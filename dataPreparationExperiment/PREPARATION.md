,# 第二版语料的第一、二阶段

[本次结果](datasets/v2/quality_report.md) · [实验库](datasets/v2/corpus.sqlite3) · [程序入口](run_preparation.py) · [数据库定义](preparation/schema.sql)

本阶段在旧库的 2,685 份当前文档中只清洗 2,201 份教师主页。其余 364 份 HTML、120 份 PDF 仅登记来源。后续开展全库的 31 题评测时，需要等其他资料完成清洗，重新核对题集证据与 ID 映射。原有向量实验仍然读取旧库。

## 如何运行

在 PyCharm 使用 SWPU_RAG 解释器直接运行 run_preparation.py 即可。程序通过只读连接加载旧库的当前文档元数据，逐文件核验 SHA-256，不需要联网、模型权重或密钥。工作目录不影响原件路径。

在项目根目录也可以执行以下命令。第一条仅在内存中做范围和样例检查。第二条在样例通过后处理所有教师主页。第三条按新子块 ID 查看正文、父块、官方网址、本地原件并从网页重新验证定位。

~~~powershell
python dataPreparationExperiment/run_preparation.py --sample
python dataPreparationExperiment/run_preparation.py
python dataPreparationExperiment/run_preparation.py --dataset v2 --inspect 40374 19518 45441
~~~

上面的回查示例依次查看赵琴琴的研究领域、苟如意的研究方向以及廖静宇的一条论文记录。要对照人工修订前后的正文，可运行以下命令。

~~~powershell
python dataPreparationExperiment/run_preparation.py --dataset v2 --inspect 21892 37417 58325
~~~

首次正式运行生成 datasets/v2，重复运行新建 v2-年月日-时分秒 目录。回查其他轮次时将 --dataset 后的值换成对应目录名。只有完整写出 manifest.json，且 status 为 completed 的快照可用于后续实验。保留目录相对位置，报告中的本地原件链接才能正确打开。

依赖见 [requirements.txt](requirements.txt)。使用本机 Hugging Face 缓存中的 Qwen3-Embedding-0.6B 分词器。文件名、摘要及切块参数在 [chunking.py](preparation/chunking.py) 中。缺少目标文件时会停止并提示，防止不同计数口径混用。

## 第一阶段 · 原件清单与结构

[source.py](preparation/source.py) 沿原采集顺序合并 [12 份清单](../swpurag/discover.py)，按 URL 对齐 documents.current_version_id。目录页和历史版本不会自动混入范围。教师标题、正文选择器来自已核验记录。只在发布页或附件记录提供依据时保存附件所属网页。

| 表或视图 | 内容 | 关键约束 |
| --- | --- | --- |
| documents | 标题、单位、URL、发布页、原件相对路径和摘要、类型、日期、处理状态 | 复用采集库 documents.id，URL 唯一。stage 为 pending 或 processed |
| parents | 原件内的主题段或同类条目组。prefix 为共享检索上下文，body 保留整组清洗正文 | 通过 doc_id 找原件，ordinal 在文档内从 1 开始 |
| chunks | 独立检索的事实或连续段落。text 不重复附加共享前缀 | 通过 parent_id 找父块，ordinal 在父块内从 1 开始。状态为 ready、review 或预留的 excluded |
| retrieval_chunks | 可参与初检的 chunk_id、parent_id、doc_id、search_text | 仅包含已处理文档内的 ready 子块，按需拼接 prefix 与 text |

各快照独立分配父块、子块 ID。不要把 ID 当作向量矩阵行号，也不要套用旧版标注 ID。每轮 manifest.json 中的 retrieval_sha256 对按新子块 ID 排序的四列检索输入做摘要。若以后复用向量缓存，还需要比较实际检索文本和模型配置。

~~~sql
-- 生成向量或 BM25 索引时，先冻结以下结果和行号映射。
SELECT chunk_id, parent_id, doc_id, search_text
FROM retrieval_chunks
ORDER BY chunk_id;

-- 示例参数为本轮子块 ID。查询时并列显示证据正文、上下文和出处。
SELECT r.chunk_id, c.text, p.prefix, p.body, c.locator, d.title, d.url, d.raw_path
FROM retrieval_chunks r
JOIN chunks c ON c.id = r.chunk_id
JOIN parents p ON p.id = r.parent_id
JOIN documents d ON d.id = r.doc_id
WHERE r.chunk_id = ?;
~~~

## 第二阶段 · 教师主页

1. [HTML 解析器](preparation/html/parser.py) 复用原清单选定的正文容器，只遍历其中的文本和结构。按块元素、列表、单元格、显式换行拆出规范化行。处理空白与不可见字符，保留英文词间空格。经历表、成果表同时满足列头明确、列数一致、无行列合并歧义时，逐行生成带列名的记录。无表头的成果表需有多行年份、文献或项目号特征，按原行保留单元格顺序，只继承 rowspan 明确覆盖的内容。其他排版表继续向下遍历，避免把外层表和内层表重复入库。
2. [教师栏目识别](preparation/html/faculty.py) 按原网页显式标题和字段划分范围。标题只提供检索上下文。学术成果、项目和专利优先保留条目边界。基本资料和叙述性正文可在同一栏目内合并。教师姓名使用存档的标题，发布单位不等于当前任职或招生状态。相同正文在不同网页出现时保留各自出处。
3. [分块器](preparation/chunking.py) 对普通段落按约 300 Token 组段，含前缀的子块软上限 400 Token，父块约 1,500 Token。父块只在同一文档、同一栏目和同一复核状态内分组。长文本先考虑段落、句号、分号等边界，最后才在连续汉字之间切开。无安全切点则保留原文送审。允许一对一父子块，不按最短长度删除正文。
4. [入库核验](preparation/database.py) 校验顺序、行号、切片和正文完整性。复核记录进入独立父块，不会因命中其他正常子块而被带入上下文。[样例检查](preparation/quality.py) 只用于回归验证，不参与新正文生成。

**定位约定**　原件路径相对于项目 data 目录。每个网页的 selector 在 sources.jsonl 中保存一次。block_start 和 block_end 是该正文容器内规范化行的闭区间，从 1 开始。父块的 heading 指向共享栏目标题行。长段切开或同一行包含多个条目时，子块另存 start、end，表示将对应行用换行连接后从 0 开始的字符区间，包含起点，不含终点。父块的行号给出覆盖范围，精确切点看其子块。回查须使用这一轮的解析规则和原件。

## 复核入口

本次 v2 的 29 条待复核记录中，21892、58325 的年份从 20014 改为 2014，37417 仅移除两个乱码字符，未补写论文题名。三条修订都同步到父块和检索文本。其余 26 条及其独立父块已删除，包括只有句号的 41252 和网址含控制符的 43190。保留记录的 ID 不变，页内顺序仍连续。

程序先从原件验证每一行，再按[人工复核表](preparation/faculty_review.csv)处理独立的待复核块。原子块 ID 供查阅。程序用文档 ID 和规范化行号查表，再核对原件摘要、定位和原正文共同生成的指纹。原件、定位或文字发生变化时，旧决定不生效。未处理的异常仍进入 review.csv。通过 --inspect 回查修订条目时会显示原文和修订结果。

| 文件 | 如何阅读 |
| --- | --- |
| [sources.jsonl](datasets/v2/sources.jsonl) | 每份原件一行。id 对应旧文档，version_id 仅供对照。manifest、entry_id 指向原采集记录。phase 表示本轮清洗范围，selector 是 HTML 的正文入口 |
| [statistics.csv](datasets/v2/statistics.csv) | 每份已处理网页一行。首批样本标记为 1 表示参加预检。结构化表格数据行是规范化行的子集 |
| [structure.csv](datasets/v2/structure.csv) | 栏目标题、空字段、重复页名等未独立索引行及原因。标题可成为检索前缀 |
| [review.csv](datasets/v2/review.csv) | 仍待人工审核的子块及原因。全部处理完毕时仅有表头 |
| [faculty_review.csv](preparation/faculty_review.csv) | 逐条复核决定及匹配指纹。每轮实际生效的子块 ID 记录在 manifest.json 的 metrics.reviewed_chunks 中 |
| [long_inputs.csv](datasets/v2/long_inputs.csv) | 可检索文本超过旧中文版 BGE 客户端 480 字符预切阈值或超过本轮子块软上限的明细 |
| [manifest.json](datasets/v2/manifest.json) | 运行时间、解释器版本、原库与清单摘要、程序摘要、样例编号、长度分布、输出文件完整性信息 |

本阶段以文本层为准，不对教师主页中的图片做 OCR，不调用 LLM 补写内容。自动化检查能确认原件摘要、记录顺序和定位，但无法代替人工判断复杂页面的栏目归属。导出内容含公开教师资料与联系信息，保存在本机并从版本控制中排除。
