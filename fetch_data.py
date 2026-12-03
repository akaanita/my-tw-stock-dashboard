python
import json
import datetime
import numpy as np
import pandas as pd
import yfinance as yf

STOCKS = {
    "2330.TW": "台積電 (2330)",
    "2454.TW": "聯發科 (2454)",
    "006208.TW": "富邦台50 (006208)",
    "0053.TW": "元大科技市值 (0053)",
    "00981A.TW": "主動統一台股增長 (00981A)",
    "00918.TW": "大華優利高填息30 (00918)"
}

MACROS = {
    "^SOX": "費城半導體",
    "TSM": "台積電 ADR",
    "^IXIC": "那斯達克",
    "^TNX": "美10年債殖利率",
    "TWD=X": "美元／台幣"
}

def calc_rsi(series, period=14):
    delta = series.diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=period).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=period).mean()
    rs = gain / loss.replace(0, np.nan)
    return 100 - (100 / (1 + rs))

def calc_kd(df, period=9):
    low_min = df['Low'].rolling(window=period).min()
    high_max = df['High'].rolling(window=period).max()
    rsv = (df['Close'] - low_min) / (high_max - low_min).replace(0, np.nan) * 100
    k = rsv.ewm(com=2, adjust=False).mean()
    d = k.ewm(com=2, adjust=False).mean()
    return k, d

def calc_macd(series):
    exp12 = series.ewm(span=12, adjust=False).mean()
    exp26 = series.ewm(span=26, adjust=False).mean()
    dif = exp12 - exp26
    dea = dif.ewm(span=9, adjust=False).mean()
    hist = (dif - dea) * 2
    return hist

def main():
    tz_tw = datetime.timezone(datetime.timedelta(hours=8))
    now_str = datetime.datetime.now(tz_tw).strftime("%Y-%m-%d %H:%M")
    
    # 抓取總經指標
    macro_data = {}
    for sym, name in MACROS.items():
        try:
            df = yf.Ticker(sym).history(period="3mo")
            if len(df) >= 2:
                close = float(df['Close'].iloc[-1])
                prev = float(df['Close'].iloc[-2])
                chg = (close - prev) / prev * 100
                macro_data[sym] = {
                    "name": name,
                    "price": round(close, 2),
                    "chg_1d": round(chg, 2)
                }
        except Exception as e:
            print(f"Macro error {sym}: {e}")

    # 抓取台股標的並計算指標
    stocks_data = []
    for sym, name in STOCKS.items():
        try:
            df = yf.Ticker(sym).history(period="6mo")
            if df.empty or len(df) < 20:
                continue
            close = df['Close']
            curr_price = float(close.iloc[-1])
            prev_price = float(close.iloc[-2])
            chg_1d = (curr_price - prev_price) / prev_price * 100
            chg_5d = (curr_price - float(close.iloc[-6])) / float(close.iloc[-6]) * 100 if len(close) >= 6 else 0.0
            
            ma5 = float(close.rolling(5).mean().iloc[-1])
            ma20 = float(close.rolling(20).mean().iloc[-1])
            ma60 = float(close.rolling(60).mean().iloc[-1]) if len(close) >= 60 else ma20
            
            rsi = float(calc_rsi(close).iloc[-1])
            k_series, d_series = calc_kd(df)
            k_val, d_val = float(k_series.iloc[-1]), float(d_series.iloc[-1])
            macd_hist = float(calc_macd(close).iloc[-1])
            
            # 20日年化波動率
            returns = close.pct_change().dropna().tail(20)
            vol_20d = float(returns.std() * np.sqrt(252) * 100)
            
            # 簡易 0-100 綜合評分邏輯
            score = 50
            if curr_price > ma5: score += 8
            if curr_price > ma20: score += 12
            if curr_price > ma60: score += 10
            if macd_hist > 0: score += 10
            if 45 <= rsi <= 70: score += 5
            if vol_20d > 50: score -= 8
            score = max(10, min(98, int(round(score))))
            
            # 狀態與操作定調
            if curr_price > ma60 and curr_price > ma20:
                status = "多頭排列・站穩季線"
                advice = "趨勢偏多，守穩月線可順勢操作，避免過度追高。"
            elif curr_price > ma20:
                status = "站上月線・受制季線"
                advice = f"守穩月線 ({round(ma20, 2)}) 可小倉位試單，季線 ({round(ma60, 2)}) 前不追高。"
            else:
                status = "月線下整理・弱勢築底"
                advice = f"仍在月線 ({round(ma20, 2)}) 之下，建議先觀望，等待帶量站回月線。"

            tag = "高優先" if score >= 75 else ("中優先" if score >= 60 else "觀望控管")

            # 近 40 日走勢序列供畫圖
            recent = df.tail(40)
            dates = [d.strftime("%m-%d") for d in recent.index]
            prices = [round(float(p), 2) for p in recent['Close']]

            stocks_data.append({
                "symbol": sym.replace(".TW", ""),
                "name": name,
                "price": round(curr_price, 2),
                "chg_1d": round(chg_1d, 2),
                "chg_5d": round(chg_5d, 2),
                "ma5": round(ma5, 2),
                "ma20": round(ma20, 2),
                "ma60": round(ma60, 2),
                "rsi": round(rsi, 1),
                "k": round(k_val, 1),
                "d": round(d_val, 1),
                "macd": round(macd_hist, 2),
                "vol": round(vol_20d, 1),
                "score": score,
                "tag": tag,
                "status": status,
                "advice": advice,
                "latest_date": df.index[-1].strftime("%Y-%m-%d"),
                "history_dates": dates,
                "history_prices": prices
            })
        except Exception as e:
            print(f"Stock error {sym}: {e}")

    output = {
        "updated_at": now_str,
        "macros": macro_data,
        "stocks": stocks_data
    }

    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print("Successfully updated data.json")

if __name__ == "__main__":
    main()
