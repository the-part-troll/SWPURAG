# 招生材料与后续行动开发回归

2026 年 11 月 30 日。基线为 `732cb042867acf44222ddc80f1538aec3fddd549`，默认库为 21 篇、833 块，SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。本轮使用默认词法、共享 Top 5、`deepseek-flash`。原独立首跑、冻结题与历次评分保留。

## 冻结与改动

修改生产代码前封存五道对照。K01 调换学历校验和证件照子问顺序，K02 调换 P24 三主题顺序，K03 单问身份证鉴证，K04 主动取消，K05 网上确认后缺考。记录必要原文、结论、适用条件和整题/子问评分要求。[冻结题与判据](../samples/admissions-actions/acceptance.json) · [封存时间与哈希](../samples/admissions-actions/freeze.json)

按正文用途识别学历报告、姓名变更证明、身份证鉴证、照片采集、照片背景、正式报名截止和选点限制。每个明确事项预留证据后合并去重，仍共用 Top 5，生产代码没有按 P 题编号或段落序号分支。

身份证鉴证条款仅在明确询问该类问题时进入候选，学历校验不再触发它。单问鉴证时，不把证件人像面、国徽面照片与报名证件照拍摄混为一项。正式报名截止优先使用省级报名通道关闭原文。

模型后处理仅检查本次实际引用的原文。若已引用的选点限制同时给出了后续选择办法而正文遗漏，补上该原句；取消退费结合唯一明确办理日期与该条款截止日比较，明确尚在期限内。正式报名截止补齐公历年份时使用该公告的发布日期元数据。事实条目仍通过原有引用编号、摘录和长度校验，不改写原件或引文。

## 目标原题与行动要求

| 题目 | 修复前 | 最终记录 |
| --- | --- | --- |
| P01 | 漏照片采集与背景，混入身份证鉴证 | 第 20、15、16 段均进 Top 5。上传学历（学籍）在线验证报告及公安机关身份信息变更证明；照片须学信网 APP 在线拍摄上传、白底，现成蓝底不符。第 12 段未进入该题候选 |
| P03 | 引文有改选办法，正文遗漏 | 明确画板类误选 5110 不予网上确认，并应选所报招生单位报考点。按题设 2026 年 10 月 18 日判断尚未截止，须在 10 月 24 日 22:00 前取消已缴费报名信息，系统统一退费 |
| P24 报名 | 温馨提示第 4 段未排进 Top 5 | 该段进入 Top 5，明确 2026 年 10 月 24 日 22:00 截止，关闭后无法补报 |
| P24 校级 | 已有据 | 仍引用校级通知说明 2026 年 10 月 10 日正常上班上课 |
| P24 馆舍 | 服务识别未覆盖延时末日 | 仍未取得延时末日，**整题未通过**；归档已收录相关公告，属于服务识别/候选漏证 |

P01 另外取得 5110 第 18 段，明确报告来自学信网；第 20 段负责姓名变更触发条件和额外公安证明，两个作用分别引用。**原冻结标注把第 18 段列作错范围，此处继续照旧计分**，没有为本轮调低错范围指标。人工核对认为其在与第 20 段合用、没有替代变更证明的情况下提供报告来源，但这项用途解释仍提交复审。最终 P01 Top 5 为第 18、20 段、省 FAQ 第 15、16 段及 5110 第 2 段。

省温馨提示第 4 段摘录只写月日钟点，原记录中的 `published_at` 为 2026 年，正文是该报名周期的截止公告。因此显示的公历年补全为 2026，摘录继续保持“10月24日22:00”原字，没有把补全年份写进 quote。

## 实答、重试与逐题验收

目标原题、五道新对照和 P20、H06、J01 共 11 道原问句均走默认 `ask`。所有轮次单独保存。

1. [修复前实答](admissions-actions-before.jsonl)保留基线输出。
2. [首次开发实答](admissions-actions-after.jsonl)中，K02 的招生和校历调用出现 `SSL: UNEXPECTED_EOF_WHILE_READING`，作为首次连接失败保留。P03 此轮仍漏改选动作，P24 未写公历年，K03 混入照片采集说明。
3. [中间复跑](admissions-actions-after-final.jsonl)验证动作补全、年份和单问鉴证筛选。随后补齐主动取消事项的统一日期核对入口。
4. [最终代码实答](admissions-actions-accepted.jsonl)有 11 条记录，无连接失败或引文拒收，32 条引用均可回查并逐字核验。完整整题通过 **8/11**，P24、K02 仅报名与校级子问通过；P20 为作答阶段失败。[逐题结果与引文支持](admissions-actions-scores.jsonl)

| 对照/回归 | 最终结果 |
| --- | --- |
| K01 学历与照片换序 | 两事项及三个必要段均完整保留 |
| K02 三主题换序 | 报名截止、校级上课通过，馆舍延时缺口保留，整题未通过 |
| K03 单问身份证鉴证 | 只答补传本人有效居民身份证人像面、国徽面照片，引用第 12 段；未混入姓名变更或报名照片拍摄规则 |
| K04 主动取消 | 按 10 月 18 日核对期限，操作、截止、不可恢复和系统统一退费有据 |
| K05 确认后缺考 | 引第 44 段明确不退费，没有套主动取消规则 |
| H06 两种退费合问 | 第 43、44 段分别对应主动取消与确认后缺考 |
| J01 下载与缺考退费 | 章程第 82 段及 5110 第 44 段均保留 |
| P20 | 最终批次只保留校级上课，招生子问误问招生单位/报考点及晚上几点，未回答四川往届预报名 |

P20 在前两轮开发实答均通过，最终代码批次却出现误澄清。其候选、Top 5、附加上下文、路由和范围与修改前逐项相同，该分支也未启用本轮新增材料动作规则。再以同代码[单独重试](admissions-actions-retry-p20.jsonl)，仍返回澄清，未替换最终批次评分。暂定位为作答阶段未稳定保留有据子问，留为剩余失败。

最终 P01、P03 与 P24 的报名子问通过。整题验收不以某个子问通过替代。K02 冻结文件的条件性缺口标签用于阶段分项记录，其继承的三个必要结论仍全部用于整题判断，馆舍遗漏照常计未通过。

实答文件保留各子问、范围、候选批次、Top 5、附加上下文和引用。另保存模型请求边界输入的离线重放，模型输出后的原文动作补全可由最终 claims 回查。[输入重放](admissions-actions-model-inputs.jsonl)

## 24 题检索与 110 题回归

| 指标 | 732cb04 基线 | 本轮 |
| --- | ---: | ---: |
| 原 24 题 Top 5 任一必要证据 | 16/19 | 16/19 |
| 原 24 题 Top 5 找齐必要证据 | 13/19 | **14/19** |
| 原 24 题已标注错范围命中 | 2 | **2** |
| 原 110 题必要证据找齐 | 80/81 | **80/81** |
| 原 110 题已标注错范围命中 | 0 | **0** |

P01 找齐全部必要证据，P24 补回报名截止但馆舍末日仍漏，P03 必要证据原已齐全，此轮补的是正文动作。原 24 题的错范围总数保持 2，但 P01 的命中从第 12 段换成第 18 段，按原冻结标注继续保留。另一处是 P05 的既有错范围。[24 题逐题差异](admissions-actions-retrieval-diff.jsonl) · [最终检索原始记录](admissions-actions-retrieval-24-final.jsonl)

110 题无新增必要证据遗漏或已标注错范围命中。N01 以省 FAQ 第 15、16 段替代先前误召回的身份证鉴证条款；N05 新增照片背景条款，仍保留省 FAQ 第 15 段的在线拍摄与 5110 第 27 段的考点限制。其他 108 题证据组合不变。H08 沿用原计分。**99 项离线测试通过**，新增四项测试核对材料/照片分离、单问鉴证、正式报名截止优先、动作与公历年份补全并重新校验引文。[110 题逐题评分](admissions-actions-regression-110-final-scored.jsonl) · [汇总](admissions-actions-regression-110-final-scored.summary.json)

默认库哈希与 21 篇、833 块规模保持基线。本轮只复跑原 24 题检索，没有重答整套 24 题，不更新旧的全量问答分数。

## 复跑命令

使用 `SWPU_RAG`，加载项目原有本地密钥，输出使用新文件名。`before` 会检查 `732cb04` 生产基线；现有修复前记录可直接复审。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.admissions-actions.run_evaluation after --output reports/admissions-actions-after-repeat.jsonl
python -B -m samples.admissions-actions.run_evaluation retry --only P20 --output reports/admissions-actions-retry-p20-repeat.jsonl
python -B -m samples.admissions-actions.run_evaluation retrieval --output reports/admissions-actions-retrieval-24-repeat.jsonl
python -B -m samples.admissions-actions.run_evaluation model-inputs --output reports/admissions-actions-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/admissions-actions-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/admissions-actions-regression-110-repeat.jsonl `
  --reference reports/library-clarification-regression-110-scored.jsonl `
  --output reports/admissions-actions-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
python -B -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest())"
```
