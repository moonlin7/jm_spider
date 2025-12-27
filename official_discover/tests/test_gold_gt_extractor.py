from official_discover.gold_gt_extractor import PageContent, assemble_gold_output


def _page(url: str, text: str, ptype: str) -> PageContent:
    return PageContent(url=url, html=f"<html><title>{ptype}</title></html>", text=text, title=ptype, type=ptype)


def test_gold_gt_assembly_extracts_core_fields():
    home_text = "欢迎访问品牌官网，唯一官网 www.brand.com，加盟热线 4001234567，联系 hi@brand.com"
    join_text = (
        "加盟费2万元\n保证金1万元\n每年管理费5000元\n总投资约80万元\n1. 提交申请\n2. 审核\n加盟条件：需要资金50万"
    )
    contact_text = "客服电话：010-88888888 邮箱 service@brand.com"
    pages = [
        _page("https://www.brand.com", home_text, "home"),
        _page("https://www.brand.com/join", join_text, "join"),
        _page("https://www.brand.com/contact", contact_text, "contact"),
    ]

    out = assemble_gold_output("https://www.brand.com", pages, [])

    assert out["franchise"]["status"] == "open"
    assert out["anti_fraud_statements"], "anti-fraud statements should be captured"
    assert out["official_contacts"], "contacts should be extracted from phones/emails"
    assert out["fees"]["fee_items"], "fee items should include amounts"
    assert out["fees"]["total_investment"]["amount_min"] is not None
    assert not out["missing_fields"], "complete sample should avoid missing field flags"
