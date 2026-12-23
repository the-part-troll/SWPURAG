# 云端实验目录速查

[正文向量化与资源对比](README.md) · [第二版全库快照](outputs/v2-parent-child/20261226-130409-full/) · [第一版全库快照](outputs/baseline/20261217-193310-full/) · [第一版检索结果](outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/)

下面以当前的 6 个模型、14 组配置为例。相同结构的目录只展开一次。

```text
embeddingExperiment/
├── README.md                         建库步骤、用量、费用和三张图
├── contend.md                        本页
├── requirements.txt                  云端实验与离线绘图依赖
├── .env                              本机密钥，不提交
├── run_embeddings.py                 正文向量化入口，默认仅预览
├── verify_embeddings.py              复核行映射、矩阵、分段和请求用量
├── providers.py                      模型 ID、维度、单价与接口
├── corpus.py                         只读查询、去重、切分、行映射
├── pipeline.py                       断点续跑、矩阵合成与汇总
├── layout.py                         目录命名与已有快照定位
├── csv_help.py                       导出 CSV 时生成中文字段说明
├── plot_embeddings.py                从已保存的建库记录离线绘图
├── evaluation/                       检索评测程序与题集
│   ├── README.md                     结果、指标和运行方法
│   ├── datasets/v1/
│   │   ├── questions.jsonl           31 道题、正例 ID 和引文
│   │   └── manifest.json             标注规则、统计与语料签名
│   ├── dataset.py                    读题、K 值和同分排序
│   ├── run_evaluation.py             校验、问句编码、检索和计分
│   └── plots.py                      绘制两张检索热力图
├── outputs/v2-parent-child/20261226-130409-full/
│   ├── corpus.json                   阶段 4.3 语料来源与摘要
│   ├── rows.jsonl                    行号、检索文本、子块、父块及原件编号
│   ├── siliconflow/                   同第一版的 12 组配置
│   ├── zhipu/                         同第一版的 2 组配置
│   ├── summary.csv                    本轮各组统计，附字段说明
│   ├── totals.json                    本轮合计及完成组数
│   └── run-*.json                     全量核验通过后生成的记录
├── figures/v2-parent-child/20261226-130409-full/
│   └── ...                            第二版的三张建库资源图及绘图数据
├── figures/baseline/20261217-193310-full/
│   ├── 01_resources.png              建库用时、估算费用和矩阵大小
│   ├── 02_inputs.png                 同维度下的分段、请求与用量
│   ├── 03_timeline.png               并行与续跑时间线
│   └── metrics.csv                   绘图数据，附 metrics-help.md
└── outputs/baseline/20261217-193310-full/
    ├── corpus.json                   语料来源、创建时间和完整签名
    ├── rows.jsonl                    14 组矩阵共用的行号、正文和出处
    ├── summary.csv                   各组建库统计，附 summary-help.md
    ├── requests-help.md              本快照下所有 requests.csv 的字段说明
    ├── totals.json                   建库总用量、耗时和估算费用
    ├── run-20261217-193310.json      本轮执行时间与校验记录
    ├── siliconflow/
    │   ├── Qwen3-Embedding-8B/       768、1024、1536、2048 维
    │   ├── Qwen3-Embedding-4B/       768、1024、1536、2048 维
    │   ├── Qwen3-Embedding-0.6B/
    │   │   ├── 768/
    │   │   └── 1024/                 各模型的维度目录结构相同
    │   │       ├── vectors.npy       按行号排列的正文向量
    │   │       ├── metadata.json     参数、用量、运行状态与矩阵校验值
    │   │       ├── requests.csv      每次请求的状态、计时和用量
    │   │       └── splits.jsonl      长文本分段记录
    │   ├── bge-m3/1024/
    │   └── bge-large-zh-v1.5/1024/
    ├── zhipu/embedding-3/             1024、2048 维
    └── evaluation/v1/
        ├── query_cache/              inputs.json 核验输入，14 份 npz 缓存问句向量
        └── 20261217-213756/          一轮评测，三张 CSV 均附同名 -help.md
            ├── 01_mean_recall.png    平均召回率
            ├── 02_hit_count.png      命中数、题均命中和命中占比
            ├── summary.csv           每组每档 K 的汇总
            ├── per_question.csv      逐题命中、漏召和排名
            ├── timing.csv            每组问句编码与检索用时
            ├── rankings.jsonl        每道题的 Top 50 及相似度
            └── experiment.json       题集、矩阵、检索提示和本轮用量
```

## 如何定位一次实验

- `baseline` 是实验名。`20261217-193310-full` 表示 2026 年 12 月 17 日 19 时 33 分 10 秒创建的全库快照。抽取前 32 行时后缀为 `-sample32`。`figures` 和 `outputs` 使用同一实验名和快照名。
- 在快照内按服务商、模型、维度找正文向量。按 `evaluation/题集版本/评测时间` 找检索结果。时间取原始记录的本地时间，精确到秒。名称冲突时加 `-02` 等序号。
- 查请求明细时看快照根目录的 [requests-help.md](outputs/baseline/20261217-193310-full/requests-help.md)。两种 `summary.csv` 含义不同，分别看 [建库字段](outputs/baseline/20261217-193310-full/summary-help.md) 和 [检索字段](outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/summary-help.md)。
- `outputs/` 只保存在本机。备份时保留完整快照，矩阵依赖同一份 `rows.jsonl`，离线评测还需要 `query_cache/`。历史本地实验另见[归档目录](../localEmbeddingEvalDeprecate/README.md)。
