"""
Downloads the official prices and saves two small files in data/

  official_prices.csv    date, instrument, asset_class, close, last
  instrument_master.csv  static data for each instrument
  corporate_actions.csv  bonus / split / dividend events for our equities

NSE files come from the powernse GitHub archive (NSE's own site blocks scripts),
FX comes from the Fed H.10 file on the datasets/exchange-rates repo.
You only need to run this if you want to change the dates or instruments.
"""
import io
import requests
import pandas as pd
import config as cfg

NSE = "https://raw.githubusercontent.com/inquilabee/powernse/main/nse-data/raw"
FX_URL = "https://raw.githubusercontent.com/datasets/exchange-rates/main/data/daily.csv"


def download_csv(url):
    r = requests.get(url, timeout=120)
    if r.status_code == 404:        # market holiday
        return None
    r.raise_for_status()
    return pd.read_csv(io.StringIO(r.text), low_memory=False)


prices, master, actions = [], {}, []

for day in pd.bdate_range(cfg.START, cfg.END).strftime("%Y-%m-%d"):
    cash = download_csv(f"{NSE}/bhavcopy/{day[:4]}/{day}.csv")
    if cash is None or cash.empty:
        print(day, "holiday")
        continue
    futures = download_csv(f"{NSE}/fo_bhavcopy/{day[:4]}/{day}.csv")

    # cash market: equities, government bonds and T-bills are all in the same file
    for asset_class, series, symbols in [("Equity", "EQ", cfg.EQUITIES),
                                         ("G-Sec", "GS", cfg.GSECS),
                                         ("T-Bill", "TB", cfg.TBILLS)]:
        rows = cash[(cash["SctySrs"] == series) & cash["TckrSymb"].isin(list(symbols))]
        for _, r in rows.iterrows():
            prices.append([day, r["TckrSymb"], asset_class, r["ClsPric"], r["LastPric"]])
            master[r["TckrSymb"]] = {"name": r["FinInstrmNm"], "asset_class": asset_class,
                                     "isin": r["ISIN"], "currency": "INR", "lot_size": 1}

    # futures
    rows = futures[futures["FinInstrmNm"].isin(cfg.FUTURES)]
    for _, r in rows.iterrows():
        prices.append([day, r["FinInstrmNm"], "Future", r["ClsPric"], r["LastPric"]])
        master[r["FinInstrmNm"]] = {"name": f"{r['TckrSymb']} future Dec 2026", "asset_class": "Future",
                                    "currency": "INR", "lot_size": r["NewBrdLotQty"],
                                    "maturity": r["XpryDt"], "underlying": r["TckrSymb"]}

    nifty = futures[(futures["TckrSymb"] == "NIFTY") & (futures["FinInstrmTp"] == "IDF")]
    spot = nifty["UndrlygPric"].iloc[0]
    prices.append([day, "NIFTY", "Index", spot, spot])

    r = requests.get(f"{NSE}/corporate_actions/{day[:4]}/{day}.json", timeout=60)
    if r.ok:
        for a in r.json():
            if a["symbol"] in cfg.EQUITIES and a["series"] == "EQ":
                actions.append([day, a["symbol"], a["subject"].strip()])
    print(day, "ok")

master["NIFTY"] = {"name": "Nifty 50 index", "asset_class": "Index", "currency": "INR", "lot_size": 1}

# FX. The Fed file has everything as foreign currency per USD
fx = download_csv(FX_URL)
for pair, (country, usd_per_unit) in cfg.FX.items():
    f = fx[(fx["Country"] == country) & fx["Date"].between(cfg.START, cfg.END)].dropna()
    for day, rate in zip(f["Date"], f["Exchange rate"]):
        rate = round(1 / rate, 4) if usd_per_unit else rate
        prices.append([day, pair, "FX", rate, rate])
    master[pair] = {"name": f"{pair[:3]}/{pair[3:]} spot", "asset_class": "FX",
                    "currency": pair[3:], "lot_size": 1}

for bond, (coupon, maturity) in cfg.GSECS.items():
    master[bond].update(coupon=coupon, maturity=maturity)
for bill, maturity in cfg.TBILLS.items():
    master[bill].update(coupon=0, maturity=maturity)

prices = pd.DataFrame(prices, columns=["date", "instrument", "asset_class", "close", "last"])
prices.sort_values(["date", "asset_class", "instrument"]).to_csv("data/official_prices.csv", index=False)

master = pd.DataFrame.from_dict(master, orient="index").rename_axis("instrument")
master = master[["name", "asset_class", "isin", "currency", "lot_size", "coupon", "maturity", "underlying"]]
master.sort_values(["asset_class", "name"]).to_csv("data/instrument_master.csv")

pd.DataFrame(actions, columns=["ex_date", "instrument", "event"]).to_csv("data/corporate_actions.csv", index=False)
print(len(prices), "prices saved for", len(master), "instruments")
