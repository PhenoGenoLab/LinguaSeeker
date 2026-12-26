# 2026-12-02 多语种双语证据可见性 100 篇审计 R1

**Status:** in-progress  
**Created:** 2026-12-02  
**Completed:** not completed (active)  
**PR:** none

## 冻结目标

完成至少 100 篇独立中文、西班牙语、葡萄牙语遗传病例/家系文章的“母语全文—同篇英文可见层”审计。目标配额为：中文 34 篇、西班牙语 33 篇、葡萄牙语 33 篇；每种语言至少 20 篇。

用户已选择主要有意义增量阈值 **δ=15%**。主要终点是：文章内经定位、规范化、患者/家系/队列绑定并通过双审和仲裁的事实中，母语全文存在而同篇英文可见层未呈现的事实比例。文章是推断聚类单位，事实是嵌套观察；不能把同一文章中的多个事实当成独立文章。

## 文章准入

文章必须同时满足：

- 人类遗传学/基因组医学病例、家系或明确界定的患者队列；
- 正文语言为中文、西班牙语或葡萄牙语，并经过来源元数据和正文检查；
- 母语全文字节可获得且有 SHA-256；
- 同一记录存在英文标题、摘要、关键词或英文图表说明，并记录具体可见层；
- 有 DOI、PMID、PMCID 或稳定出版标识；
- 至少有一条带页码/行号/字符定位的病例、变异、分离、表型、实验室、功能或随访事实。

排除综述、社论、协议、摘要-only、无法核验语言/全文/英文层的记录，以及 DOI/PMID/PMCID 重复文章。相同患者或队列在多篇文章中出现时，保留文章记录但建立链接表；主分析不把重复报道当独立证据。

## 审阅契约

每篇文章的候选事实由两名独立审阅者分别判断，分歧由独立仲裁者解决。每条纳入事实必须保存：原文哈希、原文引句和定位、英文层引句或明确不出现、规范化变异、患者/家系/队列链接、重复链接状态、两名审阅者输出和仲裁输出。双审/仲裁覆盖率目标为至少 95%。

事实维度沿用已冻结的六维 codebook：家系分离、等位基因相位、变异特异功能实验、疾病相关表型/影像、纵向随访、定量生化/实验室证据。作者给出的 ACMG 标签只作为待审线索，不能替代独立 ACMG 判断；正式重分类不是完成条件。

## 当前盘点

机器可读协议：[paired_visibility_100_article_protocol_r1.json](../../../../04_Papers/01_ACMG_Lingua-paper/benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_100_article_protocol_r1.json)。当前文章清单：[paired_visibility_100_article_inventory_r1.json](../../../../04_Papers/01_ACMG_Lingua-paper/benchmark/experiments/acmg_multilingual/overall_design/paired_visibility_100_article_inventory_r1.json)。

目前已有 45 篇来源绑定文章：中文 16、西班牙语 19、葡萄牙语 10；其中 26 篇有同篇英文层和双审/仲裁探索记录。28 条库存来源绑定已回链到原始 HTML/XML/PDF，45/45 通过 SHA-256 校验。距离冻结配额还缺中文 18、西班牙语 14、葡萄牙语 23，共 55 篇。已生成 110 条补位质量队列（中文36、西28、葡46），并完成欧洲 PMC 本地预筛；补位队列不改变冻结 manifest，也不直接进入分母。100 条冻结 manifest 仍需全文、英文层、来源哈希和患者/队列资格核验。其余探索病例库记录不能直接计入分母，因为存在语言未知、缺少英文层或未完成独立审阅等问题。

后续先补齐缺口和去重，再执行批量事实抽取与双审；在 100 篇达到准入、来源/定位完整且审阅覆盖率达标前，不计算确认性 p 值或声称多语种总体优效。

## 本轮执行记录（2026-12-02）

已新增来源完整性、语言审计和补位队列脚本：

- `scripts/audit_paired_visibility_manifest_r1.py`：读取冻结 manifest，按 PMCID 获取 Europe PMC XML，保存来源字节和 SHA-256，提取正文语言、英文可见层及病例/遗传信号，并写入可恢复的 partial checkpoint；
- `scripts/build_paired_visibility_replacement_queue_r1.py`：对候选框中未绑定记录按语言分层生成补位排序，不改变冻结 manifest。
- `scripts/bind_paired_visibility_inventory_sources_r1.py`：修复并验证库存原始来源路径和哈希。
- `scripts/audit_paired_visibility_inventory_languages_r1.py`：检查 JATS 语言和同篇英文层；PDF/HTML 仍需人工检查。
- `scripts/build_paired_visibility_quality_queue_r1.py`：从冻结/补充候选框建立两倍配额的人工资格审查池。

110 条补位队列的自动预筛结果为：63 条进入 `eligible_candidate_pending_manual_review`，13 条疑似综述/非目标，24 条正文语言不匹配，3 条检索未决，6 条没有可见英文层，1 条没有遗传病例信号。自动状态不是文章准入，不能替代全文人工核验、患者/队列去重或双审仲裁。葡语缺口仍需优先补齐。

本轮输出的关键工件哈希为：库存 `32f2316f3a2c8bf1…`、库存完整性审计 `06ada250196f7646…`、质量队列 `743bd5f9a2f966b5…`、补位预筛 `59bc20905440026e…`。冻结协议门禁保持：`retrieval_complete=false`、`review_complete=false`、`dedup_complete=false`、`primary_analysis_authorized=false`、`paid_api_calls_authorized=false`。

本轮未调用付费模型 API。网络失败、服务端 500、超时和解析失败全部保留为 `unresolved`，没有转为英文缺失或负证据。当前仍未满足 100 篇合格文章、双审/仲裁覆盖率和去重完成门禁，主分析继续关闭。
