# 第三阶段 · 其余 HTML 的清洗和父子分块

[本轮质量报告](datasets/v2-html-reviewed/quality_report.md) · [已处理记录与编号对照](datasets/v2-html-reviewed/reviewed.csv) · [待复核清单](datasets/v2-html-reviewed/review.csv) · [完整 HTML 实验库](datasets/v2-html-reviewed/corpus.sqlite3) · [程序入口](run_html.py)

## 运行和回查

在 PyCharm 选择 SWPU_RAG 解释器直接运行 [run_html.py](run_html.py)。使用前两阶段相同的依赖和本地分词器，不需要联网。首次输出 datasets/v2-html-reviewed，再次运行会创建带时间的独立目录。默认回查复核后的 v2-html-reviewed。复核前的本地快照保存在 [v2-html](datasets/v2-html/)，查旧记录时指定该目录名。下列命令在项目根目录执行。

~~~powershell
python dataPreparationExperiment/run_html.py --check
python dataPreparationExperiment/run_html.py
python dataPreparationExperiment/run_html.py --dataset v2-html-reviewed --inspect 70157 70158 70208 72083 70837 74378
python dataPreparationExperiment/run_html.py --dataset v2-html-reviewed --inspect 70139 71197 72203 72596
python dataPreparationExperiment/run_html.py --inspect 75020 73505 70684 70685 70688 70723 73229
python dataPreparationExperiment/run_html.py --dataset v2-html --inspect 75020 73505
~~~

第一条只在内存中做全量核验。第二条正式生成。后四条依次查看普通案例、确认删除的编号、本次修订和修订前的原记录。命令也可查阅本轮继承的教师记录，如 21892。回查输出可能含公开电话和邮箱，适合在本机查看。

## 怎样核对人工补充内容

全部 21 个待审编号与结果的对应关系保存在 [reviewed.csv](datasets/v2-html-reviewed/reviewed.csv) 和 manifest.json 的 `metrics.html.resolved`。确认删除的编号对应空列表，CSV 中的现父块和现子块编号留空。一个编号拆成多块时，`--inspect` 先列出全部编号，再展示首个子块、所属父块和证据。要查看其他子块可直接传入相应编号。合并的旧编号只用于回查，在 SQLite 中请查合并后的编号。此次变更在原 HTML 编号分配完毕后执行，新子块从末尾追加，文档内阅读顺序以父块和子块的 ordinal 为准。

| 复核对象 | 处理与定位 |
| --- | --- |
| 通讯录 | 11 行续号并入 10 条具名记录。75019 和 75020 并入 75018，三个号码归在原表的 MBA 中心招生办公室名下。其余 9 行按相邻行的排版推断，处理依据单独注明。表内行号仍可在 table_rows.csv 逐行查到。 |
| 73505 | 按人工核定仅修正预约年份为 2025，归档网页仍为 2024。回查时显示两个版本。 |
| 70684、70685、70688 | 三助按助管与助教、助研分开。勤工助学用文字稿，自主招聘和统筹招聘共用父块，各自保留全流程。定位到 Markdown 行号。 |
| 70723 | 通知附件 1 每个项目独立成父块，分名额和标准、申请条件、评定程序和材料时间三个子块。前缀保留通知与项目名，定位到工作表单元格。 |
| 73229 | 按转写的学位点表逐行生成子块，保留层次、专业、代码和备注。表中未单列的“项目管理”只保留在网页概述 73228 中。 |
| 70139、71197、72203、72596 | 人工确认删除孤立图片标题、跨列勾选及两行仅有类别的课程记录，同时移除各自独占的父块。原件不变，规范化行和原因保留在 structure.csv。 |

[本地补充材料](supplements/html/) 中两份 Excel、三助说明和勤工助学文字稿参与建库。Mermaid 与 MBA 截图仅留作对照。[复核清单](preparation/html/reviewed.json) 固定原件、规范化行及文字摘要和六份文件的摘要。[材料读取程序](preparation/html/supplements.py) 用标准库只读解析这两份指定表格，仅展开明确的纵向合并单元格，保留代码前导零。[修订程序](preparation/html/corrections.py) 在内存中核对原始子块及相邻行，遇到来源、内容或位置变动会停止，避免将旧决定套用到新版网页。

## 输入和分块方法

1. 以 [已复核的教师快照](datasets/v2/manifest.json) 为只读输入，核对旧库、采集清单与教师快照文件摘要。在内存复制数据库，保留已有 ID 及删除造成的编号空洞。从两个表的最大 ID 之后分别分配编号。核对教师检索输入的内容与顺序，原始归档、旧库和上轮实验均不修改。
2. [页面解析](preparation/html/pages.py) 对每份新处理的 HTML 重新验证原件摘要，读取清单指定的正文区域。分开图书馆两个馆舍，按原清单中的定位及文字检查排除项。跳过脚本、视频占位和菜单，记录按钮、重复标题和空签字栏等处理原因。发布日期使用清单或网页明确的日期，更新日期单独标记。文号随前缀保留。
3. [表格解析](preparation/html/tables.py) 按显式跨行和跨列恢复列位置。课程表可合并两级表头，行内同时包含课程名、代码、学分和勾选学期。原件明确更换列名时重新识别。排版表继续读取段落。通讯录按岗位拆分，保留原号码写法，先隔离缺名行，仅合并本次清单指定的续号。没有可靠列名的表保留单元格顺序。
4. [栏目和条文分组](preparation/html/sections.py) 将单位、标题、可确认的日期、文号、栏目和适用对象拼入父块前缀。短条文保留结论与分项，较长条文按段落分开并复用条号或上位语句。独立问答、校历事项、人员名片和表格行保留各自边界。长表格行复用事项或时间等短字段。没有正文承接的编号名录回到正文，避免期刊名等内容被当成空栏目。
5. 沿用 [通用分块器](preparation/chunking.py) 的 300 Token 目标值、400 Token 子块软上限及 1,500 Token 父块软上限。按本地 Qwen3-Embedding-0.6B 分词器估算实际输入，优先在段落或标点处切分。原件定位使用规范化行号，长段另存字符偏移。表格按整个正文区域的表序号和表内行号另建对照清单。
6. [质量核验](preparation/html_quality.py) 只在分块后核查真实案例。检索视图只返回 ready 子块。review 子块独占父块，等待人工判断。数据清单里有 120 份 PDF，第三阶段只登记已知关联，不提取 PDF、图片或视频正文。13 个内嵌 PDF 发布页未能按网址关联到当前清单中的 PDF，保留待查。

## 如何读实验结果

沿用[前两阶段的三张表和一个视图](PREPARATION.md)。数据库、sources.jsonl 和检索摘要覆盖合并结果，CSV 以及 manifest.json 中的 metrics.html 只统计这次处理的 364 页。documents.stage 为 processed 表示该 HTML 已经过处理。仅有附件或视频的发布页可以没有父块。PDF 的 stage 为 pending。子块 ID 不能当作向量矩阵行号，旧库标注需要重新核对。

| 文件 | 用途 |
| --- | --- |
| [quality_report.md](datasets/v2-html-reviewed/quality_report.md) | 待审原因、逐条预览、原件链接、正文覆盖、可核对的例子与长度分布 |
| [review.csv](datasets/v2-html-reviewed/review.csv) | 文档、父块、子块 ID 及规范化行范围和待核原因。按子块 ID 回查，未在表内复制联系方式 |
| [reviewed.csv](datasets/v2-html-reviewed/reviewed.csv) | 每个处理结果一行，包含原待审编号、现父子块编号、处理依据、来源文件和位置。多个原编号用顿号分隔 |
| [statistics.csv](datasets/v2-html-reviewed/statistics.csv) | 每页的新旧数量、结构行、结果类型、图像数量、附件关系和原件。图片数为正文区域的 img 元素数。内嵌 PDF、视频两列用 1 表示检出 |
| [source_only.csv](datasets/v2-html-reviewed/source_only.csv) | 完整的无正文页面列表。关联以 PDF 的 landing_url 与 HTML 的 url 相同为准。空值不表示网上没有附件 |
| [structure.csv](datasets/v2-html-reviewed/structure.csv) | 未单独索引的规范化行及原因。标题、文号和表头可以出现在最终检索输入中 |
| [tables.csv](datasets/v2-html-reviewed/tables.csv) | 每张解析表的物理行数、处理方式和生成的数据行数。结构异常单列，排版表的段落不计入数据行 |
| [table_rows.csv](datasets/v2-html-reviewed/table_rows.csv) | 表内物理行、规范化行与子块 ID 的关系。表序号、行号均从 1 开始。一行分成多个子块时会出现多条映射，整张名片取起始行 |
| [examples.csv](datasets/v2-html-reviewed/examples.csv) | 通过校验的代表性案例。旧块 ID 只在有明确对应时填写，不能作为完整 ID 映射 |
| [long_inputs.csv](datasets/v2-html-reviewed/long_inputs.csv) | 检索输入超过 480 字符或超过子块 Token 软上限时登记。字符阈值沿用上一轮，不能据此断定模型会截断 |
| [sources.jsonl](datasets/v2-html-reviewed/sources.jsonl) | 全部文档出处。phase 为 html 表示第三阶段。regions 记录正文区域和馆舍，pdf_ids 指向已关联附件，html_result 记录处理结果，supplements 指向参与建库的补充文件及摘要 |
| [manifest.json](datasets/v2-html-reviewed/manifest.json) | 运行时间与依赖、程序和文件摘要、教师快照标识、分块参数及汇总。metrics.retrieval_sha256 按新子块 ID 排序后计算 |

可以直接用以下查询复查隔离内容。正式建立向量索引或 BM25 索引时应读取 retrieval_chunks，并固定同一份 chunk_id 顺序。

~~~sql
SELECT c.id AS chunk_id, p.id AS parent_id, d.id AS doc_id,
       d.title, p.prefix, c.text, c.locator, d.raw_path
FROM chunks c
JOIN parents p ON p.id = c.parent_id
JOIN documents d ON d.id = p.doc_id
WHERE c.status = 'review'
ORDER BY c.id;
~~~
