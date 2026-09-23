"""Optional reusable checks for tabular C output."""

from __future__ import annotations

import re
from typing import Any


def check_product_table(output: str, item: int, price: float, year: int, month: int, day: int) -> dict[str, Any]:
    """Check relative three-column alignment, field width, and date semantics.

    The table may start at any tab stop. A date may be YYYYMMDD or YYYY/MM/DD.
    This helper is opt-in; assignment plugins should use only rules their teacher approved.
    """
    lines = output.replace("\r", "").splitlines()
    expected_date = f"{year:04d}{month:02d}{day:02d}"
    accepted_dates = {expected_date, f"{year:04d}/{month:02d}/{day:02d}"}
    expected_price = f"${price:7.2f}"
    headers: list[tuple[int, int, int, bool]] = []
    subheaders: list[tuple[int, int, bool]] = []
    data_rows: list[tuple[int, int, int, bool, bool, bool]] = []
    for line in lines:
        lower = line.lower()
        header_match = re.search(r"\bitem\b.*\bunit\b.*\bpurchase\b", lower)
        if header_match:
            raw = line[header_match.start():] if line[:header_match.start()].strip() else line
            expanded = raw.expandtabs(8).lower()
            headers.append((expanded.find("item"), expanded.find("unit"), expanded.find("purchase"), "\t" in raw))
        if re.search(r"\bprice\b.*\bdate\b", lower) and "$" not in line:
            expanded = line.expandtabs(8).lower()
            subheaders.append((expanded.find("price"), expanded.find("date"), "\t" in line))
        if "$" not in line:
            continue
        expanded = line.expandtabs(8)
        item_match = re.search(rf"(?<!\d){item}(?!\d)", expanded)
        if item_match is None:
            continue
        date_match = re.search(r"(?<!\d)(?:19|20)\d{2}(?:/\d{1,2}/\d{1,2}|\d{4})(?!\d)", expanded)
        raw_date = date_match.group(0) if date_match else ""
        price_col = expanded.find("$")
        data_rows.append((item_match.start(), price_col, date_match.start() if date_match else -1, expanded[price_col:price_col+len(expected_price)] == expected_price, raw_date in accepted_dates, "\t" in line))
    semantic_date = any(row[4] for row in data_rows)
    price_field = any(row[3] for row in data_rows)
    aligned = any(
        hi == di and hu == dp and hp == dd and sp == dp and sd == dd
        and ht and st and dt and di < dp < dd
        for hi, hu, hp, ht in headers
        for sp, sd, st in subheaders
        for di, dp, dd, _, _, dt in data_rows
    )
    result = {
        "item_ok": bool(data_rows),
        "date_ok": semantic_date,
        "price_field_ok": price_field,
        "relative_alignment_ok": aligned,
        "accepted_dates": sorted(accepted_dates),
    }
    result["passed"] = all(result[key] for key in ("item_ok", "date_ok", "price_field_ok", "relative_alignment_ok"))
    return result
