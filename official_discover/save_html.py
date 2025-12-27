"""Utility to fetch a page and save raw HTML for inspection."""
from __future__ import annotations

import argparse
import logging
import json
from pathlib import Path

from .crawler import Crawler
from .extract_saved import extract_features_from_html

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Fetch a URL and save its HTML")
    parser.add_argument("--url", required=True, help="URL to fetch")
    parser.add_argument("--out", required=True, help="Path to save HTML")
    parser.add_argument(
        "--extract-out",
        help="If set, run feature extraction on the fetched HTML and save JSON to this path",
    )
    parser.add_argument("--timeout", type=float, default=10.0, help="Request timeout")
    parser.add_argument("--sleep", type=float, default=1.0, help="Sleep after request")
    parser.add_argument(
        "--crawler-engine",
        choices=["urllib", "crawl4ai"],
        default="urllib",
        help="Fetcher backend",
    )
    parser.add_argument(
        "--respect-robots",
        type=lambda x: str(x).lower() == "true",
        default=True,
        help="Whether to obey robots.txt",
    )
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)

    crawler = Crawler(
        timeout=args.timeout,
        sleep=args.sleep,
        respect_robots=args.respect_robots,
        engine=args.crawler_engine,
    )
    result = crawler.fetch(args.url)
    if not result:
        raise SystemExit(f"Failed to fetch {args.url}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(result.text, encoding="utf-8", errors="ignore")
    logger.info("Saved HTML from %s to %s (status %s)", args.url, out_path, result.status)

    if args.extract_out:
        extract_path = Path(args.extract_out)
        extract_path.parent.mkdir(parents=True, exist_ok=True)
        features = extract_features_from_html(
            result.text,
            url=args.url,
            crawler_engine=args.crawler_engine,
        )
        extract_path.write_text(json.dumps(features, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("Saved extracted features to %s", extract_path)


if __name__ == "__main__":
    main()
