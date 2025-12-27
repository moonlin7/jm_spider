"""CLI entry point."""
from __future__ import annotations

import argparse
import json
import logging

from .pipeline import run_pipeline, export_weak_supervision, save_json

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Brand official source discovery")
    parser.add_argument("--brand", required=False, help="Brand name")
    parser.add_argument("--holding", default="", help="Holding company name")
    parser.add_argument("--endpoint", default=None, help="Internal search endpoint")
    parser.add_argument("--out", default="out.json", help="Output JSON path")
    parser.add_argument("--max-results", type=int, default=10)
    parser.add_argument("--topk-domains", type=int, default=5)
    parser.add_argument("--max-pages-per-domain", type=int, default=3)
    parser.add_argument("--sleep", type=float, default=1.0)
    parser.add_argument("--timeout", type=float, default=10.0)
    parser.add_argument("--respect-robots", type=lambda x: str(x).lower() == "true", default=True)
    parser.add_argument("--crawler-engine", choices=["urllib", "crawl4ai"], default="urllib")
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--brands-file", help="Run weak supervision export for brands.txt")
    parser.add_argument("--train-out", help="train.jsonl output path when exporting")
    return parser


def main(argv: list[str] | None = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    if args.brands_file:
        with open(args.brands_file, "r", encoding="utf-8") as f:
            brands = [line.strip() for line in f if line.strip()]
        dataset = export_weak_supervision(
            brands,
            holding=args.holding,
            endpoint=args.endpoint,
            max_results=args.max_results,
            topk_domains=args.topk_domains,
            max_pages_per_domain=args.max_pages_per_domain,
            sleep=args.sleep,
            timeout=args.timeout,
            respect_robots=args.respect_robots,
            crawler_engine=args.crawler_engine,
        )
        train_out = args.train_out or "train.jsonl"
        with open(train_out, "w", encoding="utf-8") as f:
            for row in dataset:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        logger.info("Exported %d samples to %s", len(dataset), train_out)
        return

    if not args.brand:
        parser.error("--brand is required when not exporting dataset")

    result = run_pipeline(
        brand=args.brand,
        holding=args.holding,
        endpoint=args.endpoint,
        max_results=args.max_results,
        topk_domains=args.topk_domains,
        max_pages_per_domain=args.max_pages_per_domain,
        sleep=args.sleep,
        timeout=args.timeout,
        respect_robots=args.respect_robots,
        crawler_engine=args.crawler_engine,
    )
    save_json(result, args.out)
    logger.info("Saved result to %s", args.out)


if __name__ == "__main__":
    main()
