"""End-to-end pipeline for brand official discovery."""
from __future__ import annotations

import json
import logging
import urllib.parse
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional

from .crawler import Crawler
from .features import PageAnalysis, analyze_page, FieldEvidence
from .scorer import score_domain, DomainContext
from .search_adapters import get_adapter

logger = logging.getLogger(__name__)


@dataclass
class Candidate:
    domain: str
    domain_type: str
    score: float
    decision: str
    reasons: List[str]
    extracted: Dict[str, List[str]]
    evidences: List[Dict]



def normalize_domain(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if not parsed.netloc:
        return url.replace("http://", "").replace("https://", "").split("/")[0]
    return parsed.netloc


def run_pipeline(
    brand: str,
    holding: str = "",
    endpoint: Optional[str] = None,
    max_results: int = 10,
    topk_domains: int = 5,
    max_pages_per_domain: int = 3,
    sleep: float = 1.0,
    timeout: float = 10.0,
    respect_robots: bool = True,
    crawler_engine: str = "urllib",
) -> Dict:
    adapter = get_adapter(endpoint)
    query = brand
    if holding:
        query = f"{brand} {holding} 官网"
    serp_results = adapter.search(query, max_results=max_results)
    grouped: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    for res in serp_results:
        domain = normalize_domain(res.get("link", ""))
        grouped[domain].append(res)
    domains = list(grouped.keys())[:topk_domains]

    crawler = Crawler(
        timeout=timeout,
        sleep=sleep,
        respect_robots=respect_robots,
        max_pages_per_domain=max_pages_per_domain,
        engine=crawler_engine,
    )
    candidates: List[Candidate] = []
    all_field_evidences: List[FieldEvidence] = []
    third_party_pool: List[Dict] = []

    for domain in domains:
        pages = crawler.crawl_domain(domain)
        analyses: List[PageAnalysis] = [analyze_page(crawler, p, domain) for p in pages]
        evidences = [ev for a in analyses for ev in a.evidences]
        penalty_hits = [hit for a in analyses for hit in a.penalty_hits]
        strong_statements = [s for a in analyses for s in a.strong_statements]
        regional = any(a.regional for a in analyses)

        ctx = DomainContext(
            domain=domain,
            serp_hits=grouped[domain],
            evidences=evidences,
            penalty_hits=penalty_hits,
            strong_statements=strong_statements,
            regional=regional,
        )
        breakdown = score_domain(ctx)

        extracted: Dict[str, List[str]] = defaultdict(list)
        for ev in evidences:
            if ev.value not in extracted[ev.field]:
                extracted[ev.field].append(ev.value)
        domain_type = "official_global"
        if regional:
            domain_type = "official_regional"
        if breakdown.score < 0.45 or breakdown.decision == "likely_non_official":
            domain_type = "third_party"
        candidates.append(
            Candidate(
                domain=domain,
                domain_type=domain_type,
                score=breakdown.score,
                decision=breakdown.decision,
                reasons=breakdown.reasons,
                extracted=extracted,
                evidences=[ev.__dict__ for ev in evidences],
            )
        )
        all_field_evidences.extend(evidences)
        if domain_type == "third_party":
            third_party_pool.append(
                {
                    "domain": domain,
                    "decision": breakdown.decision,
                    "score": breakdown.score,
                    "evidences": [ev.__dict__ for ev in evidences],
                }
            )

    selected = None
    if candidates:
        candidates_sorted = sorted(candidates, key=lambda c: c.score, reverse=True)
        selected = candidates_sorted[0].domain
        candidates = candidates_sorted

    extracted_fields: Dict[str, List[str]] = defaultdict(list)
    for ev in all_field_evidences:
        if ev.value not in extracted_fields[ev.field]:
            extracted_fields[ev.field].append(ev.value)

    evidence_chain: Dict[str, List[Dict]] = defaultdict(list)
    for ev in all_field_evidences:
        evidence_chain[ev.field].append({
            "source_url": ev.source_url,
            "snippet": ev.snippet,
            "fetched_at": ev.fetched_at,
            "extractor": ev.extractor,
            "dom_path": ev.dom_path,
        })

    return {
        "brand": brand,
        "holding": holding,
        "selected_official_domain": selected,
        "candidate_domains": [c.__dict__ for c in candidates],
        "extracted_fields": extracted_fields,
        "evidence_chain": evidence_chain,
        "candidate_pool_third_party": third_party_pool,
    }


def export_weak_supervision(brands: List[str], **kwargs) -> List[Dict]:
    dataset = []
    for brand in brands:
        result = run_pipeline(brand, **kwargs)
        for cand in result.get("candidate_domains", []):
            label = "official_high_conf" if cand.get("decision") == "official_high_conf" else "likely_non_official"
            if cand.get("decision") == "greylist_need_verify":
                continue
            dataset.append(
                {
                    "brand": brand,
                    "domain": cand.get("domain"),
                    "features": cand.get("extracted", {}),
                    "label": label,
                    "score": cand.get("score"),
                    "evidences": cand.get("evidences", []),
                }
            )
    return dataset


def save_json(data: Dict, path: str) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
