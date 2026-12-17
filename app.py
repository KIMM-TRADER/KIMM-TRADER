from datetime import datetime, timedelta
from email.message import EmailMessage
import hashlib
from pathlib import Path
import random
import re
import smtplib
import sqlite3
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from PIL import Image
import streamlit as st
import yfinance as yf

try:
    import pytesseract
except ImportError:
    pytesseract = None

try:
    from signals import get_signal
except ImportError:
    get_signal = None

EAT_TZ = ZoneInfo("Africa/Dar_es_Salaam")
MIN_CONFIDENCE = 50.0
DB_PATH = Path(__file__).resolve().parent / "kimm_trader.db"

st.set_page_config(
    page_title="Kimm Trader",
    page_icon="📈",
    layout="wide",
)

st.markdown(
    """
    <style>
        .block-container {
            max-width: 1120px;
            padding-top: 1.4rem;
            padding-bottom: 2.5rem;
        }
        [data-testid="stCameraInput"] video,
        [data-testid="stCameraInput"] canvas,
        [data-testid="stCameraInput"] img {
            width: 100% !important;
            min-height: 360px !important;
            max-height: 540px !important;
            object-fit: cover !important;
            border-radius: 12px !important;
        }
    </style>
    """,
    unsafe_allow_html=True,
)

if "logged_in_user" not in st.session_state:
    st.session_state["logged_in_user"] = None
if "active_page" not in st.session_state:
    st.session_state["active_page"] = "Home"

TIMEZONE_OPTIONS = {
    "Africa/Dar_es_Salaam (EAT, UTC+3)": "Africa/Dar_es_Salaam",
    "UTC (GMT+0)": "UTC",
    "Europe/London (GMT/BST)": "Europe/London",
    "America/New_York (EST/EDT)": "America/New_York",
    "Asia/Dubai (GST, UTC+4)": "Asia/Dubai",
    "Asia/Tokyo (JST, UTC+9)": "Asia/Tokyo",
}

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

PAIR_MAP = {
    "EURUSD": "EURUSD=X",
    "GBPUSD": "GBPUSD=X",
    "USDJPY": "USDJPY=X",
    "USDCHF": "USDCHF=X",
    "AUDUSD": "AUDUSD=X",
    "USDCAD": "USDCAD=X",
    "NZDUSD": "NZDUSD=X",
    "EURGBP": "EURGBP=X",
    "EURJPY": "EURJPY=X",
    "EURCHF": "EURCHF=X",
    "EURAUD": "EURAUD=X",
    "EURCAD": "EURCAD=X",
    "EURNZD": "EURNZD=X",
    "GBPJPY": "GBPJPY=X",
    "GBPCHF": "GBPCHF=X",
    "GBPAUD": "GBPAUD=X",
    "GBPCAD": "GBPCAD=X",
    "GBPNZD": "GBPNZD=X",
    "AUDJPY": "AUDJPY=X",
    "CADJPY": "CADJPY=X",
    "CHFJPY": "CHFJPY=X",
    "NZDJPY": "NZDJPY=X",
    "AUDCAD": "AUDCAD=X",
    "AUDCHF": "AUDCHF=X",
    "AUDNZD": "AUDNZD=X",
    "CADCHF": "CADCHF=X",
    "NZDCAD": "NZDCAD=X",
    "NZDCHF": "NZDCHF=X",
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
    "XAUUSD (Gold)": "GC=F",
    "XAGUSD (Silver)": "SI=F",
    "BTCUSD": "BTC-USD",
    "ETHUSD": "ETH-USD",
    "SOLUSD": "SOL-USD",
}

ALL_MODES = ["BALANCED", "TREND", "BREAKOUT"]


def _utc_now() -> datetime:
    return datetime.now(ZoneInfo("UTC")).replace(tzinfo=None)


def _eat_now() -> datetime:
    return datetime.now(EAT_TZ)


def hash_secret(value: str) -> str:
    return hashlib.sha256(value.strip().encode("utf-8")).hexdigest()


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE,
            full_name TEXT,
            email TEXT UNIQUE,
            password_hash TEXT,
            otp_hash TEXT,
            otp_expires_at TEXT,
            created_at TEXT
        )
        """
    )
    existing_cols = {
        row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()
    }
    if "created_at" not in existing_cols:
        conn.execute("ALTER TABLE users ADD COLUMN created_at TEXT")
    conn.commit()


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)
    return conn


def init_db() -> None:
    with get_connection() as conn:
        ensure_schema(conn)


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
    except Exception as exc:
        return False, f"Imeshindwa kutuma email: {exc}"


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
                _utc_now().isoformat(),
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
    expires_at = (_utc_now() + timedelta(minutes=10)).isoformat()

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

    if _utc_now() > datetime.fromisoformat(user["otp_expires_at"]):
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


@st.cache_data(ttl=120, show_spinner=False)
def compute_support_resistance(
    ticker: str,
    interval: str,
    lookback: int = 25,
    near_pct: float = 0.002,
) -> dict:
    period_map = {
        "1m": "2d",
        "3m": "5d",
        "5m": "5d",
        "15m": "10d",
        "1h": "1mo",
        "4h": "3mo",
        "1d": "6mo",
    }
    period = period_map.get(interval, "5d")

    try:
        df = yf.download(ticker, period=period, interval=interval, progress=False, auto_adjust=False)
        if df is None or df.empty:
            return {"support": None, "resistance": None, "current": None, "zone": "UNKNOWN", "detail": "S&R haikupatikana."}

        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [col[0] for col in df.columns]

        recent = df.tail(lookback)
        if len(recent) < 5:
            return {"support": None, "resistance": None, "current": None, "zone": "UNKNOWN", "detail": "Mishumaa michache kwa S&R."}

        support = float(recent["Low"].min())
        resistance = float(recent["High"].max())
        current = float(recent["Close"].iloc[-1])

        if support <= 0 or resistance <= 0 or resistance <= support:
            return {"support": support, "resistance": resistance, "current": current, "zone": "UNKNOWN", "detail": "Viwango vya S&R haviko wazi."}

        near_sup = current <= support * (1.0 + near_pct)
        near_res = current >= resistance * (1.0 - near_pct)

        if near_sup:
            zone = "NEAR_SUPPORT"
            detail = f"Bei ipo karibu na Support ({support:.5f}) | Resistance: {resistance:.5f}"
        elif near_res:
            zone = "NEAR_RESISTANCE"
            detail = f"Bei ipo karibu na Resistance ({resistance:.5f}) | Support: {support:.5f}"
        else:
            zone = "MID_RANGE"
            detail = f"Bei ipo kati ya Support ({support:.5f}) na Resistance ({resistance:.5f})"

        return {
            "support": support,
            "resistance": resistance,
            "current": current,
            "zone": zone,
            "detail": detail,
        }
    except Exception:
        return {"support": None, "resistance": None, "current": None, "zone": "UNKNOWN", "detail": "Hitilafu kuvuta data ya S&R."}


def analyze_chart_image(image_source, timeframe: str = "5m", min_confidence: float = 50.0) -> dict:
    try:
        if isinstance(image_source, Image.Image):
            img = image_source.convert("RGB")
        else:
            img = Image.open(image_source).convert("RGB")

        img_small = img.resize((240, 140))
        arr = np.asarray(img_small, dtype=np.float32)

        r = arr[:, :, 0]
        g = arr[:, :, 1]
        b = arr[:, :, 2]

        green_mask = (g > r + 22) & (g > b + 18) & (g > 80)
        red_mask = (r > g + 22) & (r > b + 18) & (r > 80)
        candle_mask = green_mask | red_mask

        green_count = float(np.sum(green_mask))
        red_count = float(np.sum(red_mask))
        colored_pixels = green_count + red_count

        if colored_pixels < 250:
            return {
                "ok": True,
                "timeframe": timeframe,
                "direction": "NEUTRAL",
                "signal_action": "WAIT",
                "percent": 0.0,
                "buy_pct": 0.0,
                "sell_pct": 0.0,
                "buy_votes": 0,
                "sell_votes": 0,
                "total_factors": 0,
                "price": None,
                "stop_loss": None,
                "take_profit": None,
                "rsi": "-",
                "adx": "-",
                "reason": f"[{timeframe}] WAIT (0.0%) — Hakuna chati ya mishumaa ya kutosha mbele ya kamera.",
                "votes": {},
                "sr_info": {
                    "support": None,
                    "resistance": None,
                    "current": None,
                    "zone": "UNKNOWN",
                    "detail": f"Elekeza kamera kwenye chati ya {timeframe}.",
                },
            }

        green_ratio = green_count / colored_pixels
        red_ratio = red_count / colored_pixels

        cols_y = []
        cols_color = []
        for x in range(240):
            g_y = np.where(green_mask[:, x])[0]
            r_y = np.where(red_mask[:, x])[0]
            if len(g_y) >= 2 or len(r_y) >= 2:
                if len(g_y) >= len(r_y):
                    cols_y.append(float(np.mean(g_y)))
                    cols_color.append(1)
                else:
                    cols_y.append(float(np.mean(r_y)))
                    cols_color.append(-1)

        all_y, _ = np.where(candle_mask)
        top_y = float(np.percentile(all_y, 8))
        bottom_y = float(np.percentile(all_y, 92))
        latest_y = float(cols_y[-1]) if cols_y else float(np.percentile(all_y, 50))

        resistance_level = round(max(1.0, min(99.0, (1.0 - top_y / 140.0) * 100.0)), 1)
        support_level = round(max(1.0, min(99.0, (1.0 - bottom_y / 140.0) * 100.0)), 1)
        current_level = round(max(1.0, min(99.0, (1.0 - latest_y / 140.0) * 100.0)), 1)

        span = max(5.0, resistance_level - support_level)
        pos_in_range = (current_level - support_level) / span
        if pos_in_range <= 0.25:
            sr_signal = "BUY"
            zone = "NEAR_SUPPORT"
        elif pos_in_range >= 0.75:
            sr_signal = "SELL"
            zone = "NEAR_RESISTANCE"
        else:
            sr_signal = "NEUTRAL"
            zone = "MID_RANGE"
        sr_detail = f"[{timeframe}] Support {support_level} • Resistance {resistance_level} • {zone}"

        ob_signal = "NEUTRAL"
        ob_label = "NO CLEAR OB"
        if len(cols_color) >= 5:
            last_dir = cols_color[-1]
            prev_slice = cols_color[-5:-1]
            if last_dir == 1 and (-1 in prev_slice):
                ob_signal = "BUY"
                ob_label = "BULLISH ORDER BLOCK"
            elif last_dir == -1 and (1 in prev_slice):
                ob_signal = "SELL"
                ob_label = "BEARISH ORDER BLOCK"

        fvg_signal = "NEUTRAL"
        fvg_label = "NO FVG"
        if len(cols_y) >= 4:
            gap_diff = cols_y[-3] - cols_y[-1]
            if gap_diff > 8.0:
                fvg_signal = "BUY"
                fvg_label = "BULLISH FVG"
            elif gap_diff < -8.0:
                fvg_signal = "SELL"
                fvg_label = "BEARISH FVG"

        recent_colors = cols_color[-3:] if len(cols_color) >= 3 else cols_color
        g_recent = sum(1 for c in recent_colors if c == 1)
        r_recent = sum(1 for c in recent_colors if c == -1)
        if g_recent >= 2 and green_ratio >= red_ratio:
            candle_signal = "BUY"
            candle_label = "BULLISH CANDLES"
        elif r_recent >= 2 and red_ratio >= green_ratio:
            candle_signal = "SELL"
            candle_label = "BEARISH CANDLES"
        else:
            candle_signal = "NEUTRAL"
            candle_label = "MIXED / DOJI"

        if len(cols_y) >= 6:
            y_arr = np.array(cols_y, dtype=np.float32)
            x_idx = np.arange(len(y_arr), dtype=np.float32)
            slope_y = float(np.polyfit(x_idx, y_arr, 1)[0])
            if slope_y < -0.35:
                trendline_signal = "BUY"
                trendline_label = "BULLISH TRENDLINE"
            elif slope_y > 0.35:
                trendline_signal = "SELL"
                trendline_label = "BEARISH TRENDLINE"
            else:
                trendline_signal = "NEUTRAL"
                trendline_label = "FLAT / SIDEWAYS"
        else:
            trendline_signal = "NEUTRAL"
            trendline_label = "INSUFFICIENT DATA"

        if len(cols_y) >= 9:
            chunk = len(cols_y) // 3
            s1_min, s1_max = float(np.min(cols_y[:chunk])), float(np.max(cols_y[:chunk]))
            s3_min, s3_max = float(np.min(cols_y[-chunk:])), float(np.max(cols_y[-chunk:]))
            if (s3_max < s1_max - 3.0) and (s3_min < s1_min - 3.0):
                ms_signal = "BUY"
                ms_label = "BULLISH BOS (HH/HL)"
            elif (s3_max > s1_max + 3.0) and (s3_min > s1_min + 3.0):
                ms_signal = "SELL"
                ms_label = "BEARISH BOS (LH/LL)"
            else:
                ms_signal = "NEUTRAL"
                ms_label = "CONSOLIDATION / RANGE"
        else:
            ms_signal = "NEUTRAL"
            ms_label = "RANGE"

        liq_signal = "NEUTRAL"
        liq_label = "NO SWEEP"
        if len(cols_y) >= 8:
            prior_high_y = float(np.min(cols_y[:-2]))
            prior_low_y = float(np.max(cols_y[:-2]))
            last_y_val = cols_y[-1]
            prev_y_val = cols_y[-2]

            if prev_y_val > prior_low_y + 2.0 and last_y_val < prior_low_y:
                liq_signal = "BUY"
                liq_label = "SELL-SIDE LIQUIDITY SWEEP"
            elif prev_y_val < prior_high_y - 2.0 and last_y_val > prior_high_y:
                liq_signal = "SELL"
                liq_label = "BUY-SIDE LIQUIDITY SWEEP"

        raw_factors = [
            ("Support & Resistance", sr_signal, zone, (zone != "UNKNOWN") and (sr_signal in ("BUY", "SELL"))),
            ("Order Block", ob_signal, ob_label, (ob_label != "NO CLEAR OB") and (ob_signal in ("BUY", "SELL"))),
            ("Fair Value Gap", fvg_signal, fvg_label, (fvg_label != "NO FVG") and (fvg_signal in ("BUY", "SELL"))),
            ("Candlestick Pattern", candle_signal, candle_label, (candle_label != "MIXED / DOJI") and (candle_signal in ("BUY", "SELL"))),
            ("Trendline", trendline_signal, trendline_label, (trendline_label not in ("INSUFFICIENT DATA", "FLAT / SIDEWAYS")) and (trendline_signal in ("BUY", "SELL"))),
            ("Market Structure", ms_signal, ms_label, (ms_label not in ("RANGE", "CONSOLIDATION / RANGE")) and (ms_signal in ("BUY", "SELL"))),
            ("Liquidity Sweep", liq_signal, liq_label, (liq_label != "NO SWEEP") and (liq_signal in ("BUY", "SELL"))),
        ]

        active_factors = [(name, sig, detail) for name, sig, detail, ok_flag in raw_factors if ok_flag]
        total_factors = len(active_factors)

        if total_factors == 0:
            return {
                "ok": True,
                "timeframe": timeframe,
                "direction": "NEUTRAL",
                "signal_action": "WAIT",
                "percent": 0.0,
                "buy_pct": 0.0,
                "sell_pct": 0.0,
                "buy_votes": 0,
                "sell_votes": 0,
                "total_factors": 0,
                "price": None,
                "stop_loss": None,
                "take_profit": None,
                "rsi": "-",
                "adx": "-",
                "reason": f"[{timeframe}] WAIT (0.0%) — Hakuna kipengele kilichopatikana wazi kwenye picha.",
                "votes": {},
                "sr_info": {
                    "support": support_level,
                    "resistance": resistance_level,
                    "current": current_level,
                    "zone": zone,
                    "detail": sr_detail,
                },
            }

        votes = {name: f"{sig} — {detail}" for name, sig, detail in active_factors}
        buy_reasons = [f"{name} ({detail})" for name, sig, detail in active_factors if sig == "BUY"]
        sell_reasons = [f"{name} ({detail})" for name, sig, detail in active_factors if sig == "SELL"]

        buy_votes = len(buy_reasons)
        sell_votes = len(sell_reasons)

        buy_pct = round((buy_votes / total_factors) * 100.0, 1)
        sell_pct = round((sell_votes / total_factors) * 100.0, 1)

        if buy_votes > sell_votes and buy_pct >= min_confidence:
            signal_action = "BUY"
            direction = "BUY"
            percent = buy_pct
            reason_text = f"[{timeframe}] BUY {buy_pct}% ({buy_votes}/{total_factors}) — {' • '.join(buy_reasons)}"
        elif sell_votes > buy_votes and sell_pct >= min_confidence:
            signal_action = "SELL"
            direction = "SELL"
            percent = sell_pct
            reason_text = f"[{timeframe}] SELL {sell_pct}% ({sell_votes}/{total_factors}) — {' • '.join(sell_reasons)}"
        else:
            signal_action = "WAIT"
            direction = "NEUTRAL"
            percent = max(buy_pct, sell_pct)
            reason_text = (
                f"[{timeframe}] WAIT ({percent}%) — Hakuna upande mmoja uliotimiza {min_confidence:.0f}% "
                f"kati ya vipengele {total_factors} vilivyopo."
            )

        return {
            "ok": True,
            "timeframe": timeframe,
            "direction": direction,
            "signal_action": signal_action,
            "percent": percent,
            "buy_pct": buy_pct,
            "sell_pct": sell_pct,
            "buy_votes": buy_votes,
            "sell_votes": sell_votes,
            "total_factors": total_factors,
            "price": None,
            "stop_loss": None,
            "take_profit": None,
            "rsi": "-",
            "adx": "-",
            "reason": reason_text,
            "votes": votes,
            "sr_info": {
                "support": support_level,
                "resistance": resistance_level,
                "current": current_level,
                "zone": zone,
                "detail": sr_detail,
            },
        }
    except Exception as exc:
        return {"ok": False, "error": f"Imeshindwa kuchambua picha ya chati: {exc}"}


def evaluate_mode(
    res: dict,
    min_conf: float = MIN_CONFIDENCE,
    mode: str = "BALANCED",
    sr_info: dict | None = None,
) -> dict:
    raw_dir = str(res.get("direction", "NO DATA")).upper()
    try:
        base_percent = float(res.get("percent", 0) or 0)
    except (TypeError, ValueError):
        base_percent = 0.0

    adjusted_percent = base_percent
    sr_notes = []
    zone = (sr_info or {}).get("zone", "UNKNOWN")
    mode_upper = (mode or "BALANCED").upper()

    if raw_dir in ("BUY", "SELL") and zone != "UNKNOWN":
        if mode_upper == "BALANCED":
            if (raw_dir == "BUY" and zone == "NEAR_SUPPORT") or (raw_dir == "SELL" and zone == "NEAR_RESISTANCE"):
                adjusted_percent = min(99.0, base_percent + 8.0)
                sr_notes.append("S&R inaunga mkono (+8%)")
            elif (raw_dir == "BUY" and zone == "NEAR_RESISTANCE") or (raw_dir == "SELL" and zone == "NEAR_SUPPORT"):
                adjusted_percent = max(0.0, base_percent - 12.0)
                sr_notes.append("Tahadhari: bei ipo kwenye ukuta wa S&R unaopinga (-12%)")
        elif mode_upper == "TREND":
            if (raw_dir == "BUY" and zone == "NEAR_RESISTANCE") or (raw_dir == "SELL" and zone == "NEAR_SUPPORT"):
                adjusted_percent = max(0.0, base_percent - 10.0)
                sr_notes.append("Trend ina ukuta wa S&R mbele (-10%)")
            elif zone == "MID_RANGE":
                adjusted_percent = min(99.0, base_percent + 4.0)
                sr_notes.append("Nafasi nzuri ya mwendo (+4%)")
        elif mode_upper == "BREAKOUT":
            if (raw_dir == "BUY" and zone == "NEAR_RESISTANCE") or (raw_dir == "SELL" and zone == "NEAR_SUPPORT"):
                adjusted_percent = min(99.0, base_percent + 7.0)
                sr_notes.append("Karibu na kuvunja kiwango cha Breakout (+7%)")
            elif zone == "MID_RANGE":
                adjusted_percent = max(0.0, base_percent - 5.0)
                sr_notes.append("Bado ipo katikati ya range (-5%)")

    qualified = raw_dir in ("BUY", "SELL") and adjusted_percent >= min_conf
    decision = raw_dir if qualified else f"BELOW {min_conf:.0f}% / NO DECISION"

    base_reason = str(res.get("reason", "") or "").strip()
    sr_text = " • ".join(sr_notes)
    combined_reason = f"{base_reason} | {sr_text}".strip(" |") if sr_text else base_reason

    return {
        "raw_direction": raw_dir,
        "percent": adjusted_percent,
        "base_percent": base_percent,
        "qualified": qualified,
        "decision": decision,
        "reason": combined_reason,
        "sr_detail": (sr_info or {}).get("detail", "S&R haikupatikana."),
    }


def _analyze_auto_ticker(pair_label: str, timeframe: str, mode: str, min_confidence: float) -> dict:
    ticker = resolve_ticker(pair_label)
    sr_info = compute_support_resistance(ticker=ticker, interval=timeframe)

    raw_res: dict = {}
    if callable(get_signal):
        try:
            maybe_res = get_signal(ticker=ticker, pair=pair_label, timeframe=timeframe, mode=mode)
            if isinstance(maybe_res, dict):
                raw_res = dict(maybe_res)
        except TypeError:
            try:
                maybe_res = get_signal(ticker, timeframe, mode)
                if isinstance(maybe_res, dict):
                    raw_res = dict(maybe_res)
            except Exception:
                raw_res = {}
        except Exception:
            raw_res = {}

    if not raw_res:
        zone = sr_info.get("zone", "UNKNOWN")
        if zone == "NEAR_SUPPORT":
            direction = "BUY"
            percent = 65.0
            reason = f"[{pair_label} • {timeframe}] BUY — {sr_info.get('detail', '')}"
        elif zone == "NEAR_RESISTANCE":
            direction = "SELL"
            percent = 65.0
            reason = f"[{pair_label} • {timeframe}] SELL — {sr_info.get('detail', '')}"
        else:
            direction = "NEUTRAL"
            percent = 40.0
            reason = f"[{pair_label} • {timeframe}] WAIT — {sr_info.get('detail', 'Hakuna signal ya wazi sasa.')}"

        raw_res = {
            "direction": direction,
            "percent": percent,
            "reason": reason,
        }

    evaluated = evaluate_mode(
        res=raw_res,
        min_conf=min_confidence,
        mode=mode,
        sr_info=sr_info,
    )
    raw_dir = str(raw_res.get("direction", "NEUTRAL")).upper()
    final_signal = raw_dir if evaluated.get("qualified") and raw_dir in ("BUY", "SELL") else "WAIT"
    return {
        "ticker": ticker,
        "signal": final_signal,
        "percent": float(evaluated.get("percent", 0.0) or 0.0),
        "reason": evaluated.get("reason", ""),
        "sr_info": sr_info,
    }


def _compute_entry_and_expiry(timeframe: str, force_five_min_expiry: bool = False) -> tuple[str, str]:
    now_eat = _eat_now()
    step_seconds = 60 if timeframe == "1m" else 300
    current_epoch = int(now_eat.timestamp())
    next_slot_epoch = ((current_epoch // step_seconds) + 1) * step_seconds
    seconds_left = next_slot_epoch - current_epoch

    entry_epoch = next_slot_epoch + step_seconds if seconds_left < 15 else next_slot_epoch
    entry_dt = datetime.fromtimestamp(entry_epoch, tz=EAT_TZ)

    expiry_seconds = 300 if force_five_min_expiry else step_seconds
    expiry_dt = entry_dt + timedelta(seconds=expiry_seconds)
    return entry_dt.strftime("%H:%M:%S EAT"), expiry_dt.strftime("%H:%M:%S EAT")


def show_auth_screen() -> None:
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
                        st.session_state["logged_in_user"] = user["username"]
                        st.session_state["active_page"] = "Home"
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
                        st.session_state["logged_in_user"] = new_username
                        st.session_state["active_page"] = "Home"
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
                    
def _render_auto_ticker_section(mode: str, min_confidence: float) -> None:
    st.subheader("📈 Soko la Kawaida (Auto Ticker)")
    pair_options = list(PAIR_MAP.keys())

    c_pair, c_tf = st.columns([2, 1])
    with c_pair:
        selected_pair = st.selectbox(
            "Chagua Pair",
            options=pair_options,
            index=0,
            key="auto_ticker_pair_select",
        )
        custom_pair = st.text_input(
            "Au weka Pair nyingine (Hiari)",
            placeholder="Mfano: EURUSD au BTCUSD",
            key="auto_ticker_custom_input",
        )
    with c_tf:
        tf = st.selectbox(
            "Timeframe",
            options=["1m", "5m", "15m", "1h", "4h", "1d"],
            index=1,
            key="auto_ticker_tf_select",
        )

    active_pair = custom_pair.strip() or selected_pair
    if st.button("🔍 Changanua Ticker", type="primary", use_container_width=True, key="btn_analyze_ticker"):
        result = _analyze_auto_ticker(
            pair_label=active_pair,
            timeframe=tf,
            mode=mode,
            min_confidence=min_confidence,
        )
        enter_at, expiry_at = _compute_entry_and_expiry(
            tf if tf in ("1m", "5m") else "5m",
            force_five_min_expiry=False,
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Signal", result["signal"])
        m2.metric("Confidence", f"{result['percent']:.1f}%")
        m3.metric("Enter At", enter_at)
        m4.metric("Expiry", expiry_at)

        st.caption(f"Ticker: `{result['ticker']}` • {result['sr_info'].get('detail', '')}")
        if result.get("reason"):
            st.write(result["reason"])


def _render_otc_camera_section(mode: str, min_confidence: float) -> None:
    st.subheader("📷 Pocket Option Live Camera Auto-Scan")
    st.caption(
        f"Muda wa sasa (EAT): **{_eat_now().strftime('%H:%M:%S EAT')}** • "
        "Signal ya OTC inaisha baada ya **dakika 5** kuanzia Enter At."
    )

    col_a, col_b = st.columns(2)
    with col_a:
        otc_pair = st.text_input(
            "OTC Pair",
            placeholder="Mfano: EURUSD OTC",
            key="otc_pair_input",
        )
    with col_b:
        timeframe = st.selectbox(
            "Timeframe ya chart",
            options=["1m", "5m"],
            index=1,
            key="otc_tf_select",
        )

    cam_photo = st.camera_input(
        "Elekeza kamera kwenye chart kisha bonyeza Take Photo",
        key="otc_live_camera_input",
    )
    uploaded_photo = st.file_uploader(
        "Au chagua picha ya chart (PNG, JPG, JPEG)",
        type=["png", "jpg", "jpeg"],
        key="otc_chart_image_uploader",
    )

    source_image = cam_photo if cam_photo is not None else uploaded_photo
    if source_image is None:
        st.info("Bonyeza **Take Photo** kwenye kamera au chagua picha ya chati ili ichambuliwe na kutoa signal.")
        return

    pil_img = Image.open(source_image).convert("RGB")
    st.image(
        pil_img,
        caption=f"{otc_pair.strip() or 'OTC Chart'} • {timeframe} • {mode}",
        use_container_width=True,
    )

    analysis = analyze_chart_image(
        image_source=pil_img,
        timeframe=timeframe,
        min_confidence=min_confidence,
    )
    if not analysis.get("ok"):
        st.error(analysis.get("error", "Imeshindwa kuchambua picha ya chati."))
        return

    evaluated = evaluate_mode(
        res=analysis,
        min_conf=min_confidence,
        mode=mode,
        sr_info=analysis.get("sr_info"),
    )

    enter_at, expiry_at = _compute_entry_and_expiry(
        timeframe=timeframe,
        force_five_min_expiry=True,
    )
    raw_signal = str(analysis.get("signal_action", "WAIT")).upper()
    final_percent = float(evaluated.get("percent", analysis.get("percent", 0.0)) or 0.0)
    final_signal = raw_signal if evaluated.get("qualified") else "WAIT"

    st.markdown("### 📊 Signal ya Moja kwa Moja (EAT)")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Signal", final_signal)
    c2.metric("Confidence", f"{final_percent:.1f}%")
    c3.metric("Enter At", enter_at)
    c4.metric("Expiry (5m)", expiry_at)

    if evaluated.get("reason"):
        st.caption(evaluated["reason"])

    votes = analysis.get("votes") or {}
    if votes:
        with st.expander("Angalia vipengele vilivyopatikana kwenye picha"):
            for factor_name, vote_text in votes.items():
                st.write(f"- **{factor_name}:** {vote_text}")


def show_main_scanner() -> None:
    st.markdown(LOGO_HTML, unsafe_allow_html=True)
    top_left, top_right = st.columns([3, 1])
    with top_left:
        st.caption(f"Akaunti: **{st.session_state['logged_in_user']}** • Muda: **{_eat_now().strftime('%H:%M:%S EAT')}**")
    with top_right:
        if st.button("🚪 Logout", use_container_width=True):
            st.session_state["logged_in_user"] = None
            st.rerun()

    source_mode = st.radio(
        "Chanzo cha Uchambuzi",
        options=[
            "Soko la Kawaida (Auto Ticker)",
            "Pocket Option Live Camera Auto-Scan",
        ],
        horizontal=True,
        key="scanner_source_mode",
    )

    mode = st.selectbox(
        "Strategy Mode",
        options=ALL_MODES,
        index=0,
        key="scanner_strategy_mode",
    )

    st.divider()

    if source_mode == "Soko la Kawaida (Auto Ticker)":
        _render_auto_ticker_section(mode=mode, min_confidence=MIN_CONFIDENCE)
    else:
        _render_otc_camera_section(mode=mode, min_confidence=MIN_CONFIDENCE)


init_db()
if not st.session_state["logged_in_user"]:
    show_auth_screen()
else:
    show_main_scanner()