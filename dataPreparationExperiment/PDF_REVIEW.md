# 阶段 4.2 · PDF 复核与补表

[本轮离线报告](outputs/pdf-4.2/20261226-004152/report.html)列出两项补充结论和原页。点图查看整页，向下展开文档 2276 的各表或其他修订。页码均按 PDF 文件顺序从 1 起算。后续建库见[阶段 4.3](PDF_PREPARATION.md)。

## 运行

用 SWPU_RAG 解释器在 PyCharm 直接运行 [run_pdf_review.py](run_pdf_review.py)，沿用 4.1 的依赖。也可以在项目根目录使用以下命令。

~~~powershell
python dataPreparationExperiment/run_pdf_review.py
python dataPreparationExperiment/run_pdf_review.py --check
python dataPreparationExperiment/run_pdf_review.py --verify 20261226-004152
~~~

默认在 `outputs/pdf-4.2/年月日-时分秒/` 中导出独立结果。第二条只检查。第三条重新处理全部原件，逐份比对已保存的结构、来源和文件摘要。只有目录内的 manifest.json 标为 completed，才表示导出完成。

## 来源与处理范围

- 原料为 [4.1 快照](outputs/pdf-4.1/20261223-214900/)、120 份 PDF 原件、[人工审核意见](阶段4.2人工审核.md)和[四份附表副本](supplements/pdf/2276/)。运行时无需访问项目外的 Excel 文件。原件及 4.1 全部结果保持只读，报告中部分整页图沿用 4.1 的相对路径。
- [复核程序](preparation/pdf_review/revise.py)按本批次原件处理。四份团队文档各自截到首个研究方向之前，保留原始物理页序。2503 保留通知及操作文字。2314 和 2319 都删除架构图和图题，保留 2319 同页课程表和表注。2481 第 10 页的《研究与发展管理》按人工确认补为 B 级，保留原始空格与判定依据。
- [附表程序](preparation/pdf_review/annex.py)只读用户提供的工作表。按文档 2276 第 14–18 页原图对齐课程、课时、学期、修读要求、符号和备注。用附表二独立核对必修学分。选修清单列的是可选项，同一组共用的修读要求只能计一次。
- 同号异名按原行保留。后续引用一门课程时应结合文档、方案、表组、原页及行号。1959 第 13 页的两个序号 42 也保留原值。
- 该批决定绑定 4.1 快照、审核文件和工作表的摘要。后续有新决定时，需同步更新对应处理、核验条件和摘要。程序不会根据 Markdown 中的文字自动执行操作。本阶段未切 PDF 检索块，未写入 SQLite，未调用模型。

## 结果与字段

| 文件 | 查看内容 |
| --- | --- |
| report.html、quality_report.md | 原页对照、处理统计和核验边界 |
| confirmed.csv、review.csv | 补充确认的两项结论与仍待判断的线索。当前不再有待定项 |
| reviewed.csv | 与 4.1 的 review.csv 顺序对应。原序号从数据第 1 行算起，原对照页指向当时的版面。正文中的“┆”标示原始分页处 |
| 2276_changes.csv | 逐格记录文件页、附表序号、课程序号、课程名、Excel 地址、原列名、附件值和复核值。移动一个值时原格和目标格分别计数，空白不代表数字零 |
| parsed/文档ID.json.gz | 每份文档一份复核结果。结构继承 [4.1 说明](PDF_LAYOUT.md)，下表列出补充字段 |
| manifest.json | 来源、程序和输出 SHA-256、统计、运行起止时间与耗时 |

| 位置 | 读取约定 |
| --- | --- |
| pages、paragraphs | 物理页序不变。保留的正文按 paragraphs 读取，refs 指向本轮页内行。调整过的原行可通过 source_lines 回查 4.1。页面原有几何统计如 chars、before 仍描述原始版面，不能当作清洗后字数 |
| pages[].issues、页内表的 resolved | 前者是仍需判断的页面。后者记录已经审核过的表格线索。原始图像和被排除的文字仅在原件或 4.1 回查 |
| tables[].rows | values 为与 columns 对齐的复核值。origins 保留原始格定位。reviewed_fields 按列下标保存原值、依据和物理格来源。文档 2481 期刊等级的 original 为空，可按 reason 区分人工补值和原始文字 |
| 2276 的新增表 | coordinate_space 为 worksheet，xs、ys 是工作表网格索引，不能用作 PDF 裁剪坐标。source 记录归档路径、摘要和工作表名。sheet_rows 把物理片段各行映射到 Excel 行，sheet_row 给出数据行或表注的实际行号，均从 1 起。跨页从同一工作表接续，组内共享格可由 origins 和 cells 的跨度识别 |
