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
import json
import urllib.request
import pandas as pd
import yfinance as yf
import base64
import io
import numpy as np
from PIL import Image
import streamlit.components.v1 as components

st.set_page_config(
    page_title="Kimm Trader",
    page_icon="📈",
    layout="centered",
)

MIN_CONFIDENCE = 50.0
DB_PATH = Path(__file__).resolve().parent / "kimm_trader.db"
if "logged_in_user" not in st.session_state:
    st.session_state["logged_in_user"] = None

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
def ensure_schema(conn):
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
def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)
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
@st.cache_data(ttl=120, show_spinner=False)
def compute_support_resistance(ticker: str, interval: str, lookback: int = 25, near_pct: float = 0.002) -> dict:
    """Huhesabu Support na Resistance ya karibu kutoka kwenye data ya mishumaa ya yfinance."""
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
    """
    Huchambua picha ya chati ya OTC kulingana na timeframe uliyoichagua (mfano 5m)
    kwa kutumia vipengele 7, ikitoa vipengele visivyokuwepo kwenye hesabu
    na kutoa uamuzi mmoja (BUY, SELL, au WAIT) pamoja na asilimia.
    """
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
        cols_color = []  # +1 green, -1 red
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

        # 1. Support & Resistance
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

        # 2. Order Block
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

        # 3. Fair Value Gap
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

        # 4. Candlestick Pattern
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

        # 5. Trendline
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

        # 6. Market Structure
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

        # 7. Liquidity Sweep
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
    except Exception as e:
        return {"ok": False, "error": f"Imeshindwa kuchambua picha ya chati: {e}"}           

def evaluate_mode(res: dict, min_conf: float = MIN_CONFIDENCE, mode: str = "BALANCED", sr_info: dict | None = None) -> dict:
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


def render_mode_card(
    mode_name: str,
    pair_label: str,
    res: dict,
    mode_eval: dict,
    entry_time_str: str,
    tz_short: str,
    sr_info: dict | None = None,
):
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

        if sr_info and sr_info.get("support") is not None and sr_info.get("resistance") is not None:
            s1, s2 = st.columns(2)
            s1.metric("Support (S&R)", f"{sr_info['support']:.5f}")
            s2.metric("Resistance (S&R)", f"{sr_info['resistance']:.5f}")
            st.caption(f"🧭 {sr_info.get('detail', '')}")

        votes = res.get("votes", {})
        if votes:
            with st.expander(f"Ona kura za viashiria ({mode_name})"):
                st.dataframe(
                    [{"Indicator / Strategy": k, "Signal": v} for k, v in votes.items()],
                    use_container_width=True,
                    hide_index=True,
                )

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
        import urllib.request
import json

HIGH_IMPACT_EVENTS = {
    "nfp", "non-farm payrolls", "cpi", "consumer price index", "fomc",
    "interest rate", "ecb", "boe", "boj", "gdp", "unemployment rate",
    "retail sales", "pmi"
}


def extract_pair_currencies(pair_str: str) -> set[str]:
    """Hutoa sarafu kuu (mfano USD, EUR, GBP, JPY) kutoka kwenye pair kama EUR/USD au XAUUSD."""
    if not pair_str:
        return set()
    clean = pair_str.upper().replace("/", "").replace("-", "").replace("_", "").strip()
    if clean.startswith("XAU"):
        return {"XAU", "USD"}
    if clean.startswith("XAG"):
        return {"XAG", "USD"}
    if len(clean) >= 6:
        return {clean[:3], clean[3:6]}
    return {clean}


def normalize_impact(raw_impact: str, event_name: str = "") -> str:
    """Hupanga uzito wa news kuwa High, Medium, au Low."""
    imp = (raw_impact or "").strip().lower()
    ev = (event_name or "").strip().lower()
    if imp in {"high", "red", "3"} or any(k in ev for k in HIGH_IMPACT_EVENTS):
        return "High"
    if imp in {"medium", "orange", "2"}:
        return "Medium"
    return "Low"


def impact_badge(level: str) -> str:
    """Hutengeneza badge ya rangi kulingana na uzito wa news."""
    if level == "High":
        return (
            "<span style='background:#dc2626;color:#fff;padding:2px 8px;"
            "border-radius:999px;font-size:11px;font-weight:700;'>🔴 HIGH</span>"
        )
    if level == "Medium":
        return (
            "<span style='background:#d97706;color:#fff;padding:2px 8px;"
            "border-radius:999px;font-size:11px;font-weight:700;'>🟠 MEDIUM</span>"
        )
    return (
        "<span style='background:#16a34a;color:#fff;padding:2px 8px;"
        "border-radius:999px;font-size:11px;font-weight:700;'>🟢 LOW</span>"
    )


def fetch_forex_calendar() -> list[dict]:
    """Huvuta kalenda ya news ya siku kutoka faireconomy.media na kuwa na fallback salama."""
    url = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
    fallback_events = [
        {"time_utc": "13:30", "currency": "USD", "impact": "High", "event": "CPI m/m"},
        {"time_utc": "13:30", "currency": "USD", "impact": "High", "event": "Core CPI m/m"},
        {"time_utc": "14:00", "currency": "EUR", "impact": "Medium", "event": "ECB Economic Bulletin"},
        {"time_utc": "15:00", "currency": "GBP", "impact": "Medium", "event": "BOE MPC Member Speech"},
        {"time_utc": "18:00", "currency": "USD", "impact": "High", "event": "FOMC Statement"},
    ]
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as resp:
            raw = json.loads(resp.read().decode("utf-8"))
        today_utc = datetime.now(ZoneInfo("UTC")).strftime("%Y-%m-%d")
        parsed = []
        for item in raw:
            date_str = str(item.get("date", ""))
            if today_utc and today_utc not in date_str:
                continue
            time_str = "00:00"
            if "T" in date_str:
                time_part = date_str.split("T", 1)[1]
                time_str = time_part[:5]
            parsed.append(
                {
                    "time_utc": time_str,
                    "currency": str(item.get("country", "")).upper().strip(),
                    "impact": str(item.get("impact", "Low")).strip(),
                    "event": str(item.get("title", "")).strip(),
                }
            )
        return parsed if parsed else fallback_events
    except Exception:
        return fallback_events

def render_news_alert_and_calendar(selected_clean_pair: str, user_tz: ZoneInfo):
    """Huonyesha onyo la news karibu na pair, kisha jedwali la rangi la news zote za siku."""
    events = fetch_forex_calendar()
    pair_currencies = extract_pair_currencies(selected_clean_pair)
    now_user = datetime.now(user_tz)
    tz_label = now_user.tzname() or str(user_tz)

    localized_rows = []
    upcoming_alerts = []

    for ev in events:
        try:
            hh, mm = map(int, ev["time_utc"].split(":"))
            ev_utc = datetime.now(ZoneInfo("UTC")).replace(
                hour=hh, minute=mm, second=0, microsecond=0
            )
            ev_local = ev_utc.astimezone(user_tz)
            diff_mins = (ev_local - now_user).total_seconds() / 60.0
            saa_lokali = ev_local.strftime("%H:%M")
        except Exception:
            saa_lokali = ev["time_utc"]
            diff_mins = None

        level = normalize_impact(ev["impact"], ev["event"])
        localized_rows.append(
            {
                "saa": saa_lokali,
                "currency": ev["currency"],
                "level": level,
                "event": ev["event"],
            }
        )

        # Tahadhari inapotokea habari ya pair husika ndani ya dakika 30 zijazo au dakika 15 zilizopita
        if ev["currency"] in pair_currencies and diff_mins is not None:
            if -15 <= diff_mins <= 30:
                upcoming_alerts.append((ev, level, saa_lokali, int(round(diff_mins))))

    for ev, level, saa_lokali, mins_left in upcoming_alerts:
        if level == "High":
            if mins_left > 0:
                st.error(
                    f"🔴 **HATARI KUBWA (HIGH NEWS — {ev['currency']}):** **{ev['event']}** "
                    f"inakuja ndani ya **dakika {mins_left}** (saa **{saa_lokali} {tz_label}**)."
                )
            else:
                st.error(
                    f"🔴 **HATARI KUBWA (HIGH NEWS — {ev['currency']}):** **{ev['event']}** "
                    f"imetoka takribani **dakika {abs(mins_left)}** zilizopita (saa **{saa_lokali} {tz_label}**)."
                )
        else:
            st.warning(
                f"🟠 **TAHADHARI YA NEWS ({level.upper()} — {ev['currency']}):** **{ev['event']}** "
                f"saa **{saa_lokali} {tz_label}**."
            )

    with st.expander(f"📅 Forex Calendar — News Zote Za Leo ({tz_label})", expanded=True):
        curr_filter = st.selectbox(
            "Chuja kwa Sarafu (au acha ZOTE)",
            ["ZOTE"] + sorted({r["currency"] for r in localized_rows if r["currency"]}),
            index=0,
        )
        impact_filter = st.selectbox(
            "Chuja kwa Uzito",
            ["ZOTE", "High", "Medium", "Low"],
            index=0,
        )

        filtered = [
            r for r in localized_rows
            if (curr_filter == "ZOTE" or r["currency"] == curr_filter)
            and (impact_filter == "ZOTE" or r["level"] == impact_filter)
        ]

        if not filtered:
            st.info("Hakuna news zinazolingana na chujio hilo kwa sasa.")
            return

        html_rows = []
        for r in filtered:
            row_bg = "#3b1219" if r["level"] == "High" else ("#33240b" if r["level"] == "Medium" else "#0f291e")
            html_rows.append(
                f"<tr style='background-color:{row_bg};border-bottom:1px solid rgba(255,255,255,0.08);'>"
                f"<td style='padding:8px;font-weight:600;'>{r['saa']}</td>"
                f"<td style='padding:8px;font-weight:700;'>{r['currency']}</td>"
                f"<td style='padding:8px;'>{impact_badge(r['level'])}</td>"
                f"<td style='padding:8px;'>{r['event']}</td>"
                f"</tr>"
            )

        table_html = (
            "<div style='overflow-x:auto;'>"
            "<table style='width:100%;border-collapse:collapse;font-size:13px;'>"
            "<thead><tr style='text-align:left;border-bottom:1px solid rgba(255,255,255,0.2);'>"
            "<th style='padding:8px;'>Saa</th>"
            "<th style='padding:8px;'>Sarafu</th>"
            "<th style='padding:8px;'>Uzito</th>"
            "<th style='padding:8px;'>Tukio</th>"
            "</tr></thead>"
            f"<tbody>{''.join(html_rows)}</tbody>"
            "</table></div>"
        )
        st.markdown(table_html, unsafe_allow_html=True)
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
            ["1m","3m", "5m", "15m", "1h", "4h", "1d"],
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

    if selected_clean_pair:
        render_news_alert_and_calendar(selected_clean_pair, user_tz)
        scan_source = st.radio(
        "Chanzo cha Uchambuzi",
        ["Soko la Kawaida (Auto Ticker)", "Pocket Option Live Camera Auto-Scan"],
        horizontal=True,
    )

    if scan_source == "Pocket Option Live Camera Auto-Scan":
        st.info(
            "📹 **Pocket Option OTC Camera Scan:** Chagua timeframe inayolingana na chati ya OTC (mfano `5m`). "
            "Kamera itanasa frame, itajizima yenyewe, kisha itachambua chati bila kugusa ticker ya kawaida."
        )

        otc_col1, otc_col2 = st.columns(2)
        with otc_col1:
            otc_pair_input = st.text_input(
                "Jina la OTC Pair (hiari)",
                value="",
                placeholder="Mfano: EURUSD OTC, USDJPY OTC...",
                key="otc_camera_pair",
            ).strip().upper()
        with otc_col2:
            otc_tf_options = ["1m", "5m", "15m", "1h", "4h", "1d"]
            default_tf_idx = otc_tf_options.index("5m") if "5m" in otc_tf_options else 0
            otc_timeframe = st.selectbox(
                "Timeframe ya Chati (linganisha na chati)",
                otc_tf_options,
                index=default_tf_idx,
                key="otc_camera_tf",
            )

        active_otc_label = otc_pair_input if otc_pair_input else f"OTC CHART ({otc_timeframe})"

        if st.button("📷 Washa Kamera Tena", key="restart_po_camera"):
            st.query_params.pop("po_frame", None)
            st.rerun()

        frame_b64 = st.query_params.get("po_frame", "")

        if not frame_b64:
            live_camera_html = """
            <div style="display:flex;flex-direction:column;gap:10px;align-items:center;background:#0f172a;padding:12px;border-radius:12px;border:1px solid #334155;">
                <video id="poVideo" autoplay playsinline muted style="width:100%;max-width:480px;border-radius:8px;background:#000;"></video>
                <canvas id="poCanvas" width="640" height="360" style="display:none;"></canvas>
                <div style="display:flex;gap:8px;flex-wrap:wrap;justify-content:center;">
                    <button type="button" onclick="captureAndStopCamera()" style="padding:10px 16px;border-radius:8px;border:none;background:#10b981;color:#fff;font-weight:700;cursor:pointer;">
                        📸 Piga Picha ya Chart & Zima Kamera
                    </button>
                </div>
                <div id="camStatus" style="font-size:12px;color:#94a3b8;">Panga chart vizuri kwenye skrini, kisha bonyeza kitufe kupiga picha...</div>
            </div>

            <script>
                const video = document.getElementById("poVideo");
                const canvas = document.getElementById("poCanvas");
                const ctx = canvas.getContext("2d");
                const statusEl = document.getElementById("camStatus");

                let activeStream = null;
                let capturedOnce = false;

                function stopCameraCompletely() {
                    if (activeStream) {
                        activeStream.getTracks().forEach(track => track.stop());
                        activeStream = null;
                    }
                    if (video) {
                        video.srcObject = null;
                    }
                }

                async function startCamera() {
                    try {
                        const stream = await navigator.mediaDevices.getUserMedia({
                            video: { facingMode: { ideal: "environment" } },
                            audio: false
                        });
                        activeStream = stream;
                        video.srcObject = stream;
                        statusEl.textContent = "Kamera imewaka • Panga chart vizuri kisha piga picha.";
                    } catch (err) {
                        statusEl.textContent = "Imeshindwa kufungua kamera: " + err.message;
                    }
                }

                function captureAndStopCamera() {
                    if (capturedOnce) return;
                    if (!video.videoWidth || !video.videoHeight) {
                        statusEl.textContent = "Subiri sekunde 1 video ya chart ianze kuonekana...";
                        return;
                    }

                    capturedOnce = true;
                    canvas.width = video.videoWidth;
                    canvas.height = video.videoHeight;
                    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

                    const dataUrl = canvas.toDataURL("image/jpeg", 0.80);
                    const base64Part = dataUrl.split(",")[1] || "";

                    stopCameraCompletely();
                    statusEl.textContent = "Picha imepigwa na kamera imezimwa. Inatuma kuchambuliwa...";

                    if (!base64Part) return;

                    const url = new URL(window.parent.location.href);
                    url.searchParams.set("po_frame", base64Part);
                    window.parent.history.replaceState({}, "", url.toString());
                    window.parent.dispatchEvent(new PopStateEvent("popstate"));
                }

                window.addEventListener("beforeunload", stopCameraCompletely);
                startCamera();
            </script>
            """
            components.html(live_camera_html, height=380)
            return

        try:
            raw_bytes = base64.b64decode(frame_b64)
            img_io = io.BytesIO(raw_bytes)

            now_user_tz = datetime.now(user_tz)
            checked_time_str = now_user_tz.strftime("%H:%M:%S")
            tz_short = now_user_tz.tzname() or tz_name

            with st.spinner(f"Kamera imezimwa • Inachambua {active_otc_label} ({otc_timeframe})..."):
                chart_analysis = analyze_chart_image(
                    img_io,
                    timeframe=otc_timeframe,
                    min_confidence=50.0,
                )

            if not chart_analysis.get("ok"):
                st.error(chart_analysis.get("error", "Imeshindwa kuchambua picha ya chati."))
                st.stop()

            final_action = chart_analysis.get("signal_action", "WAIT")
            final_pct = chart_analysis.get("percent", 0.0)
            used_count = chart_analysis.get("total_factors", 0)
            votes = chart_analysis.get("votes", {})
            tf_str = str(otc_timeframe).strip().lower()
            if tf_str.endswith("s") and tf_str[:-1].isdigit():
                tf_delta = timedelta(seconds=int(tf_str[:-1]))
            elif tf_str.endswith("m") and tf_str[:-1].isdigit():
                tf_delta = timedelta(minutes=int(tf_str[:-1]))
            elif tf_str.endswith("h") and tf_str[:-1].isdigit():
                tf_delta = timedelta(hours=int(tf_str[:-1]))
            else:
                tf_delta = timedelta(minutes=1)

            if tf_str.endswith("m") and tf_str[:-1].isdigit():
                tf_mins = max(1, int(tf_str[:-1]))
                total_mins_now = now_user_tz.hour * 60 + now_user_tz.minute
                next_slot_total_mins = ((total_mins_now // tf_mins) + 1) * tf_mins

                base_midnight = now_user_tz.replace(hour=0, minute=0, second=0, microsecond=0)
                candidate_entry = base_midnight + timedelta(minutes=next_slot_total_mins)

                seconds_to_slot = (candidate_entry - now_user_tz).total_seconds()
                if seconds_to_slot >= 15:
                    entry_dt = candidate_entry
                else:
                    entry_dt = candidate_entry + timedelta(minutes=tf_mins)
            else:
                next_minute = (now_user_tz + timedelta(minutes=1)).replace(second=0, microsecond=0)
                seconds_to_next_minute = (next_minute - now_user_tz).total_seconds()
                entry_dt = next_minute if seconds_to_next_minute >= 15 else next_minute + timedelta(minutes=1)

            expiry_dt = entry_dt + tf_delta

            entry_at_str = entry_dt.strftime("%H:%M:%S")
            expiry_at_str = expiry_dt.strftime("%H:%M:%S")

            st.subheader(f"📊 {active_otc_label} — Timeframe {otc_timeframe}")
            st.caption(
                f"Imechambuliwa saa **{checked_time_str} ({tz_short})** • "
                f"Vipengele vilivyopo kwenye hesabu: **{used_count}**"
            )
            st.write(chart_analysis.get("reason", ""))

            if votes:
                with st.expander("Ona vipengele vilivyopatikana kwenye chati"):
                    for factor_name, factor_val in votes.items():
                        st.write(f"- **{factor_name}:** {factor_val}")

            if final_action == "BUY":
                st.success(f"🟢 **BUY {final_pct}%** (kutoka vipengele {used_count} vilivyopo)")
            elif final_action == "SELL":
                st.error(f"🔴 **SELL {final_pct}%** (kutoka vipengele {used_count} vilivyopo)")
            else:
                st.warning(f"🟡 **WAIT {final_pct}%** (kutoka vipengele {used_count} vilivyopo)")

        except Exception as e:
            st.warning(f"Inasubiri frame mpya iliyo kamili ({e})...")
        st.stop()
                    
        return

    if st.button("SCAN SIGNAL", type="primary", use_container_width=True):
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

        with st.spinner(f"Inachambua {selected_clean_pair} kwa kila mode..."):
            for m in ALL_MODES:
                res = get_signal(yahoo_ticker, interval=interval, mode=m)
                results_by_mode[m] = res
                evals_by_mode[m] = evaluate_mode(res, min_conf=MIN_CONFIDENCE)

        st.subheader(f"📊 Matokeo ya {selected_clean_pair} ({interval})")
        st.caption(
            f"Imeangaliwa saa **{checked_time_str} ({tz_short})** • "
            f"Kila mode inajitegemea (kiwango cha chini: **≥ {MIN_CONFIDENCE:.0f}%**) • "
            f"Rejea kuu iliyozoeleka: **BALANCED**"
        )

        # Muhtasari wa haraka wa BALANCED (mode uliyozoea kuitumia)
        bal_eval = evals_by_mode["BALANCED"]
        if bal_eval["qualified"] and bal_eval["decision"] == "BUY":
            st.success(
                f"🟢 **BALANCED (Rejea Kuu): BUY** — Nguvu **{bal_eval['percent']:.1f}%** • "
                f"⏰ **Enter at {entry_time_str} ({tz_short})**"
            )
        elif bal_eval["qualified"] and bal_eval["decision"] == "SELL":
            st.error(
                f"🔴 **BALANCED (Rejea Kuu): SELL** — Nguvu **{bal_eval['percent']:.1f}%** • "
                f"⏰ **Enter at {entry_time_str} ({tz_short})**"
            )
        else:
            st.info(
                f"ℹ️ **BALANCED (Rejea Kuu):** Hali ya sasa ni **{bal_eval['raw_direction']} ({bal_eval['percent']:.1f}%)** "
                f"(chini ya {MIN_CONFIDENCE:.0f}%). Angalia kadi za modes nyingine hapa chini."
            )

        for mode_name in ALL_MODES:
            label_title = f"{mode_name} ⭐ (Rejea Kuu)" if mode_name == "BALANCED" else mode_name
            render_mode_card(
                label_title,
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


if st.session_state.get("logged_in_user"):
    show_main_app()
else:
    show_auth_screen()
    def show_otc_camera_scanner():
        st.markdown(LOGO_HTML, unsafe_allow_html=True)
        st.subheader("📷 OTC Camera Scan")

        timeframe = st.selectbox(
            "Chagua Timeframe",
            options=["1m", "5m"],
            index=1,
            key="otc_scan_timeframe",
        )

        cam_photo = st.camera_input(
            "Elekeza kamera kwenye chart kisha bonyeza Take Photo",
            key="otc_scan_camera",
        )

        if cam_photo is None:
            st.info("Bonyeza **Take Photo** kwenye kamera ili picha ipakiwe na kutoa signal kiotomatiki.")
            return

        pil_img = Image.open(cam_photo).convert("RGB")
        st.image(pil_img, caption="Picha iliyopigwa — imepakiwa kiotomatiki", use_container_width=True)

        now = datetime.now()
        step_seconds = 60 if timeframe == "1m" else 300
        tf_delta = timedelta(seconds=step_seconds)

        current_epoch = int(now.timestamp())
        next_slot_epoch = ((current_epoch // step_seconds) + 1) * step_seconds
        seconds_left = next_slot_epoch - current_epoch

        if seconds_left < 15:
            entry_epoch = next_slot_epoch + step_seconds
        else:
            entry_epoch = next_slot_epoch

        entry_dt = datetime.fromtimestamp(entry_epoch)
        expiry_dt = entry_dt + tf_delta

        entry_at_str = entry_dt.strftime("%H:%M:%S")
        expiry_at_str = expiry_dt.strftime("%H:%M:%S")

        analysis = analyze_chart_image(
            image_source=pil_img,
            timeframe=timeframe,
            min_confidence=MIN_CONFIDENCE,
        )

        if not analysis.get("ok"):
            st.error(analysis.get("error", "Imeshindwa kuchambua picha."))
            return

        signal_action = analysis.get("signal_action", "WAIT")
        percent = analysis.get("percent", 0.0)
        reason = analysis.get("reason", "")

        st.markdown("### 📊 Signal ya Moja kwa Moja")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Signal", signal_action)
        c2.metric("Confidence", f"{percent}%")
        c3.metric("Enter At", entry_at_str)
        c4.metric("Expiry", expiry_at_str)

        if reason:
            st.caption(reason)


    init_db()
    if not st.session_state["logged_in_user"]:
        show_auth_screen()
    else:
        show_otc_camera_scanner()