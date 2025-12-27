import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pytest

from official_discover.crawler import Crawler


@pytest.mark.network
def test_fetch_mxbc_homepage():
    crawler = Crawler(timeout=10, sleep=0, respect_robots=False, max_pages_per_domain=1)
    result = crawler.fetch("https://www.mxbc.com/")
    if result is None or result.status >= 400:
        pytest.skip("homepage not reachable in current network sandbox")
    assert len(result.text) > 1000, "homepage should return substantial HTML"
    assert "蜜雪冰城" in result.text or "MXBC" in result.text

    # also ensure crawl_domain aggregates the fetch result
    crawl_results = crawler.crawl_domain("www.mxbc.com", paths=["/"])
    if not crawl_results:
        pytest.skip("crawl_domain blocked in current environment")
    assert crawl_results[0].status == 200
    assert len(crawl_results[0].text) == len(result.text)
