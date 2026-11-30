# 人员、通知年份与多日查询开发复评

2026 年 11 月 30 日。基线为 `3e432f293e0a01459f8ca6da891e371989a0cd3f`，默认库为 21 篇、833 块，SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。沿用默认词法、共享 Top 5 和 `deepseek-flash`。本轮冻结题与复评均单独保存，原独立首跑及评分已逐文件核对保留。

## 封存与修复范围

修改生产代码前冻结 W01 人员和日期换序、W02 明确通知年份、W03 共用月份的日期换序、W04 明确遗忘旧通知年份四道对照。封存内容含结论、适用条件、必要原文、错范围证据和缺口。[冻结对照](../samples/calendar-audience/acceptance.json) · [封存时间与哈希](../samples/calendar-audience/freeze.json)

- 轮休、报到注册和正式行课进入校级主题。取证根据通知原有的学生、教职工对象筛选，兼问两类人员时保留两段，学生事项不会使用教职工段代替。回答按每类人员和每个日期明确说明范围内或范围外，避免漏掉否定分支。
- 明确说忘了旧通知年份时，直接追问年份或可识别通知的标题、链接等信息。明确指定年份的同类问题继续使用该年通知。
- 增加共用月份日期列表的文本展开。`9月25、26、27日` 逐项展开为三个日期，两个主题再各自解析；原问句仍保存在实答记录。择日取证支持多于两个日期，同一公告覆盖多日只占一个证据名额。日期区间继续按原区间规则处理。

## 四道目标原题

| 题目 | 修改前 | 最终实答及出处 |
| --- | --- | --- |
| P15 | 未取得学校暑假、轮休资料 | 校级暑假通知第 4、5 段都进 Top 5。学生 7 月 3 日至 8 月 28 日暑假，两日都在范围内；教职工 7 月 9 日至 8 月 25 日轮休，7 月 8 日尚未开始、8 月 25 日仍在轮休内 |
| P17 | 带入 2026 年通知，状态为 insufficient | 只追问旧截图对应年份或能识别通知的信息，状态 clarify，无擅定日期 |
| P19 | 仅走馆舍主题，缺校级假期证据 | 同时引用校级第 3 段和馆舍第 2 段。25、26、27 日均在中秋假期；总馆 25 日闭馆，26、27 日正常开放，两日都可选 |
| P22 | 只回答校外读者权限 | 引学生第 4 段答 8 月 29–30 日报到注册、9 月 1 日正式行课；另引权限第 8 段，题设已持证校外读者可借 3 本、30 天 |

目标原题 **4/4** 最终通过。人员换序、明确年份、日期换序和缺失年份四道对照最终 **4/4** 通过。P14 仍答全两个假期与 5 月 9 日调休；P18 明确缺 2026 年校级暑假原文，没有套 2025 年资料；U03 保留端午假期和馆舍当天公告缺口；U04 仍逐日核对并选择 10 月 6 日。[修改前 12 题](calendar-audience-before.jsonl) · [12 题前后验收](calendar-audience-checks-scores.jsonl)

## 24 题真实默认问答

首次开发复评以原问句各运行一次默认 `ask`，另运行四道对照、U03 和 U04，共 30 条。首次 24 题按原判据严格通过 **14/24**。W01 首次拿到了两类人员原文，但漏说 7 月 8 日教职工未开始轮休，按冻结判据未通过。补齐通用的逐人员、逐日期说明规则后，重新保存完整 30 题最终复跑，24 题严格通过 **15/24**。两轮均无连接失败或引文拒收，未覆盖首次记录。[首次开发实答](calendar-audience-after.jsonl) · [首次逐题评分](calendar-audience-after-scores.jsonl) · [最终实答](calendar-audience-after-final.jsonl) · [最终逐题评分](calendar-audience-after-final-scores.jsonl)

| 冻结题型 | 首次开发复评 | 最终复跑 |
| --- | ---: | ---: |
| 完整可答 | 9/15 | 9/15 |
| 部分可答 | 2/4 | 2/4 |
| 需要澄清 | 1/3 | 2/3 |
| 资料不足 | 2/2 | 2/2 |
| 严格合计 | **14/24** | **15/24** |

P04 在最终复跑中由 insufficient 变为只追问专业类别的 clarify，是本轮未改动的招生分支输出差异。该题的变动不计为本轮校历修复的直接收益。首次和最终的必要有据结论均保留 **23/36** 项。4 道部分可答题中，P16、P23 都保留了必要结论并说明缺口，P05、P12 仍不完整。

最终 24 题共 42 条引用，连同额外对照和 U03/U04 为 57 条，均通过原件位置和逐字摘录核对。语义支持、适用条件与事项完整性另按原判据计分。P22 的馆舍答复承接题设“已办理校外借书证”条件，未引用本科生或研究生权限。全部实答保留子问、范围、候选批次、入选证据和引文；另保存模型请求边界的离线输入重放。[输入重放](calendar-audience-model-inputs.jsonl) · [复评汇总](calendar-audience-summary.json)

## 检索与旧题回归

| 指标 | 3e432f2 基线 | 本轮 |
| --- | ---: | ---: |
| 24 题 Top 5 任一必要证据 | 15/19 | 16/19 |
| 24 题 Top 5 找齐必要证据 | 10/19 | **13/19** |
| 24 题已标注错范围命中 | 2 | **2** |
| 110 题必要证据找齐 | 80/81 | **80/81** |
| 110 题已标注错范围命中 | 0 | **0** |

P15、P19、P22 补齐必要证据，P17 不再带入当前年通知，改为先澄清。其他题 Top 5 不变。P16 增加人员范围，P18 更准确识别校级资料缺口，P10 的范围记录也有变化，但这三题必要证据与错范围计分不变。[24 题逐题检索差异](calendar-audience-retrieval-diff.jsonl) · [最终检索记录](calendar-audience-retrieval-24-final.jsonl)

原 110 题无新增漏证、已标注错范围或证据位置变化，H08 沿用原计分。**92 项离线测试通过**，新增测试覆盖暑假人员与注册事项、未知与明确年份、三日列表换序。[110 题逐题评分](calendar-audience-regression-110-final-scored.jsonl) · [回归汇总](calendar-audience-regression-110-final-scored.summary.json)

## 剩余失败

最终仍有 9 道严格未通过，逐项判据保留在评分文件中。

| 题目 | 所在阶段 | 尚缺事项 |
| --- | --- | --- |
| P01 | 排序及作答 | 照片白底、在线拍摄漏答；学历材料漏学信网要求，混入身份证鉴证分支 |
| P03 | 作答 | 已检得画板限制与退费条款，正文漏说改选所报招生单位报考点 |
| P05 | 作答 | 漏公历 2026 年及核实个人考场的路径 |
| P07 | 候选筛选 | 数字分类旧书 A107 的位置与外借限制未取得 |
| P10 | 主题与服务识别 | 分馆两日晚间安排和查收查引预约事项未取得 |
| P11 | 澄清 | 只问校区/馆舍，漏问未确定的到馆日期 |
| P12 | 主题与候选 | 标准规范馆藏位置及另查具体馆藏状态的路径未答 |
| P21 | 主题与日期关联 | 初试开考时刻与前一晚开放的关联未取得 |
| P24 | 候选及排序 | 分馆延时末日未入候选，四川报名截止跌出 Top 5 |

原独立首跑仍为 4/24。以上 14/24、15/24 为累积修复后的开发复评，复用原冻结问句和判据。

## 复跑命令

使用 `SWPU_RAG` 与现有本地模型配置。输出文件选择未用过的名称。`before` 模式仅应在 `3e432f2` 生产代码上运行，已有修改前记录可直接复审。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.calendar-audience.run_evaluation after --output reports/calendar-audience-after-repeat.jsonl
python -B -m samples.calendar-audience.run_evaluation retrieval --output reports/calendar-audience-retrieval-24-repeat.jsonl
python -B -m samples.calendar-audience.run_evaluation model-inputs --output reports/calendar-audience-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/calendar-audience-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/calendar-audience-regression-110-repeat.jsonl `
  --reference reports/library-services-regression-110-final-scored.jsonl `
  --output reports/calendar-audience-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
Get-FileHash data/corpus.sqlite3
```
