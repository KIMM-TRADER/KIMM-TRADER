import hashlib
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import streamlit as st
from signals import get_signal

st.set_page_config(
    page_title="Kimm Trader",
    page_icon="📈",
    layout="centered",
)

# Orodha ya Timezone zinazoweza kuchaguliwa na mtumiaji
TIMEZONE_OPTIONS = {
    "Africa/Dar_es_Salaam (EAT, UTC+3)": "Africa/Dar_es_Salaam",
    "UTC (GMT+0)": "UTC",
    "Europe/London (GMT/BST)": "Europe/London",
    "America/New_York (EST/EDT)": "America/New_York",
    "Asia/Dubai (GST, UTC+4)": "Asia/Dubai",
    "Asia/Tokyo (JST, UTC+9)": "Asia/Tokyo",
}

# Nembo (Logo) ya SVG ya Kimm Trader
LOGO_HTML = """
<div style="display: flex; align-items: center; gap: 14px; margin-bottom: 8px;">
    <svg width="52" height="52" viewBox="0 0 64 64" fill="none" xmlns="http://www.w3.org/2000/svg">
        <defs>
            <linearGradient id="kimmGrad" x1="0" y1="0" x2="64" y2="64" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#0F172A"/>
                <stop offset="100%" stop-color="#1E293B"/>
            </linearGradient>
            <linearGradient id="goldGreen" x1="12" y1="48" x2="52" y2="16" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#10B981"/>
                <stop offset="100%" stop-color="#F59E0B"/>
            </linearGradient>
        </defs>
        <rect width="64" height="64" rx="16" fill="url(#kimmGrad)" stroke="#334155" stroke-width="2"/>
        <rect x="16" y="34" width="5" height="14" rx="1.5" fill="#10B981"/>
        <line x1="18.5" y1="29" x2="18.5" y2="51" stroke="#10B981" stroke-width="2"/>
        <rect x="29" y="25" width="5" height="16" rx="1.5" fill="#10B981"/>
        <line x1="31.5" y1="20" x2="31.5" y2="45" stroke="#10B981" stroke-width="2"/>
        <path d="M14 44 L28 31 L36 36 L50 18" stroke="url(#goldGreen)" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
        <path d="M41 18 H50 V27" stroke="#F59E0B" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"/>
    </svg>
    <div>
        <div style="font-size: 28px; font-weight: 800; letter-spacing: 0.5px; line-height: 1.1;">
            KIMM <span style="color: #10B981;">TRADER</span>
        </div>
        <div style="font-size: 12px; color: #94A3B8; letter-spacing: 1.5px; text-transform: uppercase; margin-top: 2px;">
            Smart Forex &amp; Market Signals
        </div>
    </div>
</div>
"""

# Kamusi ya pairs: Jina safi linaloonekana kwa mtumiaji -> Ticker halisi ya yfinance
PAIR_MAP = {
    # --- MAJORS ---
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X",
    "USDCHF": "USDCHF=X",
    "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X",
    "NZDUSD": "NZDUSD=X",
    # --- EUR CROSSES ---
    "EURGBP": "EURGBP=X",
    "EURJPY": "EURJPY=X",
    "EURCHF": "EURCHF=X",
    "EURAUD": "EURAUD=X",
    "EURCAD": "EURCAD=X",
    "EURNZD": "EURNZD=X",
    # --- GBP CROSSES ---
    "GBPJPY": "GBPJPY=X",
    "GBPCHF": "GBPCHF=X",
    "GBPAUD": "GBPAUD=X",
    "GBPCAD": "GBPCAD=X",
    "GBPNZD": "GBPNZD=X",
    # --- JPY CROSSES ---
    "AUDJPY": "AUDJPY=X",
    "CADJPY": "CADJPY=X",
    "CHFJPY": "CHFJPY=X",
    "NZDJPY": "NZDJPY=X",
    # --- OTHER MINORS ---
    "AUDCAD": "AUDCAD=X",
    "AUDCHF": "AUDCHF=X",
    "AUDNZD": "AUDNZD=X",
    "CADCHF": "CADCHF=X",
    "NZDCAD": "NZDCAD=X",
    "NZDCHF": "NZDCHF=X",
    # --- EXOTICS ---
    "USDZAR": "USDZAR=X",
    "USDMXN": "USDMXN=X",
    "USDTRY": "USDTRY=X",
    "USDSEK": "USDSEK=X",
    "USDNOK": "USDNOK=X",
    "USDDKK": "USDDKK=X",
    "USDSGD": "USDSGD=X",
    "USDHKD": "USDHKD=X",
    "USDCNH": "USDCNH=X",
    "USDINR": "USDINR=X",
    "EURZAR": "EURZAR=X",
    "EURTRY": "EURTRY=X",
    "EURSEK": "EURSEK=X",
    "EURNOK": "EURNOK=X",
    "GBPZAR": "GBPZAR=X",
    # --- METALS & CRYPTO ---
    "XAUUSD (Gold)": "GC=F",
    "XAGUSD (Silver)": "SI=F",
    "BTCUSD": "BTC-USD",
    "ETHUSD": "ETH-USD",
    "SOLUSD": "SOL-USD",
}

ALL_MODES = ["BALANCED", "TREND", "BREAKOUT"]


def resolve_ticker(user_pair: str) -> str:
    """Inabadilisha jina safi la pair (mfano USDJPY) kwenda muundo wa yfinance nyuma ya pazia."""
    cleaned = user_pair.strip().upper().replace("/", "")
    if cleaned in PAIR_MAP:
        return PAIR_MAP[cleaned]
    if len(cleaned) == 6 and cleaned.isalpha():
        return f"{cleaned}=X"
    return cleaned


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
    st.markdown(LOGO_HTML, unsafe_allow_html=True)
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


def render_mode_card(mode_name: str, pair_label: str, res: dict, entry_time_str: str, tz_short: str):
    direction = res.get("direction", "NO DATA")
    percent = res.get("percent", 0)
    reason = res.get("reason", "")

    with st.container(border=True):
        st.markdown(f"### ⚙️ Mode: **{mode_name}**")

        if direction == "BUY":
            st.success(
                f"🟢 **DIRECTION: {direction}** ({pair_label}) — Nguvu: **{percent}%**\n\n"
                f"⏰ **Enter at {entry_time_str} ({tz_short})** (Interval ya dakika 1) • {reason}"
            )
        elif direction == "SELL":
            st.error(
                f"🔴 **DIRECTION: {direction}** ({pair_label}) — Nguvu: **{percent}%**\n\n"
                f"⏰ **Enter at {entry_time_str} ({tz_short})** (Interval ya dakika 1) • {reason}"
            )
        else:
            st.warning(
                f"🟡 **DIRECTION: {direction}** ({pair_label}) — Nguvu: **{percent}%**\n\n"
                f"⏰ **Next check / window: {entry_time_str} ({tz_short})** • {reason}"
            )

        if res.get("price") is not None:
            c1, c2, c3 = st.columns(3)
            c1.metric("Bei ya Sasa", res["price"])
            c2.metric("Stop Loss (SL)", res["stop_loss"] if res["stop_loss"] is not None else "-")
            c3.metric("Take Profit (TP)", res["take_profit"] if res["take_profit"] is not None else "-")

            c4, c5 = st.columns(2)
            c4.metric("RSI (14)", res.get("rsi", "-"))
            c5.metric("ADX (14)", res.get("adx", "-"))

        votes = res.get("votes", {})
        if votes:
            with st.expander(f"Ona kura za viashiria ({mode_name})"):
                st.dataframe(
                    [{"Indicator / Strategy": k, "Signal": v} for k, v in votes.items()],
                    use_container_width=True,
                    hide_index=True,
                )


def show_main_app():
    current_user = st.session_state.logged_in_user
    display_name = st.session_state.users.get(current_user, {}).get("name", current_user)

    top_left, top_right = st.columns([3, 1])
    with top_left:
        st.markdown(LOGO_HTML, unsafe_allow_html=True)
        st.caption(f"Karibu, **{display_name}** — Tafuta au chagua pair unayotaka")
    with top_right:
        st.write("")
        if st.button("Toka (Logout)", use_container_width=True):
            st.session_state.logged_in_user = None
            st.rerun()

    st.divider()

    # Kisanduku cha kutafuta pair haraka
    search_query = st.text_input(
        "🔍 Tafuta Pair (andika jina la pair mfano: USDJPY, EURUSD, GBP, XAUUSD)",
        placeholder="Andika hapa kutafuta pair...",
    ).strip().upper().replace("/", "")

    all_clean_pairs = list(PAIR_MAP.keys())

    if search_query:
        filtered_pairs = [p for p in all_clean_pairs if search_query in p.upper()]
        if not filtered_pairs:
            filtered_pairs = [search_query]
    else:
        filtered_pairs = all_clean_pairs

    selected_clean_pair = st.selectbox(
        f"Chagua Pair ({len(filtered_pairs)} zimepatikana)",
        filtered_pairs,
        index=0,
    )

    col1, col2 = st.columns(2)
    with col1:
        interval = st.selectbox(
            "Timeframe ya Uchambuzi",
            ["1m", "5m", "15m", "1h", "4h", "1d"],
            index=0,
        )
    with col2:
        selected_tz_label = st.selectbox(
            "🌍 Timezone",
            list(TIMEZONE_OPTIONS.keys()),
            index=0,
        )

    tz_name = TIMEZONE_OPTIONS[selected_tz_label]
    user_tz = ZoneInfo(tz_name)

    if st.button("Angalia Signal (Modes Zote)", type="primary", use_container_width=True):
        if not selected_clean_pair:
            st.error("Tafadhali tafuta au chagua pair kwanza.")
            return

        yahoo_ticker = resolve_ticker(selected_clean_pair)

        # Muda wa sasa na muda wa kuingia (kwa sheria ya sekunde 15+ za kujiandaa)
        now_user_tz = datetime.now(user_tz)
        minutes_to_add = 2 if now_user_tz.second >= 45 else 1
        entry_user_tz = (now_user_tz + timedelta(minutes=minutes_to_add)).replace(second=0, microsecond=0)

        checked_time_str = now_user_tz.strftime("%H:%M:%S")
        entry_time_str = entry_user_tz.strftime("%H:%M")
        tz_short = now_user_tz.tzname() or tz_name

        results_by_mode = {}
        with st.spinner(f"Inachambua {selected_clean_pair} kwenye modes zote 3..."):
            for m in ALL_MODES:
                results_by_mode[m] = get_signal(yahoo_ticker, interval=interval, mode=m)

        directions = [r.get("direction", "NO DATA") for r in results_by_mode.values()]
        buy_count = directions.count("BUY")
        sell_count = directions.count("SELL")

        st.subheader(f"📊 Matokeo ya {selected_clean_pair} ({interval})")
        st.caption(
            f"Imeangaliwa saa **{checked_time_str} ({tz_short})** • "
            f"Muda wa kuingia (1m interval): **Enter at {entry_time_str} ({tz_short})**"
        )

        if buy_count >= 2:
            st.success(f"🔥 **CONSENSUS ({buy_count}/3 MODES): BUY** — **Enter at {entry_time_str} ({tz_short})**")
        elif sell_count >= 2:
            st.error(f"🔥 **CONSENSUS ({sell_count}/3 MODES): SELL** — **Enter at {entry_time_str} ({tz_short})**")
        else:
            st.info(
                f"⚖️ **CONSENSUS: HAKUNA MAKUBALIANO YA PAMOJA** (BUY: {buy_count}, SELL: {sell_count}) — "
                f"Angalia maelezo ya kila mode hapa chini."
            )

        for mode_name in ALL_MODES:
            render_mode_card(mode_name, selected_clean_pair, results_by_mode[mode_name], entry_time_str, tz_short)


if st.session_state.logged_in_user:
    show_main_app()
else:
    show_auth_screen()