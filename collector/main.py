"""전체 흐름: 분양 공고 → 좌표 → 인근 실거래 → 비교 → ranking.json

실행: python -m collector.main
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

from . import config, http
from .applyhome import fetch_listings
from .geo import Geocoder
from .rank import compare, sort_rows
from .resale import estimate, load_rules
from .trades import TradeSource

ROOT = Path(__file__).resolve().parent.parent
KST = dt.timezone(dt.timedelta(hours=9))


def address_candidates(address: str) -> list[str]:
    """공고 주소는 '…동 일원 …지구 내 B-3블록'처럼 길다. 뒤를 잘라 가며 시도한다."""
    a = re.split(r"[,(（]| 일원| 일대| 외 ", address)[0].strip()
    toks = a.split()
    return [" ".join(toks[:n]) for n in range(len(toks), 2, -1)] or [a]


def locate(geo: Geocoder, address: str):
    for q in address_candidates(address):
        c = geo.geocode(q)
        if c:
            return c
    return None


def run(today: str, out_path: Path, cache_path: Path, fetch=http.fetch, log=print) -> dict:
    rules = load_rules()
    listings, warnings = fetch_listings(today, fetch=fetch)
    log(f"분양 공고 {len(listings)}건")
    geo = Geocoder(cache_path, fetch=fetch)
    trades_src = TradeSource(fetch=fetch)
    this_year = int(today[:4])
    rows = []

    for i, l in enumerate(listings, 1):
        log(f"[{i}/{len(listings)}] {l['name']}")
        center = locate(geo, l["address"])
        region = geo.region(*center) if center else None
        resale = estimate(l, rules, total_units=l.get("units"))
        trades = []
        if center:
            for sgg, sgg_name in geo.regions_within(*center, config.RADIUS_KM).items():
                for t in trades_src.recent(l["kind"], sgg, today):
                    # 좌표 변환은 비교에 쓸 수 있는 평형만 (호출 수 절약)
                    if not any(abs(t["area"] - m["area"]) <= config.AREA_TOLERANCE for m in l["models"]):
                        continue
                    c = geo.geocode(f"{sgg_name} {t['umd']} {t['jibun']}")
                    if c:
                        trades.append({**t, "lat": c[0], "lng": c[1]})
        for m in l["models"]:
            stats = compare(m["area"], m["price"], l["kind"], center, trades, this_year) if center else \
                {"market": None, "gap": None, "rate": None, "samples": 0, "old_included": False,
                 "low_sample": False, "complexes": []}
            if not center:
                status = "no_coords"
            elif l["kind"] in trades_src.broken:
                status = "trades_unavailable"
            elif stats["gap"] is None:
                status = "no_trades"
            else:
                status = "ok"
            rows.append({
                "id": f"{l['id']}-{int(m['area'])}", "kind": l["kind"], "name": l["name"],
                "sido": l["sido"], "sgg": region[1] if region else "", "address": l["address"],
                "area": round(m["area"], 2), "types": m["types"], "price": m["price"],
                **stats, "status": status, "resale": resale,
                "notice_date": l["notice_date"], "receipt_start": l["receipt_start"],
                "receipt_end": l["receipt_end"], "move_in": l["move_in"], "url": l["url"],
                "flags": l["flags"],
            })
        geo.save()

    warnings += trades_src.warnings
    if geo.failures:
        warnings.append(f"좌표 변환 실패 {geo.failures}건")
    result = {
        "generated_at": dt.datetime.now(KST).isoformat(timespec="minutes"),
        "criteria": {"radius_km": config.RADIUS_KM, "area_tolerance": config.AREA_TOLERANCE,
                     "months": config.MONTHS, "max_age_years": config.MAX_AGE_YEARS,
                     "min_samples": config.MIN_SAMPLES},
        "warnings": sorted(set(warnings)),
        "rows": sort_rows(rows),
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
    log(f"저장: {out_path} ({len(rows)}행, 경고 {len(result['warnings'])}건)")
    return result


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("--today", default=dt.datetime.now(KST).strftime("%Y-%m-%d"))
    p.add_argument("--out", type=Path, default=ROOT / "site" / "data" / "ranking.json")
    p.add_argument("--cache", type=Path, default=ROOT / "data" / "geocache.json")
    a = p.parse_args(argv)
    r = run(a.today, a.out, a.cache)
    for w in r["warnings"]:
        print("경고:", w, file=sys.stderr)


if __name__ == "__main__":
    main()
