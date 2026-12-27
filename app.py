import streamlit as st
import pandas as pd
from datetime import datetime

st.set_page_config(
    page_title="Iran Stock Scanner",
    page_icon="📈",
    layout="wide"
)

st.title("📈 Iran Stock Scanner")
st.caption("سیستم شناسایی فرصت‌های نوسان‌گیری بورس ایران")

st.warning(
    "نسخه آزمایشی: اطلاعات این صفحه ساختگی است. "
    "هیچ سیگنال واقعی خرید صادر نمی‌شود."
)

st.subheader("وضعیت سیستم")

c1, c2, c3 = st.columns(3)
c1.metric("سرمایه مبنا", "۳۰ میلیون تومان")
c2.metric("ریسک هر معامله", "۲ درصد")
c3.metric("سیگنال امروز", "۰")

st.divider()

st.subheader("تنظیمات اسکنر")

market = st.selectbox(
    "بازار",
    ["بورس و فرابورس", "فقط بورس", "فقط فرابورس"]
)

timeframe = st.selectbox(
    "تایم‌فریم تحلیل",
    ["۳۰ دقیقه + ۵ دقیقه", "۱۵ دقیقه + ۵ دقیقه"]
)

min_score = st.slider(
    "حداقل امتیاز بررسی سهم",
    50, 100, 70
)

st.divider()

st.subheader("فهرست نمادهای آزمایشی")

data = pd.DataFrame([
    {
        "نماد": "نمونه الف",
        "امتیاز": 82,
        "وضعیت": "READY",
        "نقدشوندگی": "مناسب"
    },
    {
        "نماد": "نمونه ب",
        "امتیاز": 65,
        "وضعیت": "WATCH",
        "نقدشوندگی": "متوسط"
    },
    {
        "نماد": "نمونه ج",
        "امتیاز": 45,
        "وضعیت": "حذف",
        "نقدشوندگی": "نامناسب"
    }
])

filtered = data[data["امتیاز"] >= min_score]

st.dataframe(
    filtered,
    use_container_width=True,
    hide_index=True
)

st.info(
    "در نسخه بعدی، اطلاعات واقعی TSETMC، "
    "نمودارهای ۵ و ۳۰ دقیقه‌ای و موتور تشخیص برگشت قیمت اضافه می‌شوند."
)

st.divider()

st.subheader("آمار آزمایش استراتژی")

st.metric("تعداد معاملات ثبت‌شده", "۰")
st.metric("درصد موفقیت", "هنوز قابل محاسبه نیست")

st.caption(
    "آخرین اجرای برنامه: "
    + datetime.now().strftime("%Y-%m-%d %H:%M")
)
