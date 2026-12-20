"""작은 HTTP 도우미. 테스트에서는 `fetch`를 바꿔 끼운다."""
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

HARD_LIMIT = 45  # 한 번의 요청이 이보다 오래 걸리면 포기 (서버가 응답을 질질 끄는 경우 대비)


def _open(req, timeout, hard_limit):
    box = {}

    def work():
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                box["body"] = r.read().decode("utf-8")
        except BaseException as e:  # noqa: BLE001 - 호출한 쪽으로 그대로 넘긴다
            box["error"] = e

    t = threading.Thread(target=work, daemon=True)  # 멈춘 요청이 프로그램 종료를 막지 않게
    t.start()
    t.join(hard_limit)
    if t.is_alive():
        raise TimeoutError(f"{hard_limit}초 안에 응답이 끝나지 않았어요")
    if "error" in box:
        raise box["error"]
    return box["body"]


def fetch(url: str, params: dict | None = None, headers: dict | None = None,
          timeout: float = 30, retries: int = 3, hard_limit: float = HARD_LIMIT) -> str:
    if params:
        url = url + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers=headers or {})
    last = None
    for attempt in range(retries):
        try:
            return _open(req, timeout, hard_limit)
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500:  # 권한·요청 오류는 다시 해도 같다
                raise
            last = e
        except Exception as e:  # 네트워크 오류는 잠깐 쉬고 다시 시도
            last = e
        time.sleep(2 * (attempt + 1))
    raise last
