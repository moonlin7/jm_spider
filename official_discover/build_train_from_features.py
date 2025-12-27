"""Build train.jsonl from saved feature JSON files."""
from __future__ import annotations

import argparse
import json
import logging
import urllib.parse
from pathlib import Path
from typing import Iterable, List, Tuple

logger = logging.getLogger(__name__)


def load_feature_file(path: Path) -> Tuple[str, dict, List[dict], float]:
    """Load a saved feature JSON and normalize core fields."""
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    domain = data.get("domain") or urllib.parse.urlparse(data.get("url", "")).netloc
    features = data.get("extracted_fields", {})
    evidences = data.get("evidences", [])
    score = data.get("score", 1.0 if features else 0.5)
    return domain, features, evidences, score


def build_samples(pairs: Iterable[Tuple[str, Path]], label: str = "official_high_conf") -> List[dict]:
    """Convert (brand, path) pairs into weak-supervision samples."""
    samples: List[dict] = []
    for brand, path in pairs:
        domain, features, evidences, score = load_feature_file(path)
        samples.append(
            {
                "brand": brand,
                "domain": domain,
                "features": features,
                "label": label,
                "score": score,
                "evidences": evidences,
            }
        )
    return samples


def parse_pair(arg: str) -> Tuple[str, Path]:
    if "=" not in arg:
        raise argparse.ArgumentTypeError("Expected brand=path")
    brand, path_str = arg.split("=", 1)
    path = Path(path_str)
    if not path.exists():
        raise argparse.ArgumentTypeError(f"File not found: {path}")
    return brand, path


def main(argv: List[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Build train.jsonl from feature dumps")
    parser.add_argument("--pair", action="append", required=True, help="brand=feature_json path", type=parse_pair)
    parser.add_argument("--out", default="train.jsonl", help="Output train.jsonl path")
    parser.add_argument("--label", default="official_high_conf", help="Label to assign (default official_high_conf)")
    args = parser.parse_args(argv)

    samples = build_samples(args.pair, label=args.label)
    with open(args.out, "w", encoding="utf-8") as f:
        for row in samples:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    logger.info("Wrote %d samples to %s", len(samples), args.out)


if __name__ == "__main__":
    main()
