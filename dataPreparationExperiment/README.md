# 数据准备实验

## 第四阶段 4.3 · PDF 清洗与完整语料

[原页与子块对照报告](datasets/v2-full/report.html) · [文字简报](datasets/v2-full/quality_report.md) · [完整实验库](datasets/v2-full/corpus.sqlite3) · [PDF 子块明细](datasets/v2-full/pdf_chunks.csv) · [程序入口](run_pdf.py) · [复现与字段说明](PDF_PREPARATION.md)

120 份 PDF 共生成 2,969 个父块、9,943 条可检索子块。合并复核版的 75,352 条 HTML 后，完整库中有 85,295 条可检索子块。报告提供 13 组原页对照。建议先看第 12、13 例的转导师流程和成果计分续表，旧块 27065 与 27075 的对照在第 3、4 例。

本轮未做向量化。后续从完整库的 retrieval_chunks 读取检索文本，旧版题集标注的相关块 ID 需重新核对。

## 第四阶段 4.2 · PDF 复核与补表

[原页与处理结论](outputs/pdf-4.2/20261226-004152/report.html) · [补充确认](outputs/pdf-4.2/20261226-004152/confirmed.csv) · [复核简报](outputs/pdf-4.2/20261226-004152/quality_report.md) · [程序入口](run_pdf_review.py) · [运行及字段说明](PDF_REVIEW.md)

已按[人工审核意见](阶段4.2人工审核.md)及补充确认处理 4.1 的全部 108 条线索。2314、2319 删除架构图及图题，2481 的《研究与发展管理》补为 B 级。保留同号异名课程，恢复 2276 的四张附表和 1956、1957、1959 的五页课程表。阶段 4.3 只读使用本轮 [parsed](outputs/pdf-4.2/20261226-004152/parsed/) 中的结构数据。

## 第四阶段 4.1 · PDF 解析与原页对照

[离线审核报告](outputs/pdf-4.1/20261223-214900/report.html) · [文字简报](outputs/pdf-4.1/20261223-214900/quality_report.md) · [待核清单](outputs/pdf-4.1/20261223-214900/review.csv) · [程序入口](run_pdf_layout.py) · [运行及字段说明](PDF_LAYOUT.md)

本轮已解析 120 份 PDF、1,089 页，覆盖表题、列名、合并单元格、跨页表格及正文。首页有五组原页对照，可逐页打开文档查看。99 页共 108 条原始线索，作为 4.2 复核基线保留。

## 第三阶段 · 其余 HTML

[质量报告](datasets/v2-html-reviewed/quality_report.md) · [复核结果及编号对照](datasets/v2-html-reviewed/reviewed.csv) · [待复核子块](datasets/v2-html-reviewed/review.csv) · [仅有来源的页面](datasets/v2-html-reviewed/source_only.csv) · [合并后的实验库](datasets/v2-html-reviewed/corpus.sqlite3) · [运行及字段说明](HTML_PREPARATION.md)

在 PyCharm 运行 [run_html.py](run_html.py) 即可复现。程序只读加载已复核的教师快照，清洗剩余 364 份 HTML，按[补充材料](supplements/html/)和复核记录修订后生成独立实验库。此快照只登记 PDF 的来源。

当前 `datasets/v2-html-reviewed` 已完成全部 21 条复核，其中 17 条修订或合并，4 条确认删除。库中 75,352 个子块全部可检索，待审清单为空。复核前的本地快照保留在 [v2-html](datasets/v2-html/)。用原待审编号查找处理结果可运行 `python dataPreparationExperiment/run_html.py --inspect 75020 70723 70139`。

## 第二版语料的第一、二阶段

[程序说明与表结构](PREPARATION.md) · [运行入口](run_preparation.py) · [教师主页复核报告](datasets/v2/quality_report.md) · [新实验库](datasets/v2/corpus.sqlite3)

前两阶段登记当前 2,685 份原件，完成 2,201 份教师主页的清洗、分块及人工复核。datasets/v2 固定保留这一阶段的结果，第三阶段将它作为只读输入。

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
