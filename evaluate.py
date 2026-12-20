"""
Runs the checks on every day in the sample and compares the result with the
errors that were planted in the vendor file.

Two runs: once with only the vendor file and its own history, and once with the
official price as a second source, to see how much the second source adds.
"""
import pandas as pd
from checks import PriceChecker, load_data

vendor, official, actions, master, _ = load_data()
planted = pd.read_csv("data/planted_errors.csv")
checker = PriceChecker(vendor, official, master, actions)
dates = sorted(official["date"].unique())

runs = {}
for label, use_official in [("one source", False), ("two sources", True)]:
    flags = pd.concat([checker.check_day(d, use_official) for d in dates])
    runs[label] = flags[flags["priority"] != "Low"]

result = planted.groupby("error").size().rename("planted").to_frame()
for label, flags in runs.items():
    flagged = set(zip(flags["date"], flags["instrument"]))
    hit = [(d, i) in flagged for d, i in zip(planted["date"], planted["instrument"])]
    result[label] = planted[hit].groupby("error").size()
result = result.fillna(0).astype(int)
result.loc["Total"] = result.sum()
print(result, "\n")

# flags on prices that were not planted, i.e. what an analyst would have to look into
flags = runs["two sources"]
bad = set(zip(planted["date"], planted["instrument"]))
real = flags[[(d, i) not in bad for d, i in zip(flags["date"], flags["instrument"])]]
n_prices = len(vendor)
print(f"{len(dates)} days, {n_prices} vendor prices")
print(f"{real[['date', 'instrument']].drop_duplicates().shape[0]} other prices flagged:")
print(real.groupby(["check", "asset_class"]).size().to_string(), "\n")
print(real["instrument"].value_counts().head(8).to_string())

result.to_csv("reports/evaluation.csv")
real.to_csv("reports/flags_on_real_prices.csv", index=False)
