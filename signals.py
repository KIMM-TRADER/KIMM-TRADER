from indicators import (
    get_data, ema, hma, rsi, macd, stochastic, cci, williams_r,
    awesome_oscillator, atr, bollinger, keltner_channels, adx,
    supertrend, vwap, obv, parabolic_sar
)

LABEL = {1: "BUY", -1: "SELL", 0: "NEUTRAL"}


def get_signal(pair, interval="5m", mode="BALANCED"):
    period = "1d" if interval == "1m" else "5d"
    data = get_data(pair, interval=interval, period=period)

    if data.empty or len(data) < 60:
        return {
            "pair": pair,
            "interval": interval,
            "mode": mode,
            "direction": "NO DATA",
            "percent": 0,
            "reason": "Data haitoshi au soko limefungwa",
            "votes": {},
        }

    open_p = data["Open"]
    close = data["Close"]
    high = data["High"]
    low = data["Low"]
    vol = data["Volume"] if "Volume" in data else None

    price = float(close.iloc[-1])
    votes = {}

    # 1. TREND & STRUCTURE
    fast, slow = float(ema(close, 9).iloc[-1]), float(ema(close, 21).iloc[-1])
    votes["EMA 9/21"] = 1 if fast > slow else (-1 if fast < slow else 0)

    e50 = float(ema(close, 50).iloc[-1])
    votes["EMA 50"] = 1 if price > e50 else (-1 if price < e50 else 0)

    h_series = hma(close, 20)
    votes["Hull MA"] = 1 if float(h_series.iloc[-1]) > float(h_series.iloc[-2]) else -1

    votes["Supertrend"] = int(supertrend(high, low, close).iloc[-1])

    sar_series, _ = parabolic_sar(high, low)
    votes["Parabolic SAR"] = 1 if price > float(sar_series.iloc[-1]) else -1

    adx_val, p_di, m_di = adx(high, low, close)
    adx_now = float(adx_val.iloc[-1])
    if adx_now >= 20:
        votes["ADX"] = 1 if float(p_di.iloc[-1]) > float(m_di.iloc[-1]) else -1
    else:
        votes["ADX"] = 0

    # 2. MOMENTUM & OSCILLATORS
    r = float(rsi(close, 14).iloc[-1])
    votes["RSI"] = 1 if 50 <= r <= 70 else (-1 if 30 <= r < 50 else 0)

    m_line, s_line = macd(close)
    m_now, s_now = float(m_line.iloc[-1]), float(s_line.iloc[-1])
    votes["MACD"] = 1 if m_now > s_now else (-1 if m_now < s_now else 0)

    k, d = stochastic(high, low, close)
    kk, dd = float(k.iloc[-1]), float(d.iloc[-1])
    votes["Stochastic"] = 1 if (kk > dd and kk < 80) else (-1 if (kk < dd and kk > 20) else 0)

    c_val = float(cci(high, low, close).iloc[-1])
    votes["CCI"] = 1 if 0 < c_val < 150 else (-1 if -150 < c_val < 0 else 0)

    wr_val = float(williams_r(high, low, close).iloc[-1])
    votes["Williams %R"] = 1 if -50 < wr_val < -20 else (-1 if -80 < wr_val < -50 else 0)

    ao = awesome_oscillator(high, low)
    votes["Awesome Osc"] = 1 if float(ao.iloc[-1]) > 0 else (-1 if float(ao.iloc[-1]) < 0 else 0)

    # 3. VOLATILITY & BREAKOUT
    u, md, lo = [float(x.iloc[-1]) for x in bollinger(close)]
    votes["Bollinger"] = 1 if md < price < u else (-1 if lo < price < md else 0)

    _, km, _ = [float(x.iloc[-1]) for x in keltner_channels(high, low, close)]
    votes["Keltner"] = 1 if price > km else (-1 if price < km else 0)

    highest_20 = float(high.iloc[-21:-1].max())
    lowest_20 = float(low.iloc[-21:-1].min())
    if price > highest_20:
        votes["Channel Breakout"] = 1
    elif price < lowest_20:
        votes["Channel Breakout"] = -1
    else:
        votes["Channel Breakout"] = 0

    # 4. PRICE ACTION & VOLUME
    c1 = close.iloc[-1] > open_p.iloc[-1]
    c2 = close.iloc[-2] > open_p.iloc[-2]
    c3 = close.iloc[-3] > open_p.iloc[-3]
    if c1 and c2 and c3:
        votes["Consecutive Bars"] = 1
    elif (not c1) and (not c2) and (not c3):
        votes["Consecutive Bars"] = -1
    else:
        votes["Consecutive Bars"] = 0

    if vol is not None and float(vol.sum()) > 0:
        vwap_val = float(vwap(high, low, close, vol).iloc[-1])
        votes["VWAP"] = 1 if price > vwap_val else (-1 if price < vwap_val else 0)

        obv_series = obv(close, vol)
        votes["OBV"] = 1 if float(obv_series.iloc[-1]) > float(obv_series.iloc[-5]) else -1

    # Chujio kulingana na mode
    if mode == "TREND":
        allowed = {"EMA 9/21", "EMA 50", "Hull MA", "Supertrend", "Parabolic SAR", "ADX", "MACD", "VWAP"}
        votes = {k_name: v for k_name, v in votes.items() if k_name in allowed}
    elif mode == "BREAKOUT":
        allowed = {"Bollinger", "Keltner", "Channel Breakout", "Consecutive Bars", "ADX", "OBV"}
        votes = {k_name: v for k_name, v in votes.items() if k_name in allowed}

    total = len(votes)
    buys = sum(1 for v in votes.values() if v == 1)
    sells = sum(1 for v in votes.values() if v == -1)

    min_votes = max(2, round(total * 0.60))
    if buys >= min_votes and buys > sells:
        direction = "BUY"
    elif sells >= min_votes and sells > buys:
        direction = "SELL"
    else:
        direction = "SIDEWAYS"

    percent = round(max(buys, sells) / total * 100) if total > 0 else 0
    atr_val = float(atr(high, low, close, 14).iloc[-1])

    if direction == "BUY":
        sl = round(price - (1.5 * atr_val), 5)
        tp = round(price + (3.0 * atr_val), 5)
    elif direction == "SELL":
        sl = round(price + (1.5 * atr_val), 5)
        tp = round(price - (3.0 * atr_val), 5)
    else:
        sl, tp = None, None

    regime = "STRONG TREND" if adx_now >= 25 else ("MODERATE TREND" if adx_now >= 20 else "RANGE / CHOP")
    reason = f"[{regime}] {buys}/{total} BUY, {sells}/{total} SELL"

    return {
        "pair": pair,
        "interval": interval,
        "mode": mode,
        "regime": regime,
        "price": round(price, 5),
        "direction": direction,
        "percent": percent,
        "stop_loss": sl,
        "take_profit": tp,
        "reason": reason,
        "votes": {name: LABEL[v] for name, v in votes.items()},
        "rsi": round(r, 1),
        "adx": round(adx_now, 1),
    }