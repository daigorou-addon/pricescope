#!/usr/bin/env python3
"""PriceScope data updater.

Sources (no API key / no registration needed):
- Consumer Price Index item indexes (national), Statistics Bureau direct CSV:
    https://www.stat.go.jp/data/cpi/2025/csv/zmi2025aa.csv  (2025 base, 589 items)
    https://www.stat.go.jp/data/cpi/2020/csv/zmi2020aa.csv  (2020 base, for 5-year change)
  The 1-year change uses the current (2025) base; the 5-year change uses the
  previous (2020) base series matched by item code, because the 2025-base
  series only starts in Jan 2025. Ratios are computed within one base each.
- Retail prices by city (主要品目の都市別小売価格, Retail Price Survey):
  Excel files published on e-Stat as public files (no app ID). The file IDs
  change every month, so they are discovered from the e-Stat file search.
  If the city files cannot be fetched, the previous city prices are kept.

Commercial use is allowed with attribution (public data terms / e-Stat terms).
"""
import csv
import html as html_lib
import io
import json
import os
import re
import sys
import urllib.parse
import urllib.request
import zipfile
from datetime import datetime, timedelta, timezone
from xml.etree import ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "data", "latest.json")
UA = {"User-Agent": "Mozilla/5.0 (PriceScope data updater)"}
CPI_2025 = "https://www.stat.go.jp/data/cpi/2025/csv/zmi2025aa.csv"
CPI_2020 = "https://www.stat.go.jp/data/cpi/2020/csv/zmi2020aa.csv"
MAJORS = ["食料", "住居", "光熱・水道", "家具・家事用品", "被服及び履物",
          "保健医療", "交通・通信", "教育", "教養娯楽", "諸雑費"]
CITIES = ["札幌市", "仙台市", "東京都区部", "名古屋市",
          "大阪市", "広島市", "福岡市", "那覇市"]


def fetch(url, timeout=90):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as res:
        return res.read()


def parse_cpi(raw):
    """Return (names, names_en, codes, {yyyymm: row})."""
    text = raw.decode("cp932")
    rows = list(csv.reader(io.StringIO(text)))
    names, names_en, codes = rows[0], rows[1], rows[2]
    months = {}
    for row in rows[3:]:
        if row and re.fullmatch(r"\d{6}", row[0].strip()):
            months[row[0].strip()] = row
    return names, names_en, codes, months


def shift_month(yyyymm, delta):
    y, m = int(yyyymm[:4]), int(yyyymm[4:])
    total = y * 12 + (m - 1) + delta
    return "%04d%02d" % (total // 12, total % 12 + 1)


def num(row, i):
    try:
        v = row[i].strip()
        return float(v) if v else None
    except (IndexError, ValueError, AttributeError):
        return None


def pct(now, before):
    if now is None or before is None or before == 0:
        return None
    return round((now / before - 1) * 100, 1)


# --- minimal xlsx reader (stdlib only) -------------------------------------
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}


def col_index(ref):
    letters = re.match(r"[A-Z]+", ref).group(0)
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def read_xlsx(raw):
    """Return (sheet_name, rows) for the first sheet; rows are lists."""
    zf = zipfile.ZipFile(io.BytesIO(raw))
    shared = []
    if "xl/sharedStrings.xml" in zf.namelist():
        root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
        for si in root.findall("m:si", NS):
            # exclude phonetic (furigana) runs under m:rPh
            parts = [t.text or "" for t in si.findall("m:t", NS)]
            parts += [t.text or "" for t in si.findall("m:r/m:t", NS)]
            shared.append("".join(parts))
    wb = ET.fromstring(zf.read("xl/workbook.xml"))
    sheet = wb.find("m:sheets/m:sheet", NS)
    sheet_name = sheet.get("name")
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    relmap = {rel.get("Id"): rel.get("Target") for rel in rels}
    target = relmap[sheet.get("{%s}id" % NS["r"])]
    path = target if target.startswith("xl/") else "xl/" + target.lstrip("/")
    root = ET.fromstring(zf.read(path))
    rows = []
    for row_el in root.iter("{%s}row" % NS["m"]):
        cells = {}
        for c in row_el.findall("m:c", NS):
            idx = col_index(c.get("r"))
            t = c.get("t")
            v_el = c.find("m:v", NS)
            if t == "s" and v_el is not None:
                val = shared[int(v_el.text)]
            elif t == "inlineStr":
                val = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
            elif v_el is not None:
                try:
                    val = float(v_el.text)
                    if val == int(val):
                        val = int(val)
                except ValueError:
                    val = v_el.text
            else:
                val = None
            cells[idx] = val
        if cells:
            rows.append([cells.get(i) for i in range(max(cells) + 1)])
        else:
            rows.append([])
    return sheet_name, rows


def parse_city_sheet(rows):
    """Rows of 主要品目の都市別小売価格 -> {code: {unit, prices{city: price}}}."""
    header = None
    for i, row in enumerate(rows):
        if len(row) > 14 and row[9] == "銘柄符号" and row[14] == "地域":
            header = i
            break
    if header is None:
        return {}
    cities = rows[header][15:]
    out = {}
    for row in rows[header + 1:]:
        if len(row) < 15 or row[9] is None:
            continue
        code = str(int(row[9])) if isinstance(row[9], (int, float)) else str(row[9]).strip()
        if not code.isdigit():
            continue
        prices = {}
        for city, val in zip(cities, row[15:]):
            if city in CITIES and isinstance(val, (int, float)):
                prices[city] = val
        if prices:
            out[code] = {"unit": (row[11] or "").strip() if isinstance(row[11], str) else "",
                         "prices": prices}
    return out


def fetch_city_prices(month):
    """Discover and download the 4 city-price Excel files for `month` (yyyymm)."""
    y, m = int(month[:4]), int(month[4:])
    query = urllib.parse.quote("主要品目の都市別小売価格【%d年%d月】" % (y, m))
    url = "https://www.e-stat.go.jp/stat-search/files?layout=datalist&page=1&query=" + query
    html = fetch(url).decode("utf-8", "ignore")
    ids = []
    for match in re.finditer(r"statInfId=(\d+)", html):
        seg = html[max(0, match.start() - 6000):match.start()]
        text = re.sub(r"\s+", "", html_lib.unescape(re.sub(r"<[^>]+>", "", seg)))
        if "主要品目の都市別小売価格" in text and ("調査年月%d年%d月" % (y, m)) in text:
            if match.group(1) not in ids:
                ids.append(match.group(1))
    merged = {}
    got = 0
    for sid in ids[:10]:
        sheet_name, rows = None, None
        for _attempt in range(3):
            try:
                raw = fetch("https://www.e-stat.go.jp/stat-search/file-download"
                            "?statInfId=%s&fileKind=0" % sid)
                sheet_name, rows = read_xlsx(raw)
                break
            except Exception:
                continue
        if rows is None:
            continue
        if not sheet_name.startswith("B001-"):
            continue
        part = parse_city_sheet(rows)
        if part:
            merged.update(part)
            got += 1
        if got >= 4:
            break
    if got < 4 or len(merged) < 400:
        raise RuntimeError("city price files incomplete: parts=%d items=%d"
                           % (got, len(merged)))
    return merged


def fmt_month(value):
    """'202611' or '2026-11' -> '2026-11'."""
    digits = str(value).replace("-", "")
    return "%s-%s" % (digits[:4], digits[4:6])


def build():
    names, names_en, codes, months = parse_cpi(fetch(CPI_2025))
    names20, _en20, codes20, months20 = parse_cpi(fetch(CPI_2020))
    latest = max(months)
    m1 = shift_month(latest, -12)
    m5 = shift_month(latest, -60)
    if m1 not in months:
        raise RuntimeError("1-year-ago month %s missing" % m1)
    idx20 = {code: i for i, code in enumerate(codes20)}

    # trend: last 37 months from the 2020-base series (shape only)
    trend_months = [shift_month(latest, -k) for k in range(36, -1, -1)]
    trend_months = [mm for mm in trend_months if mm in months20]

    items = []
    cat = None
    last_group_en = ""
    for i, (code, name) in enumerate(zip(codes, names)):
        if code.isdigit() and int(code) < 1000:
            last_group_en = names_en[i]
        if name in MAJORS and code.isdigit() and int(code) < 1000:
            cat = MAJORS.index(name)
        if not (code.isdigit() and int(code) >= 1000):
            continue
        y1 = pct(num(months[latest], i), num(months[m1], i))
        y5 = None
        trend = []
        if code in idx20:
            j = idx20[code]
            if m5 in months20 and latest in months20:
                y5 = pct(num(months20[latest], j), num(months20[m5], j))
            trend = [num(months20[mm], j) for mm in trend_months]
        if not any(v is not None for v in trend):
            trend = [num(months[mm], i) for mm in
                     [shift_month(latest, -k) for k in range(22, -1, -1)]
                     if mm in months]
        items.append({
            "code": code,
            "name": name,
            # some English names are only the sub-item, e.g. "(elementary school)"
            "en": (last_group_en + " " + names_en[i]) if names_en[i].startswith("(") else names_en[i],
            "cat": cat,
            "y1": y1,
            "y5": y5,
            "trend": [round(v, 1) if v is not None else None for v in trend],
        })

    total_i = codes.index("0001")
    total = {"y1": pct(num(months[latest], total_i), num(months[m1], total_i))}
    if "0001" in idx20 and m5 in months20:
        j = idx20["0001"]
        total["y5"] = pct(num(months20[latest], j), num(months20[m5], j))

    # city retail prices (keep previous ones if the fetch fails)
    city_month = latest
    try:
        city = fetch_city_prices(latest)
    except Exception as exc:  # noqa: BLE001 - fall back to previous data
        print("city prices fetch failed, keeping previous: %s" % exc, file=sys.stderr)
        city = {}
        if os.path.exists(OUT):
            prev = json.load(open(OUT, encoding="utf-8"))
            city_month = prev.get("city_month", latest)
            for it in prev.get("items", []):
                if it.get("prices"):
                    city[it["code"]] = {"unit": it.get("unit", ""),
                                        "prices": it["prices"]}
    for it in items:
        entry = city.get(it["code"])
        if entry:
            it["unit"] = entry["unit"]
            it["prices"] = entry["prices"]

    ranked = [it for it in items if it["y1"] is not None]
    jst = timezone(timedelta(hours=9))
    data = {
        "month": fmt_month(latest),
        "city_month": fmt_month(city_month),
        "generated_at": datetime.now(jst).strftime("%Y-%m-%d %H:%M JST"),
        "total": total,
        "counts": {
            "items": len(items),
            "ranked": len(ranked),
            "up": sum(1 for it in ranked if it["y1"] > 0),
            "down": sum(1 for it in ranked if it["y1"] < 0),
            "flat": sum(1 for it in ranked if it["y1"] == 0),
        },
        "cities": CITIES,
        "items": items,
    }
    return data


def main():
    data = build()
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, separators=(",", ":"))
        fh.write("\n")
    print("wrote %s month=%s items=%d ranked=%d"
          % (OUT, data["month"], data["counts"]["items"], data["counts"]["ranked"]))


if __name__ == "__main__":
    main()
