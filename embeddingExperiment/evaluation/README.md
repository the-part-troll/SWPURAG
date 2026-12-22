# 31 题云端向量检索初评

[评测入口](run_evaluation.py)使用 [v1 问题与标注](datasets/v1/questions.jsonl) 和 14 组[全库向量](../outputs/baseline/20261217-193310-full/)。只做稠密向量检索，不调用 BM25、重排或生成模型。

## 本轮结果

[本轮输出目录](../outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/)中保存了两张热力图和全部数据。橙框表示该列最大值，包含并列。

[平均召回率图](../outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/01_mean_recall.png) · [命中数图](../outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/02_hit_count.png) · [完整目录树](../contend.md)

| Top K | 平均召回率最高的模型 | 维度 | 平均召回率 | 该组合命中数 / 85 |
| ---: | --- | ---: | ---: | ---: |
| 15 | Qwen3-Embedding-4B | 768 | 77.47% | 58 / 85 |
| 20 | Qwen3-Embedding-4B | 1536 | 83.39% | 60 / 85 |
| 25 | Qwen3-Embedding-4B | 1024 | 85.88% | 61 / 85 |
| 30 | Qwen3-Embedding-4B | 1024 | 86.34% | 63 / 85 |
| 35 | Qwen3-Embedding-4B | 1024 | 86.57% | 64 / 85 |
| 50 | Qwen3-Embedding-4B | 768 | 88.82% | 70 / 85 |

平均召回率给每道题相同的权重，命中数给每个问题与正文块的配对相同的权重。例如 Top 30 时，4B 的 1024 维和 8B 的 2048 维均命中 63 对。前者 31 题均至少命中一条，后者有两题完全未命中，平均召回率分别为 86.34% 和 82.24%。Top 35 时命中总数最多的是 8B 的 2048 维，命中 66 对。

31 道题的标注仍为 `pending`，全部沿用原初评。未标注的段落可能同样相关。该轮结果只反映对这批已标注正例的召回，适合筛选下一轮候选配置。扩充题集、核对正例后再确定最终模型。

## 运行和复现

在 PyCharm 选择项目的 `SWPU_RAG` 解释器，运行 [run_evaluation.py](run_evaluation.py)。依赖已列在 [requirements.txt](../requirements.txt)。

- 无参数只核验问题、引用原文、数据库、语料快照、行号和 14 个矩阵的校验值。任一项不匹配都会在请求前停止。
- `--run` 允许请求缺失的问句向量。相同实验优先读取 `query_cache`，新请求可能产生费用。
- `--offline` 只使用已保存的问句向量重新检索、计分和绘图，缓存不足就停止。每轮结果写入新的时间戳目录，原数据保留。
- `--snapshot` 可指定某个快照。默认使用 `baseline` 最新的全库快照。下列命令从项目根目录离线复现这一轮。

```powershell
python embeddingExperiment/evaluation/run_evaluation.py --offline --snapshot "outputs/baseline/20261217-193310-full"
```

[dataset.py](dataset.py) 负责读取题集，沿用初评的六档 K 和同分处理规则。每个模型与维度组合一次批量编码 31 个问题，接口只接收问句及相应检索提示。Qwen 系列沿用旧初评的英文检索提示，BGE 中文版采用[模型卡推荐的中文指令](https://huggingface.co/BAAI/bge-large-zh-v1.5)，bge-m3 和智谱直接使用原问题。具体字符串保存在 `experiment.json`。

两端向量均已做 L2 归一化，每组一次矩阵乘法得到全库相似度。每题按分数降序、同分按 `chunk_id` 升序取 Top 50。相同正文对应的不同 ID 保留各自名次。其余五档 K 截取同一排名的前 K 条。这个做法适用于当前固定候选库、固定分数的精确检索。若后续算法按 K 改变候选或重新打分，需要重新检查能否共享排名。

评测结果保存在 `快照/evaluation/v1/评测时间/`。同级的 `query_cache/inputs.json` 保存问题、提示、行映射和正文矩阵的校验信息。输入不符时，离线模式会停止，允许请求时会另建 `v1-02` 等目录。

## 输出文件

| 文件 | 内容 |
| --- | --- |
| `01_mean_recall.png` | 每题命中的标注数除以该题全部标注数，再对 31 题取平均 |
| `02_hit_count.png` | 每格显示命中总数、总数除以 31、总数除以 85 |
| [`summary.csv` 字段](../outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/summary-help.md) | 84 行。另列跨题去重后的命中数及占 84 个不同正例 ID 的比例 |
| [`per_question.csv` 字段](../outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/per_question-help.md) | 2,604 行。含原问题、各档排名、标注、命中和漏召 ID |
| `rankings.jsonl` | 434 条 Top 50 排名，`chunk_ids` 和 `scores` 按位置一一对应 |
| [`timing.csv` 字段](../outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/timing-help.md) | 每组一行，记录 31 题批量编码和一次全库 Top 50 检索耗时、请求次数及用量 |
| `experiment.json` | 数据和矩阵签名、提示、标注状态、评测阶段用时、本轮新增用量及参考费用 |

`timing.csv` 中的 `query_api_seconds`、`api_attempts`、`query_tokens` 和 `reference_cost_cny` 属于首次编码该组问句的记录。`cached` 为真时本轮复用缓存，`api_plus_search_seconds` 只计本轮检索。`search_seconds` 包含矩阵打分、有限值检查和 Top 50 排序。`experiment.json` 中的 `evaluation_seconds` 包含问句获取、检索、计分和中间处理，排除预检和最终文件导出。批量耗时不能当成单用户在线延时，六档 K 也没有分别计时。

`20261217-213756` 这一轮保留了各组原始计时。整轮耗时无法按组准确拆分，因此 `evaluation_seconds` 留空。`measured_api_plus_search_seconds` 是保留的 14 组接口与检索时间之和，约 8.83 秒，不含计分和文件操作。后续每次独立运行都会记录自身的 `evaluation_seconds`。
