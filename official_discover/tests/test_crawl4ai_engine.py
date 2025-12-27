"""Tests for crawl4ai-backed fetcher without hitting the network."""
from __future__ import annotations

import types

from official_discover import crawler
from official_discover.crawler import Crawler


class _DummyResult:
    def __init__(self) -> None:
        self.html = "<html><body>ok</body></html>"
        self.status_code = 200


class _DummyCrawler:
    def __init__(self, *args, **kwargs) -> None:  # noqa: D401, ANN002
        pass

    async def __aenter__(self):  # noqa: D401
        return self

    async def __aexit__(self, exc_type, exc, tb):  # noqa: D401, ANN001, ANN201
        return False

    async def arun(self, url, config=None, **kwargs):  # noqa: D401, ANN001, ANN201
        self.last_url = url
        return _DummyResult()


def test_crawl4ai_engine_uses_async_backend(monkeypatch):
    monkeypatch.setattr(crawler, "AsyncWebCrawler", _DummyCrawler)
    monkeypatch.setattr(
        crawler,
        "CrawlerRunConfig",
        type("DummyCfg", (), {"__init__": lambda self, *a, **k: None}),
    )
    monkeypatch.setattr(crawler, "CacheMode", types.SimpleNamespace(BYPASS="bypass"))

    c = Crawler(engine="crawl4ai", respect_robots=False, sleep=0)
    result = c.fetch("https://example.com")

    assert result is not None
    assert "ok" in result.text
    assert result.status == 200
