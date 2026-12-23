# 云端正文向量化实验

[目录速查](contend.md) · [父子分块版快照](outputs/v2-parent-child/20261226-130409-full/) · [第一版快照](outputs/baseline/20261217-193310-full/) · [第一版检索初评](evaluation/README.md)

## 第二版 · 父子分块语料

[语料清单](outputs/v2-parent-child/20261226-130409-full/corpus.json) · [建库汇总](outputs/v2-parent-child/20261226-130409-full/summary.csv) · [字段说明](outputs/v2-parent-child/20261226-130409-full/summary-help.md) · [请求字段](outputs/v2-parent-child/20261226-130409-full/requests-help.md)

使用[阶段 4.3 完整库](../dataPreparationExperiment/datasets/v2-full/corpus.sqlite3)中 `retrieval_chunks.search_text` 的原值。每条输入由所属单位、文件名、栏目等检索前缀和子块正文组成。只给子块编码，父块正文留在 SQLite。与第一版沿用同一套 6 个模型、14 组配置和参考单价。

这份快照有 **85,295 条子块、75,628 种不同检索文本**。完全相同的输入只计算一次，回填时保留全部编号。相同正文若所属专业或班型等前缀不同，则分别计算。分段和重新归一化沿用第一版规则。

### 2026 年 12 月 26 日建库结果

**14 组全部完成并通过[离线核验](outputs/v2-parent-child/20261226-130409-full/run-20261226-130411.json)**。每组 85,295 行，共写回 1,194,130 行向量，矩阵合计约 5.61 GiB。首组试跑至末组结束共 45 分 29 秒，包含连接重试和续跑间隔。各组合运行时间相互重叠，不能相加作为实际等待时间。

| 服务商 | 完成组合 | 成功请求 | 已记录输入 Token | 按原参考单价估算 |
|---|---:|---:|---:|---:|
| 硅基流动 | 12 | 30,470 | 80,578,174 | 12.0251 元 |
| 智谱 | 2 | 8,024 | 12,998,488 | 6.4992 元 |
| 合计 | 14 | 38,494 | 93,576,662 | 18.5244 元 |

实际支付以平台账单为准。合计按未舍入值计算。共记录 38,508 次尝试，其中 12 次初始代理连接失败，另有 2 次 bge-m3 批次返回 HTTP 400。两组初始连接及 bge-m3 的中断均从断点恢复，bge-m3 后续采用每批 16 条。所有成功请求都返回了用量。不同组合的并发状况和批大小有差异，图中的建库用时不能直接代表单次问句延迟。

仅 `BAAI/bge-large-zh-v1.5` 的 1,097 行触发了程序的 480 字符预切分，占该组约 1.29%。这些行按分段长度加权合成并保留原编号。其余 13 组各自直接编码 75,628 种完整输入。这里统计的是本地分段行为，不能据此判定服务端是否截断输入。

[各模型用量表](figures/v2-parent-child/20261226-130409-full/metrics.csv) · [1024 维处理量对照](figures/v2-parent-child/20261226-130409-full/02_inputs.png) · [并行及续跑时间线](figures/v2-parent-child/20261226-130409-full/03_timeline.png)

![第二版 14 组建库用时、估算费用和矩阵大小](figures/v2-parent-child/20261226-130409-full/01_resources.png)

### 快照与父子关系

- `corpus.json` 保存完整库、上游清单、检索视图及行映射的 SHA-256。读库时先核验文件，再逐行复算检索视图摘要。全量快照中 `corpus_sha256` 等于上游 `metrics.retrieval_sha256`。
- `rows.jsonl` 的 `row` 从 0 起，与每个 `vectors.npy` 的行号对应。`text` 是待编码的完整检索文本，`text_sha256` 按其 UTF-8 字节计算。`chunk_id` 回查子块，`parent_id` 回查上下文，`doc_id` 回查原件。`ordinal` 为父块内的次序，`kind` 为内容类型。URL、原件路径和定位字段另存本地。
- 当前 31 题及其相关块标签对应第一版。旧题未经新语料标注不得直接复用。本轮只进行向量化和结果核验，不发起问句检索、重排或 LLM 调用。

### 运行、续跑与离线核验

在项目根目录使用 SWPU_RAG 解释器。第一条仅预览。第二条会调用接口，按组合保存第一批的断点。第三条正式执行，已保存的内容自动跳过。最后两条只读取本机已有材料。

~~~powershell
python embeddingExperiment/run_embeddings.py --v2
python embeddingExperiment/run_embeddings.py --v2 --run --probe --workers 6
python embeddingExperiment/run_embeddings.py --v2 --run --workers 14
python embeddingExperiment/verify_embeddings.py --snapshot outputs/v2-parent-child/20261226-130409-full
python embeddingExperiment/plot_embeddings.py --snapshot outputs/v2-parent-child/20261226-130409-full
~~~

`--workers` 控制并行的模型、维度组合数，同一组合按顺序组批。默认逐组执行。并行时每组单独使用连接、文件锁、日志和向量缓存。`--probe` 的成功用量计入同一套结果，试跑后各组暂记为 `incomplete`。它与 `--limit` 的独立抽样快照用途不同。

普通中断后直接重复正式命令。如果只有某组已退出并标为 `incomplete`，其余组合还在执行，可以单独补跑，例如 `python embeddingExperiment/run_embeddings.py --v2 --run --resume-incomplete --model m3 --batch-size 16`。此模式只接收现有断点，不会接管运行中或已完成的组合。快照总表在主进程结束或最后一次补跑结束时更新。运行中看每组 `metadata.json`，每 100 批刷新一次，实际断点按成功请求逐批写入。

[离线核验程序](verify_embeddings.py)重新比对 SQLite 与行映射，按批校验每个矩阵的摘要、形状、数据类型、有限值、L2 范数和重复输入的向量一致性，同时核对分段行、调用明细、Token 及费用。仅在全量 14 组全部通过后写出 `run-*.json`。复现其他快照时，需在后两条命令中替换目录名。

## 第一版 · 采集库正文

第一版取自 `data/corpus.sqlite3` 中各文档当前版本的 `chunks.text`。下列图表只统计第一版正文建库过程，不包含问题编码、检索或重排。

2026 年 12 月 17 日的 `baseline/20261217-193310-full` 快照现保留 **6 个模型、14 组配置**。每组均保留 77,503 个正文块的行映射。合计记录 60,951,388 个 token，按各组启动时保存的参考价估算约 **12.20 元**。这里的统计只覆盖保留的配置，历史实际扣费以平台账单为准。

[下载 14 组绘图数据](figures/baseline/20261217-193310-full/metrics.csv) · [查看离线绘图程序](plot_embeddings.py) · [查看检索初评](evaluation/README.md)

### 14 组配置的用时、费用和存储

本轮同一模型的各个维度使用了相同数量的 token，估算费用也相同。以 Qwen3-Embedding-4B 为例，四组每组约 0.60 元。选择 768 维时矩阵约 227.1 MiB，改为 1024 维约 302.7 MiB，增加了三分之一。矩阵数值区按 `行数 × 维度 × 4 字节` 计算，14 组合计约 **5.10 GiB**。

![14 组向量的任务用时、估算费用和矩阵大小](figures/baseline/20261217-193310-full/01_resources.png)

### 统一到 1024 维比较处理量

6 个模型都支持 1024 维。每个模型只取这一组，避免多测几个维度就多算几遍用量。77,503 行正文中有 55,117 种不同文本，精确去重省去了 22,386 行重复输入，占原始行数的 28.88%。长文本还会被切成多段，最终编码的片段数因模型而异。

![6 个模型在 1024 维下的分段、请求、用量与费用](figures/baseline/20261217-193310-full/02_inputs.png)

本轮 BGE 中文版有 3,714 行需要分段，约占原始行数的 4.79%。bge-m3 有 4 行，智谱有 24 行，Qwen 各组均为 0。分段行数受程序的预切分阈值影响。不同服务的分词和计量方式也会影响 token 数，比较清洗方案时宜固定模型、维度和分段策略。

### 并行与断点续跑

从首组启动到最后一组完成，共经过 **1 小时 48 分 38 秒**，最多同时运行 13 组。各组任务用时相加为 8 小时 08 分 09 秒，其中并行时段重复计入。用时包含网络、批量请求和写盘开销，且各组的并行条件不同，不能据此判断模型本身的推理速度。

![并行任务数和每组向量的实际运行区间](figures/baseline/20261217-193310-full/03_timeline.png)

上方曲线表示同时运行的任务组数，下方虚线表示等待续跑的时间。图中以 `metadata.json` 的启动和完成时间为边界，暂停前的终点近似取该段 `requests.csv` 的最后一条记录。全程共发起 27,433 次请求，其中 27,430 次成功。图二只统计成功请求。

## 离线重绘

在 PyCharm 直接运行 [plot_embeddings.py](plot_embeddings.py) 即可重绘上述三张图并导出 `metrics.csv`。绘图只读取快照元数据和续跑任务的请求记录，无需密钥、网络、数据库或重新生成向量。

也可在项目根目录执行以下命令。

```powershell
python embeddingExperiment/plot_embeddings.py --snapshot "outputs/baseline/20261217-193310-full"
```

默认读取 `baseline` 下最新的全库快照。`--snapshot` 可填绝对路径或相对于 `embeddingExperiment` 的路径。换一轮语料时，选择该轮已完成的快照目录。程序按 `figures/<实验名称>/<快照名称>/` 分开保存，每次重绘只更新相应目录中的图表和指标表。第二张图自动选择覆盖模型最多的维度，并列时优先 1024 维。

`metrics.csv` 每行对应一个模型与维度组合。`minutes` 是累计运行分钟数，`mib` 是矩阵数值区的 MiB，`split_ratio` 为分段行数除以原始行数，取值为 0 到 1。表中保留了原始精度和计费字段，方便复算。

## 在 PyCharm 启动第一版正文向量化

使用项目的 `SWPU_RAG` 解释器，运行 [run_embeddings.py](run_embeddings.py)。新环境建议使用 Python 3.12，在项目根目录执行 `python -m pip install -r embeddingExperiment/requirements.txt`。绘图和评测共用这份依赖清单，绘图需要系统安装微软雅黑、黑体或其他受支持的中文字体。

在「运行 → 编辑配置」中填写脚本参数。**留空只预览，加 `--run` 才会把正文发给服务商并可能计费。** 两个密钥分别取自 `SILICONFLOW_API_KEY` 和 `ZHIPU_API_KEY`，优先使用环境变量，其次读取本目录的 `.env`。只选一家时只需要对应密钥。

| 目的 | 脚本参数 |
| --- | --- |
| 核对全库规模、维度、预计请求次数和磁盘空间 | 留空 |
| 先取前 32 行，实测两家服务的全部组合 | `--run --limit 32` |
| 正式生成当前库的 14 组向量，或中断后继续 | `--run` |
| 只跑 Qwen 8B 的两个维度 | `--run --model qwen8b --dim 768 1536` |
| 只跑所有模型共同支持的 1024 维 | `--run --dim 1024` |
| 为新清洗版本单独建立实验 | `--run --name clean_v2 --db "P:\SWPURAG\data\corpus_v2.sqlite3"` |

最后一行的数据库路径仅作示例。若仍使用默认库，省略 `--db` 即可。`--limit` 按 `chunk_id` 升序取前 N 行，适合检查接口和文件格式。样本与全库各自计费，样本结果不并入全库。

当前库有 77,503 行，包含 55,117 种不同正文。默认每批最多 32 条，预览得到全库约 27,430 次请求，前 32 行约 19 次请求。实际次数随限流、重试和额外切分变化。全库矩阵合计约 **5.10 GiB**，还需留出共享快照和正在执行的组合所用的临时空间。建议先查看小样本的 `summary.csv` 和平台账单，再跑全库。

## 如何查找和复用实验

[目录树与文件索引](contend.md)列出了当前快照和结果。判断一次实验能否复用时，程序会核验文件中的签名。

- **实验名**由 `--name` 指定，默认 `baseline`。可用 `clean_v2` 存另一套清洗结果。改名会开启独立实验，即使原文相同，也可能再次计费。
- **快照名**用本地创建时间和范围组成，如 `20261217-193310-full`。取前 32 行时后缀为 `-sample32`。同一实验中，程序用完整的 `rows_sha256` 和抽样上限寻找已有快照，可跨日期续跑。正文、行序、版本或出处字段改变时另建快照。
- **服务商、模型名和维度**定位一组矩阵，例如 `siliconflow/Qwen3-Embedding-0.6B/1024/`。命令行仍可用 `--model qwen06b --dim 1024`。每个维度单独请求，已完成的组合会先校验再跳过。
- **题集与评测时间**位于对应快照的 `evaluation/` 下。相同输入复用问句缓存。重新分块后，要先核对标注的 `chunk_id` 和引文能否对应新语料。

CSV 导出时会自动生成中文说明。建库阶段可查看[汇总表字段](outputs/baseline/20261217-193310-full/summary-help.md)、[各组共用的请求字段](outputs/baseline/20261217-193310-full/requests-help.md)和[绘图数据字段](figures/baseline/20261217-193310-full/metrics-help.md)。检索阶段的同名汇总表含义不同，见[评测说明](evaluation/README.md)。

## 支持的组合和计费依据

下表仅列出目标维度 768、1024、1536、2048 中接口允许的部分。参考价按 2026-12-17 查到的公开信息填写，单位为人民币元 / 百万输入 token。

| 简称 | 服务商模型 ID | 本次维度 | 预切分字符上限 | 参考价 |
| --- | --- | --- | ---: | ---: |
| `qwen8b` | `Qwen/Qwen3-Embedding-8B` | 768、1024、1536、2048 | 30,000 | 0.28 |
| `qwen4b` | `Qwen/Qwen3-Embedding-4B` | 768、1024、1536、2048 | 30,000 | 0.14 |
| `qwen06b` | `Qwen/Qwen3-Embedding-0.6B` | 768、1024 | 30,000 | 0.07 |
| `m3` | `BAAI/bge-m3` | 1024 | 7,600 | 0 |
| `bge-zh` | `BAAI/bge-large-zh-v1.5` | 1024 | 480 | 0 |
| `embedding-3` | `embedding-3` | 1024、2048 | 2,800 | 0.50 |

[硅基流动嵌入接口](https://docs.siliconflow.cn/docs/api/embeddings-post)仅对 Qwen3 系列开放维度参数。两种 BGE 均省略该参数，校验返回的 1024 维。参见 [M3](https://www.siliconflow.cn/models/BAAI%2Fbge-m3) 和 [BGE 中文模型卡](https://huggingface.co/BAAI/bge-large-zh-v1.5)。

[智谱模型简介](https://docs.bigmodel.cn/cn/guide/models/embedding/embedding-3)给出了维度范围，[文本嵌入接口参数表](https://docs.bigmodel.cn/api-reference/模型-api/文本嵌入)明确列出 256、512、1024、2048。本实验取与目标清单的交集，即 1024、2048。若平台更新支持范围，可在 [providers.py](providers.py) 调整对应模型的 `dims`。

BGE 与智谱参考[硅基流动定价](https://www.siliconflow.cn/pricing)和[智谱在线定价](https://docs.bigmodel.cn/cn/guide/start/pricing)。Qwen 使用第三方公开参考价，来源为 [8B 和 4B](https://github.com/KAIWEILIUCC/llm-api-price-watch/blob/main/README_EN.md)及 [0.6B](https://global.modelmesh.info/zh/model/ali/qwen3-embedding-0.6b)。请以[硅基流动控制台](https://cloud.siliconflow.cn/me/models?types=embedding)与实际账单为准。开跑前可以修改 [providers.py](providers.py) 的单价。每个组合第一次启动时记录当时的单价，续跑沿用该值。

## 向量如何对应原文

1. 第一版提交子块正文，第二版提交含前缀的检索文本。服务商只收到文本和模型参数，独立的来源与定位字段保存在本机。按原字符串精确去重，同组的重复输入只需成功编码一次，写回时按各自的行号展开，保留每个原始 `chunk_id`。
2. 字符数用于预切分和控制批量，实际 token 数由平台返回。超长正文优先沿句末、段落切分。接口明确报告超长时，先拆小批次，单条仍超限时继续拆正文。每段向量单独 L2 归一化，再按各段字符数加权平均并重新归一化。`splits.jsonl` 记录分段行的 `row`、`chunk_id` 和各段长度。**这是长文本的近似表示**，不同模型切分的行数可能不同，分析召回差异时应同时查看 `split_rows`。
3. 接口可能乱序返回。程序按 `index` 还原输入顺序，检查条数、索引、维度、非零范数和有限值。最终 `vectors.npy` 为二维 `float32` 矩阵，每行已做 L2 归一化。`rows.jsonl` 第一行的 `row` 是 0，正好对应 `vectors[0]`。`chunk_id` 不能直接作为数组下标。
4. 只有 `metadata.json` 的 `status` 为 `completed` 才表示该组合可用。文件还记录签名、维度、预切分策略、运行参数、分段行数和矩阵校验值。以后将问题向量与文档向量比较时，需使用相同服务商、模型及维度，并对问题向量做相同归一化。

## 费用、时间与恢复

- `summary.csv` 按组合统计，`totals.json` 汇总本快照下已经启动的全部组合。分次运行时会重算汇总，跳过已完成组合不会再加一遍历史用量。`requests.csv` 每行记录一次请求的时间、输入条数、字符数、状态和平台用量。CSV 使用带 BOM 的 UTF-8，便于 Excel 打开。
- `elapsed_seconds` 为各次实际运行累计的秒数，包含网络等待、重试退避、断点写入和矩阵合成，不含两次启动之间的停机时间和公共快照准备时间。`request_seconds` 只统计发起请求到解析、校验响应的时间。两者都包含客户端开销，不能直接当成服务商模型的推理时间。
- `observed_tokens` 逐次优先取 `usage.prompt_tokens`，缺失时取 `usage.total_tokens`。`estimated_cost_cny` 按已知用量乘参考单价再除以一百万。若有成功请求缺少有效用量，`missing_usage` 会增加，收费模型的费用留空。免费模型估价为零。超时、进程被强制终止或写盘失败时，平台可能已扣费但本地还没收到或保存用量。优惠、赠送额度、调价也会造成差异。
- 每次成功请求会把片段向量和用量一起写入 `checkpoint.sqlite3`。正常中断后按相同参数重新启动即可。已完成组合会校验矩阵后跳过。未完成组合读取断点，只补未保存的片段。组合完成后移除临时缓存。`.run.lock` 用于阻止同一快照被同时启动，进程退出自动释放锁。
- 遇到限流或临时网络故障会有限重试。仍失败时停止并保留进度，可加 `--pause 1` 或改成 `--batch-size 16` 继续。密钥、余额、模型权限或响应维度异常时先核对服务商设置。运行期间请关闭正在编辑结果 CSV 的 Excel 窗口，以免 Windows 阻止文件替换。
