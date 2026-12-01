# P10 暑期服务与考试日期边界开发复评

2026-12-01，以 `c0372eee2dbc789d5d3c3708a57f0b662c9ee719` 为基线，Anaconda `SWPU_RAG`，默认 `ask`、词法、共享 Top 5，服务端模型 `deepseek-flash`。没有扩库、抓取或修改原件。默认库保持 **21 篇、833 块、38 条导入记录**，SHA-256 前后均为：

`574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`

## 修改前封存与复现

[六道对照及判据](../samples/summer-services/acceptance.json) 在修改生产代码前封存，[冻结记录](../samples/summer-services/freeze.json) 包含生产基线、库与题目哈希。P10、P05、P21 沿用原 24 题问句和判据。六道对照覆盖日期换序、同日总馆、单问预约、8 月 31 日、非硕士考试和“改成今晚”。

[修改前默认问答](summer-services-before.jsonl) 共 9 题，严格 **4/9**。P10 和日期换序题没有识别等候、预约服务；预约单问走招生；本科期末考试套用硕士外国语初试时间；“改成今晚”被推算的考前日期干扰，保留考试答案却重复追问馆舍日期。基线的 P05、P21、同日总馆与常规参考对照通过。

## 修复与最终定向验收

| 题目 | 最终默认入口输出及证据 |
| --- | --- |
| P10 | **answered**。8 月 26 日暑期表只列总馆，分馆未安排开放，20:30 不能在分馆等候；8 月 27 日分馆 **8:00–22:00**，20:30 可以等候；查收查引须 **电话预约，83032466**。分别引用暑期通知 §6、7、10 |
| SS01 日期换序 | 先答 27 日，再答 26 日，三项结论及三处引文完整；answered |
| SS02 同日总馆 | 26 日总馆 **9:00–21:00**，27 日 **8:00–22:00**，两天 20:30 均在安排时段；分别引用 §6、7；answered |
| SS03 单问预约 | 无需追问馆舍或到馆日期，引用 §10 答电话预约 **83032466**，未引用借还书处电话；answered |
| SS04 8 月 31 日 | 引同馆常规表 §23 的 **8:00–22:00**，明确仅供参考，没有该日临时公告；没有将 26 日未开放结论外推到 31 日；answered，附范围说明 |
| SS05 本科期末外国语 | **insufficient**。缺所问本科期末考试安排，证据为空，排除硕士初试章程，没有给硕士初试日期 |
| SS06 改成今晚 | 保留管理类综合能力 **2026 年 12 月 19 日 8:30**，馆舍按实答当天 **2026 年 12 月 1 日**取证，至 **22:30**，可留到 **22:25**，没有沿用 12 月 18 日或追问；answered |
| P05 | 保留业务课（二）**2026 年 12 月 20 日 14:00**及本人研招网查询指引；个人楼栋、教室另列缺口；insufficient |
| P21 | 保留管理类综合能力 **2026 年 12 月 19 日 8:30**，前晚 **12 月 18 日**仍在延时末日，22:25 在 22:30 前；answered |

[最终 9 题实答](summer-services-after-verified.jsonl) **9/9**，20 条引文核对原件位置、逐字摘录及结论支持均通过。[逐题评分与引文](summer-services-qa-scores.jsonl)

实现按服务分别取证：等候、接人进入开放查询，查收查引进入独立预约服务；多日期开放查询可与预约共用预算。P10 只占三个排名名额，分别为 §10、6、7。

“未安排开放”要求同版本存在完整的“日期／开放地点／开放时间”表头、该行日期覆盖所问日期、公告总体覆盖所问馆舍，而该行未列该馆舍。它不是从检索为空推出闭馆，也不使用总馆钟点作为分馆时刻。表格结束后恢复常规参考逻辑。新增服务筛选使用现有正文、版本及范围信息，未修改清单或数据库。

本科期末等课程考试先排除硕士招生时刻表。明确的“今晚”等相对日期优先于考前一日推算，考试答案继续使用章程原文。

## 固定日期的离线验证

SS06 原问句保持不变，固定参考日 **2026-11-16**，未注入日期或证据、未调用模型。

- 修改前：推算并注入 **2026-12-18**，又遇“今晚”，范围解析重复追问。[离线基线](summer-services-offline-before.jsonl)
- 修改后：馆舍日期为 **2026-11-16**，`date_source=relative`，无 `exam_previous_day`、无澄清；招生证据仍为章程 §76、77，馆舍为当年延时公告 §2，共 3 块。[离线结果](summer-services-offline-after.jsonl)

最终模型请求组装另存为 [离线请求边界重放](summer-services-model-inputs-verified.jsonl)，与真实 CLI 输出区分，不充当第二次模型实答。

## 完整 24 题开发复评

使用原问句、原冻结判据，最终完整复评 **24/24 严格通过**，54 条引文均回查归档并人工核对支持。完整可答 **15/15**、部分可答 **4/4**、澄清 **3/3**、缺证据 **2/2**。部分可答题均保留有据结论并说明对应缺口：P05 的开考时刻、P12 的纸本收藏地点与 OPAC、P16 的端午假期、P23 的清明假期。

[最终全量问答原始输出](summer-services-full-qa-24-verified.jsonl) · [逐题评分](summer-services-qa-scores.jsonl) · [汇总](summer-services-summary.json)

这是一套已知题的**开发复评**，不能作为新独立评测成绩，也没有修改独立首跑。

| 检索指标 | c0372ee | 本轮 |
| --- | ---: | ---: |
| 24 题任一必要证据 | 18/19 | **19/19** |
| 24 题全部必要证据 | 18/19 | **19/19** |
| 24 题已标注错范围命中 | 1 | **1** |
| 原 110 题全部必要证据 | 80/81 | **80/81** |
| 原 110 题已标注错范围命中 | 0 | **0** |

24 题仅 P10 排名证据变化，其余 23 题无新增漏证。P01 §18 的既有辅助用途说明与原错范围计分保持不变。[检索记录](summer-services-retrieval-24.jsonl) · [逐题前后差异](summer-services-retrieval-diff.jsonl)

## 110 题的 H14 复审项

原 110 题未新增必要证据漏失或已标注错范围命中；**109 题的证据及检索状态保持一致**。H08 原计分未动。H14 问 **2026 年 8 月 25 日成都二期开馆时刻**，也在 §6 的日期范围内。本轮新增该段作为“分馆未安排开放”的依据，检索状态从 `insufficient` 变为 `evidence_available`。

因此，原有要求状态完全一致的校验器未通过，实际错误为 **`ValueError: New scope or state regression for H14`**。没有修改校验器、H14 问句或旧预期，也没有将这次运行写成“110 题全部状态不变”。[原校验命令与错误](summer-services-legacy-comparator.txt)

[单独的开发对照](summer-services-regression-110-development.jsonl) 逐题保留旧口径，只显式登记 H14 的检索状态变化。其余题仍要求同一预期状态、必要证据不丢失、错范围为零。原必要证据统计仍为 **80/81**，不是因修改 H14 判据而抬高。

额外的 [H14 默认实答](summer-services-h14-ask.jsonl) 仍返回 `insufficient`，只说总馆行不能证明分馆安排，没有引用或明确说出本轮表格解释下的“分馆未安排开放”。这条单日“几点开”问法尚未充分使用新依据，作为**剩余作答问题**留档；它没有给出错误的分馆开馆钟点。原 H14 的 `insufficient` 作答状态判据保留，本轮不另改其冻结评分。P10 和冻结的日期换序题已给出确定的未安排开放结论。

**118 项离线测试通过**。原先“该段查分馆无证据”的单元测试按本轮明确要求更新为核对 §6 与 `not_scheduled`；未改变冻结评测标注。新增测试验证日期换序、总馆对照、表格结束后的常规参考、预约单问、考试阶段和“今晚”优先。

## 中间输出与失败保留

- 第一次修改后 **7/9**：预约单问仍未路由；换序题仅说无法确认，未明确未安排开放。[原始输出](summer-services-after.jsonl)
- 补齐预约主题后 **8/9**：换序题证据齐全，生成措辞仍不完整。[原始输出](summer-services-after-final.jsonl)
- 强化完整表格的范围说明后 **9/9**。[最终输出](summer-services-after-verified.jsonl)
- 第一次全量 24 题已经运行并保留；最后提示补强后又完整核对一次，两次均为 24/24。[第一次全量](summer-services-full-qa-24.jsonl) · [最终全量](summer-services-full-qa-24-verified.jsonl)

以上是不同开发状态的复评，不作为模型重试替换首跑；本轮没有连接失败、格式拒收或引文拒收。所有输出均另存。

## 原件与复跑

P10 原件为 [2026 年暑假开放通知](https://lib.swpu.edu.cn/1849.8080/noticex/20260710.html)，归档文件 `data/raw/957ed8c9ebb19c5fc19f0a07f19970e669ca79dffd49de5f45551b48b2231d01.html`，SHA-256 即文件名哈希。§6、7、10 对应 HTML **133、138、149 行**，前两项为完整表格行，第三项为预约提示；未把 §9 借还书处电话误作预约电话。

实际执行器为每题启动 `python -B -m swpurag ask 原问句 --json`，不指定 `--db`、不手工拆问、不注入证据。下列命令使用新文件名避免覆盖。`before` 仅应在 `c0372ee` 生产代码上运行，执行器会检查；当前工作区不要为复跑而回退。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.summer-services.run_evaluation after --output reports/summer-services-after-repeat.jsonl
python -B -m samples.summer-services.run_evaluation full-qa --output reports/summer-services-full-qa-24-repeat.jsonl
python -B -m samples.summer-services.run_evaluation retrieval --output reports/summer-services-retrieval-24-repeat.jsonl
python -B -m samples.summer-services.offline_dates --output reports/summer-services-offline-repeat.jsonl
python -B -m samples.summer-services.run_evaluation model-inputs --output reports/summer-services-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/summer-services-regression-110-repeat.jsonl
python -B -m unittest discover -s tests
python -B -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest())"
```

开发评分脚本 `samples/summer-services/summarize.py` 是已完成运行的人工核验汇总，读取本轮固定结果，不重新调用模型。它为 H14 单列检索状态差异，保留全部旧判据；使用排他创建保护已有评分。原校验命令及其不通过结果另存上文文本。所有引用的完整原件路径、段落或 PDF 页行、逐字摘录和结论随问答原始记录与评分保存。默认库和独立首跑保持原样，等待复审。
