# P02、P14、P20 开发回归

2026 年 11 月 30 日。代码基线为 `4eb705dc1899d1e394f3f546044e624b506a69e0`，默认库为 21 篇、833 块，SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。本轮使用默认词法、共享 Top 5、`deepseek-flash`。结果作为开发回归，原 24 题首跑及评分继续封存。[原独立评测](stage-21.md)

## 冻结和修复

代码改动前冻结了专业换序 R01、调休事项换序 R02 和日期指代歧义 R03。冻结文件含原文定位、错范围出处和缺口判据。[对照题](../samples/stage-fixes/acceptance.json) · [时间、基线与哈希](../samples/stage-fixes/freeze.json)

- P02 将专业代码前最近出现的学院和代码后的方向名称绑定到该专业。共享年度与学习方式继续生效，每个专业独立预留一行再合并去重，仍共用 Top 5。两个方向分别来自非全日制目录第 2 页第 11 行、第 3 页第 22 行，相邻第 21 行未作为所问方向的证据。
- P14 多个指定日期按各自实际覆盖的假期或调休日期选段，劳动节名称不再排除另一个日期对应的端午段。单日核对指定假期范围的原有行为继续通过回归。
- P20 校历子问明确使用「那天」且自身没有日期时，仅从招生子问继承唯一日期。招生年度不当作日历日期。仍有多个可能日期时，校历子问追问，招生子问继续按原文作答。校历子问自带日期时优先使用自己的日期。

## 实答与引文

十道原问句各走默认 `ask`，包含三道目标题、三道冻结对照、J01/J03 招生同主题合问、U03/U04 校历与馆舍合问。首次启动未加载本地密钥，错误为 `缺少 SWPURAG_API_KEY，DeepSeek 官方地址也可使用 DEEPSEEK_API_KEY`。保留该文件，随后加载既有 `envir/.env` 配置，另存修复前实答。修复前后正式对照均无连接失败或引文拒收。[初次配置失败](stage-fixes-before.jsonl) · [修复前已配置实答](stage-fixes-before-configured.jsonl) · [修复后实答](stage-fixes-after.jsonl)

| 题目 | 修复前 | 修复后 |
| --- | --- | --- |
| P02 | 缺化学化工学院目录，只保留人工环境工程 | 819 环境综合、831 工程力学均回答；前者加试化工原理、物理化学，后者工程项目管理、施工组织与管理，分别引用所问方向行 |
| P14 | 缺 6 月 20 日 | 引春季第 4、5 段，5 月 4 日在劳动节假期、6 月 20 日在端午假期，5 月 9 日正常上班上课 |
| P20 | 校历问句丢失日期，模型反问「那天」 | 校历入模问句带 2026 年 10 月 10 日，答正常上课；省 FAQ 支持四川往届 10 月 10 日不能预报名，须等 11–12 日每日 9:00–22:00 |
| R01 专业换序 | 同样缺环境工程目录 | 两行和答案均正确，一条 831 结论仅摘录方向名，严格引文支持未通过 |
| R02 调休换序 | 缺端午日期 | 三项安排及两处引文完整 |
| R03 两个日期 | 对校历笼统说明资料不足 | 只追问校历「那天」指代；保留往届预报名日期答复 |
| J01、J03 | 两事项均有据回答 | 下载打印与缺考退费、408 与下载时间均保留 |
| U03、U04 | 原验收行为正常 | U03 部分可答，馆舍当天安排仍未知；U04 分别核对两日并选择 6 日 |

三道目标原题均通过。十道开发实答严格通过从 **4/10 到 9/10**。修复后 **36/36** 条引文的原件位置与逐字摘录可核验，语义核对另记 R01 的不足。其 831 结论引用了正确的第 3 页第 22 行，但摘录仅为「研究方向：03(非全日制)人工环境工程」，无法单凭摘录证明 831；其余科目和加试摘录支持对应结论。这是本轮剩余失败样例。[逐题前后评分与出处](stage-fixes-scores.jsonl)

每条实答保留了路由后的子问、范围、候选批次、Top 5、附加上下文和引文。另在模型请求边界作离线重放，记录最终组装的问句、证据文本、页行、系统提示和范围。重放主动截断模型请求，用于审计输入；正式实答以独立的默认 CLI 记录为准。[模型边界输入重放](stage-fixes-model-inputs.jsonl)

P02 两条目标 PDF 行位于 Top 5 的第 1、2 位，均进入模型输入。P14 两条目标原段也都进入模型输入。P20 校历输入明确带 `2026年10月10日`，与招生年份 2027 分开。R03 校历直接追问，未对含混日期发起生成；招生仍得到自己的证据。附加条款标题沿用既有方式，不占 Top 5。

## 检索与离线回归

| 集合 | 修复前 | 修复后 |
| --- | --- | --- |
| 原 24 题，任一必要证据 | 14/19 | 14/19 |
| 原 24 题，找齐必要证据 | 6/19 | **8/19** |
| 原 24 题，已标注错范围命中 | 2 | 2 |
| 原 110 题，找齐必要证据 | 80/81 | **80/81** |
| 原 110 题，已标注错范围命中 | 0 | **0** |

24 题只有 P02、P14 的 Top 5 发生变化，分别补入此前漏掉的环境工程行和端午段；其余 22 题 Top 5 相同。P20 的证据已经正确，此轮只补齐路由后的日期和最终作答。原 110 题逐题必要证据、错范围与证据位置均无变化，H08 沿用原表头计分。**84 项离线测试通过**，其中 3 项新增测试覆盖跨专业方向绑定、明确日期优先和歧义指代。[24 题逐题前后差异](stage-fixes-retrieval-24-diff.jsonl) · [24 题修复后检索](stage-fixes-retrieval-24.jsonl) · [110 题评分](stage-fixes-regression-110-scored.jsonl) · [回归汇总](stage-fixes-regression-110-scored.summary.json)

上述 8/19 是开发检索结果。本轮没有重答整个 24 题，原独立问答首跑严格通过数继续为 4/24。

## 复跑命令

使用 `SWPU_RAG` 环境。加载项目原有服务端配置，生成记录使用新文件名。`before` 模式只应在 `4eb705d` 生产代码上运行，会主动检查基线。原修复前记录已随本报告保留。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

python -B -m samples.stage-fixes.run_evaluation after --output reports/stage-fixes-after-repeat.jsonl
python -B -m samples.stage-fixes.run_evaluation retrieval --output reports/stage-fixes-retrieval-24-repeat.jsonl
python -B -m samples.stage-fixes.run_evaluation model-inputs --output reports/stage-fixes-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/stage-fixes-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/stage-fixes-regression-110-repeat.jsonl `
  --reference reports/admission-compound-regression-110-scored.jsonl `
  --output reports/stage-fixes-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
Get-FileHash data/corpus.sqlite3
```
