import hashlib
import random
import smtplib
import sqlite3
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from zoneinfo import ZoneInfo
import streamlit as st
from signals import get_signal

st.set_page_config(
    page_title="Kimm Trader",
    page_icon="📈",
    layout="centered",
)

MIN_CONFIDENCE = 50.0
DB_PATH = Path(__file__).resolve().parent / "kimm_trader.db"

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


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                username TEXT PRIMARY KEY,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                otp_hash TEXT,
                otp_expires_at TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def send_otp_email(recipient_email: str, full_name: str, otp_code: str) -> tuple[bool, str]:
    try:
        sender_email = st.secrets["SMTP_EMAIL"]
        sender_password = st.secrets["SMTP_PASSWORD"]
    except Exception:
        return False, "Mfumo wa kutuma email bado haujawekwa kwenye Streamlit Secrets (SMTP_EMAIL / SMTP_PASSWORD)."

    msg = EmailMessage()
    msg["Subject"] = "Kimm Trader - Msimbo wa Kurejesha Password (OTP)"
    msg["From"] = f"Kimm Trader <{sender_email}>"
    msg["To"] = recipient_email
    msg.set_content(
        f"Habari {full_name},\n\n"
        f"Msimbo wako (OTP) wa kubadili password kwenye Kimm Trader ni: {otp_code}\n\n"
        f"Msimbo huu utaisha muda wake baada ya dakika 10.\n"
        f"Kama hukuomba kubadili password, puuzia ujumbe huu."
    )

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(sender_email, sender_password)
            smtp.send_message(msg)
        return True, "Msimbo (OTP) umetumwa kwenye email yako! Angalia Inbox au Spam."
    except Exception as e:
        return False, f"Imeshindwa kutuma email: {e}"


def create_user(username: str, full_name: str, email: str, password: str) -> tuple[bool, str]:
    clean_user = username.strip().lower()
    clean_name = full_name.strip() or clean_user
    clean_email = email.strip().lower()

    if not clean_user or not clean_email or not password:
        return False, "Username, email, na password vinahitajika."
    if " " in clean_user:
        return False, "Username isiruhusu nafasi tupu."
    if "@" not in clean_email or "." not in clean_email:
        return False, "Tafadhali weka email iliyo sahihi."
    if len(password) < 4:
        return False, "Password iwe na angalau herufi 4."

    with get_connection() as conn:
        existing_user = conn.execute(
            "SELECT username FROM users WHERE username = ?",
            (clean_user,),
        ).fetchone()
        if existing_user:
            return False, "Username hiyo tayari imesajiliwa. Chagua nyingine."

        existing_email = conn.execute(
            "SELECT email FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
        if existing_email:
            return False, "Email hiyo tayari imeshasajiliwa."

        conn.execute(
            """
            INSERT INTO users (username, full_name, email, password_hash, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                clean_user,
                clean_name,
                clean_email,
                hash_secret(password),
                datetime.utcnow().isoformat(),
            ),
        )
        conn.commit()

    return True, "Usajili umekamilika na kuhifadhiwa!"


def get_user(username: str) -> dict | None:
    clean_user = username.strip().lower()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT username, full_name, email, password_hash, otp_hash, otp_expires_at FROM users WHERE username = ?",
            (clean_user,),
        ).fetchone()
    return dict(row) if row else None


def get_user_by_email(email: str) -> dict | None:
    clean_email = email.strip().lower()
    with get_connection() as conn:
        row = conn.execute(
            "SELECT username, full_name, email, password_hash, otp_hash, otp_expires_at FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
    return dict(row) if row else None


def verify_login(username_or_email: str, password: str) -> dict | None:
    identifier = username_or_email.strip().lower()
    user = get_user_by_email(identifier) if "@" in identifier else get_user(identifier)
    if user and user["password_hash"] == hash_secret(password):
        return user
    return None


def request_password_otp(email: str) -> tuple[bool, str]:
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        return False, "Tafadhali weka email yako iliyo sahihi."

    user = get_user_by_email(clean_email)
    if not user:
        return False, "Hakuna akaunti iliyosajiliwa na email hiyo."

    otp_code = f"{random.randint(100000, 999999)}"
    expires_at = (datetime.utcnow() + timedelta(minutes=10)).isoformat()

    sent, msg = send_otp_email(clean_email, user["full_name"], otp_code)
    if not sent:
        return False, msg

    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET otp_hash = ?, otp_expires_at = ? WHERE email = ?",
            (hash_secret(otp_code), expires_at, clean_email),
        )
        conn.commit()

    return True, msg


def reset_password_with_otp(email: str, otp_code: str, new_password: str) -> tuple[bool, str]:
    clean_email = email.strip().lower()
    clean_otp = otp_code.strip()

    if not clean_email or not clean_otp or not new_password:
        return False, "Tafadhali jaza email, msimbo (OTP), na password mpya."
    if len(new_password) < 4:
        return False, "Password mpya iwe na angalau herufi 4."

    user = get_user_by_email(clean_email)
    if not user:
        return False, "Akaunti yenye email hiyo haipo."
    if not user.get("otp_hash") or not user.get("otp_expires_at"):
        return False, "Bonyeza kwanza 'Tuma Msimbo (OTP)' kupata msimbo kwenye email."

    if datetime.utcnow() > datetime.fromisoformat(user["otp_expires_at"]):
        return False, "Msimbo (OTP) umeisha muda wake (dakika 10). Omba mwingine."

    if user["otp_hash"] != hash_secret(clean_otp):
        return False, "Msimbo (OTP) ulioingiza si sahihi."

    with get_connection() as conn:
        conn.execute(
            "UPDATE users SET password_hash = ?, otp_hash = NULL, otp_expires_at = NULL WHERE email = ?",
            (hash_secret(new_password), clean_email),
        )
        conn.commit()

    return True, "Password imebadilishwa kikamilifu! Sasa unaweza kuingia (Login)."


def resolve_ticker(user_pair: str) -> str:
    cleaned = user_pair.strip().upper().replace("/", "")
    if cleaned in PAIR_MAP:
        return PAIR_MAP[cleaned]
    if len(cleaned) == 6 and cleaned.isalpha():
        return f"{cleaned}=X"
    return cleaned


def evaluate_mode(res: dict, min_conf: float = MIN_CONFIDENCE) -> dict:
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


init_db()

if "logged_in_user" not in st.session_state:
    st.session_state.logged_in_user = None

if "active_page" not in st.session_state:
    st.session_state.active_page = "Home"


def show_auth_screen():
    st.markdown(LOGO_HTML, unsafe_allow_html=True)
    st.caption("Jisajili kama wewe ni mgeni, au ingia kama tayari una akaunti")

    tab_login, tab_register, tab_recover = st.tabs([
        "🔐 Login (Ingia)",
        "📝 Register (Jisajili)",
        "📧 Sahau Password",
    ])

    with tab_login:
        with st.form("login_form"):
            identifier = st.text_input("Username au Email").strip().lower()
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Ingia", type="primary", use_container_width=True)

            if submitted:
                if not identifier or not password:
                    st.error("Tafadhali jaza username/email na password.")
                else:
                    user = verify_login(identifier, password)
                    if user:
                        st.session_state.logged_in_user = user["username"]
                        st.session_state.active_page = "Home"
                        st.success("Umeingia kwa mafanikio!")
                        st.rerun()
                    else:
                        st.error("Taarifa ulizoingiza si sahihi. Kama huna akaunti, jisajili kwenye tab ya Register.")

    with tab_register:
        st.write("Tengeneza akaunti yako hapa chini:")
        with st.form("register_form"):
            full_name = st.text_input("Jina Kamili (Hiari)").strip()
            new_username = st.text_input("Chagua Username").strip().lower()
            email = st.text_input("Email Yako (itatumika kurejesha password)").strip().lower()
            new_password = st.text_input("Tengeneza Password (angalau herufi 4)", type="password")
            confirm_password = st.text_input("Thibitisha Password", type="password")
            reg_submitted = st.form_submit_button("Jisajili", type="primary", use_container_width=True)

            if reg_submitted:
                if new_password != confirm_password:
                    st.error("Password mbili hazifanani.")
                else:
                    ok, msg = create_user(new_username, full_name, email, new_password)
                    if ok:
                        st.session_state.logged_in_user = new_username
                        st.session_state.active_page = "Home"
                        st.success(msg)
                        st.rerun()
                    else:
                        st.error(msg)

    with tab_recover:
        st.write("**Hatua ya 1:** Weka email uliyojisajilia nayo ili utumiwe msimbo (OTP).")
        rec_email = st.text_input("Email yako", key="recover_email_input").strip().lower()

        if st.button("📨 Tuma Msimbo (OTP) Kwenye Email", use_container_width=True):
            ok, msg = request_password_otp(rec_email)
            if ok:
                st.success(msg)
            else:
                st.error(msg)

        st.divider()
        st.write("**Hatua ya 2:** Ingiza msimbo uliopokea kwenye email na password mpya.")
        with st.form("recover_form"):
            otp_input = st.text_input("Msimbo (OTP wa tarakimu 6)").strip()
            rec_new_pass = st.text_input("Password Mpya (angalau herufi 4)", type="password")
            rec_confirm_pass = st.text_input("Thibitisha Password Mpya", type="password")
            rec_submitted = st.form_submit_button("Badili Password", type="primary", use_container_width=True)

            if rec_submitted:
                if rec_new_pass != rec_confirm_pass:
                    st.error("Password mpya mbili hazifanani.")
                else:
                    ok, msg = reset_password_with_otp(rec_email, otp_input, rec_new_pass)
                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)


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
    user_record = get_user(current_user)
    display_name = user_record["full_name"] if user_record else current_user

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