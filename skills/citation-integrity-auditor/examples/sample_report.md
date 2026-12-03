# 引用完整性审计报告

- 输入：`examples/sample.bib`
- 条目数：7
- 数据源：crossref, arxiv
- 生成时间：2026-12-03 11:35:19
- 工具：citation-integrity-auditor v1.0.0

## 一、结论摘要

| 状态 | 条数 | 占比 |
|---|---:|---:|
| 结构性编造（FABRICATED） | 1 | 14.3% |
| 疑似伪造（LIKELY_FAKE） | 0 | 0.0% |
| 待复核（NEEDS_REVIEW） | 1 | 14.3% |
| 可能真实（LIKELY_REAL） | 2 | 28.6% |
| 已核实（VERIFIED） | 3 | 42.9% |

- **判为伪造**：1 条（14.3%）
- **需要人工复核**：1 条（14.3%）
- **确认为真实**：5 条（71.4%）

> 口径说明：只有「结构性编造」与「疑似伪造」计入判假。「待复核」不计入判假——查不到不等于不存在。

> 分数含义：越接近 1 表示与索引记录的字段一致性越高。低分配合「待复核」只说明没找到相近记录，不是判假结论；原始分见 JSON 的 signals.raw_score。

## 二、高风险条目

| # | 引用 | 状态 | 分数 | 主要理由 |
|---:|---|---|---:|---|
| 1 | MaskGPT: Uniform Denoising Diffusion for Language | 结构性编造 | 0.05 | 引用中含占位符（如 XXXX / TODO），在正式文献中不可能出现 |

## 三、待复核条目

这些条目没有足够证据下结论，建议人工核对原文或换用其他数据源。

| # | 引用 | 分数 | 原因 |
|---:|---|---:|---|
| 1 | Open Citation Data for Educational Research | 0.45 | 链接指向机构或数据平台，学术索引不覆盖，按覆盖边界规则不判假 |

## 四、逐条明细

### 1. shi2024maskgpt — 结构性编造（0.05）

- **引用原文**：Shi. (2024). MaskGPT: Uniform Denoising Diffusion for Language. arXiv preprint arXiv:2401.XXXX
- **解析标题**：MaskGPT: Uniform Denoising Diffusion for Language
- **解析作者**：shi
- **年份**：2024
- **判定**：结构性编造（FABRICATED），置信度 0.05
- **理由**：
  - 引用中含占位符（如 XXXX / TODO），在正式文献中不可能出现

### 2. weimer2025opencitation — 待复核（0.45）

- **引用原文**：Weimer, Shahid, Heck, Oerder, Mayr 等. (2025). Open Citation Data for Educational Research
- **解析标题**：Open Citation Data for Educational Research
- **解析作者**：weimer, shahid, heck, oerder, mayr, schindler
- **年份**：2025
- **DOI**：10.5281/zenodo.16325125
- **链接**：https://doi.org/10.5281/zenodo.16325125
- **判定**：待复核（NEEDS_REVIEW），置信度 0.45
- **理由**：
  - 链接指向机构或数据平台，学术索引不覆盖，按覆盖边界规则不判假
- **检索证据**：
  - [crossref] Incentivizing Open Science: Examining the Open Data Citation Advantage in Visual Search Research（2026） DOI: 10.31234/osf.io/q8jrd_v3
  - [crossref] Open data and citation impact（2007） DOI: 10.63485/v69bw-9wh88

### 3. vaswani2017attention — 可能真实（0.72）

- **引用原文**：Vaswani, Shazeer, Parmar, Uszkoreit, Jones 等. (2017). Attention Is All You Need. Advances in Neural Information Processing Systems
- **解析标题**：Attention Is All You Need
- **解析作者**：vaswani, shazeer, parmar, uszkoreit, jones, gomez, kaiser, polosukhin
- **年份**：2017
- **DOI**：10.5555/3295222.3295349
- **判定**：可能真实（LIKELY_REAL），置信度 0.72
- **理由**：
  - 主要字段匹配，但存在年份/会议/作者不完全一致，判定为可能真实
- **检索证据**：
  - [crossref] Attention Is All You Need（2025） DOI: 10.65215/r5bs2d54
  - [crossref] Attention Is All You Need（2025） DOI: 10.65215/ysbyhc05

### 4. touvron2023llama — 可能真实（0.73）

- **引用原文**：Touvron, Martin, Stone, Lachaux, Albert. (2023). Llama: Open and Efficient Foundation Language Models. arXiv preprint arXiv:2302.13971
- **解析标题**：Llama: Open and Efficient Foundation Language Models
- **解析作者**：touvron, martin, stone, lachaux, albert
- **年份**：2023
- **判定**：可能真实（LIKELY_REAL），置信度 0.73
- **理由**：
  - 主要字段匹配，但存在年份/会议/作者不完全一致，判定为可能真实
- **检索证据**：
  - [arxiv] LLaMA: Open and Efficient Foundation Language Models（2023）
  - [crossref] Hierarchical Prompt Composition for Memory-Efficient Open-World Continual Learning in Vision-Languag…（2025） DOI: 10.21203/rs.3.rs-7970696/v1

### 5. lopez2009grobid — 已核实（1.00）

- **引用原文**：Lopez. (2009). GROBID: Combining Automatic Bibliographic Data Recognition and Term Extraction for Scholarship Publications. International Conference on Theory and Practice of Digital Libraries
- **解析标题**：GROBID: Combining Automatic Bibliographic Data Recognition and Term Extraction for Scholarship Publications
- **解析作者**：lopez
- **年份**：2009
- **DOI**：10.1007/978-3-642-04346-8_62
- **判定**：已核实（VERIFIED），置信度 1.00
- **理由**：
  - 标题、作者、年份在多源上一致，判定为真实存在
- **检索证据**：
  - [crossref] GROBID: Combining Automatic Bibliographic Data Recognition and Term Extraction for Scholarship Publi…（2009） DOI: 10.1007/978-3-642-04346-8_62
  - [crossref] GROBID: Combining Automatic Bibliographic Data Recognition and Term Extraction for Scholarship Publi…（2009） DOI: 10.1007/978-3-642-04346-8_62

### 6. ren2023selfeval — 已核实（0.82）

- **引用原文**：Ren, Zhao, Vu, Liu, Lakshminarayanan. (2023). Self-Evaluation Improves Selective Generation in Large Language Models. NeurIPS 2023 Workshop on Uncertainty and Robustness in Deep Learning
- **解析标题**：Self-Evaluation Improves Selective Generation in Large Language Models
- **解析作者**：ren, zhao, vu, liu, lakshminarayanan
- **年份**：2023
- **判定**：已核实（VERIFIED），置信度 0.82
- **理由**：
  - 标题、作者、年份在多源上一致，判定为真实存在
- **检索证据**：
  - [crossref] Autoregressive Self-Evaluation: A Case Study of Music Generation Using Large Language Models（2023） DOI: 10.1109/cai54212.2023.00118
  - [crossref] Confidence Elicitation Improves Selective Generation in Black-Box Large Language Models（2024） DOI: 10.1109/smc54092.2024.10831438

### 7. du2021softcite — 已核实（1.00）

- **引用原文**：Du. (2021). SoftCite Dataset: A Dataset of Software Mentions in Biomedical and Economic Research Publications. Journal of the Association for Information Science and Technology
- **解析标题**：SoftCite Dataset: A Dataset of Software Mentions in Biomedical and Economic Research Publications
- **解析作者**：du
- **年份**：2021
- **DOI**：10.1002/asi.24454
- **判定**：已核实（VERIFIED），置信度 1.00
- **理由**：
  - 标题、作者、年份在多源上一致，判定为真实存在
- **检索证据**：
  - [crossref] Softcite dataset: A dataset of software mentions in biomedical and economic research publications（2021） DOI: 10.1002/asi.24454
  - [crossref] Softcite dataset: A dataset of software mentions in biomedical and economic research publications（2021） DOI: 10.1002/asi.24454

## 五、方法与局限

判定采用三态加两级的五级输出：结构性编造、疑似伪造、待复核、可能真实、已核实。判假需要正向证据，索引未命中只降级为待复核。

已知局限：

1. 依赖公开学术索引，对最新预印本、非英文文献、人文社科专著的覆盖有限。
2. 数据集、软件、标准、机构页面不在论文索引内，已由覆盖边界规则保护，但仍可能漏判。
3. 作者名跨语言转写与姓名缩写会造成匹配偏差，报告中的「待复核」包含这类噪声。
4. 本工具给出的是证据与建议，不替代人工终审。
