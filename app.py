import json
import os
import sqlite3
import threading
from pathlib import Path

import pandas as pd
import streamlit as st
import market_watch_worker

DB = Path(os.getenv("SCANNER_DB_PATH", "/var/data/market_watch.sqlite3"))
st.set_page_config(page_title="اسکنر بورس ایران", page_icon="📈", layout="wide")

@st.cache_resource
def start_collector():
    thread = threading.Thread(target=market_watch_worker.run, name="tsetmc-collector", daemon=True)
    thread.start()
    return thread

collector = start_collector()
st.title("📈 اسکنر بورس و فرابورس")
st.caption("دریافت پیوسته داده‌های بازار و غربال اولیه نمادها")
st.caption("وضعیت پردازش جمع‌آوری: " + ("در حال اجرا" if collector.is_alive() else "متوقف؛ گزارش خطا در گزارش اجرای سرویس"))

@st.cache_data(ttl=20)
def load(path):
    if not Path(path).exists():
        return pd.DataFrame()
    con = sqlite3.connect(path, timeout=5)
    try:
        return pd.read_sql_query("SELECT ins_code,payload,updated_at FROM quotes", con)
    finally:
        con.close()

if st.button("تازه‌سازی داده‌ها"):
    st.cache_data.clear()

raw = load(str(DB))
if raw.empty:
    st.warning("هنوز داده‌ای از منبع بازار دریافت نشده است. وضعیت اجرای سرویس و دسترسی آن به منبع TSETMC باید بررسی شود.")
    st.caption(f"مسیر دیتابیس مشترک برنامه و جمع‌آوری‌کننده: {DB}")
    st.stop()

rows = []
for r in raw.to_dict("records"):
    try:
        q = json.loads(r["payload"])
    except (ValueError, TypeError):
        continue
    p, pc, hi = int(q.get("pl") or 0), int(q.get("pc") or 0), int(q.get("pmax") or 0)
    rows.append({
        "نماد": q.get("l18") or q.get("l30") or r["ins_code"],
        "آخرین قیمت": p,
        "تغییر روز (%)": round((p / pc - 1) * 100, 2) if p and pc else 0,
        "ارزش معاملات (ریال)": int(q.get("tval") or 0),
        "تعداد معاملات": int(q.get("tno") or 0),
        "فاصله از سقف روز (%)": round((hi - p) / hi * 100, 2) if hi and p else None,
        "آخرین به‌روزرسانی": r["updated_at"],
    })

df = pd.DataFrame(rows)
if df.empty:
    st.warning("داده معتبر برای نمایش وجود ندارد.")
    st.stop()

df["امتیاز اولیه"] = (
    df["ارزش معاملات (ریال)"].rank(pct=True) * 50
    + df["تعداد معاملات"].rank(pct=True) * 25
    + df["فاصله از سقف روز (%)"].apply(
        lambda x: 10 if pd.isna(x) else (25 if 0.2 <= x <= 3 else (12 if 0 <= x <= 5 else 0))
    )
).round(1)
df["وضعیت"] = df["امتیاز اولیه"].apply(
    lambda x: "بررسی بیشتر" if x >= 80 else ("زیرنظر" if x >= 65 else "رد")
)
df = df.sort_values("امتیاز اولیه", ascending=False)
a, b, c = st.columns(3)
a.metric("نمادهای دریافتی", len(df))
b.metric("امتیاز ۸۰+", int((df["امتیاز اولیه"] >= 80).sum()))
c.metric("امتیاز ۶۵ تا ۷۹", int(((df["امتیاز اولیه"] >= 65) & (df["امتیاز اولیه"] < 80)).sum()))
floor = st.slider("حداقل امتیاز", 0, 100, 65)
st.dataframe(df[df["امتیاز اولیه"] >= floor].head(100), use_container_width=True, hide_index=True)
with st.expander("محدودیت‌های امتیاز فعلی"):
    st.write("این امتیاز مقدماتی است و فقط ارزش معاملات، تعداد معاملات و فاصله از سقف روز را می‌سنجد. ورود پول حقیقی، قدرت خریدار، سابقه حمایت و مقاومت و اطلاعات بنیادی هنوز در امتیاز لحاظ نشده‌اند؛ بنابراین خروجی فعلی توصیه قطعی خرید نیست.")
