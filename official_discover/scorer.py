"""Explainable scoring rules for domains."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Dict

from .features import FieldEvidence, BLACKLIST_DOMAINS, PENALTY_WORDS


@dataclass
class ScoreBreakdown:
    domain: str
    score: float
    reasons: List[str] = field(default_factory=list)
    decision: str = "unknown"


RULE_WEIGHTS = {
    "weak_serp_official": 0.05,
    "strong_unique_statement": 0.45,
    "statement_match_domain": 0.20,
    "hotline": 0.15,
    "hotline_match": 0.10,
    "company": 0.15,
    "icp_or_uscc": 0.10,
    "penalty_fast_join": -0.70,
    "serp_join_bias": -0.25,
}


@dataclass
class DomainContext:
    domain: str
    serp_hits: List[Dict[str, str]]
    evidences: List[FieldEvidence]
    penalty_hits: List[str]
    strong_statements: List[str]
    regional: bool = False
    blacklist_hit: bool = False


def score_domain(ctx: DomainContext) -> ScoreBreakdown:
    score = 0.0
    reasons: List[str] = []
    # weak signal from serp title
    for hit in ctx.serp_hits:
        snippet = (hit.get("title", "") + hit.get("snippet", "")).lower()
        if "官网" in snippet:
            score += RULE_WEIGHTS["weak_serp_official"]
            reasons.append("SERP contains 官网")
        if any(word in snippet for word in ["加盟", "招商", "火爆招商"]):
            score += RULE_WEIGHTS["serp_join_bias"]
            reasons.append("SERP shows join bias")
    # penalties from domain blacklist
    if any(bad in ctx.domain for bad in BLACKLIST_DOMAINS):
        score += RULE_WEIGHTS["penalty_fast_join"]
        reasons.append("Domain blacklisted for join spam")
    # evidence features
    hotline_values = [e for e in ctx.evidences if e.field == "hotline_400"]
    company_values = [e for e in ctx.evidences if e.field == "company_name"]
    icp_values = [e for e in ctx.evidences if e.field in {"icp", "uscc"}]
    stmt_values = [e for e in ctx.evidences if e.field == "anti_fraud_statement"]

    if stmt_values:
        score += RULE_WEIGHTS["strong_unique_statement"]
        reasons.append("Anti-fraud/unique statement present")
        for stmt in stmt_values:
            if stmt.value.replace("www.", "") == ctx.domain.replace("www.", ""):
                score += RULE_WEIGHTS["statement_match_domain"]
                reasons.append("Statement domain matches")
                break
    if hotline_values:
        score += RULE_WEIGHTS["hotline"]
        reasons.append("Hotline found")
    if company_values:
        score += RULE_WEIGHTS["company"]
        reasons.append("Company name found")
    if icp_values:
        score += RULE_WEIGHTS["icp_or_uscc"]
        reasons.append("ICP/USCC found")

    if ctx.penalty_hits:
        score += RULE_WEIGHTS["penalty_fast_join"]
        reasons.append("Join spam content detected: " + ",".join(ctx.penalty_hits))

    # clip to [0,1]
    score = max(0.0, min(1.0, score))
    decision = "likely_non_official"
    if score >= 0.75 and stmt_values and company_values:
        decision = "official_high_conf"
    elif score >= 0.45:
        decision = "greylist_need_verify"

    return ScoreBreakdown(domain=ctx.domain, score=score, reasons=reasons, decision=decision)
