# 阶段 4.3 · PDF 清洗、父子分块与完整实验库

[原页对照](datasets/v2-full/report.html) · [质量简报](datasets/v2-full/quality_report.md) · [完整库](datasets/v2-full/corpus.sqlite3) · [子块明细](datasets/v2-full/pdf_chunks.csv) · [入口程序](run_pdf.py)

本轮只读加载 [HTML 复核版](datasets/v2-html-reviewed/) 和 [PDF 4.2 确认版](outputs/pdf-4.2/20261226-004152/)。120 份 PDF 整理为 2,969 个父块和 9,943 条可检索子块。完整库共有 2,685 份来源、22,918 个父块、85,295 条可检索子块。沿用第三阶段的 56 份只登记来源的 HTML，详见[原清单](datasets/v2-html-reviewed/source_only.csv)。

## 怎样审核

- 在浏览器打开 [report.html](datasets/v2-full/report.html)。每个例子从 SQLite 实际检索视图取出。点击原页可放大，展开父块可以看到同组相邻内容。文件页从 1 起算，可能不同于印刷页码。
- 建议先看 [2272 的转导师流程](datasets/v2-full/report.html#c80545) 与 [2337 的跨页计分](datasets/v2-full/report.html#c83684)。前者按原图箭头整理，后者把被夹在正文中的分值移回相应档次。两处均保留原页及复核段落编号。
- [84825](datasets/v2-full/report.html#c84825) 对应《研究与发展管理》，等级依据为人工确认。2314 第 10 页不生成子块。2319 第 14 页仍有选修课和表注。查看[同号异名原行](datasets/v2-full/same_codes.csv)可核实 4 个课程号涉及的 12 行。
- 旧块 27065 对照 [77184](datasets/v2-full/report.html#c77184)，旧块 27075 对照 [77200](datasets/v2-full/report.html#c77200)。后者从一条表头改成按学期读列，一张表对应多条新证据。以上两例不能用作整库编号映射。
- [原表重复](datasets/v2-full/duplicates.csv)列出 184 和 2328。两个原表各自把同名高数写了两行，均保留。2473 的国际贸易专题在原页只有一行，按同一课程名单元格合并逻辑行 30–32，保留课程号 31000010019。

## 运行与复现

在 PyCharm 中使用项目的 SWPU_RAG 解释器直接运行 run_pdf.py。也可以从项目根目录运行下列命令。依赖沿用 [requirements.txt](requirements.txt)，本地 Qwen 分词器只计长度，不加载权重，不访问云端。

~~~powershell
python dataPreparationExperiment/run_pdf.py --check
python dataPreparationExperiment/run_pdf.py
python dataPreparationExperiment/run_pdf.py --verify v2-full
python dataPreparationExperiment/run_pdf.py --inspect 84825 77184 77200 80545 83684
~~~

第一条进行内存试建。第二条写入独立目录，首次使用 datasets/v2-full，已有同名目录时新建带年月日和时分秒的目录。第三条从头重放，按 ID 顺序核对三张表、检索视图、来源清单和已导出文件摘要。第四条按子块 ID 回查，要查看后续快照可在第四条末尾追加 --dataset 和快照名。PDF 会重建对应文档来核对正文、父块与定位。HTML 直接显示已保存的原件、定位和父子正文。

本轮绑定 HTML、4.2、原始采集库、原件、审核材料和分词器的摘要。4.2 的判定依据见[复核说明](PDF_REVIEW.md)。快照完成以 manifest.json 中的 completed 为准。如果今后更换来源或审核结论，应先产出对应的上游快照并复查案例，避免把当前的页码与人工决定套到新文件上。

## 分块方法

1. [正文](preparation/pdf_chunks/text.py)沿用 4.2 的阅读顺序，让跨页的同一段保持连续。以方案、章节、条目和表格边界控制上下文。题名和栏目可进入前缀，空签字栏、单独附件编号、重复续表标记等不单列。四份团队文档只保留审核指定的介绍。
2. [表格](preparation/pdf_chunks/tables.py)优先按可独立回答问题的记录切分。课程按行，学分按学期列，毕业要求按观测点归并支撑课程，矩阵保留非空标记，招生方向加学院和专业。答辩安排将共用的时间、完成方式与材料清单放在同一事项下。附表 2276 使用 4.2 校对值，保留工作表行号。合并单元格中的学分和招生人数只应在组内计算一次。
3. [父子关系](preparation/pdf_chunks/model.py)只合并同文档、同类型、同上下文、同分组的连续证据。正文以约 300 词元为分组目标，检索子块含前缀的预算为 400，父块含前缀为 1,500。短事实按语义保留。长段按标点安全拆分，无法安全切分的材料单独隔离。
4. [核验](preparation/pdf_chunks/audit.py)检查所有复核段落、7,771 行逻辑表和实际子块的对应关系。学分表一行可提供九列证据，双栏表一行可对应两个子块，办事表的一行可同时支持公共事项与材料清单。排除表行仅有 2328 的两个重复表头和 2465 的末尾空行。核验范围始于 4.2 确认版，不能替代逐页人工审核。
5. 在内存中复制 HTML 复核库，从原有父、子块的最大 ID 分别接续，完成核验后写入独立 SQLite。HTML 的编号空洞保留，PDF 子块范围为 75394–85336。不要按最大编号推算条数。

## 如何使用数据库

沿用[三表及视图](preparation/schema.sql)。初检从 retrieval_chunks 读取带前缀的 search_text。命中后可通过 parent_id 取回同一上下文。以下示例同时返回出处和父块，便于在 SQLite 中抽查。

~~~sql
SELECT r.chunk_id, r.parent_id, r.doc_id, r.search_text,
       p.prefix, p.body, c.locator, d.raw_path, d.landing_url
FROM retrieval_chunks AS r
JOIN chunks AS c ON c.id = r.chunk_id
JOIN parents AS p ON p.id = r.parent_id
JOIN documents AS d ON d.id = r.doc_id
WHERE r.chunk_id IN (84825, 77184, 77200, 80545, 83684)
ORDER BY r.chunk_id;
~~~

原件按 data 目录下的 raw_path 打开。sources.jsonl 沿用 HTML 清单，PDF 增加相对 dataPreparationExperiment 的 pdf_record、对应摘要和可选的 pdf_supplements。原始物理单元格保存在 4.2 记录中，SQLite 中不重复保存整份表格。后续向量和标注应绑定 manifest.json 的 metrics.retrieval_sha256。旧版 31 道题可重新核对题意，旧块标签和旧向量不能直接复用。

## PDF 定位与明细

| 字段 | 含义 |
|---|---|
| page、page_end | 主证据的首尾文件页。单页省略末页。表格可包含复核来源页，范围中间的页不一定全部用到 |
| paragraphs | 4.2 的段落编号，按 paragraphs 中的 id 回查 refs 及文件页 |
| table、row、row_end | 4.2 逻辑表号、首行、末行，均从 1 开始。物理表号和表内行号另查 table_rows.csv |
| other_rows | 除首行之外的非连续来源，每对数字依次为逻辑表号、逻辑行号 |
| requirement_rows、requirement_pages | 观测点引用的上文毕业要求所在行，必要时另记来源页 |
| column、term、part | 从 1 起算的列号、学期或答辩事项中的具体部分 |
| sheet_row、sheet_rows、header | 2276 附表对应的工作表数据行或表注行，header 标识表头说明 |
| transcription、category_row | 原图重排或续表转写标记。2337 的类别取自上一页末行，续表的内容按原始段落回查 |
| start、end | 仅用于长文本切片，按整理后的单元计字符，左闭右开 |

[子块明细](datasets/v2-full/pdf_chunks.csv)可按文件页、类型、子块编号筛选。[逻辑行去向](datasets/v2-full/table_rows.csv)中“续接位置”依次为文件页、页内表号、表内行号。工作表行表示补充材料原行。多条编号以顿号分隔。[结构记录](datasets/v2-full/structure.csv)和[待核清单](datasets/v2-full/review.csv)分别说明未单列的结构内容和被隔离的异常。其余文件说明见[质量简报](datasets/v2-full/quality_report.md)。CSV 均为带 BOM 的 UTF-8，导入时请将长课程号设为文本。
