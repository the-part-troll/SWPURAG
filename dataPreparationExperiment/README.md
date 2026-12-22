# 数据准备实验

## 第二版语料的第一、二阶段

[程序说明与表结构](PREPARATION.md) · [运行入口](run_preparation.py) · [教师主页复核报告](datasets/v2/quality_report.md) · [新实验库](datasets/v2/corpus.sqlite3)

第二版登记当前 2,685 份原件，仅对 2,201 份教师主页从原始 HTML 重新解析并生成父子块。后续类型仍为待处理。首轮诊断与第二版建库分为两个入口，相互独立。

## 首轮语料质量诊断

在 PyCharm 中打开 [run_diagnosis.py](run_diagnosis.py)，选择项目的 `SWPU_RAG` 解释器即可运行。程序通过 SQLite 只读连接检查当前正文，读取旧实验记录，不导入原件、不改写数据库、不生成新语料或新向量。无需 API 密钥。

### 首轮结果

先看 [离线交互报告](outputs/20261221-202200/report.html) 或 [Markdown 版](outputs/20261221-202200/quality_report.md)。两版使用同一份正文。HTML 额外提供 17 组片段的前后文和可切换来源的长度分布。引用的原件按相对路径访问，在浏览器内打开 PDF 后可以核查表头与行列。数据中有教师信息和公开联系方式，输出目录沿用本机保存的方式。

### 运行诊断

在项目根目录执行以下命令。第一条只在新环境需要。第二条运行全部诊断，第三条仅打印指定正文及相邻块。

```powershell
python -m pip install -r dataPreparationExperiment/requirements.txt
python dataPreparationExperiment/run_diagnosis.py
python dataPreparationExperiment/run_diagnosis.py --inspect 27065 27075 68018
```

每次完整运行在 `outputs/年月日-时分秒/` 新建一个目录，结束时写出 `metrics.json` 及其他文件的摘要。保留既有运行结果。只查看正文无需重跑统计。每个模型的 Token 估算只使用已缓存的分词器，缺少对应文件时报告留空。依赖的文件名和哈希在 [encoding_audit.py](encoding_audit.py) 中。

### 诊断范围

- [audit_io.py](audit_io.py) 逐行核对 `data/corpus.sqlite3`、[全库行映射](../embeddingExperiment/outputs/baseline/20261217-193310-full/rows.jsonl)、[v1 题集](../embeddingExperiment/evaluation/datasets/v1/questions.jsonl)及 [20261217-213756 检索记录](../embeddingExperiment/outputs/baseline/20261217-193310-full/evaluation/v1/20261217-213756/)。核验对应原始文件的 SHA-256 和 PDF 页数。
- [overview.py](overview.py) 汇总长度、重复、异常字符、出处字段开销与缺少定位的页。[html_audit.py](html_audit.py) 检查网页栏目和段落边界。[pdf_audit.py](pdf_audit.py) 分析页内表格和顺序并导出原页截图。
- [encoding_audit.py](encoding_audit.py) 复用原程序的切分和组批函数，检查已保存的调用与分段明细。[ranking_audit.py](ranking_audit.py) 从既有排名复算命中数与平均召回率。此次诊断不检查向量数值本身。
- [report.py](report.py) 组织报告与原文案例，[template.html](template.html) 提供离线阅读和切换功能。CSV 以带 BOM 的 UTF-8 写出，见[字段说明](outputs/20261221-202200/csv-help.md)。

**适用边界**　代码绑定首轮基线，人工核实的 PDF 原页结论和选定的例子依赖这批文档。签名不一致时停止，以免把旧案例套在新数据上。未来诊断另一轮清洗时需要切换输入、核对人工案例与新旧 ID 映射。规则命中只生成复查线索，不能作为批量删除或合并的依据。
