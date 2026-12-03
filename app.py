import streamlit as st
import pandas as pd
import requests
from datetime import datetime, timezone

st.set_page_config(page_title="NOVA SPOT AI", page_icon="📈", layout="wide")

BASE = "https://api.binance.com"
SYMBOLS = ["BTCUSDT", "ETHUSDT", "BNBUSDT", "SOLUSDT"]
INITIAL_BALANCE = 30.0

def get_klines(symbol, interval="1h", limit=250):
    r = requests.get(
        f"{BASE}/api/v3/klines",
        params={"symbol": symbol, "interval": interval, "limit": limit},
        timeout=15,
    )
    r.raise_for_status()
    cols = ["open_time","open","high","low","close","volume","close_time",
            "quote_volume","trades","taker_buy_base","taker_buy_quote","ignore"]
    df = pd.DataFrame(r.json(), columns=cols)
    for c in ["open","high","low","close","volume"]:
        df[c] = pd.to_numeric(df[c])
    return df

def indicators(df):
    x = df.copy()
    x["ema20"] = x.close.ewm(span=20, adjust=False).mean()
    x["ema50"] = x.close.ewm(span=50, adjust=False).mean()
    delta = x.close.diff()
    gain = delta.clip(lower=0).ewm(alpha=1/14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1/14, adjust=False).mean()
    rs = gain / loss.replace(0, pd.NA)
    x["rsi"] = 100 - (100 / (1 + rs))
    ema12 = x.close.ewm(span=12, adjust=False).mean()
    ema26 = x.close.ewm(span=26, adjust=False).mean()
    x["macd"] = ema12 - ema26
    x["signal"] = x.macd.ewm(span=9, adjust=False).mean()
    x["vol_avg20"] = x.volume.rolling(20).mean()
    return x

def evaluate(df):
    last = df.iloc[-1]
    score = 0
    checks = []
    conditions = [
        (last.close > last.ema20, "السعر أعلى EMA20"),
        (last.ema20 > last.ema50, "EMA20 أعلى EMA50"),
        (last.rsi >= 50 and last.rsi <= 68, "RSI ضمن نطاق زخم معتدل"),
        (last.macd > last.signal, "MACD أعلى خط الإشارة"),
        (last.volume > last.vol_avg20, "الحجم أعلى متوسط 20 شمعة"),
    ]
    for ok, label in conditions:
        if bool(ok):
            score += 1
        checks.append((label, bool(ok)))
    # Conservative educational filter; no live orders.
    action = "شراء افتراضي محتمل" if score >= 4 else "انتظار"
    return action, score, checks

def send_telegram(message):
    token = st.secrets.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = st.secrets.get("TELEGRAM_CHAT_ID", "")
    if not token or not chat_id:
        return False, "لم تُضف بيانات Telegram بعد."
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    resp = requests.post(url, data={"chat_id": chat_id, "text": message}, timeout=15)
    resp.raise_for_status()
    return True, "تم إرسال التنبيه."

st.title("📈 NOVA SPOT AI")
st.caption("Binance Spot • Balanced Strategy • Paper Trading فقط")
st.warning("هذه نسخة تعليمية للمحاكاة. لا تنفذ صفقات حقيقية ولا تطلب مفاتيح Binance.")

if "balance" not in st.session_state:
    st.session_state.balance = INITIAL_BALANCE
if "trades" not in st.session_state:
    st.session_state.trades = []
if "last_analysis" not in st.session_state:
    st.session_state.last_analysis = {}

c1, c2, c3 = st.columns(3)
c1.metric("الرصيد الافتراضي", f"${st.session_state.balance:.2f}")
c2.metric("عدد الصفقات الافتراضية", len(st.session_state.trades))
c3.metric("الأصول المراقبة", len(SYMBOLS))

st.subheader("إعداد التحليل")
interval = st.selectbox("الإطار الزمني", ["15m", "1h", "4h", "1d"], index=1)
symbol = st.selectbox("العملة", SYMBOLS)
st.caption("يتم استخدام بيانات الشموع العامة من Binance. الإشارات لا تتنبأ بالسعر ولا تضمن الربح.")

if st.button("تحليل السوق الآن", type="primary", use_container_width=True):
    try:
        raw = get_klines(symbol, interval)
        data = indicators(raw)
        action, score, checks = evaluate(data)
        last = data.iloc[-1]
        st.session_state.last_analysis = {
            "symbol": symbol, "interval": interval, "action": action,
            "score": score, "price": float(last.close),
            "rsi": float(last.rsi), "checks": checks,
            "time": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        }
    except Exception as e:
        st.error(f"تعذر جلب البيانات: {e}")

a = st.session_state.last_analysis
if a:
    st.divider()
    st.subheader(f"نتيجة تحليل {a['symbol']}")
    x1, x2, x3 = st.columns(3)
    x1.metric("آخر سعر إغلاق", f"{a['price']:.6g} USDT")
    x2.metric("RSI", f"{a['rsi']:.1f}")
    x3.metric("تقييم الشروط", f"{a['score']}/5")
    st.info(f"القرار: **{a['action']}** — {a['time']}")
    st.write("تفاصيل الإشارة")
    st.table(pd.DataFrame(a["checks"], columns=["الشرط", "متحقق"]))
    if st.button("إرسال نتيجة التحليل إلى Telegram"):
        try:
            ok, msg = send_telegram(
                f"NOVA SPOT AI\\n{a['symbol']} ({a['interval']})\\n"
                f"السعر: {a['price']:.6g} USDT\\n"
                f"RSI: {a['rsi']:.1f}\\n"
                f"الشروط: {a['score']}/5\\n"
                f"القرار: {a['action']}\\n{a['time']}\\nمحاكاة فقط."
            )
            st.success(msg) if ok else st.warning(msg)
        except Exception as e:
            st.error(f"فشل إرسال Telegram: {e}")

st.divider()
st.subheader("سجل المحاكاة")
if st.session_state.trades:
    st.dataframe(pd.DataFrame(st.session_state.trades), use_container_width=True)
else:
    st.caption("لا توجد صفقات افتراضية مسجلة. هذه النسخة الأولى تعرض الإشارات فقط؛ سنضيف محرك تنفيذ المحاكاة وسجل الصفقات الدائم بعد التأكد من الاتصال والبيانات.")

with st.expander("إعداد Telegram"):
    st.markdown("""
1. افتح Telegram وابحث عن **@BotFather**.
2. أنشئ بوتاً جديداً باستخدام `/newbot`.
3. احتفظ بالتوكن بشكل سري ولا ترسله في المحادثة.
4. أرسل رسالة إلى بوتك الجديد، ثم استخرج chat_id بالطريقة التي سنشرحها في خطوة الربط.
5. أدخل التوكن وchat_id في إعدادات Secrets داخل Streamlit Cloud، وليس داخل هذا الملف.
""")

st.caption("ملاحظة: قد تنام الاستضافة المجانية أو تعيد تشغيل التطبيق؛ حالة الجلسة والرصيد الافتراضي في هذه النسخة ليست تخزيناً دائماً.")
