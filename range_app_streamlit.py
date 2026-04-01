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
# パラメータ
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
            "range_width": 0.08,
            "slope": 0.15,
            "vol": 0.012
        }

def save_params(p):
    with open("params.json", "w") as f:
        json.dump(p, f)

params = load_params()

# =========================
# サイドバー
# =========================
st.sidebar.title("メニュー")
page = st.sidebar.radio("選択", ["銘柄チェック", "バックテスト"])

def parameter_ui():
    st.sidebar.write("### パラメータ")

    p = {}
    p["buy_pos"] = st.sidebar.number_input("買いpos", 0.0, 1.0, float(params["buy_pos"]))
    p["sell_pos"] = st.sidebar.number_input("売りpos", 0.0, 1.0, float(params["sell_pos"]))
    p["buy_rsi"] = st.sidebar.number_input("買いRSI", 0.0, 100.0, float(params["buy_rsi"]))
    p["sell_rsi"] = st.sidebar.number_input("売りRSI", 0.0, 100.0, float(params["sell_rsi"]))
    p["range_width"] = st.sidebar.number_input("レンジ幅", 0.0, 1.0, float(params["range_width"]))
    p["slope"] = st.sidebar.number_input("傾き", 0.0, 1.0, float(params["slope"]))
    p["vol"] = st.sidebar.number_input("ボラ", 0.0, 1.0, float(params["vol"]))

    if st.sidebar.button("パラメータ保存"):
        save_params(p)
        st.sidebar.success("保存しました")

    return p

# =========================
# 銘柄チェック
# =========================
if page == "銘柄チェック":
    st.title("銘柄チェック")
    p = parameter_ui()

    df = pd.read_csv("stocks.csv", encoding="utf-8-sig")
    options = df.apply(lambda x: f"{x['name']} ({x['code']})", axis=1).tolist()

    selected_stocks = st.multiselect("銘柄選択（複数可）", options)

    if st.button("スキャン実行"):

        results = []

        for stock_name in selected_stocks:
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

            close_30 = close[-30:]

            upper = float(np.percentile(close_30.values.flatten(), 90))
            lower = float(np.percentile(close_30.values.flatten(), 10))

            range_width = float((upper - lower) / lower)

            x = np.arange(len(close_30))
            slope = float(np.polyfit(x, close_30.values.flatten(), 1)[0])

            vol = float(close_30.pct_change().std())

            is_range = (
                (range_width < p["range_width"])
                and (abs(slope) < p["slope"])
                and (vol < p["vol"])
            )

            price = float(close.iloc[-1])
            pos = float((price - lower) / (upper - lower))
            r = float(rsi.iloc[-1])

            if is_range:
                if pos < p["buy_pos"] and r < p["buy_rsi"]:
                    status = "買い候補"
                elif pos > p["sell_pos"] and r > p["sell_rsi"]:
                    status = "売り候補"
                else:
                    status = "レンジ内"
            else:
                status = "レンジ外"

            results.append([name, code, round(price,1), round(pos,2), round(r,1), status])

        result_df = pd.DataFrame(results, columns=["銘柄名", "コード", "価格", "pos", "RSI", "判定"])
        st.dataframe(result_df)
# =========================
# バックテスト
# =========================
elif page == "バックテスト":
    st.title("バックテスト")
    p = parameter_ui()

    df = pd.read_csv("stocks.csv", encoding="utf-8-sig")
    options = df.apply(lambda x: f"{x['name']} ({x['code']})", axis=1).tolist()

    selected_stocks = st.multiselect("銘柄選択（複数可）", options)

    money = st.number_input("投資金額", 10000, 1000000, 100000)
    start_date = st.date_input("開始日", date(2020,1,1))
    end_date = st.date_input("終了日", date(2025,1,1))

    if st.button("バックテスト実行"):

        results = []

        for stock_name in selected_stocks:

            code = stock_name.split("(")[-1].replace(")", "")
            name = stock_name.split("(")[0].strip()

            data = yf.download(code, start=start_date, end=end_date, progress=False)
            if data.empty:
                continue

            close = data["Close"]
            if isinstance(close, pd.DataFrame):
                close = close.iloc[:, 0]
            close = close.dropna()

            rsi = calc_rsi(close)

            cash = money
            stock = 0
            position = 0
            trades = 0
            wins = 0
            profits = []
            equity = []
            buy_price = 0

            for i in range(30, len(close)):
                close_30 = close[i-30:i]

                upper = float(np.percentile(close_30.values.flatten(), 90))
                lower = float(np.percentile(close_30.values.flatten(), 10))

                range_width = float((upper - lower) / lower)

                x = np.arange(len(close_30))
                slope = float(np.polyfit(x, close_30.values.flatten(), 1)[0])

                vol = float(close_30.pct_change().std())

                is_range = (
                    (range_width < p["range_width"])
                    and (abs(slope) < p["slope"])
                    and (vol < p["vol"])
                )

                if not is_range:
                    equity.append(cash if position==0 else stock*close.iloc[i])
                    continue

                price = float(close.iloc[i])
                pos = float((price - lower) / (upper - lower))
                r = float(rsi.iloc[i])

                if position == 0 and pos < p["buy_pos"] and r < p["buy_rsi"]:
                    stock = cash / price
                    buy_price = price
                    cash = 0
                    position = 1

                elif position == 1 and pos > p["sell_pos"] and r > p["sell_rsi"]:
                    cash = stock * price
                    profit = price - buy_price
                    profits.append(profit)
                    if profit > 0:
                        wins += 1
                    stock = 0
                    position = 0
                    trades += 1

                equity.append(cash if position==0 else stock*price)

            if position == 1:
                cash = stock * close.iloc[-1]

            final = cash
            profit_total = final - money
            win_rate = (wins / trades * 100) if trades > 0 else 0

            gains = [x for x in profits if x > 0]
            losses = [x for x in profits if x < 0]
            pf = abs(sum(gains) / sum(losses)) if losses else 0

            peak = equity[0] if equity else 0
            max_dd = 0
            for v in equity:
                if v > peak:
                    peak = v
                dd = (peak - v) / peak if peak != 0 else 0
                if dd > max_dd:
                    max_dd = dd

            results.append([
                name,
                int(final),
                int(profit_total),
                trades,
                round(win_rate,1),
                round(pf,2),
                round(max_dd*100,1)
            ])

        result_df = pd.DataFrame(
            results,
            columns=["銘柄", "最終資産", "利益", "取引回数", "勝率%", "PF", "最大DD%"]
        )

        result_df = result_df.sort_values("利益", ascending=False)

        st.write("## バックテスト結果ランキング")
        st.dataframe(result_df)
