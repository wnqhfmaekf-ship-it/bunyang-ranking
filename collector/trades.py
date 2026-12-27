"""국토교통부 실거래가 (아파트, 오피스텔 매매)."""
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import xml.etree.ElementTree as ET

from . import config, http

KIND_KO = {"apt": "아파트", "officetel": "오피스텔"}


def parse_trades(xml_text: str, kind: str, sgg_code: str) -> tuple[list[dict], int]:
    """(거래 목록, totalCount). 해제된 거래는 뺀다. 결과 코드가 성공이 아니면 ValueError."""
    root = ET.fromstring(xml_text)
    code = root.findtext(".//resultCode") or root.findtext(".//returnReasonCode")
    if code not in ("000", "00"):
        msg = root.findtext(".//resultMsg") or root.findtext(".//errMsg") or "알 수 없는 오류"
        raise ValueError(f"{code} {msg}")
    out = []
    for it in root.iter("item"):
        t = lambda k: (it.findtext(k) or "").strip()
        if t("cdealType") == "O":
            continue
        try:
            price = int(t("dealAmount").replace(",", ""))
            area = float(t("excluUseAr"))
        except ValueError:
            continue
        out.append({
            "kind": kind, "sgg": sgg_code, "umd": t("umdNm"), "jibun": t("jibun"),
            "name": t("aptNm") if kind == "apt" else t("offiNm"),
            "area": area, "price": price,
            "build_year": int(t("buildYear")) if t("buildYear").isdigit() else None,
            "date": f"{t('dealYear')}-{int(t('dealMonth') or 0):02d}-{int(t('dealDay') or 0):02d}",
        })
    total = int(root.findtext(".//totalCount") or 0)
    return out, total


def recent_months(today: str, n: int) -> list[str]:
    """'2026-12-20', 6 → ['202612', '202611', ..., '202607']"""
    y, m = int(today[:4]), int(today[5:7])
    out = []
    for _ in range(n):
        out.append(f"{y}{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return out


class TradeSource:
    """시군구 × 월 단위로 받아 실행 중에 캐시한다. 실패한 유형은 warnings에 남긴다."""

    def __init__(self, fetch=http.fetch, log=lambda *_: None):
        self.fetch = fetch
        self.log = log
        self.cache: dict[tuple, list] = {}
        self.warnings: list[str] = []
        self.broken: set[str] = set()
        self.deadline = None  # time.monotonic() 값. 지나면 새로 받지 않는다.
        self.skipped = 0
        self.down = False  # 연속 네트워크 오류로 서버 장애라고 판단하면 True
        self._fails_in_row = 0
        self._lock = threading.Lock()

    def _warn(self, msg: str):
        self.warnings.append(msg)
        self.log("    경고: " + msg)

    def month(self, kind: str, sgg: str, ym: str) -> list[dict]:
        key = (kind, sgg, ym)
        if key in self.cache:
            return self.cache[key]
        if kind in self.broken:
            return []
        if self.down:
            self.skipped += 1
            return []
        if self.deadline is not None and time.monotonic() > self.deadline:
            self.skipped += 1
            return []
        rows, page = [], 1
        try:
            while True:
                xml = self.fetch(f"{config.RTMS_BASE}/{config.RTMS_ENDPOINTS[kind]}", {
                    "serviceKey": os.environ.get("DATA_GO_KR_SERVICE_KEY", ""),
                    "LAWD_CD": sgg, "DEAL_YMD": ym, "numOfRows": 1000, "pageNo": page})
                got, total = parse_trades(xml, kind, sgg)
                rows += got
                if page * 1000 >= total:
                    break
                page += 1
        except ValueError as e:  # 인증·권한 오류: 이 유형은 이번 실행에서 더 부르지 않는다
            self.broken.add(kind)
            self._warn(f"{KIND_KO[kind]} 실거래가를 받지 못했습니다: {e}")
            return []
        except Exception as e:
            self._warn(f"{KIND_KO[kind]} {sgg} {ym} 실거래가 오류: {e}")
            self.cache[key] = []  # 같은 실행 안에서는 다시 요청하지 않는다
            with self._lock:
                self._fails_in_row += 1
                if not self.down and self._fails_in_row >= config.TRADES_DOWN_AFTER:
                    self.down = True
                    self._warn(f"실거래가 서버가 {self._fails_in_row}번 연달아 응답하지 않아 이번 실행에서는 조회를 멈춥니다.")
            return []
        with self._lock:
            self._fails_in_row = 0
        self.cache[key] = rows
        return rows

    def prefetch(self, kind: str, sggs, today: str, months: int = config.MONTHS,
                 workers: int = config.TRADE_WORKERS) -> None:
        jobs = [(kind, g, ym) for g in sggs for ym in recent_months(today, months)
                if (kind, g, ym) not in self.cache]
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(lambda j: self.month(*j), jobs))

    def recent(self, kind: str, sgg: str, today: str, months: int = config.MONTHS) -> list[dict]:
        return [r for ym in recent_months(today, months) for r in self.month(kind, sgg, ym)]
