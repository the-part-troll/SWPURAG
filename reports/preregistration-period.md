# 预报名适用条件与延时公告适用期开发复评

2026 年 11 月 30 日。基线为 `ff86ceabb180e0b39240f77dde3230af537e45de`，使用同一份 21 篇、833 块默认库、默认词法、共享 Top 5 与 `deepseek-flash`。数据库 SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。本轮结果单独保存为开发复评，独立首跑及原评分保持封存。

## 冻结与修改前记录

改动前封存 V11 适用日期但未给钟点、V12 真正角色不明、V13 查询 2025 年延时末日、V14 查询 2026 年延时末日四道对照。必要结论、证据和缺口一起保存；P20、P24、P01 及 K02 继续使用既有原问句。[冻结题](../samples/preregistration-period/acceptance.json) · [封存时间及哈希](../samples/preregistration-period/freeze.json) · [修改前实答](preregistration-period-before.jsonl)

本次修改前 P20 恰好答对，与上轮最终批次及重试误澄清的记录同时保留。单次成功不足以说明问题消失，因此另外用固定证据注入无关澄清。修改前 P24 和 K02 仍漏馆舍延时末日，2025、2026 年延时适用期单问也会说明不足或要求到馆日期。

## P20 已知条件核对

符合四川报名条件、明确为非应届、询问预报名日期，且没有其他待核对招生事项时，分别预留省 FAQ 的总体日期规则和非应届窗口规则。本题第 3、35 段均进入 Top 5。基于本次入模证据解析日期区间后，核对题设日期并生成完整的适用结论，再进行原有引文校验。

P20 实答明确 **2026 年 10 月 10 日不能预报名**，适用时段为 **10 月 11–12 日每天 9:00–22:00**。结论保留“符合四川省报名条件的非应届考生”限定。10 日不在其适用日期范围内，具体几点不改变该结论；V11 查询 11 日时，给出当天须在 9:00–22:00 办理的条件，无需先确定钟点。校级 **10 月 10 日正常上班上课**另引校级通知，继续保留。

模型仍通过默认链路调用。对这个条件和日期均已明确、证据完整的省级事项，模型草稿的角色或钟点追问不会取代原文所能确定的结论。记录中保留 `model_status`、被舍弃的无关追问以及 `answer_origin`。缺少任一所需规则、未明确身份日期、不同年度或另有待核对事项时，不强行套用这个核对分支。

真正没有说明报考本校还是选择本校考点的报名问句继续澄清。V12 首次开发输出误当作报考招生单位作答，首跑按未通过保留；补齐保守的角色判断后，使用同一原问句[单独重试](preregistration-period-role-retry.jsonl)返回 clarify。该重试不改变 24 题首轮分数。

## 离线无关澄清注入

使用默认入口本次选出的共享 Top 5，不增删证据，在招生模型输出处注入“您指招生单位还是报考点？请补充晚上具体几点”。校历输出同样取自本轮实际证据。恢复后的答案仍同时包含四川往届窗口、10 日不能报名和学校正常上课，状态 answered，未向用户重复该无关追问，引用全部通过校验。[注入输入、结果与断言](preregistration-period-injection.json)

注入脚本最初按问句文字分发，校历子问含“预报名安排”背景，也被错误注入，导致校历断言失败。随后改为按实际证据主题分发，最终只对招生输出注入一次无关澄清，校历断言和整体核验均通过。此为离线脚本修正，没有重写真实模型首跑。

## P24 延时适用期

“延长到 22:30 持续到哪天”识别为查询延时公告适用期，按馆舍和年份筛选 `evening_only` 公告，不要求提供某次到馆日期。馆舍子问自己写了年份时优先使用；P24 未另指定年份，承接校历子问的明确公历 2026 年。单独问句没有年份上下文时按当前年查询，并在范围中记录 assumed_year。

P24 的三项证据共同进入共享 Top 5，整题 answered。

| 子问 | 结论 | 出处 |
| --- | --- | --- |
| 校级上课 | 国庆后 2026 年 10 月 10 日正常上班上课 | 校级国庆通知第 4 段 |
| 四川报名截止 | 2026 年 10 月 24 日 22:00 | 网报温馨提示第 4 段 |
| 成都分馆延时适用期 | 晚间开放延长到 22:30，持续至 2026 年 12 月 18 日，含当日 | 2026 年延时公告第 2 段 |

K02 换序后三项也全部答出。V13 使用 2025 年公告，答至 **12 月 20 日（含当日）**；V14 使用 2026 年公告，答至 **12 月 18 日（含当日）**，没有跨年串用。这些期限只说明晚间开放安排，没有外推到借还设备、窗口或次年安排。

## P01 复审补充说明

P01 本轮实答仍完整保留两项材料，且**改名情形清单由 5110 第 20 段支撑**。

- 学历（学籍）在线验证报告。
- 公安机关身份信息变更证明，保留原文“含曾用名的户口簿或公安证明”的表述。

第 18 段只辅助说明该报告来自学信网，不能独自替代姓名变更触发条件或公安证明要求。原冻结标注仍将第 18 段计为错范围命中，用途解释另记，没有改动旧的题目、标注或独立评分。[本轮逐题评分中的 P01 说明](preregistration-period-scores-24.jsonl)

## 24 题默认 ask 开发复评

24 道原问句各运行一次默认 `ask`，另运行四道冻结对照和 K02，总计 29 条。首轮无连接失败或引文拒收。原 24 题按冻结判据严格通过 **19/24**，必要结论完整保留 **28/36** 项，43 条实际引用均可回查并逐字核验。[首轮原始输出](preregistration-period-after.jsonl) · [逐题评分](preregistration-period-scores-24.jsonl) · [汇总](preregistration-period-summary.json)

| 题型 | 严格通过 |
| --- | ---: |
| 完整可答 | 12/15 |
| 部分可答 | 2/4 |
| 需要澄清 | 3/3 |
| 资料不足 | 2/2 |
| 合计 | **19/24** |

四道新对照加 K02 首次 **4/5**，V12 角色对照首跑失败。V12 修复后的单独重试通过，其余四道原首跑保留。本轮角色修复没有改变原 24 题的路由、证据和范围，已按最终代码逐题复算确认，没有用重试替换 24 题首轮。[对照逐题评分](preregistration-period-controls-scores.jsonl)

29 条首轮输出共有 53 条正式引文，逐字及原件位置均核验。模型请求边界的离线重放另保存最终组装的问句、证据、范围和提示。[模型输入重放](preregistration-period-model-inputs.jsonl)

### 剩余五题

| 题目 | 阶段 | 未解决项 |
| --- | --- | --- |
| P05 | 作答 | 漏公历 2026 年及核实本人考场的路径 |
| P07 | 候选 | 数字分类旧书 A107 的位置与外借限制未取得，D 类答复保留 |
| P10 | 服务识别 | 分馆两日晚间安排和查收查引预约未取得 |
| P12 | 主题/候选 | 标准规范所在馆舍及另查具体馆藏状态路径未答 |
| P21 | 主题与日期关联 | 管理类初试和前一晚延时安排仍未关联取证 |

部分可答题中，P16、P23 同时保留必要有据结论并说明缺口；P05、P12 仍不完整。P01 的辅助报告来源用途单独复审，原错范围计分照旧保留。本轮 19/24 为开发复评，原独立首跑 4/24 继续保留。

## 检索和旧题回归

| 指标 | ff86cea | 本轮 |
| --- | ---: | ---: |
| 原 24 题 Top 5 任一必要证据 | 16/19 | 16/19 |
| 原 24 题 Top 5 找齐必要证据 | 14/19 | **15/19** |
| 原 24 题已标注错范围命中 | 2 | **2** |
| 原 110 题必要证据找齐 | 80/81 | **80/81** |
| 原 110 题已标注错范围命中 | 0 | **0** |

P24 补齐延时公告后找齐三项。P20 原必要证据计分原本已齐，本轮进一步确保 FAQ 第 3、35 段都优先入选。原 24 题的错范围仍为 P01 第 18 段及 P05 既有命中。[逐题检索差异](preregistration-period-retrieval-diff.jsonl) · [最终 24 题检索](preregistration-period-retrieval-24-final.jsonl)

110 题无新增漏证或已标注错范围命中，Q4 的 Top 5 改为先保留省 FAQ 第 3、35 段，仍保留适用的 5110 条款，其他 109 题证据组合一致。H08 继续按原计分。**103 项离线测试通过**，新增核对日期窗口、缺证据/角色边界及两年延时适用期。[110 题评分](preregistration-period-regression-110-final-scored.jsonl) · [汇总](preregistration-period-regression-110-final-scored.summary.json)

## 复跑命令

使用 `SWPU_RAG`，输出采用未使用过的文件名。`before` 会核对 `ff86cea` 生产基线。真实模型与离线注入分开执行，密钥沿用既有本地配置。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.preregistration-period.run_evaluation after --output reports/preregistration-period-after-repeat.jsonl
python -B -m samples.preregistration-period.run_evaluation retry --only V12 --output reports/preregistration-period-role-retry-repeat.jsonl
python -B -m samples.preregistration-period.inject_clarification --output reports/preregistration-period-injection-repeat.json
python -B -m samples.preregistration-period.run_evaluation retrieval --output reports/preregistration-period-retrieval-24-repeat.jsonl
python -B -m samples.preregistration-period.run_evaluation model-inputs --output reports/preregistration-period-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/preregistration-period-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/preregistration-period-regression-110-repeat.jsonl `
  --reference reports/admissions-actions-regression-110-final-scored.jsonl `
  --output reports/preregistration-period-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
python -B -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest())"
```
