import pandas as pd
from ta.trend import EMAIndicator, MACD
from ta.momentum import RSIIndicator
from ta.trend import ADXIndicator

def add_indicators(df):
    # 类型转换
    df["close"] = df["close"].astype(float)
    df["high"] = df["high"].astype(float)
    df["low"] = df["low"].astype(float)

    # EMA
    ema20 = EMAIndicator(close=df["close"], window=20)
    ema60 = EMAIndicator(close=df["close"], window=60)
    df["ema20"] = ema20.ema_indicator()
    df["ema60"] = ema60.ema_indicator()

    # RSI
    rsi = RSIIndicator(close=df["close"], window=14)
    df["rsi"] = rsi.rsi()

    # MACD
    macd = MACD(df["close"])
    df["macd"] = macd.macd()
    df["macd_signal"] = macd.macd_signal()

    # ATR（手动计算，避免库版本问题）
    df["tr"] = pd.concat([
        df["high"] - df["low"],
        (df["high"] - df["close"].shift(1)).abs(),
        (df["low"] - df["close"].shift(1)).abs()
    ], axis=1).max(axis=1)
    df["atr"] = df["tr"].rolling(window=14).mean()
    df.drop("tr", axis=1, inplace=True)

    # ADX（趋势强度）
    adx = ADXIndicator(high=df["high"], low=df["low"], close=df["close"], window=14)
    df["adx"] = adx.adx()

    return df