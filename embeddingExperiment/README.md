# 云端正文向量化实验

本目录只做语料向量化。输入是项目现有的 `data/corpus.sqlite3` 中各文档**当前版本**的 `chunks.text`。程序以只读方式查询，不修改原库，也不依赖以前本地模型生成的向量。问题向量化、检索评测和重排留到后续阶段。

## 在 PyCharm 运行

使用项目的 `SWPU_RAG` 解释器，运行 [run_embeddings.py](run_embeddings.py)。当前环境已能执行离线预览。新环境建议使用 Python 3.12，在项目根目录执行 `python -m pip install -r embeddingExperiment/requirements.txt`。

在「运行 → 编辑配置」中填写脚本参数。**留空只预览，加 `--run` 才会把正文发给服务商并可能计费。** 两个密钥分别取自 `SILICONFLOW_API_KEY` 和 `ZHIPU_API_KEY`，优先使用环境变量，其次读取本目录的 `.env`。只选一家时只需要对应密钥。

| 目的 | 脚本参数 |
| --- | --- |
| 核对全库规模、维度、预计请求次数和磁盘空间 | 留空 |
| 先取前 32 行，实测两家服务的全部组合 | `--run --limit 32` |
| 正式生成当前库的 15 组向量，或中断后继续 | `--run` |
| 只跑 Qwen 8B 的两个维度 | `--run --model qwen8b --dim 768 1536` |
| 只跑所有模型共同支持的 1024 维 | `--run --dim 1024` |
| 为新清洗版本单独建立实验 | `--run --name clean_v2 --db "P:\SWPURAG\data\corpus_v2.sqlite3"` |

最后一行的数据库路径仅作示例。若仍使用默认库，省略 `--db` 即可。`--limit` 按 `chunk_id` 升序取前 N 行，适合检查接口和文件格式。样本与全库各自计费，样本结果不并入全库。

当前库有 77,503 行，包含 55,117 种不同正文。默认每批最多 32 条，预览得到全库约 29,172 次请求，前 32 行约 20 次请求。实际次数随限流、重试和额外切分变化。全库矩阵合计约 **5.40 GiB**，还需留出共享快照和正在执行的组合所用的临时空间。建议先查看小样本的 `summary.csv` 和平台账单，再跑全库。

## 为什么按实验、语料、模型、维度分层

首先要能分清「哪一批正文」和「哪一种模型」。例如，保留相同的模型和维度，只更换清洗方式时，可以直接比较 `baseline` 与 `clean_v2`。在一份语料内比较模型时，所有组合都对应同一份行号和正文。

```text
embeddingExperiment/
├── .env                         本地凭据，已忽略
├── requirements.txt             云端程序依赖
├── run_embeddings.py            预览、选择组合、启动和恢复
├── providers.py                 接口参数、模型维度、参考单价、返回值校验
├── corpus.py                    只读查询、语料快照、切分和组批
├── pipeline.py                  断点、矩阵合成、统计和导出
├── README.md
└── outputs/                     实际执行后才生成，已忽略
    ├── baseline/                默认实验名称
    │   ├── sample32-44d73fd5267d5c3d/
    │   └── full-7be65032da0eb21b/
    │       ├── corpus.json      来源、行数、签名和创建时间
    │       ├── rows.jsonl       只保存一份行号、正文、出处映射
    │       ├── summary.csv      每个已启动组合一行
    │       ├── totals.json      这个快照的累计耗时、用量和参考费用
    │       ├── siliconflow/
    │       │   ├── qwen8b/
    │       │   │   ├── 768/
    │       │   │   │   ├── vectors.npy
    │       │   │   │   ├── metadata.json
    │       │   │   │   ├── requests.csv
    │       │   │   │   └── splits.jsonl
    │       │   │   └── 1024/ ...
    │       │   └── m3/1024/ ...
    │       └── zhipu/embedding-3/2048/ ...
    └── clean_v2/                未来的第二轮实验
```

- **实验名称**由 `--name` 指定。即使数据库相同，改名也会开始一次独立的付费实验。适合主动复测同一模型，或者记录不同实验条件。
- **语料快照**由全量或样本标识和 `rows.jsonl` 的 SHA-256 前 16 位命名。正文、顺序、版本或出处字段改变会自动生成新目录，旧成果保留。程序还保存完整的 `rows_sha256` 和项目原有的 `corpus_sha256`。即使后续重建数据库，也能还原当时参与嵌入的正文和出处。这里保存的是检索语料快照，原网页和完整数据库仍由项目的采集流程管理。
- **服务商、模型简称、维度**确定一次独立的向量化任务。普通版 M3 和 Pro 版分开存。每个维度都向服务商单独请求，保留实际调用开销，避免用本地裁剪替代目标维度的接口结果。
- 后续评测时，读取同一快照的 `rows.jsonl` 和各组合的 `vectors.npy` 即可。若重新分块，旧标注中的 `chunk_id` 可能已经改变，需要重新核对问题与证据的对应关系。

## 支持的组合和计费依据

下表仅列出目标维度 768、1024、1536、2048 中接口允许的部分。参考价按 2026-12-17 查到的公开信息填写，单位为人民币元 / 百万输入 token。

| 简称 | 服务商模型 ID | 本次维度 | 预切分字符上限 | 参考价 |
| --- | --- | --- | ---: | ---: |
| `qwen8b` | `Qwen/Qwen3-Embedding-8B` | 768、1024、1536、2048 | 30,000 | 0.28 |
| `qwen4b` | `Qwen/Qwen3-Embedding-4B` | 768、1024、1536、2048 | 30,000 | 0.14 |
| `qwen06b` | `Qwen/Qwen3-Embedding-0.6B` | 768、1024 | 30,000 | 0.07 |
| `m3` | `BAAI/bge-m3` | 1024 | 7,600 | 0 |
| `bge-zh` | `BAAI/bge-large-zh-v1.5` | 1024 | 480 | 0 |
| `m3-pro` | `Pro/BAAI/bge-m3` | 1024 | 7,600 | 0.07 |
| `embedding-3` | `embedding-3` | 1024、2048 | 2,800 | 0.50 |

[硅基流动嵌入接口](https://docs.siliconflow.cn/docs/api/embeddings-post)仅对 Qwen3 系列开放维度参数。三种 BGE 均省略该参数，校验返回的 1024 维。参见 [M3](https://www.siliconflow.cn/models/BAAI%2Fbge-m3)、[M3 Pro](https://www.siliconflow.cn/models/Pro%2FBAAI%2Fbge-m3) 和 [BGE 中文模型卡](https://huggingface.co/BAAI/bge-large-zh-v1.5)。

[智谱模型简介](https://docs.bigmodel.cn/cn/guide/models/embedding/embedding-3)给出了维度范围，[文本嵌入接口参数表](https://docs.bigmodel.cn/api-reference/模型-api/文本嵌入)明确列出 256、512、1024、2048。本实验取与目标清单的交集，即 1024、2048。若平台更新支持范围，可在 [providers.py](providers.py) 调整对应模型的 `dims`。

BGE 与智谱参考[硅基流动定价](https://www.siliconflow.cn/pricing)和[智谱在线定价](https://docs.bigmodel.cn/cn/guide/start/pricing)。Qwen 使用第三方公开参考价，来源为 [8B 和 4B](https://github.com/KAIWEILIUCC/llm-api-price-watch/blob/main/README_EN.md)及 [0.6B](https://global.modelmesh.info/zh/model/ali/qwen3-embedding-0.6b)。请以[硅基流动控制台](https://cloud.siliconflow.cn/me/models?types=embedding)与实际账单为准。开跑前可以修改 [providers.py](providers.py) 的单价。每个组合第一次启动时记录当时的单价，续跑沿用该值。

## 向量如何对应原文

1. 正文之外的标题、URL、定位信息只保存在本机。按原字符串精确去重，不用相似度合并。相同正文和重复片段在同一组合中只需成功编码一次。写回时按各自的行号展开，保留每个原始 `chunk_id`。
2. 字符数用于预切分和控制批量，实际 token 数由平台返回。超长正文优先沿句末、段落切分。接口明确报告超长时，先拆小批次，单条仍超限时继续拆正文。每段向量单独 L2 归一化，再按各段字符数加权平均并重新归一化。`splits.jsonl` 记录分段行的 `row`、`chunk_id` 和各段长度。**这是长文本的近似表示**，不同模型切分的行数可能不同，分析召回差异时应同时查看 `split_rows`。
3. 接口可能乱序返回。程序按 `index` 还原输入顺序，检查条数、索引、维度、非零范数和有限值。最终 `vectors.npy` 为二维 `float32` 矩阵，每行已做 L2 归一化。`rows.jsonl` 第一行的 `row` 是 0，正好对应 `vectors[0]`。`chunk_id` 不能直接作为数组下标。
4. 只有 `metadata.json` 的 `status` 为 `completed` 才表示该组合可用。文件还记录签名、维度、预切分策略、运行参数、分段行数和矩阵校验值。以后将问题向量与文档向量比较时，需使用相同服务商、模型及维度，并对问题向量做相同归一化。

## 费用、时间与恢复

- `summary.csv` 按组合统计，`totals.json` 汇总本快照下已经启动的全部组合。分次运行时会重算汇总，跳过已完成组合不会再加一遍历史用量。`requests.csv` 每行记录一次请求的时间、输入条数、字符数、状态和平台用量。CSV 使用带 BOM 的 UTF-8，便于 Excel 打开。
- `elapsed_seconds` 为各次实际运行累计的秒数，包含网络等待、重试退避、断点写入和矩阵合成，不含两次启动之间的停机时间和公共快照准备时间。`request_seconds` 只统计发起请求到解析、校验响应的时间。两者都包含客户端开销，不能直接当成服务商模型的推理时间。
- `observed_tokens` 逐次优先取 `usage.prompt_tokens`，缺失时取 `usage.total_tokens`。`estimated_cost_cny` 按已知用量乘参考单价再除以一百万。若有成功请求缺少有效用量，`missing_usage` 会增加，收费模型的费用留空。免费模型估价为零。超时、进程被强制终止或写盘失败时，平台可能已扣费但本地还没收到或保存用量。优惠、赠送额度、调价也会造成差异。
- 每次成功请求会把片段向量和用量一起写入 `checkpoint.sqlite3`。正常中断后按相同参数重新启动即可。已完成组合会校验矩阵后跳过。未完成组合读取断点，只补未保存的片段。组合完成后移除临时缓存。`.run.lock` 用于阻止同一快照被同时启动，进程退出自动释放锁。
- 遇到限流或临时网络故障会有限重试。仍失败时停止并保留进度，可加 `--pause 1` 或改成 `--batch-size 16` 继续。密钥、余额、模型权限或响应维度异常时先核对服务商设置。运行期间请关闭正在编辑结果 CSV 的 Excel 窗口，以免 Windows 阻止文件替换。
