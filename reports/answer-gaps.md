# 考试阶段、报考条件与个人信息缺口复验

2026 年 11 月 29 日完成复验。基线为 `93e19bce4f5641d05ad491c10fd8fb8bfe03892c`，使用 21 篇、833 块的默认库、默认词法 `ask`、共享 Top 5 和 `deepseek-flash`。11 月 28 日先冻结 G01–G04，再在生产代码仍处于基线时记录 14 道原问句的取证和实答。查询中的「此刻」和「现在」按实答时间解析，该类个人或实时缺口没有对应的快照数据。默认库、旧 24 题冻结文件和两份历史评分通过 SHA-256 复核，记录保持原样。[新题与判据](../samples/answer-gaps/acceptance.json) · [冻结与哈希](../samples/answer-gaps/freeze.json) · [修复前实答与取证](answer-gaps-before.jsonl)

## 逐题结果

本轮 14 道题严格通过由 **6/14** 变为 **14/14**。修复后的 23 条正式引文全部通过存档哈希、正文定位和逐字检查，另逐题核对了引文能否支持结论。两次正式记录无连接失败或引文拒收。表中 QA04 修复前已在本轮正确说明开放时点未知，修复收窄了检索范围并固定了核实路径。该题的旧库历史评分照原记录保存。[修复后实答与取证](answer-gaps-after-final.jsonl) · [逐题评分和引文定位](answer-gaps-scores.csv) · [上一轮历史评分](library-service-independent-scores.csv)

| 题号 | 基线表现 | 修复后核验 |
| --- | --- | --- |
| QA04 准考证开放与打印 | 章程第 82 段已支持下载约数和打印规则，Top 5 还带入初试时刻和报考点片段。 | 仅取章程第 82 段。考前约十天从研招网下载，使用 A4 白纸，正反面均不得涂改或书写。12 月 9 日 8:00 的下载状态需看研招网实际开放。 |
| QA05 法硕资格 | 目录和网报证据无法按先前所学专业区分资格，答复要求用户提供规则。 | 章程第 31、32 段进入候选和 Top 5。先询问报考前所学专业，并请说明是否已获得法学第二学士学位。 |
| QA06 初试查分 | 查分时点作 `insufficient`，未取到后续查询渠道。 | 仅取章程第 84 段引用研究生院网站后续通知，单独说明查分日期和开放时刻缺证据。 |
| QC04 国庆通知与课表 | 候选为空，错误提示缺 2026 年国庆通知。 | 取已归档通知第 4 段，说明它未规定 10 月 9 日是否补课、补哪天的课。个人安排需查看本人课表或学院安排。 |
| QM06 个人考场及余座 | 两类缺口已识别，答复混入考点地址与单独考试资格。 | 个人考场和座号需核对本人准考证或报考点通知。唯一正式引文是 5110 公告第 10 段的研招网查询指引。成都二期各层即时余座需以馆方实时信息为准。 |
| QM01 初试日期 | 章程第 76 段与校级第 4 段均作答。 | 保留 9 月 20 日正常上课及 2026 年 12 月 19–20 日初试。 |
| QM05 入场证件 | 章程第 82 段支持入场证件，只追问馆舍。 | 保留纸质准考证和有效居民身份证要求，只追问一期或二期。 |
| H07 复试安排 | 章程第 86 段给出后续渠道。 | 同段支持查研究生院网站并联系相关学院，复试日期和楼栋仍未知。 |
| U03 端午校馆合问 | 校级有据、馆舍证据不足。 | 保留 6 月 19–21 日放假结论，6 月 20 日分馆开闭馆及钟点仍未知。 |
| U04 国庆择日 | 校级与馆舍分别作答，选 6 日。 | 同样用两处公告说明学校两天放假、总馆 2 日闭馆、6 日正常开放，选 6 日。 |
| G01 准考证与查分时刻合问 | 已检索到第 82、84 段，答案只保留打印要求和下载时点缺口。 | 分别回答下载打印规则及查分渠道，分别说明两个时点缺口。 |
| G02 只比较法硕科目 | 两组科目正确，引文摘录只包含方向名称。 | 继续按目录第 10 页第 13、15 行比较，分别摘录 398/498 与 397/497 的科目代码和名称。 |
| G03 10 月 9 日补课与个人课程 | 命中国庆公告，缺口提示未点明具体日期和个人安排。 | 引用第 4 段的公开安排，明确该日的补课与个人课表缺口。 |
| G04 个人座号与分馆三楼余座 | 附带考点地址，并请用户提供考场分配规则。 | 只给官网已有的考试信息查询指引，分别提示个人座号和分馆三楼实时余座无法核实。 |

另用公开法硕条件问句复验。实际答复引用章程第 31、32 段，保留两类均须符合第十条及法学第二学士学位例外，4 条引文回查通过。这次补核单列。对可直接从条文确认的考试指引和缺口，系统使用已选原文及范围规则组织答复。需要汇总目录、校历或跨主题事实时，继续走现有模型与引文校验。[法硕公开规则补核](answer-gaps-law-rule.jsonl)

## 检索回归与复现

110 道旧题沿用 21 篇库的现行评分。逐题对比 Top 5、附加上下文、必要证据组及其是否进入候选池、错范围排名、覆盖及状态，结果一致。评分为 **80/81**，已标注错范围命中 **0**。H08 表头继续作为不占 Top 5 的附加上下文。U03、U04 两道实答也复核了原有证据与子问。**77 项离线测试通过**。[110 题逐题评分](answer-gaps-regression-110-final-scored.jsonl) · [回归汇总](answer-gaps-regression-110-final-scored.summary.json)

`before` 检查 `swpurag/` 与 `93e19bc` 相同。要从交付版本复跑基线，可复制新评测脚本、冻结题及相同哈希的 21 篇库到独立工作树。模型密钥使用项目既有环境变量，复跑输出使用新路径。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$baselineWork = Join-Path $PWD ('data/local/answer-gaps-baseline-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
git worktree add --detach $baselineWork 93e19bc
if ($LASTEXITCODE -ne 0) { throw 'Baseline worktree creation failed' }
Copy-Item -LiteralPath 'samples/answer-gaps' -Destination (Join-Path $baselineWork 'samples') -Recurse
Copy-Item -LiteralPath 'data/corpus.sqlite3' -Destination (Join-Path $baselineWork 'data/corpus.sqlite3')
Push-Location $baselineWork
try {
  python -B -m samples.answer-gaps.run_evaluation before --output reports/answer-gaps-before-repeat.jsonl
  if ($LASTEXITCODE -ne 0) { throw 'Baseline ask replay failed' }
} finally { Pop-Location }
```

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
python -B -m samples.answer-gaps.run_evaluation after --output reports/answer-gaps-after-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/answer-gaps-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/answer-gaps-regression-110-repeat.jsonl `
  --reference reports/calendar-column-promotion-regression-21-scored.jsonl `
  --output reports/answer-gaps-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
Get-FileHash -Algorithm SHA256 data/corpus.sqlite3
```
