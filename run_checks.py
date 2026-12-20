"""
Daily run: checks one day's vendor prices and writes the Excel exception report.

    python run_checks.py                latest date in the vendor file
    python run_checks.py 2026-11-30     any other date
"""
import sys
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation
from checks import PriceChecker, check_reference, load_data

ACTION = {
    "Missing price": "Ask vendor to resend, use official close meanwhile",
    "Zero or negative": "Reject, use official close, inform vendor",
    "Source mismatch": "Compare with a third source, correct or raise with vendor",
    "Large move": "Look for news or a corporate action before accepting",
    "Stale price": "Check if it traded, ask vendor for a refresh",
    "Yield out of range": "Check volume, likely a small odd trade",
    "Futures basis": "Check expiry, dividend and spot price used",
    "HKD peg band": "Escalate to senior, then check the quote direction",
    "Corporate action": "Confirm the adjustment with the exchange notice",
    "No trade": "Carry forward last close",
}

HEADER = PatternFill("solid", fgColor="1F3A4D")
COLOURS = {"High": "F8CBAD", "Medium": "FFE699", "Low": "E2EFDA"}


def write_table(ws, df, widths, first_row=1):
    for c, col in enumerate(df.columns, start=1):
        cell = ws.cell(first_row, c, col)
        cell.font = Font(name="Arial", size=10, bold=True, color="FFFFFF")
        cell.fill = HEADER
        cell.alignment = Alignment(horizontal="left", indent=1)
        ws.column_dimensions[get_column_letter(c)].width = widths[c - 1]
    for r, row in enumerate(df.itertuples(index=False), start=first_row + 1):
        for c, value in enumerate(row, start=1):
            cell = ws.cell(r, c, None if pd.isna(value) else value)
            cell.font = Font(name="Arial", size=10)
            is_text = isinstance(value, str)
            align, indent = ("left", 1) if is_text else (None, 0)
            cell.alignment = Alignment(vertical="center", horizontal=align, indent=indent,
                                       wrap_text=widths[c - 1] >= 40)


def write_report(date, flags, reference, prices, path):
    wb = Workbook()

    # ---- exceptions ----
    ws = wb.active
    ws.title = "Price exceptions"
    write_table(ws, flags, [10, 20, 12, 20, 48, 13, 13, 44, 12, 14, 30])
    for r in range(2, len(flags) + 2):
        ws.cell(r, 1).fill = PatternFill("solid", fgColor=COLOURS[ws.cell(r, 1).value])
    status = DataValidation(type="list", formula1='"Open,With vendor,Escalated,Closed"')
    ws.add_data_validation(status)
    status.add(f"I2:I{max(len(flags) + 1, 2)}")
    ws.freeze_panes = "C2"
    ws.auto_filter.ref = ws.dimensions

    # ---- reference data ----
    ws = wb.create_sheet("Reference data")
    write_table(ws, reference, [20, 12, 22, 18, 18])
    ws.freeze_panes = "A2"

    # ---- every price of the day ----
    ws = wb.create_sheet("All prices")
    write_table(ws, prices, [20, 12, 14, 14, 12])
    for r in range(2, len(prices) + 2):
        if ws.cell(r, 3).value is not None and ws.cell(r, 4).value is not None:
            ws.cell(r, 5, f"=C{r}/D{r}-1").number_format = "0.00%"
            ws.cell(r, 5).font = Font(name="Arial", size=10)
    ws.freeze_panes = "A2"

    # ---- summary, built with formulas so it updates when a status is changed ----
    ws = wb.create_sheet("Summary", 0)
    ws.sheet_view.showGridLines = False
    ws["A1"] = "Daily price check"
    ws["A1"].font = Font(name="Arial", size=14, bold=True)
    ws["A2"] = f"Pricing date {date}"
    ws["A2"].font = Font(name="Arial", size=10)

    lines = [("Instruments with a vendor price", "=COUNT('All prices'!C:C)"),
             ("Price exceptions", "=COUNTA('Price exceptions'!A:A)-1"),
             ("  still open", "=COUNTIF('Price exceptions'!I:I,\"Open\")"),
             ("Reference data issues", "=COUNTA('Reference data'!A:A)-1")]
    for r, (label, formula) in enumerate(lines, start=4):
        ws.cell(r, 1, label).font = Font(name="Arial", size=10)
        ws.cell(r, 2, formula).font = Font(name="Arial", size=10, bold=True)

    start = 10
    heads = ["Check", "High", "Medium", "Low", "Total"]
    table = pd.DataFrame([[c, None, None, None, None] for c in ACTION], columns=heads)
    write_table(ws, table, [34, 10, 10, 10, 10], first_row=start)
    last = start + len(table)
    for r in range(start + 1, last + 2):
        for c in range(2, 6):
            col = get_column_letter(c)
            if r == last + 1:
                f = f"=SUM({col}{start + 1}:{col}{last})"
            elif c == 5:
                f = f"=SUM(B{r}:D{r})"
            else:
                f = f"=COUNTIFS('Price exceptions'!$D:$D,$A{r},'Price exceptions'!$A:$A,{col}${start})"
            ws.cell(r, c, f).font = Font(name="Arial", size=10, bold=(r == last + 1))
            ws.cell(r, c).number_format = "0;-0;-"
            ws.cell(r, c).alignment = Alignment(horizontal="right", vertical="center")
    for c in range(2, 6):
        ws.cell(start, c).alignment = Alignment(horizontal="right")
    ws.cell(last + 1, 1, "Total").font = Font(name="Arial", size=10, bold=True)
    ws.cell(last + 1, 1).alignment = Alignment(horizontal="left", indent=1)

    for sheet in wb:
        sheet.page_setup.orientation = "landscape"
        sheet.page_setup.fitToWidth, sheet.page_setup.fitToHeight = 1, 0
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
    wb.save(path)


def main():
    vendor, official, actions, master, internal = load_data()
    date = sys.argv[1] if len(sys.argv) > 1 else vendor["date"].max()
    if date not in set(official["date"]):
        sys.exit(f"No prices for {date}, it is either a holiday or outside the sample")

    checker = PriceChecker(vendor, official, master, actions)
    flags = checker.check_day(date)
    reference = check_reference(internal, master, date)

    prices = pd.DataFrame({"Vendor price": checker.vendor.loc[date], "Official price": checker.official.loc[date]})
    prices.insert(0, "Asset class", master["asset_class"])
    prices = prices.dropna(how="all", subset=["Vendor price", "Official price"])
    prices = prices.rename_axis("Instrument").reset_index().sort_values(["Asset class", "Instrument"])
    prices["Difference"] = None

    report = pd.DataFrame({
        "Priority": flags["priority"], "Instrument": flags["instrument"],
        "Asset class": flags["asset_class"], "Check": flags["check"], "Detail": flags["detail"],
        "Vendor price": [checker.vendor.at[date, i] for i in flags["instrument"]],
        "Official price": [checker.official.at[date, i] for i in flags["instrument"]],
        "Suggested action": flags["check"].map(ACTION),
        "Status": "Open", "Checked by": None, "Comments": None})
    reference.columns = ["Instrument", "Field", "Issue", "Internal value", "Official value"]

    path = f"reports/price_exceptions_{date}.xlsx"
    write_report(date, report, reference, prices, path)

    print(f"{date}: {len(prices)} prices checked, {len(report)} exceptions, {len(reference)} reference data issues")
    print(report[["Priority", "Instrument", "Check", "Detail"]].to_string(index=False))
    print("saved", path)


if __name__ == "__main__":
    main()
