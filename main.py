import requests
import pandas as pd
import time
import os
from indicators import add_indicators

# ==================== 配置 ====================
SYMBOL = "ETH-USDT"
TIMEFRAME = "15m"          # 改为15分钟，大幅降低假信号
LIMIT = 100

PUSHPLUS_TOKEN = "1b7645d9ba604bfbaa9d8b06e25ad029"
PUSHPLUS_URL = "http://www.pushplus.plus/send"
SIGNAL_FILE = "last_signal.txt"
RETRY_INTERVAL = 10

# ATR 止损止盈倍数
ATR_STOP_MULT = 2.0
ATR_TP1_MULT = 3.0
ATR_TP2_MULT = 5.0

# ADX 阈值（ADX < 该值则视为无趋势，不产生信号）
ADX_THRESHOLD = 20
# ================================================


def fetch_okx_data():
    url = f"https://www.okx.com/api/v5/market/candles?instId={SYMBOL}&bar={TIMEFRAME}&limit={LIMIT}"
    try:
        resp = requests.get(url, timeout=10, headers={"User-Agent": "Mozilla/5.0"})
        data = resp.json()
        if data["code"] != "0":
            print(f"API错误: {data['msg']}")
            return None
        return data["data"]
    except Exception as e:
        print(f"获取数据失败: {e}")
        return None


def process_data(raw):
    df = pd.DataFrame(raw)
    df = df.iloc[:, :6]
    df.columns = ["time", "open", "high", "low", "close", "volume"]
    df = df[::-1]
    for col in ["open", "high", "low", "close", "volume"]:
        df[col] = df[col].astype(float)
    return df


def calculate_signal(df, last):
    adx = last["adx"]
    # 趋势太弱（ADX < 阈值），直接返回 WAIT，不评分
    if pd.isna(adx) or adx < ADX_THRESHOLD:
        return {
            "signal": "WAIT",
            "long_score": 0,
            "short_score": 0,
            "volume_signal": "正常",
            "support": df["low"].min(),
            "resistance": df["high"].max(),
            "price": float(last["close"]),
            "adx": adx
        }

    long_score = 0
    short_score = 0
    support = df["low"].tail(20).min()
    resistance = df["high"].tail(20).max()
    price = float(last["close"])
    vol_avg = df["volume"].tail(20).mean()
    cur_vol = float(last["volume"])
    vol_signal = "放量" if cur_vol > vol_avg * 1.5 else "正常"

    # 1. EMA 趋势
    if last["ema20"] > last["ema60"]:
        long_score += 30
    else:
        short_score += 30

    # 2. RSI
    if last["rsi"] > 60:
        long_score += 20
    elif last["rsi"] < 40:
        short_score += 20

    # 3. MACD
    if last["macd"] > last["macd_signal"]:
        long_score += 20
    else:
        short_score += 20

    # 4. 成交量
    if vol_signal == "放量":
        long_score += 15
        short_score += 15

    # 5. 突破支撑/阻力
    if price > resistance:
        long_score += 15
    if price < support:
        short_score += 15

    # 6. K线方向确认（增强信号可靠性）
    if last["close"] > last["open"]:
        long_score += 10
    elif last["close"] < last["open"]:
        short_score += 10

    # 7. ADX 强度加分（趋势越强越可信）
    if adx >= 30:
        long_score += 10
        short_score += 10

    # 确定信号等级
    if long_score >= 80:
        signal = "STRONG LONG"
    elif long_score >= 60:
        signal = "LONG"
    elif short_score >= 80:
        signal = "STRONG SHORT"
    elif short_score >= 60:
        signal = "SHORT"
    else:
        signal = "WAIT"

    return {
        "signal": signal,
        "long_score": long_score,
        "short_score": short_score,
        "volume_signal": vol_signal,
        "support": support,
        "resistance": resistance,
        "price": price,
        "adx": adx
    }


def calc_trade_levels(signal, price, atr):
    if signal == "WAIT":
        return None, None, None, None
    if "LONG" in signal:
        stop_loss = price - ATR_STOP_MULT * atr
        tp1 = price + ATR_TP1_MULT * atr
        tp2 = price + ATR_TP2_MULT * atr
    else:
        stop_loss = price + ATR_STOP_MULT * atr
        tp1 = price - ATR_TP1_MULT * atr
        tp2 = price - ATR_TP2_MULT * atr
    return stop_loss, tp1, tp2, atr


def should_notify(last_signal, current_signal):
    last = last_signal.strip().upper() if last_signal else ""
    curr = current_signal.strip().upper()

    # 首次运行
    if not last:
        if curr in ["STRONG LONG", "STRONG SHORT"]:
            return True, f"ETH {curr} 强信号", "🔥 首次检测到强信号！"
        return False, "", ""

    # 信号未变
    if last == curr:
        return False, "", ""

    # 增强
    if curr in ["STRONG LONG", "STRONG SHORT"] and last in ["LONG", "SHORT"]:
        if curr.replace("STRONG ", "") == last:
            return True, f"ETH {curr} 增强", "📈 信号增强，趋势加速"

    # 新增强信号（从 WAIT 或其他变来）
    if curr in ["STRONG LONG", "STRONG SHORT"] and last not in ["STRONG LONG", "STRONG SHORT"]:
        return True, f"ETH {curr} 强信号", "🔥 强信号出现"

    # 强信号减弱
    if last in ["STRONG LONG", "STRONG SHORT"] and curr in ["LONG", "SHORT"]:
        if last.replace("STRONG ", "") == curr:
            return True, f"ETH {curr} 减弱", "⚠️ 强信号减弱，注意风险"

    # 强信号消失（变 WAIT）
    if last in ["STRONG LONG", "STRONG SHORT"] and curr == "WAIT":
        return True, "ETH 信号消失", "⚠️ 强信号消失，建议观望"

    # 反转（多转空或空转多）
    if ("LONG" in last and "SHORT" in curr) or ("SHORT" in last and "LONG" in curr):
        return True, "ETH 趋势反转", "🔄 趋势可能反转"

    return False, "", ""


def main():
    print(f"\n{'='*50}")
    print(f"ETH监控 - {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"K线周期: {TIMEFRAME} | ADX阈值: {ADX_THRESHOLD}")
    print(f"{'='*50}")

    # 获取数据
    print("📡 获取数据...")
    raw = None
    retry = 0
    while raw is None:
        raw = fetch_okx_data()
        if raw is None:
            retry += 1
            print(f"❌ 第{retry}次失败，{RETRY_INTERVAL}秒后重试...")
            time.sleep(RETRY_INTERVAL)
    if retry > 0:
        print(f"✅ 重试{retry}次后成功")

    df = process_data(raw)
    df = add_indicators(df)
    last = df.iloc[-1]

    info = calculate_signal(df, last)
    atr = float(last["atr"])
    stop_loss, tp1, tp2, _ = calc_trade_levels(info['signal'], info['price'], atr)

    # 控制台输出
    print(f"\n💰 价格: ${info['price']:.2f}")
    print(f"📊 信号: {info['signal']}")
    print(f"做多: {info['long_score']}/100 | 做空: {info['short_score']}/100")
    print(f"成交量: {info['volume_signal']} | ADX: {info['adx']:.2f}")
    print(f"支撑: ${info['support']:.2f} | 阻力: ${info['resistance']:.2f}")
    if info['signal'] != "WAIT":
        print(f"止损: ${stop_loss:.2f} | 止盈1: ${tp1:.2f} | 止盈2: ${tp2:.2f}")

    # 读取上次信号
    last_signal = ""
    if os.path.exists(SIGNAL_FILE):
        with open(SIGNAL_FILE, "r") as f:
            last_signal = f.read().strip()
    print(f"\n📝 上次: {last_signal} → 本次: {info['signal']}")

    # 推送判断
    do_push, title, extra = should_notify(last_signal, info['signal'])
    if do_push:
        msg = f"{extra}\n"
        msg += f"信号: {last_signal} → {info['signal']}\n"
        msg += f"价格: ${info['price']:.2f}\n"
        msg += f"做多: {info['long_score']} | 做空: {info['short_score']}\n"
        msg += f"ADX: {info['adx']:.2f} | ATR: {atr:.2f}\n"
        if info['signal'] != "WAIT":
            msg += f"止损: ${stop_loss:.2f}\n"
            msg += f"止盈1: ${tp1:.2f}\n"
            msg += f"止盈2: ${tp2:.2f}\n"
        else:
            msg += "建议暂时观望\n"
        msg += f"时间: {time.strftime('%Y-%m-%d %H:%M:%S')}"

        try:
            res = requests.post(PUSHPLUS_URL, json={
                "token": PUSHPLUS_TOKEN,
                "title": title,
                "content": msg
            })
            if res.json().get("code") == 200:
                print("✅ 推送成功")
            else:
                print("⚠️ 推送失败:", res.text)
        except Exception as e:
            print(f"推送异常: {e}")

    # 保存信号
    with open(SIGNAL_FILE, "w") as f:
        f.write(info['signal'])

    print(f"{'='*50}\n")


if __name__ == "__main__":
    main()