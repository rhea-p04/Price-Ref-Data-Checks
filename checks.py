"""
All the price and reference data checks.

Each price check looks at one instrument on one date and returns a list of
(check, priority, detail) tuples. An empty list means the price is fine.
"""
import re
import numpy as np
import pandas as pd
import config as cfg


# ---------------------------------------------------------------- bond maths

def coupon_dates(maturity, after):
    """Half-yearly coupon dates after a given date, counting back from maturity."""
    dates, k = [], 0
    while True:
        d = maturity - pd.DateOffset(months=6 * k)
        if d <= after:
            return dates[::-1]
        dates.append(d)
        k += 1


def bond_yield(price, coupon, maturity, date):
    """
    Yield to maturity (% p.a., half-yearly compounding) by bisection.
    NSE prices include accrued interest, so price = PV of all remaining payments.
    """
    # from the ex-date onwards the buyer does not get the next coupon
    dates = coupon_dates(maturity, after=date + pd.offsets.BDay(1))
    years = np.array([(d - date).days / 365 for d in dates])
    cash = np.full(len(dates), coupon / 2)
    cash[-1] += 100

    low, high = -20.0, 100.0
    for _ in range(60):
        mid = (low + high) / 2
        value = (cash / (1 + mid / 200) ** (2 * years)).sum()
        if value > price:
            low = mid       # price too high means yield has to go up
        else:
            high = mid
    return mid


def tbill_yield(price, maturity, date):
    """Simple yield on a 365 day basis, the way RBI quotes it."""
    days = (maturity - date).days
    return (100 - price) / price * 365 / days * 100


# ---------------------------------------------------------------- price checks

class PriceChecker:

    def __init__(self, vendor, official, master, actions):
        self.vendor = vendor.pivot(index="date", columns="instrument", values="price")
        self.official = official.pivot(index="date", columns="instrument", values="close")
        self.vendor = self.vendor.reindex_like(self.official)
        self.master = master
        self.actions = actions
        # markets have different holidays, so keep the open days for each asset class
        self.open_days = official.groupby("asset_class")["date"].unique().to_dict()

    def previous_close(self, name, date):
        """
        Last approved (official) close before this date, adjusted for a bonus
        issue or a bond going ex-coupon today. Returns (price, note).
        """
        history = self.official[name].loc[:date].iloc[:-1].dropna()
        if history.empty:
            return None, ""
        prev = history.iloc[-1]
        info = self.master.loc[name]

        share = info["underlying"] if info["asset_class"] == "Future" else name
        today = self.actions[(self.actions["instrument"] == share) & (self.actions["ex_date"] == date)]
        for event in today["event"]:
            bonus = re.search(r"Bonus (\d+):(\d+)", event)
            if bonus:
                new, held = int(bonus[1]), int(bonus[2])
                return prev * held / (held + new), f"{event}, previous close {prev:.2f} adjusted"

        if info["asset_class"] == "G-Sec":
            day = pd.Timestamp(date)
            next_coupon = coupon_dates(pd.Timestamp(info["maturity"]), after=day)[0]
            if next_coupon <= day + pd.offsets.BDay(1):
                half = info["coupon"] / 2
                return prev - half, f"ex-coupon, previous close {prev:.2f} less {half:.2f}"
        return prev, ""

    def check(self, name, date, use_official=True):
        info = self.master.loc[name]
        kind = info["asset_class"]
        price = self.vendor.at[date, name]
        close = self.official.at[date, name]
        found = []

        # 1. missing
        if pd.isna(price):
            if pd.notna(close):
                return [("Missing price", "High", f"vendor sent nothing, official close is {close}")]
            started = self.official[name].loc[:date].notna().any()
            if kind in cfg.DAILY_PRICE_EXPECTED and started and date in self.open_days[kind]:
                return [("No trade", "Low", "no price in either source, carry forward the last close")]
            return []

        # 2. zero or negative
        if price <= 0:
            return [("Zero or negative", "High", f"vendor price is {price}")]

        # 3. against the official price
        if use_official and pd.notna(close):
            gap = price / close - 1
            if abs(gap) > cfg.SOURCE_LIMIT[kind]:
                priority = "High" if abs(gap) > 0.05 else "Medium"
                found.append(("Source mismatch", priority, f"vendor {price} vs official {close} ({gap:+.2%})"))

        # 4. against the previous close
        prev, note = self.previous_close(name, date)
        if prev:
            move = price / prev - 1
            if abs(move) > cfg.MOVE_LIMIT[kind]:
                found.append(("Large move", "Medium", f"{move:+.2%} vs previous close {prev:.2f}. {note}".strip()))
            elif note:
                found.append(("Corporate action", "Low", note))

        # 5. stale
        n = cfg.STALE_DAYS[kind]
        last_n = self.vendor[name].loc[:date].dropna().tail(n)
        if len(last_n) == n and last_n.nunique() == 1:
            found.append(("Stale price", "Medium", f"same price {price} for {n} days or more"))

        # 6. product specific checks
        day = pd.Timestamp(date)
        if kind == "G-Sec":
            y = bond_yield(price, info["coupon"], pd.Timestamp(info["maturity"]), day)
        elif kind == "T-Bill":
            maturity = pd.Timestamp(info["maturity"])
            y = tbill_yield(price, maturity, day) if (maturity - day).days >= cfg.MIN_DAYS_FOR_YIELD else None
        else:
            y = None
        if y is not None and not cfg.YIELD_BAND[0] <= y <= cfg.YIELD_BAND[1]:
            found.append(("Yield out of range", "Medium", f"price {price} implies a yield of {y:.2f}%"))

        if kind == "Future":
            spot = self.official.at[date, info["underlying"]]
            days = (pd.Timestamp(info["maturity"]) - day).days
            fair = spot * (1 + cfg.FINANCING_RATE * days / 365)
            if abs(price / fair - 1) > cfg.BASIS_LIMIT:
                found.append(("Futures basis", "Medium",
                              f"price {price} vs fair value {fair:.2f} ({price / fair - 1:+.2%})"))

        if name == "USDHKD" and not cfg.HKD_BAND[0] <= price <= cfg.HKD_BAND[1]:
            found.append(("HKD peg band", "High", f"{price} is outside {cfg.HKD_BAND}"))

        return found

    def check_day(self, date, use_official=True):
        rows = []
        for name in self.master.index:
            for check, priority, detail in self.check(name, date, use_official):
                rows.append([date, name, self.master.at[name, "asset_class"], check, priority, detail])
        out = pd.DataFrame(rows, columns=["date", "instrument", "asset_class", "check", "priority", "detail"])
        order = out["priority"].map({"High": 0, "Medium": 1, "Low": 2})
        return out.assign(o=order).sort_values(["o", "instrument"]).drop(columns="o").reset_index(drop=True)


# ---------------------------------------------------------------- reference data checks

def isin_ok(isin):
    """ISIN check digit: turn letters into numbers (A=10 ... Z=35), then Luhn."""
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", isin):
        return False
    digits = "".join(str(int(ch, 36)) for ch in isin)
    total = 0
    for i, d in enumerate(reversed(digits)):
        d = int(d)
        if i % 2 == 1:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def check_reference(internal, official, date):
    rows = []
    for name, r in internal.iterrows():
        kind = r["asset_class"]
        needed = ["name", "currency", "lot_size"]
        if kind in ("Equity", "G-Sec", "T-Bill"):
            needed.append("isin")
        if kind in ("G-Sec", "T-Bill", "Future"):
            needed.append("maturity")

        for field in needed:
            if pd.isna(r[field]):
                rows.append([name, field, "Missing field", "", official.at[name, field]])

        if pd.notna(r["isin"]):
            if not isin_ok(r["isin"]):
                rows.append([name, "isin", "Check digit fails", r["isin"], official.at[name, "isin"]])
            if (internal["isin"] == r["isin"]).sum() > 1:
                rows.append([name, "isin", "Duplicate ISIN", r["isin"], official.at[name, "isin"]])

        if pd.notna(r["maturity"]) and r["maturity"] < date:
            rows.append([name, "maturity", "Already matured", r["maturity"], official.at[name, "maturity"]])

        for field in ["isin", "currency", "lot_size", "coupon", "maturity"]:
            ours, theirs = r[field], official.at[name, field]
            if pd.notna(ours) and pd.notna(theirs) and ours != theirs:
                rows.append([name, field, "Differs from official", ours, theirs])
    return pd.DataFrame(rows, columns=["instrument", "field", "issue", "internal_value", "official_value"])


def load_data():
    vendor = pd.read_csv("data/vendor_prices.csv")
    official = pd.read_csv("data/official_prices.csv")
    actions = pd.read_csv("data/corporate_actions.csv")
    master = pd.read_csv("data/instrument_master.csv", index_col="instrument")
    internal = pd.read_csv("data/internal_master.csv", index_col="instrument")
    return vendor, official, actions, master, internal
