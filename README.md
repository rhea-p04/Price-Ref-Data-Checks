# End-of-day price and reference data checks

Python project that does what a pricing / market data team does every evening: take the prices sent by a data vendor, check them before they go into the system, and give the analyst a short list of exceptions in Excel.

It covers 45 instruments across equities, government bonds, T-bills, index and stock futures, and FX, from 31 August to 11 December 2026.

![Exception report for 30 November 2026](images/report.png)

## What it checks

| Check | What it looks for |
|---|---|
| Missing / zero price | vendor sent nothing, or 0 |
| Source mismatch | vendor price too far from the official close |
| Large move | day-on-day change above the limit for that asset class |
| Stale price | same price for several days in a row |
| Yield out of range | bond YTM or T-bill yield implied by the price is not between 5% and 9% |
| Futures basis | future too far from spot × (1 + r × t) |
| HKD peg band | USD/HKD outside 7.75 to 7.85 |
| Reference data | ISIN check digit, duplicate ISINs, missing fields, matured instruments, differences from the official record |

Two adjustments are made before the day-on-day check, otherwise good prices get flagged:

- **Bonus issues.** Tech Mahindra went ex-bonus 1:1 on 30 November 2026, so its price halved. The previous close is halved too. This also catches the opposite case, a vendor that forgot to adjust: the price looks unchanged but is twice what it should be.
- **Bond coupons.** NSE bond prices include accrued interest and fall by about half the annual coupon on the ex-date.

![Two government bonds](images/gsec_prices.png)

## Data

| File | Source |
|---|---|
| `official_prices.csv`, `instrument_master.csv`, `corporate_actions.csv` | NSE daily bhavcopy files through the [powernse](https://github.com/inquilabee/powernse) archive. FX is the Federal Reserve H.10 release through [datasets/exchange-rates](https://github.com/datasets/exchange-rates). Bond maturity dates are from CCIL and RBI lists. |
| `vendor_prices.csv`, `internal_master.csv` | **Partly simulated.** I do not have access to a paid vendor feed, so this is the real last traded price with 37 errors added on purpose (wrong decimal, swapped digits, stuck price, inverted FX quote and so on). The internal master has 7 wrong fields. |
| `planted_errors.csv` | List of the price errors that were added. The checks never read it. |

## Results

`evaluate.py` runs the checks for every day and counts how many planted errors are found, with and without the official price of the day as a second source.

| Error | Planted | Vendor file only | With second source |
|---|---|---|---|
| Wrong decimal | 4 | 4 | 4 |
| Zero price | 3 | 3 | 3 |
| Missing | 4 | 4 | 4 |
| Inverted FX quote | 2 | 2 | 2 |
| Bonus not applied | 1 | 1 | 1 |
| Stuck price | 12 | 8 | 10 |
| Swapped digits | 5 | 1 | 4 |
| Slightly wrong (1 to 3%) | 6 | 2 | 6 |
| **Total** | **37** | **25** | **34** |

- Big mistakes are easy to find from the vendor's own history. Small ones mostly need a second source.
- The 3 errors that were missed are all within the 0.5% tolerance.
- All 7 reference data errors were found.
- 73 other prices out of about 2,800 were also flagged. These are real prices that an analyst would have to look into. Some were genuine news, such as PB Fintech (-36% on 24 September after the insurance regulator's commission proposals) and APL Apollo (-21% on 23 November after the Tata Steel deal). 28 of them come from a single bond, 6.10% GS 2031, which hardly trades on NSE.

How the limits were chosen is explained in [choosing_tolerances.ipynb](choosing_tolerances.ipynb).

## How to run

```bash
pip install -r requirements.txt
python run_checks.py 2026-11-30     # writes reports/price_exceptions_2026-11-30.xlsx
python evaluate.py                  # table above
python -m pytest                    # a few tests for the yield, ISIN and adjustment logic
```

The data is already in the repo. `get_data.py` downloads it again and `make_vendor_feed.py` rebuilds the vendor file.

| File | |
|---|---|
| `config.py` | instruments, dates and tolerances |
| `checks.py` | all the checks |
| `run_checks.py` | daily run and Excel report |
| `evaluate.py` | how many planted errors are found |

## Limitations

- The planted errors are ones I chose, so the catch rate is not what it would be on a real feed.
- The futures fair value ignores dividends. That is part of the reason the Tech Mahindra future is flagged often in October, before its ₹15 dividend.
- NSE bond prices come from small retail trades. A bank would use NDS-OM or FBIL prices.
- End-of-day only, no intraday prices.
- The archive has no file for the special Diwali session on Sunday 8 November, so 9 November is compared with 6 November.
