import streamlit as st
from signals import get_signal

st.set_page_config(
    page_title="Kimm Trader",
    page_icon="📈",
    layout="centered",
)

st.title("📈 Kimm Trader")
st.caption("Chagua pair, timeframe, na mode ili kupata signal ya sasa")

pair = st.text_input("Pair / Ticker", value="BTC-USD")
col1, col2 = st.columns(2)

with col1:
    interval = st.selectbox("Timeframe", ["1m", "5m", "15m", "1h", "4h", "1d"], index=1)

with col2:
    mode = st.selectbox("Mode", ["BALANCED", "TREND", "BREAKOUT"], index=0)

if st.button("Angalia Signal", type="primary", use_container_width=True):
    with st.spinner("Inachambua soko..."):
        res = get_signal(pair.strip().upper(), interval=interval, mode=mode)

    direction = res.get("direction", "NO DATA")
    if direction == "BUY":
        st.success(f"🟢 **{direction}** — {res.get('percent', 0)}% ({res.get('reason', '')})")
    elif direction == "SELL":
        st.error(f"🔴 **{direction}** — {res.get('percent', 0)}% ({res.get('reason', '')})")
    else:
        st.warning(f"🟡 **{direction}** — {res.get('percent', 0)}% ({res.get('reason', '')})")

    if res.get("price") is not None:
        m1, m2, m3 = st.columns(3)
        m1.metric("Bei ya Sasa", res["price"])
        m2.metric("Stop Loss (SL)", res["stop_loss"] if res["stop_loss"] is not None else "-")
        m3.metric("Take Profit (TP)", res["take_profit"] if res["take_profit"] is not None else "-")

        m4, m5 = st.columns(2)
        m4.metric("RSI (14)", res.get("rsi", "-"))
        m5.metric("ADX (14)", res.get("adx", "-"))

    votes = res.get("votes", {})
    if votes:
        st.subheader("Kura za Viashiria")
        st.dataframe(
            [{"Indicator / Strategy": k, "Signal": v} for k, v in votes.items()],
            use_container_width=True,
            hide_index=True,
        )