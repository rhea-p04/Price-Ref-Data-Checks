"""
Builds the two "to be checked" files, because I don't have a paid vendor feed.

  vendor_prices.csv     starts from the real last traded price (NSE) or the Fed rate (FX),
                        then some errors are put in on purpose
  internal_master.csv   copy of the instrument master with a few wrong fields

Every planted error is written to planted_errors.csv so evaluate.py can count
how many of them the checks find. checks.py never reads that file.
"""
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)

official = pd.read_csv("data/official_prices.csv")
vendor = official[["date", "instrument", "asset_class", "last"]].rename(columns={"last": "price"})

planted = []
used = set()


def pick(asset_classes, skip=()):
    """random row that has no planted error yet (and is not in the first week)"""
    while True:
        rows = vendor[vendor["asset_class"].isin(asset_classes) & (vendor["date"] > "2026-09-04")]
        i = rng.choice(rows.index)
        key = (vendor.at[i, "instrument"], vendor.at[i, "date"])
        if key not in used and key[0] not in skip:
            used.add(key)
            return i


def plant(i, error, new_price):
    planted.append([vendor.at[i, "date"], vendor.at[i, "instrument"], error, vendor.at[i, "price"], new_price])
    vendor.at[i, "price"] = new_price


def swap_digits(price):
    """1284.70 -> 1248.70, the usual typing mistake"""
    whole, dec = f"{price:.2f}".split(".")
    d = list(whole)
    for k in range(len(d) - 1, 0, -1):
        if d[k] != d[k - 1]:
            d[k], d[k - 1] = d[k - 1], d[k]
            break
    return float("".join(d) + "." + dec)


ALL = ["Equity", "Future", "G-Sec", "FX"]

for _ in range(4):
    i = pick(ALL)
    plant(i, "decimal shift", round(vendor.at[i, "price"] * rng.choice([0.01, 0.1, 10]), 4))
for _ in range(3):
    i = pick(ALL)
    plant(i, "zero price", 0.0)
for _ in range(4):
    i = pick(ALL)
    plant(i, "missing", np.nan)
for _ in range(5):
    i = pick(["Equity", "Future"])
    plant(i, "swapped digits", swap_digits(vendor.at[i, "price"]))
for _ in range(6):
    i = pick(ALL)
    decimals = 4 if vendor.at[i, "asset_class"] == "FX" else 2
    wrong = vendor.at[i, "price"] * (1 + rng.choice([-1, 1]) * rng.uniform(0.01, 0.03))
    plant(i, "slightly wrong", round(wrong, decimals))
for pair in ["EURUSD", "USDSGD"]:
    i = rng.choice(vendor[(vendor["instrument"] == pair) & (vendor["date"] > "2026-09-04")].index)
    plant(i, "inverted FX quote", round(1 / vendor.at[i, "price"], 4))

# price stuck for four days
for asset_class in ["Equity", "Equity", "Future", "FX"]:
    i = pick([asset_class], skip=["TECHM", "TECHM26DECFUT"])
    name = vendor.at[i, "instrument"]
    rows = vendor[(vendor["instrument"] == name) & (vendor["date"] >= vendor.at[i, "date"])].index[:4]
    stuck = vendor.at[rows[0], "price"]
    for r in rows[1:]:
        plant(r, "stuck price", stuck)

# vendor does not adjust TECHM for the 1:1 bonus on the ex-date (real event, 30 Nov 2026)
i = vendor[(vendor["instrument"] == "TECHM") & (vendor["date"] == "2026-11-30")].index[0]
plant(i, "bonus not applied", round(vendor.at[i, "price"] * 2, 2))

vendor = vendor.dropna(subset=["price"])
vendor.to_csv("data/vendor_prices.csv", index=False)
planted = pd.DataFrame(planted, columns=["date", "instrument", "error", "correct_price", "planted_price"])
planted.sort_values(["date", "instrument"]).to_csv("data/planted_errors.csv", index=False)

# ---- reference data ----
m = pd.read_csv("data/instrument_master.csv", index_col="instrument")
m.at["SUNPHARMA", "isin"] = "INE044A01063"          # last digits swapped
m.at["AXISBANK", "isin"] = m.at["ICICIBANK", "isin"]  # copied from the row above
m.at["LT", "currency"] = None
m.at["754GS2036", "coupon"] = 7.45
m.at["734GS2064", "maturity"] = "2054-04-22"
m.at["TECHM26DECFUT", "lot_size"] = 600             # lot size before the bonus
m.at["91D241226", "maturity"] = "2026-11-24"        # already matured
m.to_csv("data/internal_master.csv")

print(len(planted), "price errors planted")
print(planted.groupby("error").size())
