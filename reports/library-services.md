# P08、P09、P23 与 R01 开发回归

2026 年 11 月 30 日。基线为 `cadf1ec942ad9d4addfac713ba5cb15c51720598` 和 21 篇、833 块默认库，使用默认词法、共享 Top 5 与 `deepseek-flash`。默认库 SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。本轮所有新增结果作为开发回归保存。[原阶段评测](stage-21.md)及原首跑评分继续封存。

## 冻结与修复

生产代码改动前，先冻结三个对照及其必要原文、错范围出处和缺口。V01 两人中仅本科生身份明确，须保留本科生已用完续借次数的回答并追问室友身份。V02 单问校外认证，仅需认证原文。V03 确实询问暑期延期，原到期日为 7 月 12 日、计划归还日为 9 月 6 日，仍须使用暑期第 12 段判断。[冻结题](../samples/library-services/acceptance.json) · [封存时间、代码和库哈希](../samples/library-services/freeze.json)

- 双读者续借按各自身份分别筛选、各留一个名额，再合并到共享 Top 5。未知身份只影响对应读者的结论，已知身份的规则仍可回答。「还没超期」先作为书的状态识别，不触发假期延期。另补齐「各续过一次」「再续」等省略“续借”的说法。
- 将文献传递识别为独立服务。兼问认证与找全文时分别取证，单问认证沿用指南认证段。文献传递限于馆方公布的入口、提交请求、处理后下载流程。
- 开放问题中的「去成都总馆还书」作为到馆目的处理，独立的续借或延期事项仍保留。开放查询继续按日期和馆舍选证据，无法确认当天安排时明确缺口。
- PDF 提示要求初试科目引用科目原文，加试引用备注单元格。另对只有方向摘录的第四门引文作受限补全，前提是结论确实含同一行第四门的完整代码与名称。方向或科目不符时不补写，引文继续经过原有逐字、编号与长度校验。

## 默认 ask 实答与引文支持

11 道原问句在修复前后各实答一次，连接失败 0、引文拒收 0，无模型重试。修复前严格通过 **7/11**，修复后 **11/11**。本轮四项目标全部通过，修复后 **23/23** 条引文通过原件位置、逐字摘录及人工语义支持核验。[修复前原始输出](library-services-before.jsonl) · [修复后原始输出](library-services-after.jsonl) · [逐题评分与引文支持](library-services-scores.jsonl)

| 题目 | 修复前 | 修复后与原文支持 |
| --- | --- | --- |
| P08 | 追问已明确的两人身份 | 权限第 2、5 段均进 Top 5。本科生已用 1 次，不能再续；研究生可再续 1 次、30 天。没有取得或引用假期延期条款 |
| P09 | 仅给出校外认证，漏文献传递 | 指南第 23、28 段均进 Top 5。给出统一身份认证、校园 VPN、CARSI，并说明文献传递入口、填写信息提交请求、老师处理后下载，无全文或时效保证 |
| P23 | 将到馆还书背景作为借阅事项，追问身份 | 引春季通知第 3 段答清清明 4 月 4–6 日放假。馆舍子问为 `insufficient`，明确缺 2026 年 4 月 5 日成都总馆适用开放公告，常规表只供参考 |
| R01 | 本轮修复前重跑已引用完整科目 | 修复后分别从非全日制第 2 页第 11 行、第 3 页第 22 行引用 819 环境综合、831 工程力学，以及各自备注中的加试科目 |
| V01 | 误选延期资料，未保留本科生结论 | 本科生不能再续的有据答复保留，仅追问室友类别，状态 `clarify` |
| V02 | 正常 | 三种校外认证完整，只取指南第 23 段 |
| V03 | 正常 | 引暑期第 12 段，原到期日 7 月 12 日落在延期范围，9 月 6 日归还视为不超期，保留截止条件 |
| P02 | 正常 | 819、831 及两组加试仍各归自己的方向行，引文包含相应科目原文 |
| QL02 | 正常 | 三种认证方式完整，没有读者身份或馆舍追问 |
| B07 | 正常 | 保留两处含当日条款和“已经到期的未归还图书”限定，说明重叠边界无法确定并建议向馆方核实 |
| U03 | 正常 | 保留端午放假结论，馆舍当天安排未知，状态仍为部分可答 |

R01 上一轮「仅引方向名」的失败记录保留在 [stage-fixes-after.jsonl](stage-fixes-after.jsonl)。本轮修复前重跑已经返回支持科目的完整摘录，因此此次实答证明的是修复后引用支持通过。新增离线测试另强制提供旧的方向名摘录，验证只有同一行实际科目与结论一致时才能补全；错误科目不会被补成有效科目引文。

实答文件逐题保留路由、范围、候选批次、Top 5、模型输出和引用。最终代码重新准备的证据、路由和范围已与修复后实答逐题比对一致。另留存模型请求边界的离线输入重放，包含各子问实际组装的问句、证据文本和范围，重放截断模型请求，不产生新的实答分数。[模型边界输入重放](library-services-model-inputs.jsonl)

## 24 题检索和 110 题回归

| 指标 | cadf1ec | 本轮最终代码 |
| --- | --- | --- |
| 原 24 题，Top 5 任一必要证据 | 14/19 | 15/19 |
| 原 24 题，Top 5 找齐必要证据 | 8/19 | **10/19** |
| 原 24 题，已标注错范围命中 | 2 | **2** |
| 原 110 题，找齐必要证据 | 80/81 | **80/81** |
| 原 110 题，已标注错范围命中 | 0 | **0** |

24 题只有 P08、P09 的 Top 5 发生变化，分别补齐双读者规则和文献传递原文。P23 的 Top 5 保持原有清明通知及常规开放表，修复的是服务识别与馆舍状态，未将常规表作为当天开放的保证。其余题没有新增漏证或已标注错范围命中。[24 题逐题前后差异](library-services-retrieval-24-diff.jsonl) · [最终 24 题检索](library-services-retrieval-24-final.jsonl)

110 题必要证据与已标注错范围结果逐题一致，Top 5 没有变化，H08 沿用原计分口径。**89 项离线测试通过**。新增 5 项测试覆盖双读者与未超期状态、部分身份缺失、认证与文献传递分别取证、还书目的与开放查询，以及 PDF 科目引文补全的正反例。新增测试中曾发现省略“续借”的问法漏识别，修正后重新生成最终检索与 110 题结果。[最终 110 题评分](library-services-regression-110-final-scored.jsonl) · [汇总](library-services-regression-110-final-scored.summary.json)

本轮 11 道开发实答内未发现剩余失败。原 24 题的其他问题仍以原首跑评分为准，本轮未重答整套 24 题；原独立评测严格通过数仍为 4/24。

## 复跑命令

使用 `SWPU_RAG` 环境及项目原有本地密钥。输出文件采用新名称。`before` 模式仅应在 `cadf1ec` 生产代码上运行，入口会检查基线。修复前记录已随报告保存。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.library-services.run_evaluation after --output reports/library-services-after-repeat.jsonl
python -B -m samples.library-services.run_evaluation retrieval --output reports/library-services-retrieval-24-repeat.jsonl
python -B -m samples.library-services.run_evaluation model-inputs --output reports/library-services-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/library-services-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/library-services-regression-110-repeat.jsonl `
  --reference reports/stage-fixes-regression-110-scored.jsonl `
  --output reports/library-services-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
Get-FileHash data/corpus.sqlite3
```
