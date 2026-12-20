import threading
import time
import urllib.request

import pytest

from collector import http


def test_hard_limit_abandons_stuck_request(monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: threading.Event().wait(5))
    monkeypatch.setattr(http.time, "sleep", lambda s: None)  # 재시도 대기 생략
    t = time.monotonic()
    with pytest.raises(TimeoutError):
        http.fetch("https://example.invalid", retries=2, hard_limit=0.2)
    assert time.monotonic() - t < 2
