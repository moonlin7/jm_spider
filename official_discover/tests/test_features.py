import sys
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from official_discover.features import extract_fields, detect_unique_statement, detect_penalties, FieldEvidence
from official_discover.scorer import score_domain, DomainContext


def test_regex_extraction():
    text = "联系我们：400-123-4567，邮箱 info@example.com，备案号 ICP 备 123456号，统一社会信用代码 91350211M000100Y1B，公司：某某有限公司"
    evidences = extract_fields(text, "http://example.com")
    fields = {e.field for e in evidences}
    assert {"hotline_400", "email", "icp", "uscc", "company_name"}.issubset(fields)


def test_unique_statement_detection_matches_domain():
    text = "本网站为唯一官方网站：www.brand.com，严正声明"
    ev = detect_unique_statement(text, "brand.com")
    assert ev is not None
    assert "unique_statement" in ev.extractor
    assert ev.value == "www.brand.com"


def test_penalty_detection():
    text = "这是一个火爆招商的项目库，提供加盟电话"
    hits = detect_penalties(text)
    assert "火爆招商" in hits and "项目库" in hits


def test_scoring_official_high_conf():
    evidences = [
        FieldEvidence(field="anti_fraud_statement", value="brand.com", source_url="", snippet="", fetched_at=time.time(), extractor="unique_statement"),
        FieldEvidence(field="company_name", value="某某有限公司", source_url="", snippet="", fetched_at=time.time(), extractor="regex"),
    ]
    ctx = DomainContext(
        domain="brand.com",
        serp_hits=[{"title": "品牌官网", "snippet": "官网"}],
        evidences=evidences,
        penalty_hits=[],
        strong_statements=["brand.com"],
        regional=False,
    )
    breakdown = score_domain(ctx)
    assert breakdown.decision == "official_high_conf"
    assert breakdown.score >= 0.75


def test_scoring_penalty():
    evidences = []
    ctx = DomainContext(
        domain="91jm.com",
        serp_hits=[{"title": "品牌加盟电话", "snippet": "火爆招商"}],
        evidences=evidences,
        penalty_hits=["火爆招商"],
        strong_statements=[],
        regional=False,
    )
    breakdown = score_domain(ctx)
    assert breakdown.decision == "likely_non_official"
    assert breakdown.score < 0.45
