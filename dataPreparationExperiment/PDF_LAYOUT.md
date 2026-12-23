# 第四阶段 4.1 · PDF 版面与跨页解析

本轮只读 [HTML 复核版来源清单](datasets/v2-html-reviewed/sources.jsonl) 和项目内的 PDF 原件。按文档 ID 核对文件哈希，对照[首轮诊断](outputs/20261221-202200/pdf_tables.csv)中的页首课程号。程序不写入任何 SQLite 库，不切检索块，不调用网络服务。原始图片和待核断点留给 4.2。

## 运行

在 PyCharm 选择 SWPU_RAG 解释器运行 [run_pdf_layout.py](run_pdf_layout.py)。新环境从 [requirements.txt](requirements.txt) 安装依赖。也可在项目根目录运行以下命令。

~~~powershell
python dataPreparationExperiment/run_pdf_layout.py
python dataPreparationExperiment/run_pdf_layout.py --refresh
python dataPreparationExperiment/run_pdf_layout.py --check
python dataPreparationExperiment/run_pdf_layout.py --inspect 2314 14
~~~

默认使用 4 个进程。内存紧张可加 `--workers 1`。首次从原件生成物理版面，再次运行会校验并复用 `outputs/pdf-4.1/cache`。第二条忽略旧缓存。第三条完成全量结构检查，可刷新缓存，不导出新报告。第四条查最新已完成轮次的文档 2314 第 14 页，附加 `--run 年月日-时分秒` 可选历史轮次。

## 审核入口

每次完整运行在 `outputs/pdf-4.1/年月日-时分秒/` 下保留独立结果。直接用浏览器打开 `report.html`，可从五个案例、待核清单或文档索引进入逐页对照。浅橙色页码有待核线索，重点页可点原图放大，其他页可打开原始 PDF。链接使用物理页码，印刷页码仅作参考。文档 ID 与旧版本 ID 可能不同。

| 结果文件 | 用法与口径 |
| --- | --- |
| quality_report.md、report.html | 简报和离线入口。配套的 report.css、viewer 和 previews 需保留相对位置 |
| review.csv | 优先级、文档 ID、文件页、对象、位置、原因和对照页。按线索计数，同页可有多条。未接续的断点可能恰是自然段落边界 |
| documents.csv | 文档及旧版本编号、标题、物理页数、表组数、待核页数、相对 data 的原件路径及摘要 |
| pages.csv | 每页的类型、去重后字符数、图像与表框数量、适用方案、章节、版面或表格线索。正文断点及课程号冲突另见 review.csv |
| tables.csv | 每个物理表片段一行。逻辑表号在同一份文档内有效。表头行数包含表内通栏题名，续页可以为零。合并恢复的行按起始页计数 |
| links.csv | 接续与保留分段的候选。起止页、逻辑表号、判据及文字断点，分隔符“┆”表示原始分页处 |
| images.csv | 图像对象、原图尺寸、页面占比及页级线索。占比按显示框与页面相交面积计算，不代表文字覆盖率 |
| codes.csv | 同一表组内，同一个十位课程号对应多个不同课程名的原始行。原件保留原值，名称差异不一定意味着原文有错 |
| cases.csv、baseline.csv | 固定案例回归及旧诊断的 12 个可疑片段。检查首个课程号是否再出现于同一片段的后续数据行。不能据此推断所有课程号正确 |
| parsed/文档ID.json.gz | 按文档保留物理版面及恢复结构，便于后续核定和父子分块 |
| manifest.json | 程序、基线和原件摘要，运行环境、用时、统计与结果文件校验值。生成此文件表示完整运行结束 |

## 如何回溯结构

- [物理版面](preparation/pdf_layout/extract.py) 使用 pdfplumber 定位字符和网格。去除识别线条时干扰表格的白色无描边底框，保留黑色细矩形。若多根纵线在页首或页尾同高终止，可补一条候选横线重新求格。该操作留下辅助线位置及审核标记。未进入网格的字符按原页读取。pypdfium2 单独渲染重点页。
- [文档结构](preparation/pdf_layout/structure.py) 按页面纵向位置、横向位置排列正文与表格，识别章节、方案标题和表题，避免跨表收集标题。元数据标题与原页局部标题均保留。页末语句未结束、下一页字号和位置相符且没有新条目或表格时，尝试跨页接续。栏目复杂或多栏的页面仍可能需要核对。
- [表格恢复](preparation/pdf_layout/tables.py) 使用原格覆盖范围展开纵向合并，按列恢复多层字段。每个独立表题限定当前表格。跨页要求列边界可对齐并具备额外依据，例如重复表头、序号连续或同一列的取值类型。表格延续、共享类别和同一行断句分别判断。普通空白保持为空。依据跨页排版推断的共享格、补线形成的表格、科研图示里的网格均需复查。
- [核验](preparation/pdf_layout/quality.py) 对比实际案例与旧诊断。程序逐一核对每份文件的页序、保留行和物理表行归属。核验只说明解析结果内部可回查，不能证明原页全部文字、表格或隐含语义均正确。不会自动修正同号异名、异常字形或图片中的数字。

结构数据中 `pages` 保存物理页，`paragraphs` 保留原行引用，`tables` 保存文档内的逻辑表组，`table_links` 和 `text_links` 记录跨页依据。页码、页内表号、表内行号、正文行号均从 1 开始。左上角为坐标原点，单位为 PDF 点。物理表的 `xs/ys` 表示网格线位置，`cells` 的五项为起始行、起始列、结束行、结束列、原文，网格索引从 0 开始且不含结束位置。`opened` 标记从开放边界收回字符的单元格下标。

逻辑表的 `columns` 与各行 `values` 顺序对应，`origins` 从逻辑列下标映射至页内物理单元格下标，两者从 0 开始。横向合并值只放入首列，具体跨度看原格。跨页行额外保存 `continued_at`，跨页字段的 `sources` 指向两页的页号、表号和单元格下标。学期学分表的 `terms` 是按学期读取原值的辅助视图，不重新计算学分。
