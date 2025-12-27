"""Gold GT Extractor: crawl an official site with crawl4ai and emit gold JSON."""
from __future__ import annotations

import argparse
import json
import logging
import re
import urllib.parse
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from typing import Dict, Iterable, List, Optional, Set, Tuple

from .crawler import Crawler, FetchResult

logger = logging.getLogger(__name__)


@dataclass
class PageContent:
    url: str
    html: str
    text: str
    title: str
    type: str


JOIN_KEYWORDS = ["加盟", "招商", "join", "franchise", "合作", "开店", "申请"]
CONTACT_KEYWORDS = ["联系", "contact", "客服", "电话", "热线"]
ABOUT_KEYWORDS = ["关于", "about"]
LEGAL_KEYWORDS = ["协议", "条款", "隐私", "法律", "免责声明", "声明", "policy", "terms", "反诈", "防诈骗"]
ANTI_FRAUD_WORDS = ["唯一官网", "唯一电话", "谨防冒用", "未授权第三方", "防诈骗", "反诈骗", "严正声明"]


class _AnchorExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: List[Tuple[str, str]] = []
        self._current_href: Optional[str] = None
        self._current_text: List[str] = []

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, str | None]]):  # type: ignore[override]
        if tag.lower() == "a":
            href = None
            for k, v in attrs:
                if k.lower() == "href":
                    href = v
                    break
            self._current_href = href
            self._current_text = []

    def handle_endtag(self, tag: str):  # type: ignore[override]
        if tag.lower() == "a" and self._current_href:
            text = "".join(self._current_text).strip()
            self.links.append((self._current_href, text))
            self._current_href = None
            self._current_text = []

    def handle_data(self, data: str):  # type: ignore[override]
        if self._current_href is not None:
            self._current_text.append(data)


def _extract_title(html: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html, re.IGNORECASE | re.DOTALL)
    return m.group(1).strip() if m else ""


class GoldGTExtractor:
    """Crawl a single official site with crawl4ai and emit GT JSON."""

    def __init__(
        self,
        max_pages: int = 20,
        max_depth: int = 3,
        respect_robots: bool = True,
        timeout: float = 15.0,
        sleep: float = 1.0,
    ) -> None:
        self.max_pages = max_pages
        self.max_depth = max_depth
        self.respect_robots = respect_robots
        self.timeout = timeout
        self.sleep = sleep
        self.crawler = Crawler(
            timeout=timeout,
            sleep=sleep,
            respect_robots=respect_robots,
            engine="crawl4ai",
            fallback_to_urllib=False,
        )

    def run(self, official_site_url: str) -> Dict:
        pages, redirect_chain = self.crawl_site(official_site_url)
        return assemble_gold_output(official_site_url, pages, redirect_chain)

    def crawl_site(self, official_site_url: str) -> Tuple[List[PageContent], List[str]]:
        queue: List[Tuple[str, int]] = [(official_site_url, 0)]
        seen: Set[str] = set()
        pages: List[PageContent] = []
        redirect_chain: List[str] = []
        primary_domain = urllib.parse.urlparse(official_site_url).netloc

        while queue and len(pages) < self.max_pages:
            url, depth = queue.pop(0)
            if url in seen or depth > self.max_depth:
                continue
            seen.add(url)
            res = self.crawler.fetch(url)
            if not res:
                continue
            if res.url != url:
                redirect_chain.append(res.url)
            page = self._build_page(res)
            pages.append(page)
            for link, _ in self._discover_links(page.html, url, primary_domain):
                if len(pages) + len(queue) >= self.max_pages:
                    break
                queue.append((link, depth + 1))
        return pages, redirect_chain

    def _build_page(self, fetch: FetchResult) -> PageContent:
        title = _extract_title(fetch.text)
        text = self.crawler.extract_text(fetch.text)
        ptype = classify_page(fetch.url, title, text)
        return PageContent(url=fetch.url, html=fetch.text, text=text, title=title, type=ptype)

    def _discover_links(self, html: str, base_url: str, primary_domain: str) -> List[Tuple[str, str]]:
        extractor = _AnchorExtractor()
        extractor.feed(html)
        links: List[Tuple[str, str]] = []
        for href, text in extractor.links:
            if not href:
                continue
            normalized = urllib.parse.urljoin(base_url, href)
            parsed = urllib.parse.urlparse(normalized)
            if parsed.scheme not in {"http", "https"}:
                continue
            if not _same_domain(primary_domain, parsed.netloc):
                continue
            ltype = classify_link(href, text)
            if ltype is None:
                continue
            links.append((normalized, ltype))
        return links


def classify_link(href: str, text: str) -> Optional[str]:
    lower = (text or href).lower()
    if any(k in lower for k in ["join", "franchise", "apply"]):
        return "join"
    if any(k in text for k in JOIN_KEYWORDS):
        return "join"
    if any(k in lower for k in ["contact", "service"]):
        return "contact"
    if any(k in text for k in CONTACT_KEYWORDS):
        return "contact"
    if any(k in lower for k in ["about"]):
        return "about"
    if any(k in text for k in ABOUT_KEYWORDS):
        return "about"
    if any(k in text for k in LEGAL_KEYWORDS) or any(k in lower for k in ["policy", "terms", "privacy"]):
        return "legal"
    return None


def classify_page(url: str, title: str, text: str) -> str:
    for kw in JOIN_KEYWORDS:
        if kw in url or kw in title or kw in text[:200]:
            return "join"
    for kw in CONTACT_KEYWORDS:
        if kw in url or kw in title or kw in text[:200]:
            return "contact"
    for kw in ABOUT_KEYWORDS:
        if kw in url or kw in title:
            return "about"
    if any(kw in url or kw in title for kw in LEGAL_KEYWORDS):
        return "legal"
    if any(w in text for w in ANTI_FRAUD_WORDS):
        return "anti_fraud"
    return "home" if "home" in url or not url else "other"


PHONE_REGEX = re.compile(r"(?:400[- ]?\d{3}[- ]?\d{4}|1[3-9]\d{9}|\d{3,4}-\d{7,8})")
EMAIL_REGEX = re.compile(r"[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
AMOUNT_REGEX = re.compile(r"(\d+(?:\.\d+)?)(万|万元|元|%|％)")


def assemble_gold_output(official_site_url: str, pages: List[PageContent], redirect_chain: List[str]) -> Dict:
    primary_domain = urllib.parse.urlparse(official_site_url).netloc
    crawled_at = datetime.now(timezone.utc).isoformat()
    contacts = _extract_contacts(pages)
    anti_fraud = _extract_anti_fraud(pages)
    status = _infer_franchise_status(pages)
    requirements = _extract_requirements(pages)
    steps = _extract_steps(pages)
    fees, total_investment = _extract_fees(pages)
    entrypoints = _extract_entrypoints(pages)
    risk_flags: List[str] = []
    missing_fields = _collect_missing_fields(contacts, fees, total_investment, entrypoints, status)

    return {
        "source": {
            "official_site_url": official_site_url,
            "crawled_at": crawled_at,
            "domains": {
                "primary_domain": primary_domain,
                "redirect_chain": redirect_chain,
            },
            "pages_crawled": [
                {"url": p.url, "title": p.title, "type": p.type or "other"} for p in pages
            ],
        },
        "brand": {"canonical_name": None, "aliases": [], "category": None},
        "official_entrypoints": entrypoints,
        "official_contacts": contacts,
        "franchise": {
            "status": status,
            "scope": None,
            "requirements": requirements,
            "process_steps": steps,
        },
        "fees": {
            "total_investment": total_investment,
            "fee_items": fees,
        },
        "anti_fraud_statements": anti_fraud,
        "risk_flags": risk_flags,
        "missing_fields": missing_fields,
    }


def _extract_contacts(pages: List[PageContent]) -> List[Dict]:
    contacts: List[Dict] = []
    seen: Set[Tuple[str, str]] = set()
    for p in pages:
        for m in PHONE_REGEX.findall(p.text):
            value = _normalize_phone(m)
            key = ("phone", value)
            if key in seen:
                continue
            seen.add(key)
            scope = "franchise" if "加盟" in _snippet(p.text, m) else "unknown"
            contacts.append(
                {
                    "type": "phone" if not value.startswith("400-") else "400",
                    "value": value,
                    "scope": scope,
                    "confidence": "high",
                    "evidence": [{"url": p.url, "snippet": _snippet(p.text, m)}],
                }
            )
        for m in EMAIL_REGEX.findall(p.text):
            key = ("email", m)
            if key in seen:
                continue
            seen.add(key)
            contacts.append(
                {
                    "type": "email",
                    "value": m,
                    "scope": "unknown",
                    "confidence": "medium",
                    "evidence": [{"url": p.url, "snippet": _snippet(p.text, m)}],
                }
            )
    return contacts


def _normalize_phone(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if digits.startswith("400") and len(digits) == 11:
        return f"400-{digits[3:6]}-{digits[6:]}"
    if len(digits) >= 11:
        return digits[:11]
    if "-" in value:
        return value
    if len(digits) >= 10:
        return digits
    return value


def _extract_anti_fraud(pages: List[PageContent]) -> List[Dict]:
    statements: List[Dict] = []
    seen: Set[str] = set()
    for p in pages:
        for word in ANTI_FRAUD_WORDS:
            if word in p.text:
                snippet = _snippet(p.text, word)
                if snippet in seen:
                    continue
                seen.add(snippet)
                statements.append(
                    {
                        "type": "warning" if "防" in word or "谨防" in word else "unique_official_site",
                        "content": snippet,
                        "confidence": "high",
                        "evidence": [{"url": p.url, "snippet": snippet}],
                    }
                )
    return statements


def _infer_franchise_status(pages: List[PageContent]) -> str:
    joined = "\n".join(p.text for p in pages)
    if re.search(r"不开放加盟|未授权加盟|仅直营", joined):
        return "closed"
    if re.search(r"加盟|招商", joined):
        return "open"
    return "unknown"


def _extract_requirements(pages: List[PageContent]) -> List[Dict]:
    reqs: List[Dict] = []
    seen: Set[str] = set()
    for p in pages:
        for line in _split_lines(p.text):
            if "条件" not in line and "需" not in line:
                continue
            content = line.strip()
            if content in seen:
                continue
            seen.add(content)
            reqs.append(
                {
                    "requirement_type": _guess_requirement_type(content),
                    "value": None,
                    "confidence": "medium",
                    "evidence": [{"url": p.url, "snippet": content}],
                }
            )
    return reqs


def _extract_steps(pages: List[PageContent]) -> List[Dict]:
    steps: List[Dict] = []
    step_no = 1
    for p in pages:
        for line in _split_lines(p.text):
            if re.match(r"^\d+\.\s*", line):
                content = re.sub(r"^\d+\.\s*", "", line).strip()
                steps.append(
                    {
                        "step": step_no,
                        "content": content,
                        "confidence": "medium",
                        "evidence": [{"url": p.url, "snippet": line.strip()}],
                    }
                )
                step_no += 1
            elif re.match(r"^第[一二三四五六七八九十]步", line):
                content = re.sub(r"^第[一二三四五六七八九十]步[:：]?", "", line).strip()
                steps.append(
                    {
                        "step": step_no,
                        "content": content,
                        "confidence": "medium",
                        "evidence": [{"url": p.url, "snippet": line.strip()}],
                    }
                )
                step_no += 1
    return steps


def _extract_fees(pages: List[PageContent]) -> Tuple[List[Dict], Dict]:
    fee_items: List[Dict] = []
    total_investment = {
        "amount_min": None,
        "amount_max": None,
        "currency": "CNY",
        "billing_period": "one_time",
        "approx": False,
        "exclusions": [],
        "conditions": [],
        "confidence": "low",
        "evidence": [],
    }
    seen_fee_snippets: Set[str] = set()
    for p in pages:
        for line in _split_lines(p.text):
            if "费" not in line and "投资" not in line:
                continue
            amounts = AMOUNT_REGEX.findall(line)
            approx = bool(re.search(r"约|左右|起", line))
            if "总投资" in line or "投资" in line:
                if amounts:
                    nums = [float(a[0]) for a in amounts]
                    total_investment.update(
                        {
                            "amount_min": min(nums),
                            "amount_max": max(nums),
                            "approx": approx,
                            "confidence": "medium",
                            "evidence": [{"url": p.url, "snippet": line.strip()}],
                        }
                    )
            fee_type = _guess_fee_type(line)
            evidence_entry = {"url": p.url, "snippet": line.strip()}
            if line.strip() in seen_fee_snippets:
                continue
            seen_fee_snippets.add(line.strip())
            if amounts:
                amount_min, amount_max = _amount_bounds(amounts)
                fee_items.append(
                    {
                        "fee_type": fee_type,
                        "amount": None if amount_min != amount_max else amount_min,
                        "amount_min": amount_min if amount_min != amount_max else None,
                        "amount_max": amount_max if amount_min != amount_max else None,
                        "currency": "CNY",
                        "billing_period": _billing_period(line),
                        "approx": approx,
                        "conditions": [],
                        "scope_note": None,
                        "confidence": "medium",
                        "evidence": [evidence_entry],
                    }
                )
            elif fee_type != "other":
                fee_items.append(
                    {
                        "fee_type": fee_type,
                        "amount": None,
                        "amount_min": None,
                        "amount_max": None,
                        "currency": "CNY",
                        "billing_period": "unknown",
                        "approx": False,
                        "conditions": [],
                        "scope_note": None,
                        "confidence": "low",
                        "evidence": [evidence_entry],
                    }
                )
    return fee_items, total_investment


def _guess_fee_type(line: str) -> str:
    mapping = {
        "加盟费": "franchise_fee",
        "品牌使用费": "franchise_fee",
        "保证金": "deposit",
        "管理费": "management_fee",
        "培训费": "training_fee",
        "设备": "equipment_fee",
        "装修": "decoration_fee",
        "物料": "materials_fee",
        "系统费": "system_fee",
        "提成": "royalty",
        "分成": "royalty",
    }
    for key, ftype in mapping.items():
        if key in line:
            return ftype
    return "other"


def _amount_bounds(amounts: Iterable[Tuple[str, str]]) -> Tuple[float, float]:
    vals = [float(num) for num, _unit in amounts]
    if not vals:
        return (0.0, 0.0)
    return (min(vals), max(vals))


def _billing_period(line: str) -> str:
    if "每年" in line or "年" in line and "费" in line and "每" in line:
        return "per_year"
    if "每月" in line or "月" in line and "每" in line:
        return "per_month"
    if "%" in line or "％" in line:
        return "percent_of_revenue"
    return "one_time"


def _extract_entrypoints(pages: List[PageContent]) -> List[Dict]:
    entries: List[Dict] = []
    added: Set[str] = set()
    for p in pages:
        if p.type in {"home", "join", "contact"}:
            etype = "join" if p.type == "join" else "contact" if p.type == "contact" else "home"
            if p.url in added:
                continue
            added.add(p.url)
            entries.append(
                {
                    "type": etype,
                    "url": p.url,
                    "confidence": "high",
                    "evidence": [{"url": p.url, "snippet": p.text[:140]}],
                }
            )
    return entries


def _collect_missing_fields(
    contacts: List[Dict],
    fees: List[Dict],
    total_investment: Dict,
    entrypoints: List[Dict],
    status: str,
) -> List[Dict]:
    missing: List[Dict] = []
    if not contacts:
        missing.append({"field_path": "official_contacts", "reason": "官网未披露联系方式或未被解析"})
    if not entrypoints:
        missing.append({"field_path": "official_entrypoints", "reason": "未找到官网内加盟/联系入口链接"})
    if not fees:
        missing.append({"field_path": "fees.fee_items[*].amount", "reason": "官网未披露具体金额或未找到加盟费用页面"})
    if total_investment.get("evidence") == []:
        missing.append({"field_path": "fees.total_investment", "reason": "官网未披露总投资口径"})
    if status == "unknown":
        missing.append({"field_path": "franchise.status", "reason": "官网未明确说明是否开放加盟"})
    return missing


def _snippet(text: str, match: str, window: int = 80) -> str:
    idx = text.find(match)
    if idx == -1:
        return text[:window]
    start = max(0, idx - window)
    end = min(len(text), idx + len(match) + window)
    return text[start:end]


def _split_lines(text: str) -> List[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


def _guess_requirement_type(content: str) -> str:
    if "资金" in content or "投资" in content:
        return "capital"
    if "面积" in content or "平方" in content:
        return "area"
    if "位置" in content or "商圈" in content:
        return "location"
    if "经验" in content or "从业" in content:
        return "experience"
    if "年龄" in content:
        return "age"
    return "other"


def _same_domain(primary: str, candidate: str) -> bool:
    if not candidate:
        return False
    if candidate == primary:
        return True
    return candidate.endswith("." + primary.lstrip("www."))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Gold GT extractor for an official site")
    parser.add_argument("--official-site-url", required=True, help="Official site URL to crawl")
    parser.add_argument("--out", default="gold_gt.json", help="Output JSON path")
    parser.add_argument("--max-pages", type=int, default=20, help="Maximum pages to crawl")
    parser.add_argument("--max-depth", type=int, default=3, help="Maximum depth to follow links")
    parser.add_argument("--respect-robots", type=lambda x: str(x).lower() == "true", default=True)
    parser.add_argument("--timeout", type=float, default=15.0)
    parser.add_argument("--sleep", type=float, default=1.0)
    return parser


def main(argv: Optional[List[str]] = None) -> None:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO)
    extractor = GoldGTExtractor(
        max_pages=args.max_pages,
        max_depth=args.max_depth,
        respect_robots=args.respect_robots,
        timeout=args.timeout,
        sleep=args.sleep,
    )
    try:
        result = extractor.run(args.official_site_url)
    except RuntimeError as exc:
        logger.error("Failed to run crawl: %s", exc)
        raise
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    logger.info("Saved gold GT JSON to %s", args.out)


if __name__ == "__main__":
    main()
