"""Instruments, dates and tolerances used by all the scripts."""

START = "2026-08-31"
END = "2026-12-11"

EQUITIES = ["HDFCBANK", "RELIANCE", "ICICIBANK", "INFY", "TCS", "SBIN", "BHARTIARTL",
            "ITC", "LT", "AXISBANK", "KOTAKBANK", "HINDUNILVR", "M&M", "MARUTI",
            "SUNPHARMA", "TATASTEEL", "TITAN", "TECHM", "APLAPOLLO", "POLICYBZR"]

# maturity dates are from the CCIL / RBI lists of outstanding government securities
GSECS = {"738GS2027": (7.38, "2027-06-20"),
         "92GS2030":  (9.20, "2030-09-30"),
         "610GS2031": (6.10, "2031-07-12"),
         "726GS2032": (7.26, "2032-08-22"),
         "754GS2036": (7.54, "2036-05-23"),
         "718GS2037": (7.18, "2037-07-24"),
         "725GS2063": (7.25, "2063-06-12"),
         "734GS2064": (7.34, "2064-04-22")}

TBILLS = {"91D241226":  "2026-12-24",
          "364D070127": "2027-01-07",
          "91D140127":  "2027-01-14",
          "364D280527": "2027-05-28"}

FUTURES = ["NIFTY26DECFUT", "HDFCBANK26DECFUT", "RELIANCE26DECFUT",
           "INFY26DECFUT", "TECHM26DECFUT"]

# pair -> (country name in the Fed H.10 file, True if the market quotes it as USD per unit)
FX = {"USDINR": ("India", False), "USDJPY": ("Japan", False), "USDHKD": ("Hong Kong", False),
      "USDSGD": ("Singapore", False), "USDCNY": ("China", False),
      "EURUSD": ("Euro", True), "GBPUSD": ("United Kingdom", True)}

# ---- tolerances (see choosing_tolerances.ipynb for how these were picked) ----

# max day-on-day move before somebody has to look at it
MOVE_LIMIT = {"Equity": 0.07, "Index": 0.03, "Future": 0.07, "G-Sec": 0.025,
              "T-Bill": 0.01, "FX": 0.01}

# max gap between vendor price and the official price
SOURCE_LIMIT = {"Equity": 0.005, "Index": 0.005, "Future": 0.005, "G-Sec": 0.01,
                "T-Bill": 0.005, "FX": 0.005}

# number of days in a row with exactly the same price
STALE_DAYS = {"Equity": 3, "Index": 3, "Future": 3, "G-Sec": 5, "T-Bill": 5, "FX": 3}

# T-bills do not trade every day on NSE so a gap is normal for them
DAILY_PRICE_EXPECTED = ["Equity", "Index", "Future", "G-Sec", "FX"]

YIELD_BAND = (5.0, 9.0)        # % p.a., for G-Secs and T-bills
MIN_DAYS_FOR_YIELD = 14        # a T-bill yield is meaningless in the last few days
HKD_BAND = (7.75, 7.85)        # HKMA convertibility band
FINANCING_RATE = 0.065         # used for futures fair value
BASIS_LIMIT = 0.015            # max gap between future and fair value
