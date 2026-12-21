from datetime import datetime, timedelta
from email.message import EmailMessage
import hashlib
import base64
import io
import json
from pathlib import Path
import random
import re
import smtplib
import sqlite3
import urllib.request
from zoneinfo import ZoneInfo
from google import genai
from google.genai import types
import numpy as np
import pandas as pd
from PIL import Image
import streamlit as st
import yfinance as yf
from PIL import Image, ImageDraw
import numpy as np
from indicators import get_data
import streamlit.components.v1 as components
import textwrap
camera_dir = Path(__file__).resolve().parent / "components" / "camera"
if (camera_dir / "index.html").exists():
    KIMM_CAMERA = components.declare_component("kimm_camera", path=str(camera_dir))
else:
    KIMM_CAMERA = None
try:
    from signals import get_signal
except ImportError:
    get_signal = None

EAT_TZ = ZoneInfo("Africa/Dar_es_Salaam")
MIN_CONFIDENCE = 50.0
DB_PATH = Path(__file__).resolve().parent / "kimm_trader.db"






def analyze_chart_with_gemini(image_source, timeframe="5m", pair="OTC"):
    """
    KIMM TRADER - Weighted Signal Engine.
    Gemini identifies evidence.
    Python calculates percentages and applies S/R protection.
    """

    try:
        api_key = st.secrets["GEMINI_API_KEY"]
        client = genai.Client(api_key=api_key)

        # ==================================
        # 1. OPTIMIZE CHART IMAGE
        # ==================================

        image_buffer = io.BytesIO()

        optimized_image = image_source.convert("RGB")
        optimized_image.thumbnail((1280, 1280))

        optimized_image.save(
            image_buffer,
            format="JPEG",
            quality=85,
            optimize=True
        )

        image_part = types.Part.from_bytes(
            data=image_buffer.getvalue(),
            mime_type="image/jpeg"
        )

        # ==================================
        # 2. ANALYSIS WEIGHTS
        # ==================================

        weights = {
            "market_structure": 25,
            "momentum": 20,
            "support_resistance": 20,
            "candlestick": 15,
            "order_block": 10,
            "fvg": 5,
            "breakout_rejection": 5
        }

        core_factors = {
            "market_structure",
            "momentum",
            "support_resistance",
            "candlestick"
        }

        # ==================================
        # 3. GEMINI ANALYSIS PROMPT
        # ==================================

        prompt = f"""
You are KIMM TRADER, an advanced OTC chart analyst.

PAIR: {pair}
CHART TIMEFRAME: {timeframe}
TRADE EXPIRATION: 5 MINUTES.

Each visible candle represents {timeframe}.
Trade expiration is 5 minutes.

Analyze the uploaded chart carefully.

IMPORTANT:
Not all seven indicators must be visible.
Do not invent invisible indicators.
Evaluate only evidence that can actually be seen.

ANALYZE THESE SEVEN FACTORS:

1. MARKET STRUCTURE:
Trend, higher highs, higher lows, lower highs,
lower lows and structural breaks.

2. MOMENTUM:
Bullish and bearish candle strength,
buying and selling pressure.

3. SUPPORT AND RESISTANCE:
Visible support zones, resistance zones,
rejections and breakout behavior.

4. CANDLESTICK:
Engulfing, pin bars, rejection candles,
and other visible candle patterns.

5. ORDER BLOCK:
Visible bullish or bearish order blocks.

6. FAIR VALUE GAP:
Visible bullish or bearish imbalance.

7. BREAKOUT AND REJECTION:
Breakouts, failed breakouts, retests and rejections.

FOR EACH FACTOR RETURN:

visible: true or false
direction: BUY, SELL or NEUTRAL
strength: 1, 2 or 3
evidence: brief explanation

Strength:
1 = Weak evidence
2 = Moderate evidence
3 = Strong evidence

If a factor is not visible:
visible = false
direction = NEUTRAL
strength = 0

IMPORTANT:
A factor with no visible evidence must not vote.

========================================
SUPPORT AND RESISTANCE PROTECTION
========================================

This protection has priority over all scores.

Identify the current price position:

AT_SUPPORT
AT_RESISTANCE
BETWEEN
SUPPORT_BROKEN
RESISTANCE_BROKEN
UNKNOWN

Rules:

1. If price is AT_SUPPORT, SELL is blocked
unless a confirmed bearish breakdown exists.

2. If price is AT_RESISTANCE, BUY is blocked
unless a confirmed bullish breakout exists.

3. A wick crossing a zone is NOT a confirmed breakout.

4. A breakout requires a visible candle close
beyond the support or resistance zone.

5. If the candle is still forming, do not
claim that its breakout is confirmed.

6. A bullish rejection at support can support BUY
when other evidence agrees.

7. A bearish rejection at resistance can support SELL
when other evidence agrees.

8. Never allow multiple indicator votes to override
these support and resistance protection rules.

Return these fields:

position: one of the six position values above.
breakout_confirmed: true or false.
candle_closed: true or false.
explanation: brief explanation.

If unclear, use UNKNOWN and false.

========================================
OUTPUT FORMAT
========================================

Return valid JSON only.

Use exactly this structure:

{{
    "factors": {{
        "market_structure": {{
            "visible": true,
            "direction": "BUY",
            "strength": 3,
            "evidence": "Clear bullish structure"
        }},
        "momentum": {{
            "visible": true,
            "direction": "BUY",
            "strength": 2,
            "evidence": "Bullish momentum"
        }},
        "support_resistance": {{
            "visible": true,
            "direction": "NEUTRAL",
            "strength": 0,
            "evidence": "Price between zones"
        }},
        "candlestick": {{
            "visible": true,
            "direction": "BUY",
            "strength": 2,
            "evidence": "Bullish rejection"
        }},
        "order_block": {{
            "visible": false,
            "direction": "NEUTRAL",
            "strength": 0,
            "evidence": "Not clearly visible"
        }},
        "fvg": {{
            "visible": false,
            "direction": "NEUTRAL",
            "strength": 0,
            "evidence": "Not visible"
        }},
        "breakout_rejection": {{
            "visible": false,
            "direction": "NEUTRAL",
            "strength": 0,
            "evidence": "Not visible"
        }}
    }},
    "market_position": {{
        "position": "BETWEEN",
        "breakout_confirmed": false,
        "candle_closed": false,
        "explanation": "Price is between visible zones"
    }},
    "reason": "Brief analysis",
    "observations": "Technical observations"
}}

Do not calculate final percentages.
Python will calculate all scores.

Never force BUY or SELL.
Never invent evidence.
"""

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=[prompt, image_part],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                thinking_config=types.ThinkingConfig(
                    thinking_level=types.ThinkingLevel.MEDIUM
                )
            )
        )

        result = json.loads(response.text)

        # ==================================
        # 4. EXTRACT FACTOR EVIDENCE
        # ==================================

        factors = result.get("factors", {})

        if not isinstance(factors, dict):
            raise ValueError("Invalid Gemini factor structure")

        buy_points = 0.0
        sell_points = 0.0

        buy_weight = 0
        sell_weight = 0

        buy_count = 0
        sell_count = 0

        visible_weight = 0
        factor_votes = []

        for factor, weight in weights.items():

            data = factors.get(factor, {})

            if not isinstance(data, dict):
                continue

            if data.get("visible") is not True:
                continue

            direction = str(
                data.get("direction", "NEUTRAL")
            ).upper().strip()

            if direction not in ["BUY", "SELL", "NEUTRAL"]:
                continue

            try:
                strength = int(data.get("strength", 0))
            except (TypeError, ValueError):
                strength = 0

            if strength < 1 or strength > 3:
                continue

            visible_weight += weight

            factor_votes.append({
                "factor": factor,
                "direction": direction,
                "strength": strength,
                "weight": weight,
                "evidence": str(data.get("evidence", ""))
            })

            weighted_points = weight * (strength / 3)

            if direction == "BUY":
                buy_points += weighted_points
                buy_weight += weight
                buy_count += 1

            elif direction == "SELL":
                sell_points += weighted_points
                sell_weight += weight
                sell_count += 1

        # ==================================
        # 5. CALCULATE PERCENTAGES
        # ==================================

        total_directional_points = buy_points + sell_points

        if total_directional_points > 0:

            buy_percentage = (
                buy_points / total_directional_points
            ) * 100

            sell_percentage = (
                sell_points / total_directional_points
            ) * 100

        else:
            buy_percentage = 0
            sell_percentage = 0

        buy_percentage = round(buy_percentage, 1)
        sell_percentage = round(sell_percentage, 1)

        # ==================================
        # 6. DIRECTIONAL EVIDENCE CHECK
        # ==================================

        buy_core = any(
            vote["factor"] in core_factors
            and vote["direction"] == "BUY"
            for vote in factor_votes
        )

        sell_core = any(
            vote["factor"] in core_factors
            and vote["direction"] == "SELL"
            for vote in factor_votes
        )

        buy_qualified = (
            buy_count >= 2
            and buy_core
            and buy_weight >= 30
            and buy_percentage >= 60
            and (buy_percentage - sell_percentage) >= 12
        )

        sell_qualified = (
            sell_count >= 2
            and sell_core
            and sell_weight >= 30
            and sell_percentage >= 60
            and (sell_percentage - buy_percentage) >= 12
        )

        # ==================================
        # 7. SUPPORT & RESISTANCE PROTECTION
        # ==================================

        market_position = result.get("market_position", {})

        if not isinstance(market_position, dict):
            market_position = {}

        position = str(
            market_position.get("position", "UNKNOWN")
        ).upper().strip()

        breakout_confirmed = (
            market_position.get("breakout_confirmed") is True
        )

        candle_closed = (
            market_position.get("candle_closed") is True
        )

        confirmed_breakout = (
            breakout_confirmed and candle_closed
        )

        # ==================================
        # 8. FINAL SIGNAL DECISION
        # ==================================

        signal = "WAIT"

        protection_reason = ""

        if buy_qualified:

            if position == "AT_RESISTANCE":
                if not confirmed_breakout:
                    protection_reason = (
                        "BUY blocked: price is testing resistance "
                        "without a confirmed breakout."
                    )
                else:
                    signal = "BUY"

            elif position == "RESISTANCE_BROKEN":
                if confirmed_breakout:
                    signal = "BUY"
                else:
                    protection_reason = (
                        "BUY blocked: resistance breakout "
                        "is not confirmed."
                    )

            elif position == "SUPPORT_BROKEN":
                protection_reason = (
                    "BUY blocked: support has been broken."
                )

            elif position == "AT_SUPPORT":
                signal = "BUY"

            else:
                signal = "BUY"

        elif sell_qualified:

            if position == "AT_SUPPORT":
                if not confirmed_breakout:
                    protection_reason = (
                        "SELL blocked: price is testing support "
                        "without a confirmed breakdown."
                    )
                else:
                    signal = "SELL"

            elif position == "SUPPORT_BROKEN":
                if confirmed_breakout:
                    signal = "SELL"
                else:
                    protection_reason = (
                        "SELL blocked: support breakdown "
                        "is not confirmed."
                    )

            elif position == "RESISTANCE_BROKEN":
                protection_reason = (
                    "SELL blocked: resistance has been broken."
                )

            elif position == "AT_RESISTANCE":
                signal = "SELL"

            else:
                signal = "SELL"

        # ==================================
        # 9. FINAL EXPLANATION
        # ==================================

        reason = str(
            result.get("reason", "Analysis completed.")
        )

        if protection_reason:
            reason = protection_reason

        elif signal == "WAIT":
            reason = (
                "Insufficient directional evidence or "
                "conflicting market conditions. "
                f"BUY: {buy_percentage}% | "
                f"SELL: {sell_percentage}%."
            )

        observations = str(
            result.get("observations", "")
        )

        return {
            "signal": signal,
            "confidence": round(
                max(buy_percentage, sell_percentage), 1
            ),
            "bullish_score": buy_percentage,
            "bearish_score": sell_percentage,
            "buy_percentage": buy_percentage,
            "sell_percentage": sell_percentage,
            "visible_weight": visible_weight,
            "buy_count": buy_count,
            "sell_count": sell_count,
            "market_position": position,
            "factor_votes": factor_votes,
            "reason": reason,
            "observations": observations
        }

    except Exception as e:

        return {
            "signal": "WAIT",
            "confidence": 0,
            "bullish_score": 0,
            "bearish_score": 0,
            "buy_percentage": 0,
            "sell_percentage": 0,
            "visible_weight": 0,
            "buy_count": 0,
            "sell_count": 0,
            "market_position": "UNKNOWN",
            "factor_votes": [],
            "reason": "Gemini analysis failed.",
            "observations": str(e)
        }

def analyze_forex_with_gemini(pair, interval, technical_results):
    """
    Gemini Forex analysis:
    - Inachambua OHLC candles.
    - Inalinganisha indicators za BALANCED, TREND na BREAKOUT.
    - Inatoa BUY, SELL au WAIT.
    """

    try:
        api_key = st.secrets["GEMINI_API_KEY"]
        client = genai.Client(api_key=api_key)

        period = "1d" if interval == "1m" else "5d"

        candles = get_data(
            pair,
            interval=interval,
            period=period
        )

        if candles.empty or len(candles) < 60:
            return {
                "decision": "WAIT",
                "reason": "Data ya Forex haitoshi kufanya uchambuzi.",
                "confidence": 0
            }

        # Candles 30 za hivi karibuni
        recent = candles.tail(30)

        candle_data = []

        for timestamp, row in recent.iterrows():
            candle_data.append({
                "time": str(timestamp),
                "open": round(float(row["Open"]), 6),
                "high": round(float(row["High"]), 6),
                "low": round(float(row["Low"]), 6),
                "close": round(float(row["Close"]), 6),
                "volume": float(row["Volume"])
                if "Volume" in row and pd.notna(row["Volume"])
                else 0
            })

        # Matokeo ya technical engine
        technical_data = {}

        for mode, result in technical_results.items():
            technical_data[mode] = {
                "direction": result.get("direction"),
                "percent": result.get("percent"),
                "regime": result.get("regime"),
                "price": result.get("price"),
                "stop_loss": result.get("stop_loss"),
                "take_profit": result.get("take_profit"),
                "reason": result.get("reason"),
                "votes": result.get("votes"),
                "rsi": result.get("rsi"),
                "adx": result.get("adx")
            }

        market_payload = {
            "pair": pair,
            "timeframe": interval,
            "candles": candle_data,
            "technical_analysis": technical_data
        }

        
        prompt = f"""
You are KIMM TRADER, a professional short-term Forex prediction engine.

PAIR: {pair}
CHART TIMEFRAME: {interval}
PREDICTION HORIZON: THE NEXT 5 MINUTES.
TRADE EXPIRATION: 5 MINUTES.

YOUR MAIN OBJECTIVE:
Predict whether the market price is more likely to move UP or DOWN
during the next 5 minutes from the latest available market data.

This is NOT a general long-term trend analysis.

MARKET DATA:
{json.dumps(market_payload, default=str)}

ANALYSIS REQUIREMENTS:

1. MARKET STRUCTURE:
Identify the current structure, trend direction,
higher highs, higher lows, lower highs and lower lows.

2. MOMENTUM:
Evaluate recent bullish and bearish candle strength.
Determine which side currently has stronger pressure.

3. PRICE ACTION:
Analyze the latest candles, rejection, engulfing,
breakouts, retests and possible reversals.

4. SUPPORT AND RESISTANCE:
Identify nearby levels using supplied data.
Do not invent price levels.

5. SHORT-TERM PREDICTION:
Focus specifically on the likely price direction
over the next 5 minutes.

6. TECHNICAL CONFIRMATION:
Compare your independent analysis with:
BALANCED, TREND and BREAKOUT.

Do not assume that all three modes must agree.
Explain any disagreement.

DECISION RULES:

BUY:
Only when short-term bullish evidence is convincing
and there is no major bearish obstacle.

SELL:
Only when short-term bearish evidence is convincing
and there is no major bullish obstacle.

WAIT:
When evidence is weak, conflicting, or unclear.

IMPORTANT:
- Do not confuse the current trend with the next 5-minute prediction.
- Do not force a trade.
- Do not invent evidence.
- Confidence is an analysis-strength score,
  NOT a probability of winning.
- If the data is delayed or insufficient, choose WAIT.

RETURN ONLY VALID JSON:

{{
    "decision": "BUY, SELL or WAIT",
    "confidence": 0,
    "agreement": "AGREE or DISAGREE",
    "prediction_horizon": "NEXT 5 MINUTES",
    "market_structure": "Short explanation",
    "momentum": "Short explanation",
    "price_action": "Short explanation",
    "reason": "Explain the expected next 5-minute direction",
    "risk_note": "Important market risk"
}}
"""




        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.2
            )
        )

        result = json.loads(response.text)

        
        decision = str(result.get("decision", "WAIT")).upper().strip()

        prediction_horizon = str(
            result.get("prediction_horizon", "")
        ).upper().strip()

        if prediction_horizon != "NEXT 5 MINUTES":
            decision = "WAIT"

        if decision not in ["BUY", "SELL", "WAIT"]:
            decision = "WAIT"

        result["decision"] = decision
        result["prediction_horizon"] = prediction_horizon


        return result

    except Exception as e:
        return {
            "decision": "WAIT",
            "confidence": 0,
            "agreement": "ERROR",
            "reason": f"Gemini Forex analysis error: {str(e)}"
        }
        




st.set_page_config(
    page_title="KimmTrader",
    page_icon="static/icon-192.png",
    layout="wide",
)

st.markdown(
    """
    <link rel="manifest" href="/app/static/manifest.json">
    <meta name="theme-color" content="#050505">
    <meta name="apple-mobile-web-app-capable" content="yes">
    <meta name="apple-mobile-web-app-title" content="KimmTrader">
    """,
    unsafe_allow_html=True
)
st.markdown(
    """
    <link rel="apple-touch-icon" href="/app/static/icon-192.png">
    <link rel="icon" type="image/png" href="/app/static/icon-192.png">
    """,
    unsafe_allow_html=True
)


st.markdown("""
<style>
:root {
    --bg: #080E1C;
    --panel: #101D32;
    --panel2: #14294B;
    --blue: #168BFF;
    --text: #F1F5F9;
    --muted: #94A3B8;
    --green: #25C995;
    --red: #F87171;
}

.stApp {
    background: var(--bg);
    color: var(--text);
}

[data-testid="stHeader"] {
    background: transparent;
}

.block-container {
    max-width: 1450px;
    padding-top: 1.5rem;
    padding-bottom: 3rem;
}

[data-testid="stSidebar"] {
    background: #0B1527;
    border-right: 1px solid #203653;
}

[data-testid="stSidebar"] * {
    color: var(--text);
}

.stButton > button {
    background: var(--blue);
    color: white;
    border: none;
    border-radius: 10px;
    min-height: 44px;
    font-weight: 700;
    transition: 0.2s ease;
}

.stButton > button:hover {
    background: #0875DB;
    border: none;
    color: white;
}

div[data-testid="stMetric"] {
    background: var(--panel);
    border: 1px solid #203653;
    padding: 18px;
    border-radius: 14px;
}

.stTextInput input,
.stSelectbox div[data-baseweb="select"] {
    background: var(--panel);
    border-radius: 9px;
}

div[data-testid="stTabs"] button {
    font-weight: 600;
}

hr {
    border-color: #203653;
}

[data-testid="stCameraInput"] {
    width: 100% !important;
}

[data-testid="stCameraInput"] video,
[data-testid="stCameraInput"] canvas,
[data-testid="stCameraInput"] img {
    width: 100% !important;
    min-height: 300px !important;
    max-height: 650px !important;
    object-fit: cover !important;
    border-radius: 14px !important;
}

@media (max-width: 768px) {
    .block-container {
        padding: 1rem 0.8rem 2rem;
    }
}
</style>
""", unsafe_allow_html=True)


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

HIGH_IMPACT_EVENTS = {
    "nfp",
    "non-farm payrolls",
    "cpi",
    "consumer price index",
    "fomc",
    "interest rate",
    "ecb",
    "boe",
    "boj",
    "gdp",
    "unemployment rate",
    "retail sales",
    "pmi",
}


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


from PIL import Image, ImageDraw
import numpy as np


def _analyze_annotated_overlay(annotated_img: Image.Image, timeframe: str, min_confidence: float) -> dict:
    """Huchambua moja kwa moja picha iliyochorwa (annotated_img) ili kutoa signal."""
    w, h = annotated_img.size
    small = annotated_img.resize((240, 140))
    arr = np.asarray(small, dtype=np.float32)

    r = arr[:, :, 0]
    g = arr[:, :, 1]
    b = arr[:, :, 2]

    # 1. Soma mistari iliyochorwa ya Resistance (nyekundu) na Support (kijani angavu)
    res_row_scores = np.sum((r > g + 55) & (r > b + 55) & (r > 160), axis=1)
    sup_row_scores = np.sum((g > r + 45) & (g > b + 20) & (g > 155), axis=1)

    res_y_small = float(np.argmax(res_row_scores)) if np.max(res_row_scores) > 15 else 20.0
    sup_y_small = float(np.argmax(sup_row_scores)) if np.max(sup_row_scores) > 15 else 115.0
    if sup_y_small <= res_y_small + 10:
        sup_y_small = min(130.0, res_y_small + 40.0)

    # 2. Soma mishumaa iliyochorwa (rangi za kijani na nyekundu za mishumaa)
    green_mask = (g > r + 22) & (g > b + 18) & (g > 75)
    red_mask = (r > g + 22) & (r > b + 18) & (r > 75)
    candle_mask = green_mask | red_mask

    colored_pixels = float(np.sum(candle_mask))
    if colored_pixels < 120:
        return {
            "direction": "NEUTRAL",
            "signal_action": "WAIT",
            "percent": 0.0,
            "reason": f"[{timeframe}] WAIT — Hakuna alama za kutosha kwenye picha iliyochorwa.",
            "votes": {},
            "sr_info": {"zone": "UNKNOWN", "detail": "Chati haikusomeka baada ya kuchora."},
        }

    cols_x = []
    cols_y = []
    cols_color = []
    for x in range(240):
        g_y = np.where(green_mask[:, x])[0]
        r_y = np.where(red_mask[:, x])[0]
        if len(g_y) >= 1 or len(r_y) >= 1:
            cols_x.append(x)
            if len(g_y) >= len(r_y):
                cols_y.append(float(np.mean(g_y)))
                cols_color.append(1)
            else:
                cols_y.append(float(np.mean(r_y)))
                cols_color.append(-1)

    latest_y_small = float(cols_y[-1]) if cols_y else ((res_y_small + sup_y_small) / 2.0)
    span = max(8.0, sup_y_small - res_y_small)
    pos_from_top = (latest_y_small - res_y_small) / span  # 0.0 = Resistance (juu), 1.0 = Support (chini)

    if pos_from_top >= 0.72:
        sr_signal = "BUY"
        zone = "NEAR_SUPPORT"
    elif pos_from_top <= 0.28:
        sr_signal = "SELL"
        zone = "NEAR_RESISTANCE"
    else:
        sr_signal = "NEUTRAL"
        zone = "MID_RANGE"

    # 3. Mwelekeo wa Trendline iliyochorwa kwenye picha
    tl_signal = "NEUTRAL"
    tl_label = "SIDEWAYS"
    if len(cols_y) >= 6:
        slope = float(np.polyfit(np.array(cols_x, dtype=np.float32), np.array(cols_y, dtype=np.float32), 1)[0])
        if slope < -0.25:
            tl_signal = "BUY"
            tl_label = "BULLISH TRENDLINE"
        elif slope > 0.25:
            tl_signal = "SELL"
            tl_label = "BEARISH TRENDLINE"

    # 4. Mishumaa ya mwisho kwenye picha iliyochorwa
    candle_signal = "NEUTRAL"
    candle_label = "MIXED"
    if len(cols_color) >= 3:
        last_three = cols_color[-3:]
        g_cnt = sum(1 for c in last_three if c == 1)
        r_cnt = sum(1 for c in last_three if c == -1)
        if g_cnt >= 2:
            candle_signal = "BUY"
            candle_label = "BULLISH CANDLES"
        elif r_cnt >= 2:
            candle_signal = "SELL"
            candle_label = "BEARISH CANDLES"

    # 5. Fair Value Gap (FVG) iliyochorwa (kisanduku chenye rangi ya FVG: cyan/amber/emerald)
    fvg_signal = "NEUTRAL"
    fvg_label = "NO FVG"
    bull_fvg_px = float(np.sum((g > r + 35) & (b > r + 15) & (g > 110)))
    bear_fvg_px = float(np.sum((r > g + 35) & (g > b + 10) & (r > 170)))
    if bull_fvg_px > bear_fvg_px and bull_fvg_px > 40:
        fvg_signal = "BUY"
        fvg_label = "BULLISH FVG"
    elif bear_fvg_px > bull_fvg_px and bear_fvg_px > 40:
        fvg_signal = "SELL"
        fvg_label = "BEARISH FVG"

    factors = [
        ("Support & Resistance", sr_signal, zone),
        ("Trendline", tl_signal, tl_label),
        ("Candlestick", candle_signal, candle_label),
        ("Fair Value Gap", fvg_signal, fvg_label),
    ]
    active = [(n, s, d) for n, s, d in factors if s in ("BUY", "SELL")]

    if not active:
        return {
            "direction": "NEUTRAL",
            "signal_action": "WAIT",
            "percent": 0.0,
            "reason": f"[{timeframe}] WAIT — Hakuna mwelekeo wa wazi kwenye picha iliyochorwa.",
            "votes": {},
            "sr_info": {
                "zone": zone,
                "detail": f"Support {int(round(sup_y_small / 140 * h))}px • Resistance {int(round(res_y_small / 140 * h))}px • {zone}",
            },
        }

    buy_items = [f"{n} ({d})" for n, s, d in active if s == "BUY"]
    sell_items = [f"{n} ({d})" for n, s, d in active if s == "SELL"]
    total = len(active)
    buy_pct = round((len(buy_items) / total) * 100.0, 1)
    sell_pct = round((len(sell_items) / total) * 100.0, 1)

    if len(buy_items) > len(sell_items) and buy_pct >= min_confidence and zone != "NEAR_RESISTANCE":
        action = "BUY"
        pct = buy_pct
        reason = f"[{timeframe}] BUY {pct}% ({len(buy_items)}/{total} kwenye picha iliyochorwa) — {' • '.join(buy_items)}"
    elif len(sell_items) > len(buy_items) and sell_pct >= min_confidence and zone != "NEAR_SUPPORT":
        action = "SELL"
        pct = sell_pct
        reason = f"[{timeframe}] SELL {pct}% ({len(sell_items)}/{total} kwenye picha iliyochorwa) — {' • '.join(sell_items)}"
    else:
        action = "WAIT"
        pct = max(buy_pct, sell_pct)
        reason = f"[{timeframe}] WAIT ({pct}%) — Hakuna mlingano wa kutosha (≥ {min_confidence:.0f}%) au S&R inapinga ({zone})."

    return {
        "direction": action if action in ("BUY", "SELL") else "NEUTRAL",
        "signal_action": action,
        "percent": pct,
        "reason": reason,
        "votes": {n: f"{s} — {d}" for n, s, d in active},
        "sr_info": {
            "zone": zone,
            "detail": f"Support {int(round(sup_y_small / 140 * h))}px • Resistance {int(round(res_y_small / 140 * h))}px • {zone}",
        },
    }


def analyze_chart_image(image_source, timeframe: str = "5m", min_confidence: float = 65.0) -> dict:
    try:
        if isinstance(image_source, Image.Image):
            orig_img = image_source.convert("RGB")
        else:
            orig_img = Image.open(image_source).convert("RGB")

        annotated_img = orig_img.copy()
        draw = ImageDraw.Draw(annotated_img, "RGBA")
        orig_w, orig_h = annotated_img.size

        w_small, h_small = 240, 140
        img_small = orig_img.resize((w_small, h_small))
        arr = np.asarray(img_small, dtype=np.float32)

        r = arr[:, :, 0]
        g = arr[:, :, 1]
        b = arr[:, :, 2]

        green_mask = (g > r + 22) & (g > b + 18) & (g > 75)
        red_mask = (r > g + 22) & (r > b + 18) & (r > 75)
        candle_mask = green_mask | red_mask

        if float(np.sum(candle_mask)) < 120:
            return {
                "ok": True,
                "timeframe": timeframe,
                "direction": "NEUTRAL",
                "signal_action": "WAIT",
                "percent": 0.0,
                "reason": f"[{timeframe}] WAIT — Mishumaa haionekani wazi kwenye picha.",
                "votes": {},
                "annotated_image": annotated_img,
                "sr_info": {"zone": "UNKNOWN", "detail": "Hakuna chati ya kutosha."},
            }

        cols_x = []
        cols_y = []
        cols_color = []
        for x in range(w_small):
            g_y = np.where(green_mask[:, x])[0]
            r_y = np.where(red_mask[:, x])[0]
            if len(g_y) >= 1 or len(r_y) >= 1:
                cols_x.append(x)
                if len(g_y) >= len(r_y):
                    cols_y.append(float(np.mean(g_y)))
                    cols_color.append(1)
                else:
                    cols_y.append(float(np.mean(r_y)))
                    cols_color.append(-1)

        def to_orig_x(xs: float) -> int:
            return int(max(0, min(orig_w - 1, round((xs / w_small) * orig_w))))

        def to_orig_y(ys: float) -> int:
            return int(max(0, min(orig_h - 1, round((ys / h_small) * orig_h))))

        all_y, _ = np.where(candle_mask)
        top_y_small = float(np.percentile(all_y, 8))
        bottom_y_small = float(np.percentile(all_y, 92))

        # 1. Chora Support & Resistance
        res_y = to_orig_y(top_y_small)
        sup_y = to_orig_y(bottom_y_small)
        zone_pad = max(8, int(orig_h * 0.025))

        draw.rectangle([0, max(0, res_y - zone_pad), orig_w, min(orig_h, res_y + zone_pad)], fill=(239, 68, 68, 45))
        draw.line([(0, res_y), (orig_w, res_y)], fill=(239, 68, 68, 240), width=max(2, orig_w // 260))
        draw.text((12, max(4, res_y - 18)), "RESISTANCE", fill=(254, 202, 202, 255))

        draw.rectangle([0, max(0, sup_y - zone_pad), orig_w, min(orig_h, sup_y + zone_pad)], fill=(16, 185, 129, 45))
        draw.line([(0, sup_y), (orig_w, sup_y)], fill=(16, 185, 129, 240), width=max(2, orig_w // 260))
        draw.text((12, min(orig_h - 18, sup_y + 6)), "SUPPORT", fill=(167, 243, 208, 255))

        # 2. Chora Trendline
        if len(cols_y) >= 6:
            y_arr = np.array(cols_y, dtype=np.float32)
            x_arr = np.array(cols_x, dtype=np.float32)
            slope, intercept = np.polyfit(x_arr, y_arr, 1)
            y_start_s = float(slope * float(x_arr[0]) + intercept)
            y_end_s = float(slope * float(x_arr[-1]) + intercept)
            tl_color = (34, 197, 94, 245) if slope < -0.25 else ((249, 115, 22, 245) if slope > 0.25 else (59, 130, 246, 240))
            draw.line(
                [(to_orig_x(float(x_arr[0])), to_orig_y(y_start_s)), (to_orig_x(float(x_arr[-1])), to_orig_y(y_end_s))],
                fill=tl_color,
                width=max(2, orig_w // 240),
            )

        # 3. Weka alama kwenye Candlesticks za mwisho
        if len(cols_color) >= 3:
            for cx_s, cy_s, c_dir in zip(cols_x[-3:], cols_y[-3:], cols_color[-3:]):
                ox, oy = to_orig_x(cx_s), to_orig_y(cy_s)
                rad = max(5, orig_w // 120)
                dot_col = (16, 185, 129, 235) if c_dir == 1 else (239, 68, 68, 235)
                draw.ellipse([ox - rad, oy - rad, ox + rad, oy + rad], outline=dot_col, width=2)

        # 4. Chora Fair Value Gap (FVG)
        if len(cols_y) >= 4:
            for idx in range(len(cols_y) - 1, 1, -1):
                y_c1 = cols_y[idx - 2]
                y_c3 = cols_y[idx]
                diff = y_c1 - y_c3
                if abs(diff) >= 6.0:
                    x1 = to_orig_x(cols_x[idx - 2])
                    x2 = min(orig_w, to_orig_x(cols_x[idx]) + max(24, orig_w // 25))
                    y_top = to_orig_y(min(y_c1, y_c3))
                    y_bot = to_orig_y(max(y_c1, y_c3))
                    if diff > 0:
                        box_fill, box_out = (56, 189, 248, 70), (56, 189, 248, 240)
                    else:
                        box_fill, box_out = (245, 158, 11, 70), (245, 158, 11, 240)
                    draw.rectangle([x1, y_top, x2, y_bot], fill=box_fill, outline=box_out, width=2)
                    draw.text((x1 + 4, max(4, y_top - 15)), "FVG", fill=box_out)
                    break

        # Changanua picha ile ile iliyochorwa (annotated_img) kupata signal
        overlay_res = _analyze_annotated_overlay(annotated_img, timeframe=timeframe, min_confidence=min_confidence)

        return {
            "ok": True,
            "timeframe": timeframe,
            "direction": overlay_res["direction"],
            "signal_action": overlay_res["signal_action"],
            "percent": overlay_res["percent"],
            "reason": overlay_res["reason"],
            "votes": overlay_res["votes"],
            "annotated_image": annotated_img,
            "sr_info": overlay_res["sr_info"],
        }
    except Exception as exc:
        return {"ok": False, "error": f"Imeshindwa kuchora/kuchambua picha: {exc}"}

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


def _compute_otc_window_eat(timeframe: str) -> tuple[datetime, datetime]:
    now_eat = _eat_now()
    step_seconds = 60 if timeframe == "1m" else 300
    current_epoch = int(now_eat.timestamp())
    next_slot_epoch = ((current_epoch // step_seconds) + 1) * step_seconds
    seconds_left = next_slot_epoch - current_epoch
    entry_epoch = next_slot_epoch + step_seconds if seconds_left < 15 else next_slot_epoch
    entry_dt = datetime.fromtimestamp(entry_epoch, tz=EAT_TZ)
    expiry_dt = entry_dt + timedelta(minutes=5)
    return entry_dt, expiry_dt




def show_auth_screen() -> None:
    st.markdown("""
    <style>
    .stApp {
        background:
            radial-gradient(ellipse at 80% 20%, #063b78 0%, transparent 38%),
            radial-gradient(ellipse at 10% 90%, #062b61 0%, transparent 40%),
            linear-gradient(135deg, #010817, #03132d 55%, #010817);
        color: #F5F9FF;
    }

    [data-testid="stHeader"] {
        background: transparent;
    }

    .block-container {
        max-width: 1550px;
        padding-top: 1rem;
        padding-bottom: 2rem;
    }

    .kimm-topbar {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 15px;
        padding: 12px 20px 20px;
        margin-bottom: 30px;
        border-bottom: 1px solid #078BFF88;
    }

    .kimm-brand {
        font-size: 32px;
        font-weight: 950;
        letter-spacing: 1px;
        color: white;
        white-space: nowrap;
    }

    .kimm-brand span {
        color: #00DDF5;
    }

    .kimm-tagline {
        color: #E4EEFF;
        font-size: 17px;
        font-weight: 650;
        text-align: center;
    }

    .kimm-tagline span {
        color: #00E6A0;
        padding: 0 9px;
    }

    .kimm-online {
        color: #00E6A0;
        font-weight: 900;
        font-size: 16px;
        white-space: nowrap;
    }

    .kimm-hero {
        min-height: 680px;
        padding: 38px 30px;
        border: 1px solid #087BFF88;
        border-radius: 25px;
        background:
            radial-gradient(circle at 75% 75%, #0759b955, transparent 42%),
            linear-gradient(145deg, #061a3c, #010b20);
        box-shadow: 0 0 35px #007bff22;
        overflow: hidden;
    }

    .kimm-welcome {
        font-size: clamp(34px, 4vw, 60px);
        font-weight: 950;
        line-height: 1.12;
        color: #FFFFFF;
        margin-top: 18px;
        letter-spacing: -1px;
    }

    .kimm-welcome span {
        display: block;
        font-style: italic;
        background: linear-gradient(90deg, #087BFF, #00E1F5);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }

    .kimm-hero-sub {
        color: #E3EEFF;
        font-size: 24px;
        font-style: italic;
        font-weight: 650;
        margin-top: 18px;
    }

    .kimm-feature {
        display: flex;
        align-items: center;
        gap: 16px;
        color: #F4F8FF;
        font-size: 19px;
        font-style: italic;
        margin-top: 22px;
    }

    .kimm-feature-icon {
        display: flex;
        align-items: center;
        justify-content: center;
        width: 52px;
        height: 52px;
        flex-shrink: 0;
        border-radius: 50%;
        background: linear-gradient(135deg, #087BFF, #00DDF2);
        box-shadow: 0 0 18px #00BFFF88;
        font-size: 25px;
    }

    .kimm-chart {
        width: 100%;
        max-width: 650px;
        margin-top: 25px;
        filter: drop-shadow(0 0 8px #008CFF77);
    }

    .kimm-slogan {
        text-align: center;
        border: 1px solid #00BFFF;
        border-radius: 35px;
        padding: 13px;
        margin-top: 12px;
        color: white;
        font-size: 19px;
        font-weight: 800;
        font-style: italic;
        box-shadow: 0 0 18px #008CFF55;
    }

    [data-testid="stVerticalBlockBorderWrapper"] {
        border: 1px solid #00AFFF !important;
        border-radius: 25px !important;
        background:
            radial-gradient(circle at 50% 0%, #0755a955, transparent 40%),
            linear-gradient(145deg, #061832f5, #020b20f5) !important;
        box-shadow: 0 0 35px #087BFF44;
        padding: 22px !important;
    }

    .kimm-lock {
        text-align: center;
        font-size: 65px;
        line-height: 1.2;
        filter: drop-shadow(0 0 12px #00BFFF);
    }

    .kimm-auth-heading {
        text-align: center;
        font-size: 39px;
        font-weight: 950;
        font-style: italic;
        color: white;
        margin: 5px 0 5px;
    }

    .kimm-auth-sub {
        text-align: center;
        font-size: 17px;
        color: #D3E4FF;
        margin-bottom: 25px;
    }

    .stTabs [data-baseweb="tab-list"] {
        display: flex;
        gap: 5px;
        border-bottom: 1px solid #168BFF66;
    }

    .stTabs [data-baseweb="tab"] {
        flex: 1;
        justify-content: center;
        background: #071B3D;
        border: 1px solid #24466D;
        border-radius: 12px 12px 0 0;
        padding: 15px 5px;
        color: #FFFFFF;
        font-size: 15px;
        font-weight: 850;
    }

    .stTabs [data-baseweb="tab"] p {
        font-size: 15px !important;
        font-weight: 850 !important;
    }

    .stTabs [aria-selected="true"] {
        background: linear-gradient(110deg, #086BFF, #00CBEA) !important;
        color: white !important;
        border-color: #00D9F5 !important;
    }

    .stTabs [data-baseweb="tab-panel"] {
        padding-top: 22px;
    }

    .stTabs [data-baseweb="tab-panel"] h2,
    .stTabs [data-baseweb="tab-panel"] h3 {
        color: white !important;
        font-size: 25px !important;
        font-weight: 900 !important;
        text-align: center;
    }

    .stTabs [data-baseweb="tab-panel"] p,
    .stTabs [data-baseweb="tab-panel"] label {
        color: #D7E6FF !important;
        font-size: 15px !important;
    }

    .stTabs [data-baseweb="tab-panel"] input {
        background: #06162E !important;
        color: white !important;
        border: 1px solid #41658F !important;
        border-radius: 12px !important;
        min-height: 49px;
        font-size: 16px !important;
    }

    .stTabs [data-baseweb="tab-panel"] input:focus {
        border-color: #00CFF2 !important;
        box-shadow: 0 0 0 1px #00CFF2 !important;
    }

    .stTabs [data-baseweb="tab-panel"] button {
        border-radius: 12px !important;
        min-height: 52px;
        font-size: 16px !important;
        font-weight: 900 !important;
    }

    .stFormSubmitButton button {
        background: linear-gradient(100deg, #086BFF, #00CDEB) !important;
        color: white !important;
        border: none !important;
        box-shadow: 0 0 15px #008CFF44;
    }

    .stFormSubmitButton button:hover {
        box-shadow: 0 0 25px #008CFF99;
    }

    @media (max-width: 900px) {
        .kimm-topbar {
            flex-direction: column;
            text-align: center;
        }

        .kimm-brand {
            font-size: 27px;
        }

        .kimm-tagline {
            font-size: 14px;
        }

        .kimm-hero {
            min-height: auto;
            padding: 28px 20px;
        }

        .kimm-welcome {
            font-size: 38px;
        }

        .kimm-hero-sub {
            font-size: 19px;
        }

        .kimm-feature {
            font-size: 16px;
        }

        .kimm-auth-heading {
            font-size: 30px;
        }
    }

    @media (max-width: 500px) {
        .stTabs [data-baseweb="tab"] {
            padding: 10px 2px;
            font-size: 11px;
        }

        .stTabs [data-baseweb="tab"] p {
            font-size: 11px !important;
        }

        [data-testid="stVerticalBlockBorderWrapper"] {
            padding: 12px !important;
        }
    }
    </style>

    <div class="kimm-topbar">
        <div class="kimm-brand">📈 KIMM <span>TRADER</span></div>
        <div class="kimm-tagline">
            Trade Smart <span>●</span> Analyze Better <span>●</span> Win More
        </div>
        <div class="kimm-online">● ONLINE</div>
    </div>
    """, unsafe_allow_html=True)

    left, right = st.columns([1.0, 1.12], gap="large")

    with left:
        st.markdown("""<div class="kimm-hero">
<div class="kimm-welcome">
WELCOME TO
<span>KIMM TRADER</span>
</div>
<div class="kimm-hero-sub">
Your Smart Trading Partner
</div>
<div class="kimm-feature">
<span class="kimm-feature-icon">⚡</span>
Real-Time Market Analysis
</div>
<div class="kimm-feature">
<span class="kimm-feature-icon">📊</span>
Advanced Trading Signals
</div>
<div class="kimm-feature">
<span class="kimm-feature-icon">🛡</span>
Secure & Reliable Platform
</div>
<svg class="kimm-chart" viewBox="0 0 650 300" xmlns="http://www.w3.org/2000/svg">
<defs>
<linearGradient id="kimmChartGradient" x1="0" y1="0" x2="1" y2="1">
<stop offset="0%" stop-color="#00E5FF"/>
<stop offset="100%" stop-color="#087BFF"/>
</linearGradient>
</defs>
<g opacity=".22" stroke="#168BFF">
<path d="M0 50 H650 M0 100 H650 M0 150 H650 M0 200 H650 M0 250 H650"/>
</g>
<g stroke="url(#kimmChartGradient)" stroke-width="5">
<path d="M35 245 V210 M65 260 V195 M95 225 V165 M125 210 V150 M155 235 V175 M185 195 V130 M215 205 V145 M245 175 V110 M275 195 V135 M305 155 V90 M335 170 V105 M365 140 V75 M395 155 V95 M425 115 V55 M455 130 V70 M485 100 V40 M515 115 V55 M545 80 V25"/>
</g>
<path d="M10 255 L65 230 L115 215 L165 220 L215 180 L265 190 L315 145 L365 155 L415 105 L465 115 L515 65 L570 75 L625 15" fill="none" stroke="#00DDF5" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M590 18 L625 15 L617 50" fill="none" stroke="#00DDF5" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>
</svg>
<div class="kimm-slogan">
🏆 Trade Smarter. Achieve More.
</div>
</div>""", unsafe_allow_html=True)

    with right:
        with st.container(border=True):
            st.markdown("""
            <div class="kimm-lock">🔐</div>
            <div class="kimm-auth-heading">Karibu Tena!</div>
            <div class="kimm-auth-sub">
                Ingia kwenye akaunti yako ya KIMM TRADER
            </div>
            """, unsafe_allow_html=True)

            tab_login, tab_register, tab_recover = st.tabs([
                "🔐 Login",
                "👤 Register",
                "✉ Sahau Password",
            ])

            with tab_login:
                with st.form("login_form"):
                    identifier = st.text_input(
                        "Username au Email"
                    ).strip().lower()

                    password = st.text_input(
                        "Password",
                        type="password"
                    )

                    submitted = st.form_submit_button(
                        "INGIA KWENYE AKAUNTI",
                        type="primary",
                        use_container_width=True
                    )

                    if submitted:
                        if not identifier or not password:
                            st.error(
                                "Tafadhali jaza username/email na password."
                            )
                        else:
                            user = verify_login(identifier, password)

                            if user:
                                st.session_state["logged_in_user"] = user["username"]
                                st.session_state["active_page"] = "Home"
                                st.success("Umeingia kwa mafanikio!")
                                st.rerun()
                            else:
                                st.error(
                                    "Taarifa ulizoingiza si sahihi. "
                                    "Kama huna akaunti, jisajili kwenye tab ya Register."
                                )

            with tab_register:
                st.markdown("### Tengeneza Akaunti Yako")
                st.caption(
                    "Jaza taarifa zako kujiunga na KIMM TRADER."
                )

                with st.form("register_form"):
                    full_name = st.text_input(
                        "Jina Kamili (Hiari)"
                    ).strip()

                    new_username = st.text_input(
                        "Chagua Username"
                    ).strip().lower()

                    email = st.text_input(
                        "Email Yako (itatumika kurejesha password)"
                    ).strip().lower()

                    new_password = st.text_input(
                        "Tengeneza Password (angalau herufi 4)",
                        type="password"
                    )

                    confirm_password = st.text_input(
                        "Thibitisha Password",
                        type="password"
                    )

                    reg_submitted = st.form_submit_button(
                        "TENGENEZA AKAUNTI",
                        type="primary",
                        use_container_width=True
                    )

                    if reg_submitted:
                        if new_password != confirm_password:
                            st.error("Password mbili hazifanani.")
                        else:
                            ok, msg = create_user(
                                new_username,
                                full_name,
                                email,
                                new_password
                            )

                            if ok:
                                st.session_state["logged_in_user"] = new_username
                                st.session_state["active_page"] = "Home"
                                st.success(msg)
                                st.rerun()
                            else:
                                st.error(msg)

            with tab_recover:
                st.markdown("### Rejesha Password")
                st.caption(
                    "Tumia email yako kurejesha akaunti."
                )

                st.write(
                    "**Hatua ya 1:** Weka email uliyojisajilia nayo ili utumiwe OTP."
                )

                rec_email = st.text_input(
                    "Email yako",
                    key="recover_email_input"
                ).strip().lower()

                if st.button(
                    "📨 TUMA MSIMBO (OTP) KWENYE EMAIL",
                    use_container_width=True
                ):
                    ok, msg = request_password_otp(rec_email)

                    if ok:
                        st.success(msg)
                    else:
                        st.error(msg)

                st.divider()

                st.write(
                    "**Hatua ya 2:** Ingiza OTP na password mpya."
                )

                with st.form("recover_form"):
                    otp_input = st.text_input(
                        "Msimbo (OTP wa tarakimu 6)"
                    ).strip()

                    rec_new_pass = st.text_input(
                        "Password Mpya (angalau herufi 4)",
                        type="password"
                    )

                    rec_confirm_pass = st.text_input(
                        "Thibitisha Password Mpya",
                        type="password"
                    )

                    rec_submitted = st.form_submit_button(
                        "BADILI PASSWORD",
                        type="primary",
                        use_container_width=True
                    )

                    if rec_submitted:
                        if rec_new_pass != rec_confirm_pass:
                            st.error(
                                "Password mpya mbili hazifanani."
                            )
                        else:
                            ok, msg = reset_password_with_otp(
                                rec_email,
                                otp_input,
                                rec_new_pass
                            )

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
) -> None:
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





def show_home_page(display_name: str) -> None:
    st.markdown("""
    <style>
    .kimm-dashboard {
        color: #F1F5F9;
    }
    .kimm-hero {
        position: relative;
        overflow: hidden;
        background: linear-gradient(115deg,#102D52 0%,#0A1B32 58%,#071426 100%);
        border: 1px solid #245181;
        border-radius: 20px;
        padding: 30px;
        margin-bottom: 22px;
        box-shadow: 0 12px 35px rgba(0,0,0,.22);
    }
    .kimm-hero:after {
        content: "";
        position: absolute;
        width: 220px;
        height: 220px;
        right: -65px;
        top: -100px;
        border-radius: 50%;
        background: rgba(22,139,255,.13);
    }
    .kimm-kicker {
        color: #60A5FA;
        font-size: 11px;
        font-weight: 800;
        letter-spacing: 2px;
    }
    .kimm-hero h1 {
        color: #FFFFFF;
        font-size: 32px;
        font-weight: 850;
        margin: 12px 0 7px;
    }
    .kimm-hero p {
        color: #A9BED8;
        font-size: 14px;
        margin: 0;
    }
    .kimm-status {
        display: inline-block;
        margin-top: 19px;
        padding: 7px 12px;
        border-radius: 30px;
        background: rgba(37,201,149,.12);
        border: 1px solid rgba(37,201,149,.35);
        color: #25C995;
        font-size: 11px;
        font-weight: 800;
    }
    .kimm-heading {
        color: #F8FAFC;
        font-size: 18px;
        font-weight: 800;
        margin: 25px 0 13px;
    }
    .kimm-stat {
        background: linear-gradient(145deg,#122844,#0B1729);
        border: 1px solid #203D60;
        border-radius: 15px;
        padding: 19px;
        min-height: 125px;
    }
    .kimm-stat-label {
        color: #94A3B8;
        font-size: 10px;
        font-weight: 800;
        letter-spacing: 1px;
    }
    .kimm-stat-value {
        color: #FFFFFF;
        font-size: 29px;
        font-weight: 850;
        margin-top: 12px;
    }
    .kimm-stat-note {
        color: #60A5FA;
        font-size: 11px;
        margin-top: 4px;
    }
    .kimm-panel {
        background: linear-gradient(145deg,#10223A,#0A1729);
        border: 1px solid #203D60;
        border-radius: 16px;
        padding: 20px;
        min-height: 155px;
    }
    .kimm-panel-title {
        color: #F8FAFC;
        font-size: 16px;
        font-weight: 800;
        margin-bottom: 9px;
    }
    .kimm-panel-desc {
        color: #94A3B8;
        font-size: 12px;
        line-height: 1.7;
    }
    .kimm-tag {
        display: inline-block;
        color: #60A5FA;
        background: #102C4D;
        border: 1px solid #245181;
        border-radius: 6px;
        padding: 5px 9px;
        font-size: 10px;
        font-weight: 800;
        margin-top: 13px;
    }
    .kimm-mode {
        background: #0D1B30;
        border: 1px solid #203D60;
        border-radius: 10px;
        padding: 13px;
        text-align: center;
        color: #DCEBFA;
        font-size: 12px;
        font-weight: 800;
    }
    .kimm-marquee {
        width: 100%;
        overflow: hidden;
        white-space: nowrap;
        background: linear-gradient(90deg,#04152D,#082B50,#04152D);
        border: 2px solid #087BFF;
        border-radius: 15px;
        padding: 18px 0;
        margin-bottom: 25px;
        box-shadow: 0 0 25px rgba(0,180,255,.3);
    }
    .kimm-marquee span {
        display: inline-block;
        padding-left: 100%;
        font-size: clamp(38px, 5vw, 68px);
        font-weight: 1000;
        letter-spacing: 3px;
        animation: kimm-scroll 13s linear infinite,
                   kimm-colors 4s linear infinite;
        text-shadow: 0 0 18px currentColor;
    }
    @keyframes kimm-scroll {
        from { transform: translateX(0); }
        to { transform: translateX(-100%); }
    }
    @keyframes kimm-colors {
        0% { color: #087BFF; }
        25% { color: #00E5FF; }
        50% { color: #00E6A0; }
        75% { color: #FFFFFF; }
        100% { color: #087BFF; }
    }
    </style>
    """, unsafe_allow_html=True)

    st.markdown(
        textwrap.dedent("""
        <div class="kimm-dashboard">
          <div class="kimm-marquee">
            <span>WELCOME TO KIMM TRADING APP ✦ WELCOME TO KIMM TRADING APP</span>
          </div>
          <div class="kimm-hero">
            <div class="kimm-kicker">KIMM TRADER / PREMIUM TERMINAL</div>
            <h1>Welcome Back</h1>
            <p>Your intelligent workspace for Forex and OTC market analysis.</p>
            <div class="kimm-status">TRADING WORKSPACE READY</div>
          </div>
        </div>
        """),
        unsafe_allow_html=True,
    )

    st.markdown(f"### Welcome, {display_name}")
    st.caption("Your trading overview and analysis workspace.")

    st.markdown(
        '<div class="kimm-heading">TRADING OVERVIEW</div>',
        unsafe_allow_html=True,
    )

    stats = [
        ("AVAILABLE PAIRS", str(len(PAIR_MAP)), "Supported market pairs"),
        ("SIGNAL THRESHOLD", f"{MIN_CONFIDENCE:.0f}%", "Minimum confidence setting"),
        ("STRATEGY MODES", str(len(ALL_MODES)), "Available analysis modes"),
    ]

    cols = st.columns(3)
    for col, item in zip(cols, stats):
        with col:
            st.markdown(
                f'<div class="kimm-stat">'
                f'<div class="kimm-stat-label">{item[0]}</div>'
                f'<div class="kimm-stat-value">{item[1]}</div>'
                f'<div class="kimm-stat-note">{item[2]}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

    st.markdown(
        '<div class="kimm-heading">QUICK ACCESS</div>',
        unsafe_allow_html=True,
    )

    left, right = st.columns(2)

    with left:
        st.markdown(
            '<div class="kimm-panel">'
            '<div class="kimm-panel-title">FOREX & OTC SIGNALS</div>'
            '<div class="kimm-panel-desc">'
            'Scan supported markets, analyze chart conditions and '
            'review BUY, SELL or WAIT opportunities.'
            '</div>'
            '<div class="kimm-tag">MARKET SCANNER</div>'
            '</div>',
            unsafe_allow_html=True,
        )

        if st.button(
            "OPEN SIGNALS",
            key="home_signals",
            use_container_width=True,
        ):
            st.session_state["active_page"] = "Signals"
            st.rerun()

    with right:
        st.markdown("""
        <div class="kimm-panel">
            <div class="kimm-panel-title">SMART ANALYSIS ENGINE</div>
            <div class="kimm-panel-desc">
                Technical rules and integrated AI analysis work together
                to evaluate market opportunities.
            </div>
            <div class="kimm-tag">TECHNICAL + AI</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown(
        '<div class="kimm-heading">MARKET COVERAGE</div>',
        unsafe_allow_html=True,
    )

    forex, otc = st.columns(2)

    with forex:
        st.markdown("""
        <div class="kimm-panel">
            <div class="kimm-panel-title">FOREX MARKET</div>
            <div class="kimm-panel-desc">
                Currency pairs, technical indicators, price action
                and market trend analysis.
            </div>
            <div class="kimm-tag">CURRENCY MARKETS</div>
        </div>
        """, unsafe_allow_html=True)

    with otc:
        st.markdown("""
        <div class="kimm-panel">
            <div class="kimm-panel-title">OTC MARKET</div>
            <div class="kimm-panel-desc">
                Pocket Option chart scanning and AI-assisted
                chart analysis.
            </div>
            <div class="kimm-tag">OTC CHART SCANNER</div>
        </div>
        """, unsafe_allow_html=True)

    st.markdown(
        '<div class="kimm-heading">ANALYSIS STRATEGIES</div>',
        unsafe_allow_html=True,
    )

    mode_cols = st.columns(len(ALL_MODES))
    for col, mode in zip(mode_cols, ALL_MODES):
        with col:
            st.markdown(
                f'<div class="kimm-mode">{mode}</div>',
                unsafe_allow_html=True,
            )

    st.markdown("---")
    st.caption("KIMM TRADER  |  PREMIUM FOREX & OTC ANALYSIS")





def extract_pair_currencies(pair_str: str) -> set[str]:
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
    imp = (raw_impact or "").strip().lower()
    ev = (event_name or "").strip().lower()
    if imp in {"high", "red", "3"} or any(k in ev for k in HIGH_IMPACT_EVENTS):
        return "High"
    if imp in {"medium", "orange", "2"}:
        return "Medium"
    return "Low"


def impact_badge(level: str) -> str:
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


def render_news_alert_and_calendar(selected_clean_pair: str, user_tz: ZoneInfo) -> None:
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

    with st.expander(f"📅 Forex Calendar — News Zote Za Leo ({tz_label})", expanded=False):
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



def show_signals_page() -> None:

    st.markdown("""
    <style>
    .kimm-signals-header {
        background: linear-gradient(120deg, #071426, #102B4C, #073B58);
        border: 1px solid #087FA5;
        border-radius: 16px;
        padding: 24px;
        margin-bottom: 22px;
        box-shadow: 0 5px 25px rgba(0,207,255,0.10);
    }

    .kimm-signals-title {
        color: #FFFFFF;
        font-size: 27px;
        font-weight: 800;
        letter-spacing: 1px;
        margin: 0;
    }

    .kimm-signals-subtitle {
        color: #8DB9D8;
        font-size: 13px;
        margin-top: 7px;
    }

    .kimm-signals-live {
        color: #00E5A8;
        font-size: 12px;
        font-weight: 700;
        margin-top: 15px;
    }
    </style>

    <div class="kimm-signals-header">
        <div class="kimm-signals-title">
            KIMM TRADER
        </div>
        <div class="kimm-signals-subtitle">
            PREMIUM MARKET SIGNALS & ANALYSIS
        </div>
        <div class="kimm-signals-live">
            ● ANALYSIS CENTER
        </div>
    </div>
    """, unsafe_allow_html=True)

    st.caption(
        f"Muda wa sasa (EAT): **{_eat_now().strftime('%H:%M:%S EAT')}**"
    )


    search_query = st.text_input(
        "🔍 Tafuta Pair (andika jina la pair mfano: USDJPY, EURUSD, GBP, XAUUSD)",
        placeholder="Andika hapa kutafuta pair...",
    ).strip().upper().replace("/", "")

    all_clean_pairs = list(PAIR_MAP.keys())
    if search_query:
        filtered_pairs = [p for p in all_clean_pairs if search_query in p.upper()] or [search_query]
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
            ["1m", "3m", "5m", "15m", "1h", "4h", "1d"],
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
        st.caption("EAT • Expiry 5m")
        otc_col1, otc_col2, otc_col3 = st.columns(3)
        with otc_col1:
            otc_pair_input = st.text_input(
                "Jina la OTC Pair (hiari)",
                value="",
                placeholder="Mfano: EURUSD OTC",
                key="otc_camera_pair",
            ).strip().upper()
        with otc_col2:
            otc_timeframe = st.selectbox(
                "Timeframe ya chati",
                ["1m", "5m", "15m"],
                index=1,
                key="otc_camera_tf",
            )
        with otc_col3:
            otc_mode = st.selectbox(
                "Strategy Mode",
                ALL_MODES,
                index=0,
                key="otc_camera_mode",
            )

        if "kimm_camera_open" not in st.session_state:
            st.session_state.kimm_camera_open = False

        col_open, col_close = st.columns(2)
        with col_open:
            if st.button("📷 OPEN CAMERA", key="open_kimm_camera", use_container_width=True):
                st.session_state.kimm_camera_open = True
                st.rerun()
        with col_close:
            if st.button("CLOSE CAMERA", key="close_kimm_camera", use_container_width=True):
                st.session_state.kimm_camera_open = False
                st.session_state.pop("kimm_camera_fallback", None)
                st.rerun()

        camera_data = None

        if st.session_state.kimm_camera_open:
            if KIMM_CAMERA is not None:
                camera_data = KIMM_CAMERA(
                    key="kimm_camera_capture",
                    default=None,
                )
            else:
                st.markdown(
                    """
                    <style>
                    div[data-testid="stCameraInput"],
                    div[data-testid="stCameraInput"] > label,
                    div[data-testid="stCameraInput"] > div,
                    div[data-testid="stCameraInput"] > div > div,
                    div[data-testid="stCameraInput"] picture,
                    div[data-testid="stCameraInput"] video,
                    div[data-testid="stCameraInput"] img,
                    div[data-testid="stCameraInput"] canvas,
                    div[data-testid="stCameraInput"] iframe {
                        width: 100% !important;
                        max-width: 100% !important;
                        min-width: 100% !important;
                    }
                    div[data-testid="stCameraInput"] video,
                    div[data-testid="stCameraInput"] img,
                    div[data-testid="stCameraInput"] canvas {
                        min-height: 440px !important;
                        height: 55dvh !important;
                        object-fit: contain !important;
                        border-radius: 10px !important;
                    }
                    div[data-testid="stCameraInput"] button {
                        width: 100% !important;
                    }
                    </style>
                    """,
                    unsafe_allow_html=True,
                )
                camera_data = st.camera_input(
                    "Piga picha ya chart",
                    key="kimm_camera_fallback",
                )

        uploaded_img = st.file_uploader(
            "Au chagua picha ya chart (PNG, JPG, JPEG)",
            type=["png", "jpg", "jpeg"],
            key="po_chart_upload",
        )

        source_file = None
        if st.session_state.kimm_camera_open and camera_data is not None:
            if hasattr(camera_data, "getvalue"):
                source_file = io.BytesIO(camera_data.getvalue())
            elif isinstance(camera_data, str):
                b64_str = camera_data.split(",", 1)[1] if "," in camera_data else camera_data
                source_file = io.BytesIO(base64.b64decode(b64_str))
            elif isinstance(camera_data, dict):
                raw = camera_data.get("image") or camera_data.get("data")
                if hasattr(raw, "getvalue"):
                    source_file = io.BytesIO(raw.getvalue())
                elif isinstance(raw, (bytes, bytearray)):
                    source_file = io.BytesIO(bytes(raw))
                elif isinstance(raw, str):
                    b64_str = raw.split(",", 1)[1] if "," in raw else raw
                    source_file = io.BytesIO(base64.b64decode(b64_str))
        elif uploaded_img is not None:
            source_file = uploaded_img

        if source_file is not None:
            try:
                chart_image = Image.open(
                    io.BytesIO(source_file.getvalue())
                ).convert("RGB")

                with st.spinner(
                    f"Gemini AI inachambua chati ya {otc_pair_input} ({otc_timeframe})..."
                ):
                    chart_analysis = analyze_chart_with_gemini(
                        chart_image,
                        timeframe=otc_timeframe,
                        pair=otc_pair_input,
                    )

                action = chart_analysis.get("signal", "WAIT")
                confidence = float(chart_analysis.get("confidence", 0))
                label = otc_pair_input or "POCKET OPTION OTC"

                st.image(
                    chart_image,
                    caption="Picha ya chati iliyochambuliwa na Gemini AI",
                    use_container_width=True,
                )

                entry_eat_dt, expiry_eat_dt = _compute_otc_window_eat(
                    timeframe=otc_timeframe
                )

                st.subheader(
                    f"📊 {label} • {otc_timeframe.upper()} ({otc_mode})"
                )

                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Signal", action)
                m2.metric("Confidence", f"{confidence:.1f}%")
                m3.metric("Enter At (EAT)", entry_eat_dt.strftime("%H:%M:%S"))
                m4.metric("Expiry (EAT)", expiry_eat_dt.strftime("%H:%M:%S"))

                if action == "BUY":
                    st.success(f"🟢 BUY • {confidence:.1f}%")
                elif action == "SELL":
                    st.error(f"🔴 SELL • {confidence:.1f}%")
                else:
                    st.warning(f"🟡 WAIT • {confidence:.1f}%")

                with st.expander("Sababu na vipengele vya uchambuzi"):
                    st.write(chart_analysis.get("reason", "Hakuna maelezo."))
                    st.write(chart_analysis.get("observations", ""))

            except Exception as exc:
                st.error(f"Hitilafu wakati wa kuchambua picha: {exc}")

        return


    if st.button("SCAN SIGNAL", type="primary", use_container_width=True):
        if not selected_clean_pair:
            st.error("Tafadhali tafuta au chagua pair kwanza.")
            return

        if not callable(get_signal):
            st.error("Moduli ya `signals.py` (`get_signal`) haikupatikana.")
            return

        yahoo_ticker = resolve_ticker(selected_clean_pair)
        sr_info = compute_support_resistance(yahoo_ticker, interval)

        now_user_tz = datetime.now(user_tz)
        minutes_to_add = 2 if now_user_tz.second >= 45 else 1
        entry_user_tz = (now_user_tz + timedelta(minutes=minutes_to_add)).replace(second=0, microsecond=0)

        checked_time_str = now_user_tz.strftime("%H:%M:%S")
        entry_time_str = entry_user_tz.strftime("%H:%M")
        tz_short = now_user_tz.tzname() or tz_name

        

        results_by_mode = {}
        evals_by_mode = {}
        gemini_result = {}

        with st.spinner(f"Inachambua {selected_clean_pair} kwa Technical Analysis na Gemini AI..."):

            # 1. Technical analysis: modes zote tatu
            for m in ALL_MODES:
                res = get_signal(yahoo_ticker, interval=interval, mode=m)
                results_by_mode[m] = res

                evals_by_mode[m] = evaluate_mode(
                    res,
                    min_conf=MIN_CONFIDENCE,
                    mode=m,
                    sr_info=sr_info
                )

            # 2. Gemini analysis
            gemini_result = analyze_forex_with_gemini(
                yahoo_ticker,
                interval,
                results_by_mode
            )

        st.subheader(f"📊 Matokeo ya {selected_clean_pair} ({interval})")
        st.caption(
            f"Imeangaliwa saa **{checked_time_str} ({tz_short})** • "
            f"Kila mode inajitegemea (kiwango cha chini: **≥ {MIN_CONFIDENCE:.0f}%**) • "
            f"Rejea kuu iliyozoeleka: **BALANCED**"
        )

        bal_eval = evals_by_mode["BALANCED"]

        # 3. Compare Technical Analysis with Gemini
        technical_decision = (
            bal_eval["decision"]
            if bal_eval["qualified"]
            else "WAIT"
        )

        gemini_decision = gemini_result.get("decision", "WAIT")

        if technical_decision == gemini_decision and technical_decision in ["BUY", "SELL"]:
            final_decision = technical_decision
        else:
            final_decision = "WAIT"

        st.divider()
        st.subheader("🤖 KIMM TRADER - FINAL CONFIRMATION")

        if final_decision == "BUY":
            st.success("🟢 FINAL SIGNAL: BUY")
        elif final_decision == "SELL":
            st.error("🔴 FINAL SIGNAL: SELL")
        else:
            st.warning("🟡 FINAL SIGNAL: WAIT")

        col1, col2 = st.columns(2)

        with col1:
            st.metric(
                "Technical Analysis",
                technical_decision,
                f"BALANCED: {bal_eval['percent']:.1f}%"
            )

        with col2:
            st.metric(
                "Gemini AI",
                gemini_decision,
                f"Confidence: {gemini_result.get('confidence', 0)}"
            )

        st.write("**Gemini Market Structure:**")
        st.write(gemini_result.get("market_structure", "Haipatikani."))

        st.write("**Gemini Price Action:**")
        st.write(gemini_result.get("price_action", "Haipatikani."))

        st.info(
            gemini_result.get(
                "reason",
                "Hakuna maelezo ya ziada yaliyopatikana."
            )
        )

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
                sr_info=sr_info,
            )





def show_main_app() -> None:
    current_user = st.session_state["logged_in_user"]
    user_record = get_user(current_user)
    display_name = user_record["full_name"] if user_record else current_user

    pages = [
        "Home",
        "Signals",
        "Markets",
        "AI Analysis",
        "Technical Analysis",
        "Signal History",
        "Saved Signals",
        "Favorites",
        "Notifications",
        "Settings",
        "My Account",
    ]

    page_icons = {
        "Home": "⌂",
        "Signals": "📊",
        "Markets": "🌍",
        "AI Analysis": "🤖",
        "Technical Analysis": "📈",
        "Signal History": "🕘",
        "Saved Signals": "💾",
        "Favorites": "⭐",
        "Notifications": "🔔",
        "Settings": "⚙️",
        "My Account": "👤",
    }

    if st.session_state.get("active_page") not in pages:
        st.session_state["active_page"] = "Home"

    st.markdown("""
    <style>
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg,#071426,#050B16);
        border-right: 1px solid #18365B;
    }

    [data-testid="stSidebar"] .stRadio label {
        padding: 10px 12px;
        border-radius: 9px;
        transition: 0.2s;
    }
    /* KIMM TRADER HAMBURGER MENU */
[data-testid="stSidebarCollapsedControl"] button {
    background: #0B1D35 !important;
    border: 1px solid #00CFFF !important;
    border-radius: 10px !important;
    color: #00E5FF !important;
}

[data-testid="stSidebarCollapsedControl"] button svg {
    color: #00E5FF !important;
    fill: #00E5FF !important;
}

[data-testid="stSidebarCollapsedControl"] button:hover {
    background: #12365B !important;
    box-shadow: 0 0 12px #00CFFF;
}
/* KIMM TRADER THREE-LINE MENU */
[data-testid="stSidebarCollapsedControl"] button {
    width: 48px !important;
    height: 42px !important;
    background: #0B1D35 !important;
    border: 2px solid #00CFFF !important;
    border-radius: 10px !important;
    color: #00E5FF !important;
}

[data-testid="stSidebarCollapsedControl"] button svg {
    display: none !important;
}

[data-testid="stSidebarCollapsedControl"] button::before {
    content: "☰";
    font-size: 29px;
    font-weight: 900;
    color: #00E5FF;
    line-height: 1;
}

[data-testid="stSidebarCollapsedControl"] button:hover {
    background: #12365B !important;
    box-shadow: 0 0 15px #00CFFF;
}

    [data-testid="stSidebar"] .stRadio label:hover {
        background: #14294B;
    }

    [data-testid="stSidebar"] [data-testid="stWidgetLabel"] {
        display: none;
    }

    .kimm-user-card {
        background: #101D32;
        border: 1px solid #203D60;
        border-radius: 13px;
        padding: 14px;
        margin: 15px 0;
    }

    .kimm-page-header {
        background: linear-gradient(110deg,#102747,#071426);
        border: 1px solid #1D4B78;
        border-radius: 15px;
        padding: 20px;
        margin-bottom: 22px;
    }
    </style>
    """, unsafe_allow_html=True)

    with st.sidebar:
        st.markdown(LOGO_HTML, unsafe_allow_html=True)

        st.markdown(f"""
        <div class="kimm-user-card">
            <div style="color:#60A5FA;font-size:11px;font-weight:700;">
                ACCOUNT PROFILE
            </div>
            <div style="color:white;font-size:17px;font-weight:700;margin-top:5px;">
                👤 {display_name}
            </div>
            <div style="color:#25C995;font-size:11px;margin-top:5px;">
                ● ACCOUNT ACTIVE
            </div>
        </div>
        """, unsafe_allow_html=True)

        st.markdown(
            "<p style='color:#60A5FA;font-size:11px;font-weight:800;'>"
            "MAIN NAVIGATION</p>",
            unsafe_allow_html=True
        )

        selected_page = st.radio(
            "Navigation",
            pages,
            index=pages.index(st.session_state["active_page"]),
            format_func=lambda page: f"{page_icons[page]}   {page}",
            label_visibility="collapsed",
            key="kimm_navigation",
        )

        st.session_state["active_page"] = selected_page

        st.divider()

        if st.button("🚪  LOG OUT", use_container_width=True):
            st.session_state["logged_in_user"] = None
            st.session_state["active_page"] = "Home"
            st.rerun()

        st.caption("KIMM TRADER © 2026")
        st.caption("SMART FOREX & OTC ANALYSIS")

    st.markdown(
        f"""<div class="kimm-page-header">
<div style="color:#60A5FA;font-size:11px;font-weight:800;">KIMM TRADER / TRADING TERMINAL</div>
<div style="color:white;font-size:27px;font-weight:800;margin-top:5px;">{page_icons[selected_page]} {selected_page}</div>
<div style="color:#94A3B8;font-size:12px;margin-top:5px;">Welcome back, {display_name}</div>
</div>""",
        unsafe_allow_html=True,
    )

    if selected_page == "Home":
        show_home_page(display_name)
    elif selected_page == "Signals":
        show_signals_page()
    elif selected_page == "My Account":
        st.subheader("My Account")
        st.write(f"**Username:** {current_user}")
        st.write(f"**Full name:** {display_name}")
    else:
        st.info(
            f"{selected_page} itaunganishwa na mfumo wake "
            "katika hatua inayofuata."
        )


init_db()
if st.session_state.get("logged_in_user"):
    show_main_app()
else:
    show_auth_screen()