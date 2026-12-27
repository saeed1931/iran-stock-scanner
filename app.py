import json
from datetime import datetime
import pandas as pd
import streamlit as st

from tsetmc_client import fetch_market_watch, extract_rows, MarketDataError

st.set_page_config(page_title="اسکنر بورس ایران", page_icon="📈", layout="wide")
st.title("اسکنر هوشمند بورس ایران")
st.caption("نسخه آزمایشی اتصال به داده بازار؛ هنوز سیگنال معاملاتی صادر نمی‌کند.")

with st.sidebar:
    st.header("تنظیمات بررسی")
    market = st.selectbox("بازار", ["بورس و فرابورس", "فقط بورس", "فقط فرابورس"])
    strategy = st.radio("روش بررسی", ["نوسان‌گیری کوتاه‌مدت", "شکار روند چندروزه"])
    timeframe = st.selectbox("دوره بررسی", ["۵ و ۳۰ دقیقه", "۱۵ و ۶۰ دقیقه"])
    st.caption("فیلترهای ورود و امتیازدهی پس از تأیید ساختار داده واقعی فعال می‌شوند.")

c1, c2, c3 = st.columns(3)
c1.metric("روش انتخابی", strategy)
c2.metric("دوره بررسی", timeframe)
c3.metric("وضعیت سیگنال", "غیرفعال تا اعتبارسنجی داده")

st.info("در این مرحله فقط دریافت و ساختار داده خام بازار آزمایش می‌شود. هیچ نماد، قیمت یا سیگنال ساختگی در خروجی نمایش داده نمی‌شود.")

if st.button("دریافت تازه اطلاعات بازار", type="primary"):
    st.session_state.pop("market_payload", None)
    st.session_state.pop("market_error", None)
    try:
        payload = fetch_market_watch()
        rows = extract_rows(payload)
        st.session_state["market_payload"] = payload
        st.session_state["market_rows"] = rows
        st.session_state["market_fetched_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    except MarketDataError as exc:
        st.session_state["market_error"] = str(exc)
    except Exception as exc:
        st.session_state["market_error"] = f"خطای پیش‌بینی‌نشده در پردازش داده: {exc}"

if st.session_state.get("market_error"):
    st.error(st.session_state["market_error"])

rows = st.session_state.get("market_rows")
if rows is not None:
    st.success(f"داده دریافت شد؛ تعداد ردیف‌های قابل‌خواندن: {len(rows):,}")
    st.caption(f"زمان دریافت: {st.session_state.get('market_fetched_at', '—')}")
    frame = pd.json_normalize(rows)
    st.subheader("داده خام دریافتی از منبع بازار")
    st.dataframe(frame, use_container_width=True, hide_index=True)
    st.subheader("فیلدهای شناسایی‌شده")
    st.write(list(frame.columns))
    with st.expander("مشاهده نمونه پاسخ خام"):
        st.code(json.dumps(st.session_state.get("market_payload"), ensure_ascii=False, indent=2)[:20000], language="json")
    st.warning("نمایش ردیف‌ها به معنی تأیید صحت معنای فیلدها نیست. تا زمان تطبیق شناسه نماد، قیمت پایانی، آخرین معامله، حجم و ارزش معاملات با منبع معتبر، رتبه‌بندی و سیگنال صادر نمی‌شود.")
else:
    st.warning("هنوز داده‌ای در این نشست دریافت نشده است. برای آزمایش اتصال، دکمه دریافت تازه اطلاعات بازار را بزنید.")

st.divider()
st.subheader("مراحل بعدی توسعه")
st.markdown("""
1. تطبیق فیلدهای پاسخ با نماد، قیمت، حجم، ارزش و وضعیت مجاز معاملات.
2. دریافت داده تاریخی و ساخت کندل‌های ۵، ۱۵ و ۳۰ دقیقه‌ای.
3. پیاده‌سازی جداگانه دو روش و فیلتر نقدشوندگی.
4. ثبت همه سیگنال‌های موفق و ناموفق برای آزمون ۳۰روزه.
5. فعال‌سازی گزارش و هشدار ایمیلی پس از تکمیل زیرساخت ارسال.
""")
st.caption("این نسخه ابزار آزمایش اتصال است و توصیه خرید یا فروش ارائه نمی‌کند.")
