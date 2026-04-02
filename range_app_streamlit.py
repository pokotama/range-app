import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import json
from datetime import date

# =========================
# RSI
# =========================
def calc_rsi(series, period=14):
    delta = series.diff()
    gain = delta.where(delta > 0, 0)
    loss = -delta.where(delta < 0, 0)
    avg_gain = gain.rolling(period).mean()
    avg_loss = loss.rolling(period).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))

# =========================
# ATR
# =========================
def calc_atr(df, period=14):
    high = df["High"]
    low = df["Low"]
    close = df["Close"]

    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
        high = high.iloc[:, 0]
        low = low.iloc[:, 0]

    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()

    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    return tr.rolling(period).mean()

# =========================
# パラメータ保存
# =========================
def load_params():
    try:
        with open("params.json", "r") as f:
            return json.load(f)
    except:
        return {
            "buy_pos": 0.25,
            "sell_pos": 0.75,
            "buy_rsi": 35,
            "sell_rsi": 65,
            "atr_mult": 2.0,
            "slope": 0.15
        }

def save_params(p):
    with open("params.json", "w") as f:
        json.dump(p, f)

params = load_params()

# =========================
# バックテスト
# =========================
def backtest(data, p, money):
    close = data["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    close = close.dropna()

    rsi = calc_rsi(close)
    atr = calc_atr(data)

    cash = money
    stock = 0
    position = 0
    equity_curve = []

    for i in range(30, len(close)):
        close_30 = close[i-30:i]
        upper = close_30.max()
        lower = close_30.min()

        x = np.arange(len(close_30))
        slope = float(np.polyfit(x, close_30.values, 1)[0])

        is_range = (
            (upper - lower) < atr.iloc[i] * p["atr_mult"]
            and abs(slope) < p["slope"]
        )

        price = close.iloc[i]
        pos = (price - lower) / (upper - lower) if (upper - lower) != 0 else 0.5
        r = rsi.iloc[i]

        if is_range:
            if position == 0 and pos < p["buy_pos"] and r < p["buy_rsi"]:
                stock = cash / price
                cash = 0
                position = 1

            elif position == 1 and pos > p["sell_pos"] and r > p["sell_rsi"]:
                cash = stock * price
                stock = 0
                position = 0

        equity = cash if position == 0 else stock * price
        equity_curve.append(equity)

    final = cash if position == 0 else stock * close.iloc[-1]
    return final - money, equity_curve

# =========================
# 最適化
# =========================
def optimize(data, money):
    best_profit = -999999
    best = None

    patterns = []
    for atr_mult in [1.5, 2.0, 2.5, 3.0]:
        for buy_pos in [0.2, 0.25, 0.3]:
            for sell_pos in [0.7, 0.75, 0.8]:
                for buy_rsi in [30, 35, 40]:
                    for sell_rsi in [60, 65, 70]:
                        patterns.append((atr_mult, buy_pos, sell_pos, buy_rsi, sell_rsi))

    progress = st.progress(0)
    status = st.empty()
    total = len(patterns)

    for i, (atr_mult, buy_pos, sell_pos, buy_rsi, sell_rsi) in enumerate(patterns):
        status.text(f"最適化計算中... {i+1}/{total}")

        p = {
            "buy_pos": buy_pos,
            "sell_pos": sell_pos,
            "buy_rsi": buy_rsi,
            "sell_rsi": sell_rsi,
            "atr_mult": atr_mult,
            "slope": 0.15
        }

        profit, _ = backtest(data, p, money)

        if profit > best_profit:
            best_profit = profit
            best = p

        progress.progress((i+1)/total)

    status.text("最適化完了！")
    return best_profit, best

# =========================
# UI
# =========================
st.sidebar.title("メニュー")
page = st.sidebar.radio("選択", ["銘柄チェック", "バックテスト"])

def parameter_ui():
    if "params" not in st.session_state:
        st.session_state.params = load_params()

    current = st.session_state.params

    st.sidebar.write("### パラメータ")

    p = {}
    p["buy_pos"]  = st.sidebar.number_input("買いpos",  0.0, 1.0,   float(current["buy_pos"]),  step=0.01)
    p["sell_pos"] = st.sidebar.number_input("売りpos",  0.0, 1.0,   float(current["sell_pos"]), step=0.01)
    p["buy_rsi"]  = st.sidebar.number_input("買いRSI",  0.0, 100.0, float(current["buy_rsi"]),  step=1.0)
    p["sell_rsi"] = st.sidebar.number_input("売りRSI",  0.0, 100.0, float(current["sell_rsi"]), step=1.0)
    p["atr_mult"] = st.sidebar.number_input("ATR倍率",  0.5, 5.0,   float(current["atr_mult"]), step=0.1)
    p["slope"]    = st.sidebar.number_input("傾き",     0.0, 1.0,   float(current["slope"]),    step=0.01)

    if st.sidebar.button("パラメータ保存"):
        save_params(p)
        st.session_state.params = p
        st.sidebar.success("保存しました")
        st.rerun()

    return p

# =========================
# 銘柄チェック
# =========================
if page == "銘柄チェック":
    st.title("銘柄チェック")
    p = parameter_ui()

    df = pd.read_csv("stocks.csv", encoding="utf-8-sig")
    options = df.apply(lambda x: f"{x['name']} ({x['code']})", axis=1).tolist()
    selected = st.multiselect("銘柄選択", options)

    if st.button("スキャン実行"):
        results = []
        progress = st.progress(0)
        status = st.empty()
        total = len(selected)

        for i, stock_name in enumerate(selected):
            status.text(f"処理中: {stock_name} ({i+1}/{total})")

            code = stock_name.split("(")[-1].replace(")", "")
            name = stock_name.split("(")[0].strip()

            data = yf.download(code, period="6mo", progress=False)
            if data.empty:
                continue

            close = data["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]

            close = close.dropna()
            rsi = calc_rsi(close)
            atr = calc_atr(data)

            close_30 = close[-30:]
            upper = close_30.max()
            lower = close_30.min()

            x = np.arange(len(close_30))
            slope = float(np.polyfit(x, close_30.values, 1)[0])

            is_range = (
                (upper - lower) < atr.iloc[-1] * p["atr_mult"]
                and abs(slope) < p["slope"]
            )

            price = close.iloc[-1]
            pos = (price - lower) / (upper - lower) if (upper - lower) != 0 else 0.5
            r = rsi.iloc[-1]

            status_text = "レンジ外"
            if is_range:
                if pos < p["buy_pos"] and r < p["buy_rsi"]:
                    status_text = "買い候補"
                elif pos > p["sell_pos"] and r > p["sell_rsi"]:
                    status_text = "売り候補"
                else:
                    status_text = "レンジ内"

            results.append([name, code, round(price,1), round(pos,2), round(r,1), status_text])
            progress.progress((i+1)/total)

        status.text("完了！")
        st.dataframe(pd.DataFrame(results, columns=["銘柄","コード","価格","pos","RSI","判定"]))

# =========================
# バックテスト
# =========================
elif page == "バックテスト":
    st.title("バックテスト")
    p = parameter_ui()

    df = pd.read_csv("stocks.csv", encoding="utf-8-sig")
    options = df.apply(lambda x: f"{x['name']} ({x['code']})", axis=1).tolist()
    selected = st.multiselect("銘柄選択", options)

    money = st.number_input("投資金額", 10000, 1000000, 100000)
    start = st.date_input("開始日", date(2020,1,1))
    end = st.date_input("終了日", date(2025,1,1))

    if st.button("最適化"):
        results_opt = []
        progress = st.progress(0)
        status = st.empty()
        total = len(selected)

        for i, stock_name in enumerate(selected):
            status.text(f"最適化中: {stock_name} ({i+1}/{total})")

            code = stock_name.split("(")[-1].replace(")", "")
            name = stock_name.split("(")[0].strip()

            data = yf.download(code, start=start, end=end, progress=False)
            if data.empty:
                continue

            best_profit, best = optimize(data, money)
            results_opt.append((name, code, best_profit, best))
            progress.progress((i+1)/total)

        st.session_state["opt_results"] = results_opt
        st.rerun()

    if "opt_results" in st.session_state:
        for name, code, best_profit, best in st.session_state["opt_results"]:
            st.write(f"### {name}")
            st.write("最適パラメータ")
            st.write(best)
            st.write(f"利益: {int(best_profit)} 円")

            if st.button(f"{name}_このパラメータを採用", key=f"save_{code}"):
                save_params(best)
                st.session_state.params = best
                st.rerun()

    if st.button("通常バックテスト"):
        progress = st.progress(0)
        status = st.empty()
        total = len(selected)

        for i, stock_name in enumerate(selected):
            status.text(f"バックテスト中: {stock_name} ({i+1}/{total})")

            code = stock_name.split("(")[-1].replace(")", "")
            name = stock_name.split("(")[0].strip()

            data = yf.download(code, start=start, end=end, progress=False)
            if data.empty:
                continue

            profit, curve = backtest(data, p, money)

            st.write(f"### {name}")
            st.write(f"利益: {int(profit)} 円")
            st.line_chart(curve)

            progress.progress((i+1)/total)

        status.text("完了！")
