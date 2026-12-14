import numpy as np
import pandas as pd
import yfinance as yf


def get_data(pair, interval="5m", period="5d"):
    df = yf.download(pair, interval=interval, period=period, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna()


# --- MOVING AVERAGES ---
def ema(series, length):
    return series.ewm(span=length, adjust=False).mean()


def wma(series, length):
    weights = np.arange(1, length + 1)
    return series.rolling(length).apply(lambda x: np.dot(x, weights) / weights.sum(), raw=True)


def hma(series, length=20):
    half_len = int(length / 2)
    sqrt_len = int(np.sqrt(length))
    return wma(2 * wma(series, half_len) - wma(series, length), sqrt_len)


# --- OSCILLATORS ---
def rsi(series, length=14):
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / length, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / length, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))


def macd(series, fast=12, slow=26, signal=9):
    macd_line = ema(series, fast) - ema(series, slow)
    signal_line = ema(macd_line, signal)
    return macd_line, signal_line


def stochastic(high, low, close, k_len=14, d_len=3):
    lowest_low = low.rolling(k_len).min()
    highest_high = high.rolling(k_len).max()
    k = 100 * (close - lowest_low) / (highest_high - lowest_low).replace(0, np.nan)
    d = k.rolling(d_len).mean()
    return k, d


def cci(high, low, close, length=20):
    tp = (high + low + close) / 3
    sma_tp = tp.rolling(length).mean()
    mad = tp.rolling(length).apply(lambda x: np.mean(np.abs(x - np.mean(x))), raw=True)
    return (tp - sma_tp) / (0.015 * mad.replace(0, np.nan))


def williams_r(high, low, close, length=14):
    hh = high.rolling(length).max()
    ll = low.rolling(length).min()
    return -100 * (hh - close) / (hh - ll).replace(0, np.nan)


def awesome_oscillator(high, low):
    mp = (high + low) / 2
    return mp.rolling(5).mean() - mp.rolling(34).mean()


# --- VOLATILITY & BANDS ---
def atr(high, low, close, length=14):
    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / length, adjust=False).mean()


def bollinger(series, length=20, std_dev=2):
    mid = series.rolling(length).mean()
    std = series.rolling(length).std()
    return mid + std_dev * std, mid, mid - std_dev * std


def keltner_channels(high, low, close, length=20, mult=1.5):
    mid = ema(close, length)
    rng = atr(high, low, close, length)
    return mid + mult * rng, mid, mid - mult * rng


# --- TREND & VOLUME ---
def adx(high, low, close, length=14):
    up = high.diff()
    down = -low.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr_s = atr(high, low, close, length)
    plus_di = 100 * pd.Series(plus_dm, index=close.index).ewm(alpha=1 / length, adjust=False).mean() / tr_s
    minus_di = 100 * pd.Series(minus_dm, index=close.index).ewm(alpha=1 / length, adjust=False).mean() / tr_s
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return dx.ewm(alpha=1 / length, adjust=False).mean(), plus_di, minus_di


def supertrend(high, low, close, length=10, mult=3.0):
    hl2 = (high + low) / 2
    atr_val = atr(high, low, close, length)
    upper = hl2 + mult * atr_val
    lower = hl2 - mult * atr_val
    direction = pd.Series(1, index=close.index)

    for i in range(1, len(close)):
        if close.iloc[i] > upper.iloc[i - 1]:
            direction.iloc[i] = 1
        elif close.iloc[i] < lower.iloc[i - 1]:
            direction.iloc[i] = -1
        else:
            direction.iloc[i] = direction.iloc[i - 1]
            if direction.iloc[i] == 1 and lower.iloc[i] < lower.iloc[i - 1]:
                lower.iloc[i] = lower.iloc[i - 1]
            if direction.iloc[i] == -1 and upper.iloc[i] > upper.iloc[i - 1]:
                upper.iloc[i] = upper.iloc[i - 1]
    return direction


def parabolic_sar(high, low, af_start=0.02, af_step=0.02, af_max=0.2):
    sar = high.copy().astype(float)
    trend = 1  # 1 = uptrend, -1 = downtrend
    af = af_start
    ep = low.iloc[0] if len(low) > 0 else 0.0
    sar.iloc[0] = low.iloc[0]

    for i in range(1, len(high)):
        prev_sar = sar.iloc[i - 1]
        if trend == 1:
            curr_sar = prev_sar + af * (ep - prev_sar)
            curr_sar = min(curr_sar, low.iloc[i - 1], low.iloc[i - 2] if i >= 2 else low.iloc[i - 1])
            if low.iloc[i] < curr_sar:
                trend = -1
                curr_sar = ep
                ep = low.iloc[i]
                af = af_start
            else:
                if high.iloc[i] > ep:
                    ep = high.iloc[i]
                    af = min(af + af_step, af_max)
        else:
            curr_sar = prev_sar + af * (ep - prev_sar)
            curr_sar = max(curr_sar, high.iloc[i - 1], high.iloc[i - 2] if i >= 2 else high.iloc[i - 1])
            if high.iloc[i] > curr_sar:
                trend = 1
                curr_sar = ep
                ep = high.iloc[i]
                af = af_start
            else:
                if low.iloc[i] < ep:
                    ep = low.iloc[i]
                    af = min(af + af_step, af_max)
        sar.iloc[i] = curr_sar

    return sar, trend


def vwap(high, low, close, volume):
    tp = (high + low + close) / 3
    return (tp * volume).cumsum() / volume.cumsum().replace(0, np.nan)


def obv(close, volume):
    return (np.sign(close.diff()).fillna(0) * volume).cumsum()