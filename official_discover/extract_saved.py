"""Extract features from already-downloaded HTML pages."""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
from typing import Dict, Optional

from .crawler import Crawler, FetchResult
from .features import analyze_page


def _normalize_domain(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.netloc:
        return parsed.netloc.replace("www.", "")
    return url.replace("http://", "").replace("https://", "").split("/")[0].replace("www.", "")


def extract_features_from_html(
    html: str,
    url: str,
    domain: Optional[str] = None,
    *,
    crawler_engine: str = "urllib",
) -> Dict:
    """Run feature extraction against saved HTML content.

    Args:
        html: Raw HTML content.
        url: The URL the HTML was fetched from (used for evidence source).
        domain: Domain to compare against uniqueness statements. If omitted, it is
            inferred from the URL.
        crawler_engine: Passed to :class:`Crawler` for consistent text extraction
            behavior (rendered HTML already provided).
    Returns:
        A dict containing evidences, extracted fields, penalty hits, and flags.
    """

    domain = domain or _normalize_domain(url)
    crawler = Crawler(engine=crawler_engine)
    fetch_result = FetchResult(url=url, status=200, text=html, fetched_at=time.time())
    analysis = analyze_page(crawler, fetch_result, domain)

    extracted_fields: Dict[str, list] = {}
    for ev in analysis.evidences:
        extracted_fields.setdefault(ev.field, []).append(ev.value)

    return {
        "url": url,
        "domain": domain,
        "extracted_fields": extracted_fields,
        "evidences": [ev.__dict__ for ev in analysis.evidences],
        "penalty_hits": analysis.penalty_hits,
        "strong_statements": analysis.strong_statements,
        "regional": analysis.regional,
    }


def _cli():
    parser = argparse.ArgumentParser(description="Extract features from saved HTML.")
    parser.add_argument("--html", required=True, help="Path to saved HTML file")
    parser.add_argument("--url", required=True, help="Source URL of the HTML")
    parser.add_argument("--domain", help="Domain to compare uniqueness statements")
    parser.add_argument("--crawler-engine", default="urllib", help="Text extractor backend (for consistency)")
    parser.add_argument("--out", required=True, help="Output JSON path")
    args = parser.parse_args()

    with open(args.html, "r", encoding="utf-8", errors="ignore") as f:
        html = f.read()

    result = extract_features_from_html(
        html,
        url=args.url,
        domain=args.domain,
        crawler_engine=args.crawler_engine,
    )
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    _cli()
