"""거리 계산과 네이버 지도 좌표 변환."""
import json
import math
import os
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import config, http

EARTH_KM = 6371.0088


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(a))


def ring_points(lat: float, lng: float, radius_km: float, n: int = 8) -> list[tuple[float, float]]:
    """중심에서 radius_km 떨어진 둘레 위의 점 n개."""
    pts = []
    for i in range(n):
        b = 2 * math.pi * i / n
        dlat = radius_km / EARTH_KM * math.cos(b)
        dlng = radius_km / (EARTH_KM * math.cos(math.radians(lat))) * math.sin(b)
        pts.append((lat + math.degrees(dlat), lng + math.degrees(dlng)))
    return pts


class Geocoder:
    """네이버 지도 API. 결과는 파일에 캐시해서 다음 실행 때 다시 부르지 않는다."""

    def __init__(self, cache_path: Path, fetch=http.fetch):
        self.cache_path = Path(cache_path)
        self.fetch = fetch
        self.cache = json.loads(self.cache_path.read_text()) if self.cache_path.exists() else {}
        self.headers = {
            "x-ncp-apigw-api-key-id": os.environ.get("NAVER_MAP_CLIENT_ID", ""),
            "x-ncp-apigw-api-key": os.environ.get("NAVER_MAP_CLIENT_SECRET", ""),
            "Accept": "application/json",
        }
        self.failures = 0
        self.skipped = 0
        self.denied: set[str] = set()  # 권한 오류가 난 API ("geocode", "reverse")
        self.deadline = None  # time.monotonic() 값. 지나면 캐시에 없는 주소는 건너뛴다.

    def save(self):
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        self.cache_path.write_text(json.dumps(self.cache, ensure_ascii=False, indent=0))

    def geocode(self, address: str) -> tuple[float, float] | None:
        key = "g:" + address
        if key in self.cache:
            return tuple(self.cache[key]) if self.cache[key] else None
        if "geocode" in self.denied:
            return None
        if self.deadline is not None and time.monotonic() > self.deadline:
            self.skipped += 1
            return None
        result = None
        try:
            d = json.loads(self.fetch(config.NAVER_GEOCODE, {"query": address}, self.headers))
            addrs = d.get("addresses") or []
            if addrs:
                result = (float(addrs[0]["y"]), float(addrs[0]["x"]))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                self.denied.add("geocode")
            self.failures += 1
            return None
        except Exception:
            self.failures += 1
            return None  # 실패는 캐시하지 않는다 (다음에 다시 시도)
        self.cache[key] = list(result) if result else None
        return result

    def geocode_many(self, addresses, workers: int = config.WORKERS) -> dict:
        """여러 주소를 동시에 변환. {주소: 좌표 또는 None}"""
        todo = list(dict.fromkeys(addresses))
        with ThreadPoolExecutor(workers) as ex:
            return dict(zip(todo, ex.map(self.geocode, todo)))

    def region(self, lat: float, lng: float) -> tuple[str, str] | None:
        """좌표가 속한 (시군구코드 5자리, '경기도 수원시 권선구')."""
        key = f"r:{lat:.4f},{lng:.4f}"
        if key in self.cache:
            return tuple(self.cache[key]) if self.cache[key] else None
        if "reverse" in self.denied:
            return None
        try:
            d = json.loads(self.fetch(config.NAVER_REVERSE, {
                "coords": f"{lng},{lat}", "orders": "legalcode", "output": "json"}, self.headers))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403):
                self.denied.add("reverse")
            self.failures += 1
            return None
        except Exception:
            self.failures += 1
            return None
        result = None
        for r in d.get("results") or []:
            code = r.get("code", {}).get("id", "")
            reg = r.get("region", {})
            if len(code) >= 5:
                names = [reg.get(f"area{i}", {}).get("name", "") for i in (1, 2)]
                result = (code[:5], " ".join(n for n in names if n))
                break
        self.cache[key] = list(result) if result else None
        return result

    def regions_within(self, lat: float, lng: float, radius_km: float) -> dict[str, str]:
        """반경 안에 걸치는 시군구들 {코드: 이름}."""
        out = {}
        for p in [(lat, lng)] + ring_points(lat, lng, radius_km) + ring_points(lat, lng, radius_km / 2):
            r = self.region(*p)
            if r:
                out[r[0]] = r[1]
        return out
