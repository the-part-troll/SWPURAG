# 预报名与延时公告时间边界开发回归

2026 年 12 月 1 日收尾。基线为 `4e59676a0d5efb24d0c7c38018e8d4a4086fffd2`，同一份默认库保持 21 篇、833 块，SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。使用默认 `ask`、默认词法、共享 Top 5 和 `deepseek-flash`。

修改前封存六道边界题，并以原问句保存基线实答；P20、P24 作为旧题回归同批执行。[冻结题及判据](../samples/time-boundaries/acceptance.json) · [封存时间和哈希](../samples/time-boundaries/freeze.json) · [修改前输出](time-boundaries-before.jsonl)

## 四川预报名

原实现仅判断日期是否落在非应届窗口内，忽略明确钟点，也把题设“不符合四川报名条件”改写成了符合条件。预报名核对还会覆盖同一主题中正式报名截止的答复。

修复后先保留题设资格，再核对日期和明确钟点。只对预报名事项应用该规则；兼问正式报名截止时按事项分别检索、分别作答，再合并到共享 Top 5。两个子问共享省份、招生年度，各自保留查询日期、钟点和证据。

| 题目 | 修改前 | 修复后 |
| --- | --- | --- |
| Y01 符合条件，10 月 11 日 21:00 | 只给当日窗口，未明确核对 21:00 | 明确该时刻在 9:00–22:00 内，可以办理 |
| Y02 符合条件，10 月 11 日 23:00 | 同样给出可在当日办理的泛化答复 | 明确 23:00 已超过当日办理时段，不能在该时刻办理 |
| Y03 明确不符合四川报名条件 | 把题设改写成符合条件 | 按题设不能适用该四川非应届规则，不能因日期、钟点合适而忽略资格 |
| Y04 预报名与正式截止合问 | 只剩预报名答复 | 预报名引 FAQ 第 3、35 段；正式报名引温馨提示第 4 段，保留 2026 年 10 月 24 日 22:00 截止 |

第一次修改后实答中，Y03 已说不能办理，但末尾仍出现“请在该时段内办理”的矛盾邀请，按未通过记录。进一步将其改为“上述时段只适用于符合条件的考生”，用同一原问句单独复测通过。[第一次修改后输出](time-boundaries-after.jsonl) · [Y03 修正后复测](time-boundaries-ineligible-retry.jsonl)

P20 原问复验继续说明符合条件的四川往届生 10 月 10 日不能预报名，适用时段为 10 月 11–12 日每天 9:00–22:00，并保留校级 10 月 10 日正常上班上课。没有要求先补钟点或重新确认招生单位/报考点角色。

## 图书馆延时

原实现对整句只设置一个“查延时适用期”开关，合问的另一个到馆日期也被该开关覆盖，漏取国庆闭馆公告；明确问 9 月 1 日那次延时时，也没有用该日期约束延时公告。

修复后，延时适用期和具体某日开放按各自子问取证、作答。日常开放子问继承唯一明确的共享年份和馆舍。延时子问自带具体日期时，先核对该日期是否落在公告适用区间，不能只看年份相同。

| 题目 | 修复后结论与引用 |
| --- | --- |
| Y05 “2026 年成都总馆秋季延时到哪天？10 月 2 日总馆开放吗？” | 引 2026 年延时公告第 2 段，答延时至 12 月 18 日、晚间至 22:30；另引国庆公告第 2 段，答 10 月 2 日闭馆 |
| Y06 “2026 年 9 月 1 日那次延时到哪天？” | 状态 insufficient。现有原件无法确认该次安排；引用现有 10 月 19 日至 12 月 18 日公告，明确它不包含 9 月 1 日，不能拿其末日作为该次答案 |

Y06 所取的 10 月 19 日公告标为范围对照用途，只支持“不覆盖所问日期”的判断，未用于确认该次延时。该答复和引文由实际原文区间校验，既有日期范围不一致时直接保留证据缺口。

P24 原问复验仍完整答出校级 10 月 10 日正常上课、四川正式报名 10 月 24 日 22:00 截止、成都分馆延时至 12 月 18 日三项，并各引对应原文。

## 逐题验收与检查

六道冻结对照与 P20、P24 共 8 题。第一次修改后严格通过 **7/8**，Y03 的矛盾尾句保留为失败记录；选用单独复测后的 Y03，最终 **8/8**。本轮各次实答均无模型连接失败或引文拒收。最终选用的 21 条引文通过原件位置、逐字摘录和结论支持核对。[逐题前后评分、引用及复测选择](time-boundaries-scores.jsonl)

两类合问均保留子问计划、各自范围、候选批次和入模证据。来源只使用本次实际进入共享预算的材料，合并去重后 Top 5 上限不变。另保存模型请求边界输入的离线重放，范围校验直接作答的部分不会重复调用模型。[模型输入重放](time-boundaries-model-inputs.jsonl)

| 检索指标 | 基线 | 本轮 |
| --- | ---: | ---: |
| 已知 24 题任一必要证据 | 16/19 | 16/19 |
| 已知 24 题必要证据找齐 | 15/19 | **15/19** |
| 已知 24 题已标注错范围命中 | 2 | **2** |
| 原 110 题必要证据找齐 | 80/81 | **80/81** |
| 原 110 题已标注错范围命中 | 0 | **0** |

24 题检索的 Top 5、范围和必要证据计分逐题一致；110 题无新增漏证、错范围或证据组合变化，H08 继续沿用原计分。[24 题差异](time-boundaries-retrieval-diff.jsonl) · [24 题检索](time-boundaries-retrieval-24.jsonl) · [110 题评分](time-boundaries-regression-110-scored.jsonl) · [汇总](time-boundaries-regression-110-scored.summary.json)

**107 项离线测试通过**。新增测试覆盖明确钟点与资格否定、预报名核对不消费正式截止子问、延时与具体日期分别使用公告，以及早于公告生效日的锚定日期不被误用。

本轮验收题最终均通过；第一次修改后 Y03 的失败与单独复测均保留。已有默认库、独立首跑、冻结题和原评分口径继续保留。本轮未重答整套 24 题，其全量问答分数仍见[上一轮开发复评](preregistration-period.md)。

## 复跑命令

使用 `SWPU_RAG`，加载原有本地密钥，输出采用新文件名。`before` 模式只应在 `4e59676` 生产基线上运行。修复后整组实答和单独复测分开记录。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.time-boundaries.run_evaluation after --output reports/time-boundaries-after-repeat.jsonl
python -B -m samples.time-boundaries.run_evaluation retry --only Y03 --output reports/time-boundaries-ineligible-retry-repeat.jsonl
python -B -m samples.time-boundaries.run_evaluation retrieval --output reports/time-boundaries-retrieval-24-repeat.jsonl
python -B -m samples.time-boundaries.run_evaluation model-inputs --output reports/time-boundaries-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/time-boundaries-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/time-boundaries-regression-110-repeat.jsonl `
  --reference reports/preregistration-period-regression-110-final-scored.jsonl `
  --output reports/time-boundaries-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
python -B -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest())"
```
