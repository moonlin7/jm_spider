"""Simple crawler with robots awareness and text extraction."""
from __future__ import annotations

import asyncio
import logging
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from dataclasses import dataclass
from html.parser import HTMLParser
from typing import Dict, List, Optional

try:  # Optional heavy dependency
    from crawl4ai import AsyncWebCrawler, CacheMode, CrawlerRunConfig
except Exception:  # pragma: no cover - handled gracefully at runtime
    AsyncWebCrawler = None  # type: ignore[assignment]
    CacheMode = None  # type: ignore[assignment]
    CrawlerRunConfig = None  # type: ignore[assignment]

logger = logging.getLogger(__name__)


@dataclass
class FetchResult:
    url: str
    status: int
    text: str
    fetched_at: float


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._texts: List[str] = []
        self._skip = False

    def handle_starttag(self, tag, attrs):  # type: ignore[override]
        if tag in {"script", "style", "noscript"}:
            self._skip = True

    def handle_endtag(self, tag):  # type: ignore[override]
        if tag in {"script", "style", "noscript"}:
            self._skip = False

    def handle_data(self, data):  # type: ignore[override]
        if not self._skip:
            text = data.strip()
            if text:
                self._texts.append(text)

    def get_text(self) -> str:
        return "\n".join(self._texts)


class Crawler:
    def __init__(
        self,
        timeout: float = 10.0,
        sleep: float = 1.0,
        respect_robots: bool = True,
        max_pages_per_domain: int = 3,
        engine: str = "urllib",
        user_agent: str = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36",
        fallback_to_urllib: bool = True,
    ) -> None:
        self.timeout = timeout
        self.sleep = sleep
        self.respect_robots = respect_robots
        self.max_pages_per_domain = max_pages_per_domain
        self.engine = engine
        self.user_agent = user_agent
        self.fallback_to_urllib = fallback_to_urllib
        self._robots_cache: Dict[str, urllib.robotparser.RobotFileParser] = {}

    def _allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parsed = urllib.parse.urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._robots_cache:
            rp = urllib.robotparser.RobotFileParser()
            rp.set_url(urllib.parse.urljoin(base, "/robots.txt"))
            try:
                rp.read()
            except Exception:  # noqa: BLE001
                rp = None
            self._robots_cache[base] = rp
        rp = self._robots_cache.get(base)
        if rp is None:
            return True
        try:
            return rp.can_fetch("*", url)
        except Exception:  # noqa: BLE001
            return True

    def _fetch_urllib(self, url: str) -> Optional[FetchResult]:
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": self.user_agent,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
            )
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                status = resp.getcode() or 0
                text = resp.read().decode(errors="ignore") if 200 <= status < 400 else ""
                return FetchResult(url=url, status=status, text=text, fetched_at=time.time())
        except Exception as exc:  # noqa: BLE001
            logger.warning("Fetch failed %s: %s", url, exc)
            return None
        finally:
            time.sleep(self.sleep)

    async def _crawl4ai_once(self, url: str):
        if AsyncWebCrawler is None or CrawlerRunConfig is None or CacheMode is None:
            raise RuntimeError("crawl4ai is not installed")
        cfg = CrawlerRunConfig(
            cache_mode=CacheMode.BYPASS,
            check_robots_txt=self.respect_robots,
            wait_until="domcontentloaded",
            page_timeout=int(self.timeout * 1000),
            verbose=False,
            log_console=False,
        )
        async with AsyncWebCrawler() as crawler:
            return await crawler.arun(url, config=cfg)

    def _fetch_crawl4ai(self, url: str) -> Optional[FetchResult]:
        try:
            result = asyncio.run(self._crawl4ai_once(url))
        except RuntimeError as exc:  # event loop already running
            try:
                loop = asyncio.get_event_loop()
                result = loop.run_until_complete(self._crawl4ai_once(url))
            except Exception:  # noqa: BLE001
                logger.warning("crawl4ai fetch failed %s: %s", url, exc)
                return None
        except Exception as exc:  # noqa: BLE001
            logger.warning("crawl4ai fetch failed %s: %s", url, exc)
            return None

        if result is None:
            return None
        status = getattr(result, "status_code", 200) or 0
        text = getattr(result, "html", "") or ""
        fetched_at = time.time()
        return FetchResult(url=url, status=status, text=text, fetched_at=fetched_at)

    def fetch(self, url: str) -> Optional[FetchResult]:
        if not self._allowed(url):
            logger.info("Blocked by robots: %s", url)
            return None
        if self.engine == "crawl4ai":
            res = self._fetch_crawl4ai(url)
            if res:
                return res
            if not self.fallback_to_urllib:
                return None
            logger.info("Falling back to urllib for %s", url)
        return self._fetch_urllib(url)

    def extract_text(self, html: str) -> str:
        parser = _TextExtractor()
        parser.feed(html)
        return parser.get_text()

    def crawl_domain(self, domain: str, paths: Optional[List[str]] = None) -> List[FetchResult]:
        paths = paths or ["/", "/about", "/contact", "/join", "/franchise", "/faq", "/legal", "/statement", "/disclaimer"]
        results: List[FetchResult] = []
        parsed_domain = domain
        if not parsed_domain.startswith("http"):
            parsed_domain = "https://" + parsed_domain
        base = parsed_domain.rstrip("/")
        for path in paths[: self.max_pages_per_domain]:
            url = urllib.parse.urljoin(base + "/", path.lstrip("/"))
            res = self.fetch(url)
            if res:
                results.append(res)
        return results
