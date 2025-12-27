from official_discover.extract_saved import extract_features_from_html


def test_extract_features_from_saved_html():
    html = """
    <html><body>
    <p>唯一官网www.mxbc.com</p>
    <p>客服热线：400-123-4567</p>
    <p>蜜雪冰城有限公司</p>
    <p>ICP备12345号</p>
    <p>邮箱 contact@example.com</p>
    </body></html>
    """
    result = extract_features_from_html(html, url="https://www.mxbc.com/franchise", domain="mxbc.com")
    assert result["domain"] == "mxbc.com"
    extracted = result["extracted_fields"]
    assert "hotline_400" in extracted and "400-123-4567" in extracted["hotline_400"]
    assert "email" in extracted and "contact@example.com" in extracted["email"]
    assert "icp" in extracted
    assert "company_name" in extracted
    assert "anti_fraud_statement" in extracted
    assert result["penalty_hits"] == []
