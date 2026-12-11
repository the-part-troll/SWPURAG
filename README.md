# SWPURAG · 西南石油大学官网语料库

本项目保存毕业设计使用的官网原件、清洗后的正文和四套段落向量。截至 2026-12-11，默认库按 URL 收录 **2,685 篇文档**，有 **77,503 个当前正文块**。四套向量都以这批正文为输入。

| 查阅内容 | 项目位置 |
| --- | --- |
| 用户确定的收录范围 | [收录范围](收录范围/) |
| 官网原始 HTML、PDF | [data/raw](data/raw/) |
| 各批次 URL 清单、抓取收据、附件关系和清洗结果 | [samples](samples/) |
| 清洗后的正文、版本、URL 和原件定位 | [data/corpus.sqlite3](data/corpus.sqlite3) |
| 清洗与入库源码 | [swpurag](swpurag/) |
| 采集方法、毕业设计查阅示例 | [操作手册](codex写的相关说明/操作手册.md) · [数据结构说明](codex写的相关说明/数据结构说明.md) |

## 已生成的段落向量

| 编码模型 | 每块维数 | PyCharm 入口 |
| --- | ---: | --- |
| Qwen/Qwen3-Embedding-0.6B | 1,024 | [build_embeddings.py](Qwen-Qwen3-Embedding-test/build_embeddings.py) |
| codefuse-ai/F2LLM-v2-330M | 896 | [build_embeddings.py](codefuse-ai-F2LLM-v2-330M-test/build_embeddings.py) |
| sentence-transformers/all-MiniLM-L6-v2 | 384 | [build_embeddings.py](sentence-transformers-all-MiniLM-L6-v2-test/build_embeddings.py) |
| shibing624/text2vec-base-chinese | 768 | [build_embeddings.py](shibing624-text2vec-base-chinese-test/build_embeddings.py) |

每个入口在自己的 `embedding-results/corpus-*/` 下保存结果。`vectors.npy` 的第 `i` 行对应同批 `rows.jsonl` 中 `row = i` 的记录。用其中的 `chunk_id` 能在数据库的 `chunks.id` 查到原文，`version_id` 对应这段文字所属的文档版本。`metadata.json` 记录模型版本、维度和有序语料的 SHA-256。

## 离线查看与重建

在项目根目录的 PowerShell 中运行。第一条命令只读查看现有数据，第二条从 12 份清单和本地原件生成一份单独的数据库。

```powershell
$py = 'C:\Users\libai\anaconda3\envs\SWPU_RAG\python.exe'
& $py -B -m swpurag stats
& $py -B -m swpurag --db "$env:TEMP\swpurag-rebuilt.sqlite3" import --all
```

要核对首次导入的计数，请为重建选择一个新文件名。原库保留了历史上的重复导入记录，重建库的 `attempts` 反映本次回放。需要查阅某批爬虫、核对 PDF 页码或单独运行某个模型时，可按[操作手册](codex写的相关说明/操作手册.md)定位。

当前开发进度停在段落嵌入。混合检索、重排与调用 LLM 留待后续设计。
