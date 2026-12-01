# H14 作答与单列复审判据

2026-12-01，以 `b0fc64ab6b79aa1eaa3ffc41458550404f1bb33b` 为基线。使用 Anaconda `SWPU_RAG`、默认 `ask`、词法检索、共享 Top 5、`deepseek-flash`。本轮只改作答及本轮验收文件，没有改变检索排序、归档、清单或默认库。

默认库保持 **21 篇、833 块、38 条导入记录**，SHA-256 前后均为：

`574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`

## 修改前记录与修复

先保存 [五题及判据](../samples/h14-review/acceptance.json)、[冻结与保留文件哈希](../samples/h14-review/freeze.json)，随后运行 [修改前默认问答](h14-review-before.jsonl)。H14 已有第 6 段，却仍称缺少分馆安排，没有用完整开放表作出判断。

提示存在两处冲突：总规则笼统禁止从“只列某馆”判断其他馆，单日规则又把补常规钟点的要求接在 `not_scheduled` 之后。现在明确完整时刻表的例外，并将补同馆常规开馆钟点限定到 **`regular_resume` 明确恢复正常开放**的情形。未安排开放时不能补常规钟点，也不能使用其他馆的开馆时间。

作答前另核对**实际入选证据**：所问日期须在行范围内，公告总体覆盖所问馆舍、行内地点未列该馆，正文仍完整保留日期、地点、时间三列，正文日期与行范围一致。只有通过核对的整行才能支持 `not_scheduled`。缺失、残缺或不适用时不能保留确定的否定判断；多日期合问只把缺行的那一天改为未确认，保留其他日期或服务的证据。

生产规则没有写入 H14 编号、固定日期或答案。8 月 31 日的常规参考说明明确补上“现有归档暑期表未覆盖所问日期”，不声称当日实际开放或未安排开放。

## 默认 ask 实答验收

| 题目 | 最终结论与引用 |
| --- | --- |
| H14 原问 | **answered**：“2026年8月25日，暑假开放安排通知只列出成都总馆9:00-21:00，成都分馆未安排开放，因此没有公布当天成都分馆的开馆时间。”引用暑期通知 **§6 整行**，没有补分馆常规钟点 |
| P10 | **answered**。26 日分馆未安排开放；27 日 **8:00–22:00**、可 20:30 等候；查收查引电话预约 **83032466**，分别引 §6、7、10 |
| HR01 同日总馆 | **answered**。按 §6 的 **9:00–21:00**，即 **9:00 开馆**，没有将分馆判断用于总馆 |
| HR02 8 月 31 日分馆 | **answered，附范围说明**。仅引同馆常规表的 **8:00–22:00**供参考，明确归档暑期表未覆盖该日，不能据常规表确认实际开放 |
| HR03 日期换序 | **answered**。先 27 日、后 26 日，仍完整保留两日结论及电话预约，三处各自引用 |

最终 **5/5**，10 条引文均已核对归档位置、逐字摘录及结论支持。H14 的依据是完整开放表及其适用日期，不是“没有搜到分馆”或某个关键词。

[修改后五题原始输出](h14-review-after.jsonl) · [HR02 补充范围说明后的复测](h14-review-after-hr02.jsonl) · [逐题评分与引文核验](h14-review-answer-scores.jsonl) · [汇总](h14-review-answer-summary.json)

按本轮更明确的覆盖范围判据，修改前为 **3/5**；第一次修改后 **4/5**，HR02 已有常规参考但未明确说暑期表未覆盖该日。补齐说明后只复测 HR02，其他四题沿用各自修改后首次输出，最终 5/5。没有覆盖任何首跑，没有连接失败、格式拒收或引文拒收。

H14 原件为 [2026 年暑假开放通知](https://lib.swpu.edu.cn/1849.8080/noticex/20260710.html)，归档文件 `data/raw/957ed8c9ebb19c5fc19f0a07f19970e669ca79dffd49de5f45551b48b2231d01.html`。第 6 段位于 HTML **133 行**，选择器 `#vv_content > table:nth-of-type(1) > tbody:nth-of-type(1) > tr:nth-of-type(3)`。原行全文：

```text
7月20日-8月26日
总馆
9:00-21:00
```

第 7、10 段分别位于 **138、149 行**。逐条官网链接、原件路径、哈希、段落和行号随评分记录保存。未重新抓取官网或声称进行了浏览器实测。

## H14 单列复审判据

原 [H 题冻结标注](../samples/hybrid-library-mixed.json)、[原比较器](../swpurag/mixed_eval.py) 和 [原报错记录](summer-services-legacy-comparator.txt) 保持原样，文件哈希在本轮核对。没有将原 H14 的 `expected_status=insufficient` 改写。

单列 [本轮复审判据](../samples/h14-review/review-rubric.json)，仅核准 **H14 的检索状态从 `insufficient` 到 `evidence_available`**。本轮作答预期另为 `answered`。核准必须逐项满足：

1. 原问句与旧冻结预期未变；日期为 **2026-08-25**，校区为成都，所问馆舍为 **成都分馆／二期**。
2. 检索范围为 `not_scheduled`，没有额外澄清或未取到的行。
3. Top 5 实际含指定暑期原件 **§6、第 133 行**，且原件哈希一致、可回查。
4. 选中正文完整为上述三列表格行；日期落在 **7 月 20 日至 8 月 26 日**，地点只列总馆，而文档整体覆盖成都两馆。
5. 作答必须引用该行解释分馆未安排开放及未公布当天开馆时间，不添加分馆常规钟点。

新 [复审比较器](../samples/h14-review/review_regression.py) 独立保存，不改原比较器。对其余 **109 题**继续检查原问句和预期、原必要证据不得丢失、错范围为零、检索状态与分主题状态不变；另核对本轮 Top 5 与 `b0fc64a` 基线逐题一致。

[复审边界检查](h14-review-rubric-checks.json) 确认仅原 H14 被接受；改日期、改馆舍、改段落、删去行日期或改问句的五种样本均被拒绝。不是遇到 H14 编号便放行。

## 检索及离线测试

| 指标 | 结果 |
| --- | --- |
| 已知 24 题必要证据找齐 | **19/19**，与 b0fc64a 逐题相同 |
| 24 题已标注错范围命中 | **1**，仍为 P01 的既有 §18，计分未改 |
| 原 110 题必要证据找齐 | **80/81**，保持原分母和原口径 |
| 原 110 题已标注错范围命中 | **0** |
| H14 单列必要证据验收 | **1/1**，不并入原分母冒充新分数 |
| 其余 109 题原标准比较 | **109/109 通过** |
| 相比 b0fc64a 证据或检索状态变化 | **0**；H14 检索状态变化发生于上轮，本轮核准 |
| 离线测试 | **120 项通过** |

[24 题检索](h14-review-retrieval-24.jsonl) · [110 题原始记录](h14-review-regression-110.jsonl) · [逐题复审结果](h14-review-regression-110-approved.jsonl) · [复审汇总](h14-review-regression-110-approved.summary.json)

离线测试覆盖单日作答、实际证据缺失、正文缺日期列、日期超范围、正文地点与标记不一致、错误馆舍、以及合问中丢失一行时保留另一日期的有据答复。8 月 31 日不由未开放条款外推。最终 [模型输入重放](h14-review-model-inputs-final.jsonl) 为请求边界的离线记录，不是新增模型首跑。

原比较器若继续直接与旧 H14 状态比较，仍应报先前的状态不一致；本轮的核准入口是单列复审比较器，不能据此宣称原比较器已改或原冻结评分已更新。原独立首跑保持原样，本轮没有重评整套 24 题生成问答。

## 复跑命令

原输出受排他创建保护，复跑请使用新文件名。模型凭据沿用本地配置，不打印或保存到报告。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.h14-review.run_evaluation after --output reports/h14-review-after-repeat.jsonl
python -B -m samples.h14-review.run_evaluation retrieval --output reports/h14-review-retrieval-24-repeat.jsonl
python -B -m samples.h14-review.run_evaluation model-inputs --output reports/h14-review-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/h14-review-regression-110-repeat.jsonl
python -B -m samples.h14-review.review_regression --results reports/h14-review-regression-110-repeat.jsonl `
  --output reports/h14-review-regression-110-approved-repeat.jsonl
python -B -m unittest discover -s tests
python -B -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest())"
```

`before` 仅能在生产代码仍为 `b0fc64a` 时运行；当前工作区不要为复跑而回退。实答执行器逐题调用默认 `python -B -m swpurag ask 原问句 --json`，没有指定数据库、手工拆问或注入证据。问句、取证轨迹、实际证据、原始答案、耗时和引文校验均有记录。本轮交付后停止，等待复审。
