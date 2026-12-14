import hashlib
import streamlit as st
from signals import get_signal

st.set_page_config(
    page_title="Kimm Trader",
    page_icon="📈",
    layout="centered",
)

# Orodha pana ya Forex pairs (Majors, Minors/Crosses, & Exotics kwa muundo wa yfinance)
FOREX_PAIRS = [
    # --- MAJORS ---
    "EURUSD=X",
    "GBPUSD=X",
    "USDJPY=X",
    "USDCHF=X",
    "AUDUSD=X",
    "USDCAD=X",
    "NZDUSD=X",
    # --- EUR CROSSES ---
    "EURGBP=X",
    "EURJPY=X",
    "EURCHF=X",
    "EURAUD=X",
    "EURCAD=X",
    "EURNZD=X",
    # --- GBP CROSSES ---
    "GBPJPY=X",
    "GBPCHF=X",
    "GBPAUD=X",
    "GBPCAD=X",
    "GBPNZD=X",
    # --- JPY CROSSES ---
    "AUDJPY=X",
    "CADJPY=X",
    "CHFJPY=X",
    "NZDJPY=X",
    # --- OTHER MINORS ---
    "AUDCAD=X",
    "AUDCHF=X",
    "AUDNZD=X",
    "CADCHF=X",
    "NZDCAD=X",
    "NZDCHF=X",
    # --- EXOTICS & METALS ---
    "USDZAR=X",
    "USDMXN=X",
    "USDTRY=X",
    "USDSEK=X",
    "USDNOK=X",
    "USDDKK=X",
    "USDSGD=X",
    "USDHKD=X",
    "USDCNH=X",
    "USDINR=X",
    "EURZAR=X",
    "EURTRY=X",
    "EURSEK=X",
    "EURNOK=X",
    "GBPZAR=X",
    "GC=F",       # Gold (XAU/USD futures)
    "SI=F",       # Silver (XAG/USD futures)
]


def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


if "users" not in st.session_state:
    st.session_state.users = {
        "kimm": {
            "name": "Kimm Trader",
            "password_hash": hash_password("1234"),
        }
    }

if "logged_in_user" not in st.session_state:
    st.session_state.logged_in_user = None


def show_auth_screen():
    st.title("📈 Kimm Trader")
    st.caption("Ingia kwenye akaunti yako au jisajili kama wewe ni mgeni")

    tab_login, tab_register = st.tabs(["🔐 Login (Ingia)", "📝 Register (Jisajili)"])

    with tab_login:
        with st.form("login_form"):
            username = st.text_input("Username").strip().lower()
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Ingia", type="primary", use_container_width=True)

            if submitted:
                user_data = st.session_state.users.get(username)
                if not username or not password:
                    st.error("Tafadhali jaza username na password.")
                elif user_data and user_data["password_hash"] == hash_password(password):
                    st.session_state.logged_in_user = username
                    st.success("Umeingia kwa mafanikio!")
                    st.rerun()
                else:
                    st.error("Username au password si sahihi.")

        st.info("Akaunti ya majaribio: Username **`kimm`** | Password **`1234`**")

    with tab_register:
        st.write("Kama wewe ni mgeni, tengeneza akaunti mpya hapa chini:")
        with st.form("register_form"):
            full_name = st.text_input("Jina Kamili (Hiari)").strip()
            new_username = st.text_input("Chagua Username").strip().lower()
            new_password = st.text_input("Tengeneza Password (angalau herufi 4)", type="password")
            confirm_password = st.text_input("Thibitisha Password", type="password")
            reg_submitted = st.form_submit_button("Jisajili", type="primary", use_container_width=True)

            if reg_submitted:
                if not new_username or not new_password:
                    st.error("Username na password vinahitajika.")
                elif " " in new_username:
                    st.error("Username isiruhusu nafasi tupu.")
                elif new_username in st.session_state.users:
                    st.error("Username hiyo tayari imetumika. Chagua nyingine.")
                elif len(new_password) < 4:
                    st.error("Password iwe na angalau herufi 4.")
                elif new_password != confirm_password:
                    st.error("Password mbili hazifanani.")
                else:
                    st.session_state.users[new_username] = {
                        "name": full_name if full_name else new_username,
                        "password_hash": hash_password(new_password),
                    }
                    st.session_state.logged_in_user = new_username
                    st.success("Usajili umekamilika! Karibu Kimm Trader.")
                    st.rerun()


def show_main_app():
    current_user = st.session_state.logged_in_user
    display_name = st.session_state.users.get(current_user, {}).get("name", current_user)

    top_left, top_right = st.columns([3, 1])
    with top_left:
        st.title("📈 Kimm Trader")
        st.caption(f"Karibu, **{display_name}** — Chagua pair ya Forex au ingiza ya kwako")
    with top_right:
        st.write("")
        if st.button("Toka (Logout)", use_container_width=True):
            st.session_state.logged_in_user = None
            st.rerun()

    st.divider()

    # Chagua kutoka kwenye Forex pairs zote au andika pair yako mwenyewe
    pair_options = FOREX_PAIRS + ["Andika pair nyingine (Custom)"]
    selected_option = st.selectbox(
        "Chagua Pair ya Forex (unaweza kutafuta kwa kuandika)",
        pair_options,
        index=0,
    )

    if selected_option == "Andika pair nyingine (Custom)":
        clean_pair = st.text_input(
            "Ingiza Pair / Ticker unayotaka",
            placeholder="Mfano: BTC-USD, ETH-USD, US30, ^GSPC",
        ).strip().upper()
    else:
        clean_pair = selected_option

    col1, col2 = st.columns(2)
    with col1:
        interval = st.selectbox("Timeframe", ["1m", "5m", "15m", "1h", "4h", "1d"], index=1)
    with col2:
        mode = st.selectbox("Mode", ["BALANCED", "TREND", "BREAKOUT"], index=0)

    if st.button("Angalia Signal", type="primary", use_container_width=True):
        if not clean_pair:
            st.error("Tafadhali chagua au ingiza pair kwanza.")
            return

        with st.spinner(f"Inachambua {clean_pair}..."):
            res = get_signal(clean_pair, interval=interval, mode=mode)

        direction = res.get("direction", "NO DATA")
        if direction == "BUY":
            st.success(f"🟢 **{direction}** ({clean_pair}) — {res.get('percent', 0)}% ({res.get('reason', '')})")
        elif direction == "SELL":
            st.error(f"🔴 **{direction}** ({clean_pair}) — {res.get('percent', 0)}% ({res.get('reason', '')})")
        else:
            st.warning(f"🟡 **{direction}** ({clean_pair}) — {res.get('percent', 0)}% ({res.get('reason', '')})")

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


if st.session_state.logged_in_user:
    show_main_app()
else:
    show_auth_screen()