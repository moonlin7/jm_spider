import json
from pathlib import Path

from official_discover.build_train_from_features import build_samples


def test_build_samples_from_feature_files(tmp_path: Path) -> None:
    feature = {
        "domain": "example.com",
        "extracted_fields": {"company_name": ["Example LLC"], "anti_fraud_statement": ["example.com"]},
        "evidences": [{"field": "company_name", "value": "Example LLC"}],
    }
    feature_path = tmp_path / "example.json"
    feature_path.write_text(json.dumps(feature), encoding="utf-8")

    samples = build_samples([("示例品牌", feature_path)], label="official_high_conf")
    assert len(samples) == 1
    sample = samples[0]
    assert sample["brand"] == "示例品牌"
    assert sample["domain"] == "example.com"
    assert sample["label"] == "official_high_conf"
    assert sample["features"]["company_name"] == ["Example LLC"]
