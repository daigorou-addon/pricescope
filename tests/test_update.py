#!/usr/bin/env python3
"""Offline tests for scripts/update.py parsing helpers."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
import update  # noqa: E402


def test_shift_month():
    assert update.shift_month("202611", -12) == "202511"
    assert update.shift_month("202611", -60) == "202111"
    assert update.shift_month("202601", -1) == "202512"


def test_fmt_month():
    assert update.fmt_month("202611") == "2026-11"
    assert update.fmt_month("2026-11") == "2026-11"
    assert update.fmt_month("2026--11") == "2026-11"


def test_pct():
    assert update.pct(110.0, 100.0) == 10.0
    assert update.pct(90.0, 100.0) == -10.0
    assert update.pct(None, 100.0) is None
    assert update.pct(100.0, 0) is None


def test_parse_cpi():
    header = "類・品目,総合,食料,うるち米Ａ\nGroup/Item,All items,Food,Rice\n" \
             "類・品目符号,0001,0002,1001\n含類総連番,001,002,003\n" \
             "ウエイト,1,2,3\nウエイト１万分比,1,2,3\n" \
             "202511,100.0,100.0,100.0\n202611,102.5,103.0,67.1\n"
    names, names_en, codes, months = update.parse_cpi(header.encode("cp932"))
    assert names[3] == "うるち米Ａ"
    assert codes[1] == "0001"
    assert update.num(months["202611"], 3) == 67.1


def test_parse_city_sheet():
    header = [None] * 15 + ["札幌市", "東京都区部", "大阪市"]
    header[9] = "銘柄符号"
    header[14] = "地域"
    row = [None] * 18
    row[9] = 1001
    row[11] = "1袋･5kg"
    row[15], row[16], row[17] = 4123, 3544, "..."
    out = update.parse_city_sheet([header, row])
    assert out["1001"]["unit"] == "1袋･5kg"
    assert out["1001"]["prices"] == {"札幌市": 4123, "東京都区部": 3544}


if __name__ == "__main__":
    test_shift_month()
    test_fmt_month()
    test_pct()
    test_parse_cpi()
    test_parse_city_sheet()
    print("ok")
