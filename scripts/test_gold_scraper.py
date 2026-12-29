#!/usr/bin/env python3
"""Parser checks for Bank of Taiwan gold quotes. No network required."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from gold_price_scraper import GoldScrapeError, parse_gold_csv, parse_gold_html


CSV_SAMPLE = """日期,牌價幣別,商品重量,本行買入價格,本行賣出價格
20261229,新台幣(TWD),1公克,3800.000,3843.000
20261228,新台幣(TWD),1公克,3801.000,3844.000
"""

# Same payload as the live download: UTF-8 BOM, which must still parse.
CSV_BOM_SAMPLE = "\ufeff" + CSV_SAMPLE

HTML_SAMPLE = """
<html><body>
<table class="table table-striped">
  <thead><tr><th>日期</th><th>牌價幣別</th><th>商品重量</th><th>本行買入價格</th><th>本行賣出價格</th></tr></thead>
  <tbody>
    <tr><td>2026/12/29</td><td>新台幣 (TWD)</td><td>1公克</td><td>3800</td><td>3843</td></tr>
  </tbody>
</table>
</body></html>
"""

CHALLENGE = "<!DOCTYPE html><html><head><title>Challenge Validation</title></head><body></body></html>"


def main() -> int:
    csv_frame = parse_gold_csv(CSV_SAMPLE)
    assert list(csv_frame["date"].dt.strftime("%Y-%m-%d")) == ["2026-12-29", "2026-12-28"]
    assert float(csv_frame.iloc[0]["buy_price"]) == 3800
    assert float(csv_frame.iloc[0]["sell_price"]) == 3843

    bom_frame = parse_gold_csv(CSV_BOM_SAMPLE)
    assert float(bom_frame.iloc[0]["buy_price"]) == 3800

    html_frame = parse_gold_html(HTML_SAMPLE)
    assert html_frame.iloc[0]["date"].strftime("%Y-%m-%d") == "2026-12-29"
    assert float(html_frame.iloc[0]["buy_price"]) == 3800
    assert float(html_frame.iloc[0]["sell_price"]) == 3843

    for parser in (parse_gold_csv, parse_gold_html):
        try:
            parser(CHALLENGE)
        except GoldScrapeError:
            pass
        else:
            raise AssertionError(f"{parser.__name__} should reject a challenge page")

    print("gold scraper parser checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
