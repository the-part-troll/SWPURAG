# 考试时刻与前一晚馆舍安排开发回归

2026 年 12 月 1 日。基线为 `90bdac77f0a687acaf817afe3558520c0bf5e4b6`，沿用 21 篇、833 块默认库、默认 `ask`、默认词法及共享 Top 5。数据库 SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。

## 冻结与复现

改动前封存三道对照及必要原文、适用条件和缺口。Z01 以业务课（二）确定前一晚，Z02 明确指定馆舍日期，Z03 未唯一确定考试日期。与 P05、P21、P20、P24 一起保存默认入口的修改前实答。[冻结题](../samples/exam-eve/acceptance.json) · [封存时间与哈希](../samples/exam-eve/freeze.json) · [修改前记录](exam-eve-before.jsonl)

P05 复现为仅回答“12 月 20 日 14:00”，漏公历年和个人考试信息查询指引。P21 整题走馆舍，未取得管理类综合能力的考试时刻，只追问到馆日期。两道有明确考试科目的对照也会丢失考试事项；Z03 已取得公开考试区间，但馆舍部分没有转为针对日期的澄清。

## 修复与原问验收

考试科目与时间问法按同一事项识别，先取章程的公历年份段，再取对应科目的时刻段。科目日期与年份必须来自同一文档版本。只有科目明确且检索结果能唯一确定考试日期，才将前一日传给馆舍子问；馆舍自带日期时保留自己的日期。仅作为备考背景出现的科目名称，不因另一个馆舍问句的“几点”激活考试事项。

个人“分到哪栋楼、哪间教室”按个人考场事项处理，仅取本人考试信息的查询指引。公开考点地址不用于推定个人分配。

| 题目 | 最终答复与证据 |
| --- | --- |
| P05 | 业务课（二）于 **2026 年 12 月 20 日 14:00** 开考，引用章程第 76、80 段。引用 5110 公告第 10 段说明到研招网查询考试信息、下载并打印准考证；楼栋、教室及座号单独说明证据不足，整体 insufficient |
| P21 | 管理类综合能力于 **2026 年 12 月 19 日 8:30** 开考，引用章程第 76、77 段；前一晚据此推为 **12 月 18 日**。引用当年延时公告第 2 段说明总馆当晚至 **22:30**，明确 **22:25 在公布时段内**，整体 answered |

P05 的排名证据仅为章程第 76、80 段和考点第 10 段。P21 为章程第 76、77 段和当年延时第 2 段。两题均只占 3 个排名名额，来源各自对应年份、时刻、查询渠道及馆舍安排。考试时刻由实际原文解析并核对，个人信息缺口独立保留。

## 三道对照及旧题实答

| 题目 | 验收 |
| --- | --- |
| Z01 业务课（二）的前一晚 | 考试为 12 月 20 日，前一晚为 **12 月 19 日**。以当年延时公告作范围对照，明确其末日是 12 月 18 日，不覆盖 19 日，不能据此确认当晚有延时；状态 insufficient |
| Z02 明确 12 月 17 日到馆 | 考试仍答 12 月 19 日 8:30，馆舍按明确的 **12 月 17 日**取证，没有改成推算的 18 日，直接说明可留到 22:25 |
| Z03 考试日不唯一 | 保留公开初试区间 **2026 年 12 月 19–20 日**，仅追问以哪科/哪天考试推算前一晚，或直接给到馆日期；保留 22:25，不重复问已明确总馆，整体 clarify |
| P20 | 10 月 10 日四川往届生不能预报名，11–12 日 9:00–22:00 窗口及校级正常上课均保留 |
| P24 | 校级 10 月 10 日上课、四川正式报名 10 月 24 日 22:00 截止、分馆延时至 12 月 18 日三项及各自引文均保留 |

第一次修改后 7 题中，Z02 虽答了延时截止 22:30，却只说“而非 22:25”，没有直接回答用户能否留到该时刻，按不完整保存。补齐停留钟点与开放截止的直接比较提示，并明确个人楼栋、教室缺口措辞后，完整重跑 7 题。第一次修改后 **6/7**，最终 **7/7**。两轮均无连接失败或引文拒收，未覆盖先前输出。[第一次修改后实答](exam-eve-after.jsonl) · [最终实答](exam-eve-after-final.jsonl) · [逐题前后评分与引文](exam-eve-scores.jsonl)

最终 21 条引用均通过原件位置、逐字摘录与结论支持核对。P05、P21 的公历年由章程第 76 段支持，科目月日钟点由第 80、77 段支持；馆舍开放由当年公告支持。推算记录另保存 `exam_previous_day`，包含考试日期、馆舍日期和支持该推算的实际正文块 ID。

## 检索与离线回归

| 指标 | 90bdac7 | 本轮 |
| --- | ---: | ---: |
| 已知 24 题任一必要证据 | 16/19 | 17/19 |
| 已知 24 题必要证据找齐 | 15/19 | **16/19** |
| 已知 24 题已标注错范围命中 | 2 | **1** |
| 原 110 题必要证据找齐 | 80/81 | **80/81** |
| 原 110 题已标注错范围命中 | 0 | **0** |

24 题中仅 P05、P21 的 Top 5 变化。P05 原计分只要求第 80 段，本来已命中；本轮补齐年份与查询指引，并排除公开地址。P21 由漏证恢复为必要证据齐全。剩余 1 处旧错范围命中仍是 P01 第 18 段，辅助用途按既有复审说明记录，原计分没有修改。[24 题逐题差异](exam-eve-retrieval-diff.jsonl) · [最终检索记录](exam-eve-retrieval-24-final.jsonl)

原 110 题无新增漏证、已标注错范围或证据组合变化，H08 继续沿用原计分。[110 题逐题评分](exam-eve-regression-110-final-scored.jsonl) · [回归汇总](exam-eve-regression-110-final-scored.summary.json)

**111 项离线测试通过**。新增测试核对年份与个人查询指引、唯一前一晚与明确馆舍日期分别处理、日期不唯一时保留考试证据，以及科目备考背景不会把馆舍钟点误判为考试时间。

本轮七道验收题最终均通过。原默认库、独立首跑与冻结判据保留；本轮只复跑整套 24 题的检索，未更新整套生成问答评分。首次 Z02 的不完整答复和最终完整重跑均单独留档。

## 复跑命令

使用 `SWPU_RAG` 和原有本地模型配置，输出采用新文件名。`before` 会核对 `90bdac7` 生产基线，只应在该版本上运行。模型请求边界的离线重放另记，用于回查各子问及证据组装，不再次调用模型。[输入重放](exam-eve-model-inputs.jsonl)

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.exam-eve.run_evaluation after --output reports/exam-eve-after-repeat.jsonl
python -B -m samples.exam-eve.run_evaluation retrieval --output reports/exam-eve-retrieval-24-repeat.jsonl
python -B -m samples.exam-eve.run_evaluation model-inputs --output reports/exam-eve-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/exam-eve-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/exam-eve-regression-110-repeat.jsonl `
  --reference reports/time-boundaries-regression-110-scored.jsonl `
  --output reports/exam-eve-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
python -B -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest())"
```
