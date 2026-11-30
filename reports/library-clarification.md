# 图书馆缺口与澄清并存开发回归

2026 年 11 月 30 日。基线为 `ccd7e16992a95c1a8eeba270bda4d15303834632` 和 21 篇、833 块默认库，SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。本轮沿用默认词法、共享 Top 5 和 `deepseek-flash`，结果单独保存为开发回归。

## 封存与修改

生产代码修改前冻结五道对照。G01 仅缺到馆日期，G02 仅缺馆舍选择，G03 为用户指定的端午、开馆与双人续借合问，G04 为单人身份不明，G05 主动比较两类规则。问句、所需原文、结论和缺口一并封存。[对照与判据](../samples/library-clarification/acceptance.json) · [时间、基线和库哈希](../samples/library-clarification/freeze.json)

- 开放查询先收集缺少的地点和日期，再一次发出追问。已有日期或馆舍不重复索取。已给出的钟点回显保留，P11 的“晚上十点二十”转换为 `22:20`；没有唯一可识别钟点时不擅选一个。
- 续借身份追问与已识别的资料缺口合并保留。既有原文结论和引文继续展示。存在资料缺口时总状态为 `insufficient`，追问仍在 `follow_up` 中保留，范围记录继续保存 `unsupported` 与 `reader_clarification`。
- 单人明确说不确定本人属于本科生还是研究生时，先确认适用身份。两名已明确身份的读者、主动比较两类规则的问句继续分别取得权限条款。

## 默认 ask 前后核验

P11、五道新对照以及 P08、P23、U03、U09，共 10 道原问句在修改前后各运行一次默认 `ask`。无连接失败、引文拒收或模型重试。修改前按本轮冻结判据通过 **6/10**，修改后 **10/10**。修复后 10 条正式引用均通过原件位置、逐字摘录及结论支持核对。[修改前实答](library-clarification-before.jsonl) · [修改后实答](library-clarification-after.jsonl) · [逐题评分与引用](library-clarification-scores.jsonl)

| 题目 | 修改前 | 修改后 |
| --- | --- | --- |
| P11 | 只追问校区/馆舍，漏日期 | 一次询问校区、馆舍、日期，回显 22:20，无需重报钟点 |
| G01 仅缺日期 | 已问日期，但未回显既有钟点 | 仅问日期并回显 22:20，没有重复询问成都总馆 |
| G02 仅缺馆舍 | 把未决定的总馆或分馆当成同时查询 | 只确认总馆还是分馆，保留已给日期和 22:20，不追问日期 |
| G03 端午＋开馆＋续借 | 已识别开馆缺口，但最终被室友身份追问覆盖，状态 clarify | 保留校级放假、本科生不能再续、总馆当天安排缺口和室友身份追问，状态 insufficient |
| G04 单人身份不明 | 检索两类规则，本次模型最终也追问身份 | 直接确认本人适用类别，不由模型替用户选身份 |
| G05 规则比较 | 正常 | 权限第 2、5 段分别支持本科生 1 次、30 天及研究生 2 次、每次 30 天 |
| P08 两名明确读者 | 正常 | 本科生已用 1 次不能再续；研究生还能再续 1 次、30 天，各引自己的条款 |
| P23 清明合问 | 正常 | 保留清明放假日期及成都总馆当天专项公告缺口，馆舍子问仍 insufficient |
| U03 端午馆舍合问 | 正常 | 保留校级端午答复及分馆当天开放资料缺口，常规表仅参考 |
| U09 身份未提供 | 正常 | 继续先问读者类别，没有未经确认的个人续借结论 |

G04 修复前本次实答已经追问身份，记录如实计为通过。改动将它落实为取证与状态判断，未将一次原本正确的模型输出记成错误。

G03 的两项有据结论分别引用春季通知第 5 段和借阅权限第 2 段。馆舍子问的实际 `follow_up` 同时包含以下两项。

> 现有归档没有成都总馆在2026-06-20适用的开放公告，无法确认当天是否开放或具体开闭馆时间。 请补充另一位读者的类别，例如本科生、研究生或校外读者。

常规表明确作为参考，没有将 8:00 开馆推定为该日实际安排，也没有要求已明确为本科生的用户再次提供身份。范围中的两个字段及最终合并文本均保存在原始记录。另有模型请求边界的离线输入重放，保存各子问实际组装的问句、范围和证据，重放不重复调用模型。[模型输入重放](library-clarification-model-inputs.jsonl)

## 检索与回归

| 指标 | ccd7e16 | 本轮 |
| --- | ---: | ---: |
| 原 24 题 Top 5 任一必要证据 | 16/19 | 16/19 |
| 原 24 题 Top 5 找齐必要证据 | 13/19 | **13/19** |
| 原 24 题已标注错范围命中 | 2 | **2** |
| 原 110 题必要证据找齐 | 80/81 | **80/81** |
| 原 110 题已标注错范围命中 | 0 | **0** |

24 题的 Top 5 及必要证据计分全部一致。P11 的范围记录补齐一次性追问和 22:20，P21 的原日期追问增加回显 22:25，其未解决的跨主题关联仍保留为旧失败。其余题范围无变化。[24 题逐题差异](library-clarification-retrieval-diff.jsonl) · [检索原始结果](library-clarification-retrieval-24.jsonl)

110 题逐题无新增漏证、错范围或证据位置变化。H08 继续沿用原计分口径。**95 项离线测试通过**，新增三项测试覆盖一次收齐缺失条件的三种输入、单人身份不明与规则比较的区别，以及有据续借结论、开馆缺口和身份追问同时保留。[110 题逐题评分](library-clarification-regression-110-scored.jsonl) · [回归汇总](library-clarification-regression-110-scored.summary.json)

本轮 10 道开发实答未发现剩余失败。原 24 题中的其他失败继续见[上一轮报告](calendar-audience.md)。本轮仅复跑其检索，没有重答整套 24 题，不能据此更新上一轮全量问答分数。默认库和既有独立首跑、开发复评记录均已核验保留。

## 复跑命令

使用 `SWPU_RAG` 和项目原有本地密钥。输出文件使用未占用的名称。`before` 模式会检查生产代码基线，仅应在 `ccd7e16` 上执行。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.library-clarification.run_evaluation after --output reports/library-clarification-after-repeat.jsonl
python -B -m samples.library-clarification.run_evaluation retrieval --output reports/library-clarification-retrieval-24-repeat.jsonl
python -B -m samples.library-clarification.run_evaluation model-inputs --output reports/library-clarification-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/library-clarification-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/library-clarification-regression-110-repeat.jsonl `
  --reference reports/calendar-audience-regression-110-final-scored.jsonl `
  --output reports/library-clarification-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
Get-FileHash data/corpus.sqlite3
```
