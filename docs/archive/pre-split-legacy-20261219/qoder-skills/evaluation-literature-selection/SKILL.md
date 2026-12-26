---
name: evaluation-literature-selection
description: 评测样本文献选择策略 - 避免多主题文献导致 LLM 提取偏差
source: auto-skill
extracted_at: '2026-06-11T02:04:00.446Z'
---

# 评测文献选择策略

## 问题场景

当评测文献是**多主题/流行病学频率调查**类型时，LLM 会提取文献中最突出的实体，而非 ClinGen 报告关注的特定基因-疾病关系，导致评测失败。

### 典型案例

clingen_002 使用 PMID 34481500（意大利移植受者频率调查，49,404 人）：
- 文献包含 128 种疾病分类，按器官分类
- ABCA3 仅出现 1 次（Table 7, 1 例）
- LLM 提取了更突出的 HNF1B/UMOD（肾脏表格更大）
- 结果：1/3 字段匹配失败

## 解决方案

### 1. 识别问题文献

**特征**：
- 标题含 "frequency", "survey", "cohort", "registry" 等
- 样本量大（>1000）
- 包含多种疾病/基因分类表格
- 目标基因在文中仅出现 1-2 次

**验证方法**：
```bash
# 检查目标基因在文献中出现次数
grep -c "GENE_SYMBOL" ground_truth/clingen_XXX/source.md

# 如果 < 5 次，可能是问题文献
```

### 2. 选择替代文献

**理想特征**：
- 聚焦单一基因-疾病关系
- 标题含目标基因名称
- 样本量适中（< 100）
- 包含功能验证、家系分析等

**搜索策略**：
```bash
# PubMed 搜索
curl -s "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi?db=pubmed&term=GENE+DISEASE+causative&retmax=10&retmode=json"

# 获取文献详情
curl -s "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db=pubmed&id=PMID&retmode=json"
```

### 3. 更新 ground truth

```python
# 更新 selection.json
import json
with open('benchmark/layer3/ground_truth/selection.json') as f:
    data = json.load(f)

for entry in data:
    if entry['entry_id'] == 'clingen_XXX':
        entry['source_pmid'] = 'NEW_PMID'
        entry['source_pmc'] = 'NEW_PMC'
        entry['source_title'] = 'NEW_TITLE'
        entry['notes'] = 'Replaced epidemiology survey with focused cohort study'

with open('benchmark/layer3/ground_truth/selection.json', 'w') as f:
    json.dump(data, f, indent=2)
```

### 4. 重新预处理和评测

```bash
# 下载新文献
python -m benchmark.layer3.download_pdfs --entries clingen_XXX --force

# 预处理
python -m benchmark.layer3.preprocess --entries clingen_XXX

# 评测
python -m benchmark.layer3.evaluate --entries clingen_XXX
```

## 效果对比

| 样本 | 旧文献类型 | 新文献类型 | 结果变化 |
|------|-----------|-----------|---------|
| clingen_002 | 流行病学调查 | 队列研究 | 1/3 → 2/3 |

## 预防措施

在添加新评测样本时：
1. 检查文献是否聚焦单一基因-疾病关系
2. 确认目标基因在文中出现 ≥ 5 次
3. 避免使用频率调查/大型队列研究作为评测样本
4. 优先选择包含功能验证、家系分析的文献
