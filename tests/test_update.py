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


def test_find_long_series_candidates():
    index = "全国 1 品目別価格指数（1970年1月～最新月）"

    def block(base, area, sid, title):
        return ("<li>%s年基準消費者物価指数 / 長期時系列データ / 品目別価格指数 / %s / 月次</li>"
                "<li>調査年月 2026年11月</li>"
                '<a href="/stat-search/file-download?statInfId=%s&fileKind=1">CSV</a>'
                '<a href="/stat-search/files?layout=dataset&stat_infid=%s">%s</a>'
                % (base, area, sid, sid, title))

    # same order as the real listing: index, month-on-month, year-on-year
    html = (block(2025, "東京都区部", "965", index.replace("全国", "東京都区部"))
            + block(2025, "全国", "945", index)
            + block(2025, "全国", "950", "全国 2 品目別価格指数 前月比（1970年2月～最新月）")
            + block(2025, "全国", "955", "全国 3 品目別価格指数 前年同月比（1971年1月～最新月）")
            + block(2020, "全国", "844", index))
    cands = update.find_long_series_candidates(html)
    assert cands == [(2025, "202611", "945"), (2020, "202611", "844")], cands


def test_check_index_values():
    codes = ["code", "0001"]
    months = {m: [m, "101.5"] for m in ("202111", "202511", "202611")}
    update.check_index_values(codes, months)
    months["202611"] = ["202611", "2.5"]  # a year-on-year file
    try:
        update.check_index_values(codes, months)
    except RuntimeError:
        pass
    else:
        raise AssertionError("percentage changes must be rejected")


def test_validate_data_rejects_empty_y5():
    items = [{"y1": 1.0, "y5": None, "trend": [100.0]} for _ in range(589)]
    data = {"items": items, "total": {"y1": 2.5, "y5": None}}
    try:
        update.validate_data(data)
    except RuntimeError as exc:
        assert "y5 coverage=0/589" in str(exc)
    else:
        raise AssertionError("empty y5 must be rejected")
    for it in items:
        it["y5"] = 3.0
    data["total"]["y5"] = 16.0
    update.validate_data(data)


if __name__ == "__main__":
    test_shift_month()
    test_fmt_month()
    test_pct()
    test_parse_cpi()
    test_parse_city_sheet()
    test_find_long_series_candidates()
    test_check_index_values()
    test_validate_data_rejects_empty_y5()
    print("ok")
