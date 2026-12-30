import json
import os
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st
import market_watch_worker

DB = Path(os.getenv("SCANNER_DB_PATH", "/var/data/market_watch.sqlite3"))
TEHRAN = ZoneInfo("Asia/Tehran")
st.set_page_config(page_title="اسکنر بورس ایران", page_icon="📈", layout="wide")


@st.cache_resource
def start_collector():
    thread = threading.Thread(target=market_watch_worker.run, name="tsetmc-collector", daemon=True)
    thread.start()
    return thread


collector = start_collector()
st.title("📈 اسکنر بورس و فرابورس")
st.caption("پایش داده‌های بازار و رویدادهای قیمتی؛ خروجی فعلی غربال اولیه است، نه سیگنال قطعی خرید.")

if st.button("تازه‌سازی داده‌ها"):
    st.cache_data.clear()


@st.cache_data(ttl=15)
def load_data(path):
    if not Path(path).exists():
        return pd.DataFrame(), pd.DataFrame(), None, 0
    con = sqlite3.connect(path, timeout=5)
    try:
        quotes = pd.read_sql_query("SELECT ins_code,payload,updated_at FROM quotes", con)
        events = pd.read_sql_query(
            "SELECT event_type,event_at,symbol,details FROM events ORDER BY event_at DESC LIMIT 50", con
        )
        latest = con.execute("SELECT MAX(observed_at) FROM observations").fetchone()[0]
        count = con.execute("SELECT COUNT(*) FROM observations").fetchone()[0]
        return quotes, events, latest, count
    finally:
        con.close()


raw, events, latest, observation_count = load_data(str(DB))
if raw.empty:
    st.warning("هنوز داده‌ای دریافت نشده است. دسترسی سرویس به TSETMC و گزارش اجرای سرویس را بررسی کنید.")
    st.caption(f"جمع‌آورنده: {'فعال' if collector.is_alive() else 'متوقف'} | دیتابیس: {DB}")
    st.stop()

try:
    latest_dt = datetime.fromisoformat(latest) if latest else None
    if latest_dt and latest_dt.tzinfo is None:
        latest_dt = latest_dt.replace(tzinfo=TEHRAN)
    age = (datetime.now(TEHRAN) - latest_dt).total_seconds() if latest_dt else None
except (TypeError, ValueError):
    age = None

if age is None:
    st.error("زمان آخرین مشاهده قابل تشخیص نیست؛ تازگی داده تأیید نشده است.")
elif age > 180:
    st.error(f"داده قدیمی است: آخرین مشاهده {int(age // 60)} دقیقه قبل.")
else:
    st.success(f"آخرین مشاهده بازار {int(age)} ثانیه قبل ثبت شده است.")

rows = []
for item in raw.to_dict("records"):
    try:
        q = json.loads(item["payload"])
        price, close, high = int(q.get("pl") or 0), int(q.get("pc") or 0), int(q.get("pmax") or 0)
        rows.append({
            "نماد": q.get("l18") or q.get("l30") or item["ins_code"],
            "آخرین قیمت": price,
            "تغییر روز (%)": round((price / close - 1) * 100, 2) if price and close else 0,
            "ارزش معاملات (ریال)": int(q.get("tval") or 0),
            "تعداد معاملات": int(q.get("tno") or 0),
            "فاصله از سقف روز (%)": round((high - price) / high * 100, 2) if high and price else None,
            "آخرین به‌روزرسانی": item["updated_at"],
        })
    except (ValueError, TypeError):
        continue

df = pd.DataFrame(rows)
if df.empty:
    st.warning("هیچ داده معتبر قیمتی برای نمایش وجود ندارد.")
    st.stop()

# Relative ranking for initial screening only; not the agreed six-factor score.
# Missing client-flow, historical levels and fundamental data are not fabricated.
df["رتبه غربال اولیه"] = (
    df["ارزش معاملات (ریال)"].rank(pct=True) * 60
    + df["تعداد معاملات"].rank(pct=True) * 20
    + df["فاصله از سقف روز (%)"].apply(
        lambda x: 20 if pd.notna(x) and 0.2 <= x <= 3 else (10 if pd.notna(x) and 0 <= x <= 5 else 0)
    )
).round(1)
df = df.sort_values("رتبه غربال اولیه", ascending=False)

a, b, c, d = st.columns(4)
a.metric("نمادهای دریافتی", len(df))
b.metric("نمادهای با ارزش معاملات بالاتر", int((df["ارزش معاملات (ریال)"] >= df["ارزش معاملات (ریال)"].quantile(.75)).sum()))
c.metric("نمادهای نزدیک سقف (۰ تا ۳٪)", int(df["فاصله از سقف روز (%)"].between(0, 3, inclusive="both").sum()))
d.metric("مشاهدات ذخیره‌شده", f"{observation_count:,}")

st.subheader("روش اول: لمس سقف و عقب‌نشینی")
st.caption("رویدادهای ثبت‌شده واقعی از جریان تابلوی امروز؛ این رویداد به‌تنهایی سیگنال ورود نیست.")
minimum_value = st.number_input("حداقل ارزش معاملات (ریال)", min_value=0, value=0, step=1000000000)
retreat_events = events[events["event_type"] == "retreat_after_upper_limit"].copy()
if not retreat_events.empty:
    retreat_events = retreat_events.merge(
        df[["نماد", "ارزش معاملات (ریال)", "آخرین قیمت", "رتبه غربال اولیه"]],
        left_on="symbol", right_on="نماد", how="left"
    )
    retreat_events = retreat_events[retreat_events["ارزش معاملات (ریال)"].fillna(0) >= minimum_value]
    st.dataframe(
        retreat_events[["event_at", "symbol", "details", "ارزش معاملات (ریال)", "آخرین قیمت", "رتبه غربال اولیه"]]
        .rename(columns={"event_at":"زمان رویداد", "symbol":"نماد", "details":"جزئیات رویداد"}),
        use_container_width=True, hide_index=True
    )
else:
    st.info("تا این لحظه رویداد عقب‌نشینی پس از لمس سقف ثبت نشده است.")

st.subheader("روش دوم: نمادهای نقدشونده نزدیک سقف روز")
st.caption("فهرست بررسی دستی است؛ نزدیک‌بودن به سقف روز به‌تنهایی شکست مقاومت یا موقعیت خرید محسوب نمی‌شود.")
near_ceiling = df[
    df["فاصله از سقف روز (%)"].between(0, 3, inclusive="both")
    & (df["ارزش معاملات (ریال)"] >= minimum_value)
].copy()
st.dataframe(
    near_ceiling[["نماد", "آخرین قیمت", "تغییر روز (%)", "ارزش معاملات (ریال)", "تعداد معاملات", "فاصله از سقف روز (%)", "رتبه غربال اولیه", "آخرین به‌روزرسانی"]].head(100),
    use_container_width=True, hide_index=True
)

st.subheader("رویدادهای قیمتی اخیر")
if events.empty:
    st.info("هنوز رویدادی ثبت نشده است.")
else:
    labels = {
        "upper_limit_touched": "لمس سقف قیمت روز",
        "retreat_after_upper_limit": "عقب‌نشینی پس از لمس سقف",
    }
    event_rows = []
    for event in events.to_dict("records"):
        try:
            details = json.loads(event["details"])
        except (ValueError, TypeError):
            details = {}
        event_rows.append({
            "زمان": event["event_at"],
            "نماد": event["symbol"],
            "رویداد": labels.get(event["event_type"], event["event_type"]),
            "عقب‌نشینی (%)": details.get("retreat_pct"),
            "آخرین قیمت": details.get("last_price"),
            "ارزش معاملات (ریال)": details.get("value"),
        })
    st.dataframe(pd.DataFrame(event_rows), use_container_width=True, hide_index=True)

with st.expander("محدودیت‌های فعلی"):
    st.write(
        "امتیاز فعلی فقط ارزش معاملات، تعداد معاملات و فاصله از سقف روز را می‌سنجد. "
        "ورود پول حقیقی، قدرت خریدار، حمایت و مقاومت تاریخی و فیلتر بنیادی هنوز محاسبه نمی‌شوند. "
        "پس امتیاز بالا به‌تنهایی توصیه خرید نیست. داده زنده نیز تا مشاهده تازگی در زمان اجرا تأییدشده محسوب نمی‌شود."
    )
