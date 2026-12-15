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

MIN_CONFIDENCE = 50.0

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


def evaluate_mode(res: dict, min_conf: float = MIN_CONFIDENCE) -> dict:
    """Inakagua kama mode imefikia angalau min_conf (50%) na ina mwelekeo halali (BUY/SELL)."""
    raw_dir = str(res.get("direction", "NO DATA")).upper()
    try:
        percent = float(res.get("percent", 0) or 0)
    except (TypeError, ValueError):
        percent = 0.0

    qualified = raw_dir in ("BUY", "SELL") and percent >= min_conf
    decision = raw_dir if qualified else f"BELOW {min_conf:.0f}% / NO DECISION"
    return {
        "raw_direction": raw_dir,
        "percent": percent,
        "qualified": qualified,
        "decision": decision,
        "reason": res.get("reason", ""),
    }


if "users" not in st.session_state:
    st.session_state.users = {}

if "logged_in_user" not in st.session_state:
    st.session_state.logged_in_user = None

if "active_page" not in st.session_state:
    st.session_state.active_page = "Home"


def show_auth_screen():
    st.markdown(LOGO_HTML, unsafe_allow_html=True)
    st.caption("Jisajili kama wewe ni mgeni, au ingia kama tayari una akaunti")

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
                    st.session_state.active_page = "Home"
                    st.success("Umeingia kwa mafanikio!")
                    st.rerun()
                else:
                    st.error("Username au password si sahihi. Kama huna akaunti, jisajili kwenye tab ya Register.")

    with tab_register:
        st.write("Tengeneza akaunti yako hapa chini ili uweze kuingia:")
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
                    st.session_state.active_page = "Home"
                    st.success("Usajili umekamilika! Karibu Kimm Trader.")
                    st.rerun()


def render_mode_card(mode_name: str, pair_label: str, res: dict, mode_eval: dict, entry_time_str: str, tz_short: str):
    qualified = mode_eval["qualified"]
    decision = mode_eval["decision"]
    raw_dir = mode_eval["raw_direction"]
    percent = mode_eval["percent"]
    reason = mode_eval["reason"]

    with st.container(border=True):
        st.markdown(f"### ⚙️ Mode: **{mode_name}**")

        if qualified and decision == "BUY":
            st.success(
                f"🟢 **UAMUZI: BUY** ({pair_label}) — Nguvu: **{percent:.1f}%** (≥ {MIN_CONFIDENCE:.0f}%)\n\n"
                f"⏰ **Enter at {entry_time_str} ({tz_short})** • {reason}"
            )
        elif qualified and decision == "SELL":
            st.error(
                f"🔴 **UAMUZI: SELL** ({pair_label}) — Nguvu: **{percent:.1f}%** (≥ {MIN_CONFIDENCE:.0f}%)\n\n"
                f"⏰ **Enter at {entry_time_str} ({tz_short})** • {reason}"
            )
        else:
            st.warning(
                f"🟡 **UAMUZI: HAKUNA (Chini ya {MIN_CONFIDENCE:.0f}%)** — "
                f"Hali ya sasa: **{raw_dir} ({percent:.1f}%)** • {reason}"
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


def show_home_page(display_name: str):
    st.subheader("🏠 Home — Karibu Kimm Trader")
    st.write(f"Habari **{display_name}**, karibu kwenye dashibodi yako ya uchambuzi wa masoko.")

    m1, m2, m3 = st.columns(3)
    m1.metric("Pairs Zinazopatikana", len(PAIR_MAP))
    m2.metric("Kiwango cha Mode", f"≥ {MIN_CONFIDENCE:.0f}%")
    m3.metric("Modes Zilizounganishwa", len(ALL_MODES))

    with st.container(border=True):
        st.markdown("### 📌 Mwongozo wa Haraka")
        st.markdown(
            "- **Modes Zote 3 (`BALANCED`, `TREND`, `BREAKOUT`):** Zinachambuliwa kwa pamoja ukibonyeza kuangalia signal.\n"
            f"- **Sheria ya Signal Kuu:** Hutoka tu endapo modes zote 3 zinafikisha angalau **{MIN_CONFIDENCE:.0f}%** na zina mwelekeo mmoja (`BUY` au `SELL`).\n"
            "- **Muda wa Kuingia (`Enter at`):** Huonyeshwa kulingana na **Timezone** uliyochagua na kukuachia muda wa kujiandaa."
        )

    if st.button("🚀 Nenda Kwenye Signals", type="primary", use_container_width=True):
        st.session_state.active_page = "Signals"
        st.rerun()


def show_signals_page():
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
        evals_by_mode = {}

        with st.spinner(f"Inachambua {selected_clean_pair} kwenye modes zote 3..."):
            for m in ALL_MODES:
                res = get_signal(yahoo_ticker, interval=interval, mode=m)
                results_by_mode[m] = res
                evals_by_mode[m] = evaluate_mode(res, min_conf=MIN_CONFIDENCE)

        qualified_modes = [e for e in evals_by_mode.values() if e["qualified"]]
        qualified_buy = [m for m, e in evals_by_mode.items() if e["qualified"] and e["decision"] == "BUY"]
        qualified_sell = [m for m, e in evals_by_mode.items() if e["qualified"] and e["decision"] == "SELL"]

        st.subheader(f"📊 Matokeo ya {selected_clean_pair} ({interval})")
        st.caption(
            f"Imeangaliwa saa **{checked_time_str} ({tz_short})** • "
            f"Kiwango cha uamuzi kwa kila mode: **≥ {MIN_CONFIDENCE:.0f}%** • "
            f"Modes zilizofikisha ≥{MIN_CONFIDENCE:.0f}%: **{len(qualified_modes)}/3**"
        )

        # Signal kuu hutoka tu endapo modes ZOTE 3 zimefikisha >= 50% na zina mwelekeo mmoja
        if len(qualified_buy) == len(ALL_MODES):
            avg_conf = sum(evals_by_mode[m]["percent"] for m in ALL_MODES) / len(ALL_MODES)
            st.success(
                f"🟢 **SIGNAL KUU: BUY (3/3 MODES ≥ {MIN_CONFIDENCE:.0f}% — Wastani {avg_conf:.1f}%)**\n\n"
                f"⏰ **Enter at {entry_time_str} ({tz_short})**"
            )
        elif len(qualified_sell) == len(ALL_MODES):
            avg_conf = sum(evals_by_mode[m]["percent"] for m in ALL_MODES) / len(ALL_MODES)
            st.error(
                f"🔴 **SIGNAL KUU: SELL (3/3 MODES ≥ {MIN_CONFIDENCE:.0f}% — Wastani {avg_conf:.1f}%)**\n\n"
                f"⏰ **Enter at {entry_time_str} ({tz_short})**"
            )
        else:
            st.warning(
                f"🟡 **HAKUNA SIGNAL KUU YA BUY/SELL (WAIT)**\n\n"
                f"Inahitajika **modes zote 3** ziwe na angalau **{MIN_CONFIDENCE:.0f}%** na **mwelekeo mmoja** "
                f"(BUY ≥{MIN_CONFIDENCE:.0f}%: {len(qualified_buy)}/3 | SELL ≥{MIN_CONFIDENCE:.0f}%: {len(qualified_sell)}/3)."
            )

        for mode_name in ALL_MODES:
            render_mode_card(
                mode_name,
                selected_clean_pair,
                results_by_mode[mode_name],
                evals_by_mode[mode_name],
                entry_time_str,
                tz_short,
            )


def show_main_app():
    current_user = st.session_state.logged_in_user
    display_name = st.session_state.users.get(current_user, {}).get("name", current_user)

    top_left, top_right = st.columns([3, 1])
    with top_left:
        st.markdown(LOGO_HTML, unsafe_allow_html=True)
        st.caption(f"Akaunti: **{display_name}**")
    with top_right:
        st.write("")
        if st.button("Toka (Logout)", use_container_width=True):
            st.session_state.logged_in_user = None
            st.session_state.active_page = "Home"
            st.rerun()

    # Menu kuu ya kuchagua kati ya Home na Signals
    menu_choice = st.radio(
        "Menu",
        ["Home", "Signals"],
        index=0 if st.session_state.active_page == "Home" else 1,
        horizontal=True,
        label_visibility="collapsed",
        format_func=lambda x: "🏠 Home" if x == "Home" else "📊 Signals",
    )
    st.session_state.active_page = menu_choice

    st.divider()

    if st.session_state.active_page == "Home":
        show_home_page(display_name)
    else:
        show_signals_page()


if st.session_state.logged_in_user:
    show_main_app()
else:
    show_auth_screen()