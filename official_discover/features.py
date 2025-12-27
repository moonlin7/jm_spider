"""Feature extraction and heuristic detections."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Dict, List, Optional

from .crawler import FetchResult, Crawler

REGEXES = {
    "hotline_400": re.compile(r"400\s*-?\s*\d{3}\s*-?\s*\d{4}"),
    "email": re.compile(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "icp": re.compile(r"ICP\s*备?\s*\d{4,}\s*号?\d*", re.IGNORECASE),
    "uscc": re.compile(r"[0-9A-Z]{18}"),
    "company_name": re.compile(r"[\u4e00-\u9fa5A-Za-z0-9（）()·]{2,30}(?:有限责任公司|有限公司|集团|公司)"),
}

PENALTY_WORDS = [
    "招商加盟",
    "火爆招商",
    "项目库",
    "排行榜",
    "一键获取资料",
    "立即咨询",
    "加盟电话",
    "品牌大全",
]

BLACKLIST_DOMAINS = ["jiameng", "zhaoshang", "91jm", "3158", "78.cn", "jiameng.com"]

REGIONAL_KEYWORDS = ["马来西亚", "新加坡", "印尼", "越南", "地区官方", "regional"]


@dataclass
class FieldEvidence:
    field: str
    value: str
    source_url: str
    snippet: str
    fetched_at: float
    extractor: str
    dom_path: Optional[str] = None


@dataclass
class PageAnalysis:
    url: str
    text: str
    evidences: List[FieldEvidence]
    penalty_hits: List[str]
    strong_statements: List[str]
    regional: bool


def extract_fields(text: str, url: str, extractor: str = "regex", max_per_field: int = 5) -> List[FieldEvidence]:
    """Extract structured fields with light normalization and de-duplication.

    The previous implementation emitted every regex hit, which could flood the
    evidence list. We now cap per-field hits and normalize values to reduce
    duplicates and noisy fragments (especially for company names).
    """

    evidences: List[FieldEvidence] = []
    seen: Dict[str, set] = {name: set() for name in REGEXES}
    for name, pattern in REGEXES.items():
        for match in pattern.findall(text):
            value = _normalize_value(name, match)
            if not value or value in seen[name]:
                continue
            seen[name].add(value)
            evidences.append(
                FieldEvidence(
                    field=name,
                    value=value,
                    source_url=url,
                    snippet=_surrounding(text, match),
                    fetched_at=time.time(),
                    extractor=extractor,
                )
            )
            if len(seen[name]) >= max_per_field:
                break
    return evidences


def detect_unique_statement(text: str, domain: str) -> Optional[FieldEvidence]:
    pattern = re.compile(r"唯一(官网|官方网站)[^\n]{0,20}?([A-Za-z0-9.-]+\.[A-Za-z]{2,})")
    m = pattern.search(text)
    if not m:
        return None
    claimed = m.group(2)
    match_domain = claimed.replace("www.", "") == domain.replace("www.", "")
    return FieldEvidence(
        field="anti_fraud_statement",
        value=claimed,
        source_url="",
        snippet=_surrounding(text, m.group(0)),
        fetched_at=time.time(),
        extractor="unique_statement" + ("_match" if match_domain else ""),
    )


def detect_penalties(text: str) -> List[str]:
    hits = []
    for word in PENALTY_WORDS:
        if word in text:
            hits.append(word)
    return hits


def analyze_page(crawler: Crawler, fetch_result: FetchResult, domain: str) -> PageAnalysis:
    text = crawler.extract_text(fetch_result.text)
    evidences = extract_fields(text, fetch_result.url)
    stmt = detect_unique_statement(text, domain)
    strong_statements = [stmt.value] if stmt else []
    if stmt:
        evidences.append(stmt)
    penalties = detect_penalties(text)
    regional = any(word in text for word in REGIONAL_KEYWORDS)
    return PageAnalysis(
        url=fetch_result.url,
        text=text,
        evidences=evidences,
        penalty_hits=penalties,
        strong_statements=strong_statements,
        regional=regional,
    )


def _normalize_value(field: str, value: str) -> str:
    cleaned = value.strip()
    if field == "hotline_400":
        digits = re.sub(r"\D", "", cleaned)
        if len(digits) == 11 and digits.startswith("400"):
            cleaned = f"400-{digits[3:6]}-{digits[6:]}"
        else:
            cleaned = cleaned.replace(" ", "")
    if field == "icp":
        cleaned = cleaned.upper()
    if field == "uscc":
        cleaned = cleaned.upper()
    if field == "company_name":
        cleaned = cleaned.strip("，。,./\\\n")
        if len(cleaned) < 4:
            return ""
    if len(cleaned) > 80:
        return ""
    return cleaned


def _surrounding(text: str, match: str, window: int = 80) -> str:
    idx = text.find(match)
    if idx == -1:
        return match
    start = max(0, idx - window)
    end = min(len(text), idx + len(match) + window)
    return text[start:end]
