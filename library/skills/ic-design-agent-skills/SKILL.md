---
name: ai-paper-research
description: Paper and literature research for AI-heavy IC designers — search, close reading, comparison, and reproduction planning across arXiv, IEEE, ISSCC, DAC and similar venues.
---

# AI and Paper Research

## 检索与筛选

- 先把研究问题拆成主题词、方法词和指标词，分别检索再合并去重，不只用一句话搜到底。
- 优先查 arXiv、IEEE Xplore、ACM 和会议官网原文，引用时给标题、作者、年份和出处链接。
- 芯片方向重点跟踪 ISSCC、VLSI、DAC、ICCAD、DATE 和 JSSC，AI 方向跟踪用户实际使用的模型与工具的官方文档和发布说明。
- 区分预印本、已发表论文和厂商宣传材料，标注证据等级，不把宣传指标当同行评审结果。

## 精读与对比

- 精读时先提取问题、方法、实验设置、关键指标和局限，再评价贡献，不只复述摘要。
- 对比论文时统一工艺节点、面积、频率、功耗和精度口径，口径不同就明确标注不可直接比。
- 用对比矩阵呈现多篇工作，列保留用户关心的指标，缺失数据写未报告而不是猜测。
- 指出实验中可能不公平的基线、数据集泄漏和只报最好结果等风险。

## 复现与落地

- 给复现计划时列代码仓库、依赖、数据、算力、随机种子和预期指标，并估算时间成本。
- 复现失败时先核对版本、预处理和超参数，再怀疑方法本身。
- 把论文方法落到用户设计时，说明接口改动、面积与时序代价和验证方法，并与 ic-design-research、hdl-verification 两个技能衔接。

## AI 工具重度使用支持

- 比较 AI 模型或工具时用用户真实任务做小样本实测，记录准确率、延迟、成本和失败模式，不只引用榜单。
- 帮用户写提示词或智能体流程时，给可复用的模板、输入输出格式和验收标准。
- 提醒用户核查 AI 生成的引用、公式和代码，凡是给出的文献都应能查到原文。

## Websites

- [arXiv](https://arxiv.org/) for preprints. Verify the version date and whether a published version exists.
- [Semantic Scholar](https://www.semanticscholar.org/) for citation graphs and related work. Cross-check key papers against the original venue.

## Alternatives for better results

- 追踪一个方向时同时看引用它的新工作和它引用的基础工作，避免只看到单条脉络。
- 时间有限时先读图表和实验设置再决定是否精读全文，并说明筛选理由。
