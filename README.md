# Official Discover

Python 工具用于品牌官方源发现与字段抽取，帮助过滤冒充官网的招商聚合站/快招站。

## 安装

```bash
pip install -r requirements.txt  # 如有需要，或直接使用内置依赖
```

如需更强的渲染抓取（JavaScript、懒加载），安装列表中的 `crawl4ai` 即可启用；推荐使用 Python 3.10+。

## 使用示例

### 直接运行 CLI

```bash
python -m official_discover --brand "蜜雪冰城" --out out.json
```

### 指定内部搜索服务

内部搜索接口需支持 `POST /search`，请求体 `{"query": "..."}`，返回 `{"results":[{"title":...,"link":...,"snippet":...}]}`。

```bash
python -m official_discover --brand "蜜雪冰城" --endpoint http://127.0.0.1:8000/search --out out.json
```

### 使用 Serper

未提供 `--endpoint` 时自动读取环境变量 `SERPER_API_KEY` 调用 Serper API：

```bash
export SERPER_API_KEY=your_key
python -m official_discover --brand "蜜雪冰城"
```

### 控制抓取

可通过参数调整：

- `--max-results` 搜索结果数量
- `--topk-domains` 进入抓取的域名数
- `--max-pages-per-domain` 每个域名抓取路径数（首页、about/contact/join/legal 等）
- `--sleep` 请求间隔，`--timeout` 超时
- `--respect-robots true|false` 是否遵守 robots（默认 true）
- `--crawler-engine urllib|crawl4ai` 选择抓取后端（默认轻量 `urllib`，如需渲染请选 `crawl4ai`）
- `--verbose` 输出调试日志

### 单独抓取并保存 HTML

如需直接抓取某个 URL 并保存完整 HTML，可使用 `save_html` 工具（默认遵守 robots）。支持切换 `--crawler-engine crawl4ai` 使用渲染版抓取：

```bash
python -m official_discover.save_html --url https://www.mxbc.com --out data/mxbc_home.html
python -m official_discover.save_html --url https://www.mxbc.com --out data/mxbc_home_rendered.html --crawler-engine crawl4ai
python -m official_discover.save_html --url https://www.mxbc.com/franchise --out data/mxbc_franchised.html --crawler-engine crawl4ai --extract-out data/mxbc_franchised_features.json
```

### 对已保存的 crawl4ai HTML 进行特征抽取

对于已下载的（包含 crawl4ai 渲染结果的）HTML，可直接跑特征抽取并保存证据 JSON：

```bash
python -m official_discover.extract_saved --html data/mxbc_franchised.html \
  --url https://www.mxbc.com/franchise --domain mxbc.com \
  --out data/mxbc_franchised_features.json
```

输出 JSON 会包含 regex 抽取字段、唯一官网声明、惩罚词命中、区域标记等，可用于人工检查或训练样本。

### Gold GT Extractor（面向官方站金标加盟信息）

当已知官网 URL 时，可使用 `gold_gt_extractor` 触发 crawl4ai 渲染抓取（默认遵守 robots、最多 20 页），并输出严格金标 JSON（包含加盟入口、联系方式、加盟状态、费用条目、反诈声明、缺失原因等）：

```bash
python -m official_discover.gold_gt_extractor --official-site-url https://www.mxbc.com --out data/mxbc_gold_gt.json
```

抓取策略会优先发现首页、加盟/合作/开店页面、联系我们、关于、法律/声明/反诈页，所有高风险字段（电话、加盟费用、入口）均附带证据片段。若官网未披露金额、入口或联系方式，会在 `missing_fields` 给出原因。

### 特征组织与训练输入

- **字段与证据**：`extract_saved`/`pipeline` 输出的 `evidences` 中包含 `field`、`value`、`source_url`、`snippet`、`fetched_at`、`extractor`，
  聚合后形成 `extracted_fields`（以字段名为键，值为去重后的列表）。
- **得分特征**：`scorer` 会记录规则命中并生成解释性 `score` 与 `decision`。`train_ranker.py` 将高置信弱监督样本转换为
  `has_hotline_400/has_company_name/has_icp/has_uscc/has_anti_fraud_statement` 以及 `score_hint` 六个特征，再用逻辑回归训练，
  便于后续替换或扩展特征工程。
- **查看样例**：本仓库提供了 `data/mxbc_home_features.json`（蜜雪冰城首页快照）、`data/mxbc_franchised_features.json`
  （蜜雪冰城加盟页）、`data/chabaidao_home_features.json`（茶百道官方快照，因代理限制为离线保存文本）、
  `data/houzuotea_home_features.json`（厚作茶示例快照，当前为离线整理文本，联网后可重新抓取官网替换）四组特征输出，便于核查抽取效果。

## 惩罚词/黑名单扩展

`official_discover/features.py` 中 `PENALTY_WORDS`、`BLACKLIST_DOMAINS` 可按需扩展；评分权重在 `official_discover/scorer.py` 的 `RULE_WEIGHTS` 中调整。

## 弱监督导出与训练

1. 准备 `brands.txt`（每行一个品牌）。
2. 运行弱监督导出：

```bash
python -m official_discover --brands-file brands.txt --train-out train.jsonl
```

3. 训练基线排序/二分类模型：

```bash
python -m official_discover.train_ranker train.jsonl --out model.pkl
```

输出会报告验证集 AUC 并保存模型到 `model.pkl`。

### 利用已保存的特征文件快速生成 train.jsonl

若已通过 `extract_saved` 得到官方站点的特征 JSON，可直接组合为训练集：

```bash
python -m official_discover.build_train_from_features \
  --pair "蜜雪冰城=data/mxbc_home_features.json" \
  --pair "茶百道=data/chabaidao_home_features.json" \
  --out data/train.jsonl
```

每个 `--pair` 参数表示 `品牌=特征文件路径`，默认标签为 `official_high_conf`，可用 `--label` 覆写。

## 合规说明

- 默认遵守站点 robots.txt，可通过 `--respect-robots false` 关闭（不推荐）。
- 内置抓取间隔 `--sleep` 用于基础频率限制，避免过载目标站点。
- 仅抓取相对稳定的公开页面（首页、about/contact/join/franchise/faq/legal/声明等），不进行深度爬取。
- 默认为主流浏览器 User-Agent，可在 `Crawler(user_agent=...)` 时自定义，若目标站有访问限制可结合 `--respect-robots false` 在合规前提下手动调整。

## 输出结构示例

```json
{
  "brand": "...",
  "selected_official_domain": "...",
  "candidate_domains": [
    {
      "domain": "...",
      "domain_type": "official_china|official_regional|third_party|unknown",
      "score": 0.93,
      "decision": "official_high_conf",
      "reasons": ["..."],
      "extracted": {"company_name": ["..."], "hotline_400": ["..."]},
      "evidences": [{"url": "...", "snippet": "...", "field": "anti_fraud_statement"}]
    }
  ],
  "extracted_fields": {"company_name": ["..."], "icp": ["..."]},
  "evidence_chain": {"company_name": [{"source_url": "...", "snippet": "..."}]},
  "candidate_pool_third_party": [
    {"domain": "...", "decision": "likely_non_official", "score": 0.1, "evidences": []}
  ]
}
```
