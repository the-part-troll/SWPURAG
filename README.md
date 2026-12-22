# SWPURAG · 西南石油大学官网语料库

本项目保存毕业设计使用的官网原件、清洗后的正文、云端段落向量和检索初评结果。截至 2026-12-11，默认库按 URL 收录 **2,685 篇文档**，有 **77,503 个当前正文块**。云端初评使用了这批正文。

| 查阅内容 | 项目位置 |
| --- | --- |
| 用户确定的收录范围 | [收录范围](收录范围/) |
| 官网原始 HTML、PDF | [data/raw](data/raw/) |
| 各批次 URL 清单、抓取收据、附件关系和清洗结果 | [samples](samples/) |
| 清洗后的正文、版本、URL 和原件定位 | [data/corpus.sqlite3](data/corpus.sqlite3) |
| 清洗与入库源码 | [swpurag](swpurag/) |
| 采集方法、毕业设计查阅示例 | [操作手册](codex写的相关说明/操作手册.md) · [数据结构说明](codex写的相关说明/数据结构说明.md) |

## 云端向量化与检索初评

[实验目录树](embeddingExperiment/contend.md) · [正文建库与资源对比](embeddingExperiment/README.md) · [31 题检索结果](embeddingExperiment/evaluation/README.md)

当前快照保留 **6 个云端模型、14 组模型与维度组合**。各组共用 [rows.jsonl](embeddingExperiment/outputs/baseline/20261217-193310-full/rows.jsonl)。矩阵第 `i` 行对应 `row = i`，用该记录的 `chunk_id` 在 `chunks.id` 回查原文。

- [run_embeddings.py](embeddingExperiment/run_embeddings.py) 默认只预览计划。[plot_embeddings.py](embeddingExperiment/plot_embeddings.py) 可离线重绘建库图表。
- [run_evaluation.py](embeddingExperiment/evaluation/run_evaluation.py) 默认核对标注、正文与矩阵。传入 `--offline` 可复用已保存的问句向量重新检索和计分。
- [历史本地实验](localEmbeddingEvalDeprecate/README.md) 保留四套本地模型的脚本、结果与当时的题集。后续实验使用[云端评测题集](embeddingExperiment/evaluation/datasets/v1/)。

## 离线查看与重建

在项目根目录的 PowerShell 中运行。第一条命令只读查看现有数据，第二条从 12 份清单和本地原件生成一份单独的数据库。

```powershell
$py = 'C:\Users\libai\anaconda3\envs\SWPU_RAG\python.exe'
& $py -B -m swpurag stats
& $py -B -m swpurag --db "$env:TEMP\swpurag-rebuilt.sqlite3" import --all
```

要核对首次导入的计数，请为重建选择一个新文件名。原库保留了历史上的重复导入记录，重建库的 `attempts` 反映本次回放。需要查阅某批爬虫或核对 PDF 页码时，可按[操作手册](codex写的相关说明/操作手册.md)定位。

目前已完成云端段落嵌入和稠密向量检索初评。混合检索、重排与调用 LLM 留待后续设计。
