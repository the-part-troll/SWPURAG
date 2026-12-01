# P07、P12 馆藏修复开发回归

2026-12-01。生产基线 `83061ab00a39425e5fa6bdce2de3269f3a455a62`，Anaconda `SWPU_RAG`，默认 `ask`、词法检索、共享 Top 5，实际模型 `deepseek-flash`。本轮没有扩库、抓取网站或连接 OPAC。默认库仍为 **21 篇、833 块、38 条导入记录**，SHA-256 前后均为：

`574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`

## 封存与修改前记录

修改生产代码前封存 [三道对照](../samples/collections-reference/acceptance.json) 和 [基线、题目及库哈希](../samples/collections-reference/freeze.json)，随后用原问句运行默认 CLI。P07、P12 继续引用原 24 题冻结文件，两组 QL06 判据保持原样。所有执行输出采用新文件名，未改独立首跑和既有评分。

[修改前 13 题原始输出](collections-reference-before.jsonl) · [修改后 13 题原始输出](collections-reference-after.jsonl) · [逐题人工评分及引文支持核验](collections-reference-scores.jsonl)

## 修复及实答

| 题目 | 修改前 | 修改后及引文支持 |
| --- | --- | --- |
| P07 两本书 | 仅有 D 类区域；旧书位置、限制漏答，insufficient | **answered**。1996 年且数字科图分类旧书取《开放时间与文献分布》§2，答总馆 **1 楼 A107、不开放、不外借**；D 类中文法律图书取 §16，答总馆 **5 楼 A501、所列中文图书可外借**。两条引文各自同时支持位置和外借规定 |
| P12 指定版标准规范 | 误走招生，未取馆藏证据 | **insufficient，保留有据部分**。《读者指南》§2 答纸本标准规范收藏在 **成都分馆**；§18 引 OPAC 按书名、作者、关键词、索书号搜索及查看在馆情况。明确无法确认题设 2021 年印本是否入藏、今天是否在架 |
| CR01 2001 年数字索书号 | 追问分类，没有说明原条款年限 | **insufficient**。引用 §2 作适用条件对照，说明 2001 年不满足该条款的出版年条件，未判入 A107，也未推断该书可以外借 |
| CR02 分馆 D 类 | 分馆一楼、不外借 | **answered**。分馆 §25 的 D 政治、法律分类项与 §24 的 **1 楼、均不外借**规定共同支持，未用总馆 A501 |
| CR03 一般收藏地点 | 误走招生，未答地点 | **answered**。直接引指南 §2 答成都分馆，未要求补馆舍、身份、日期 |

馆藏匹配继续使用同馆舍、同版本的原件结构，数字分类增加出版年条件核对。界限 **1998 年以前**从原文读取，不在提示词中写入 P07 的答案。不同书的数字分类条件按分句匹配；不符合时，条款仅用于解释限制，不作为该书实际位置。字母分类仍使用原双列分类项边界。

纸本标准规范增加图书馆主题及收藏服务识别。一般收藏概述和指定记录查询分别取证；OPAC 指引不被用作某本书在架、可借的证明。离线组装时另发现 P12 的印刷年会被继承为“今天”的年份，已把出版、印刷年从服务查询日期解析中移除；实际修改后问答使用 **2026-12-01**。[初次输入重放](collections-reference-model-inputs.jsonl) 与 [最终输入重放](collections-reference-model-inputs-final.jsonl) 分开保存，前者为中间诊断，不是模型实答。

## 两组 QL06 复测

| 题号 | 修改后结论、状态和取证 |
| --- | --- |
| QL06 | 二期 TP，**3 楼、不外借**；§28、29；answered |
| C01 | 一期 TP 中文图书，**5 楼 A505、可外借**；§17；answered |
| C02 | 手机续借，**我的图书馆／移动图书馆**；指南 §18；answered |
| C03 | 南充 TP 位置与外借缺证据，未套用成都规则；insufficient |
| CL01、CL02 | 建筑科学／TU，二期 **4 楼、不外借**；§30、31；answered |
| CL03 | TH 机械、仪表工业，二期 **4 楼、不外借**；§30、31；answered |
| CL04 | “科学类”无法唯一分类，追问具体类别或索书号；clarify |

修改前上述 8 题均通过，修改后仍为 **8/8**。连同 P07、P12 和三道新对照，本轮人工严格验收从 **9/13** 到 **13/13**。修改后 20 条引文全部逐字匹配归档，并人工核对其结论支持；位置、外借规定分段时结合相应分类项核对。两轮没有模型连接失败、格式拒收或引文拒收，未进行模型重试。

## 原件回查

| 原件 | 段落及归档位置 | 本轮用途 |
| --- | --- | --- |
| [开放时间与文献分布](https://lib.swpu.edu.cn/1858.80/marx/map.html) | §2，HTML 第 **101** 行，`#tab1_cont > p:nth-of-type(2)` | A107 出版年、分类、位置及限制 |
| 同上 | §16，第 **163** 行，`#tab1_cont > p:nth-of-type(8)` | 总馆 D 类 A501，中文图书可外借 |
| 同上 | §24、25 | 分馆一楼规则及 D 分类项；两处定位随逐题引文保留 |
| [读者指南](https://lib.swpu.edu.cn/1858.80/marx/guide.html) | §2，第 **111** 行，`#vv_content > div:nth-of-type(1) > p:nth-of-type(2)` | 成都分馆收藏纸本标准规范 |
| 同上 | §18，第 **129** 行，`#vv_content > div:nth-of-type(1) > p:nth-of-type(19)` | OPAC 查询指引 |

两份原件分别位于 `data/raw/83c36105dfb7e0dcb48b71ed32824aeba4931dfa3a8829c515b9430427174dcb.html`、`data/raw/d181ca9990948ba93e0f3e8ebd2db6f21470ea0907a5a7266ed84bf799b1a218.html`。精确原件路径、SHA-256、选择器、行号和每条摘录均随 [评分与引文记录](collections-reference-scores.jsonl) 保存。此处为本地归档回查，未宣称官网当前页面再次抓取或浏览器实测。

## 检索回归与剩余问题

| 指标 | 83061ab | 本轮 |
| --- | ---: | ---: |
| 已知 24 题任一必要证据 | 17/19 | **18/19** |
| 已知 24 题全部必要证据 | 16/19 | **18/19** |
| 已知 24 题已标注错范围命中 | 1 | **1** |
| 原 110 题全部必要证据 | 80/81 | **80/81** |
| 原 110 题已标注错范围命中 | 0 | **0** |

24 题只有 P07、P12 的 Top 5 变化，其余 22 题证据排名及评分不变。P12 的原判据只要求收藏概述，本轮额外核对 OPAC 指引，不修改原冻结判据。剩余检索未齐为 **P10**；原错范围命中仍是 **P01 的第18段**，既有辅助用途说明和原计分保持不变。[24 题检索](collections-reference-retrieval-24.jsonl) · [逐题前后差异](collections-reference-retrieval-diff.jsonl)

110 题没有新增漏证、错范围或证据组合变化，H08 保持原计分。[110 题逐题记录](collections-reference-regression-110-scored.jsonl) · [汇总](collections-reference-regression-110-scored.summary.json)

**114 项离线测试通过**，包括不同旧书的出版年不互借、分馆 D 类定位与权限、一般收藏与指定记录分开，以及印刷年不影响今天。默认库未改，独立首跑与评分未动。本轮只复跑整套 24 题的检索，没有更新整套 24 题的生成式问答总分。具体版次、在架和可借复本仍需个人实时查询，系统没有获得这些实时能力。

## 复跑命令

使用原服务端配置，不打印凭据；输出选新文件名。`before` 仅能在生产代码仍为 `83061ab` 时运行，执行器会检查基线。修改后不为复跑基线而回退工作区。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$entry = Get-Content -LiteralPath 'envir/.env' |
  Where-Object { $_ -match '^\s*DEEPSEEK_API_KEY\s*=' } | Select-Object -First 1
if (-not $entry) { throw 'Missing configured model key' }
$env:SWPURAG_API_KEY = ($entry -split '=', 2)[1].Trim().Trim([char[]]@(34,39))

# 本轮已在修改前运行并保存；不要在修复代码上重建修改前结果。
# python -B -m samples.collections-reference.run_evaluation before --output reports/collections-reference-before-repeat.jsonl
python -B -m samples.collections-reference.run_evaluation after --output reports/collections-reference-after-repeat.jsonl
python -B -m samples.collections-reference.run_evaluation retrieval --output reports/collections-reference-retrieval-24-repeat.jsonl
python -B -m samples.collections-reference.run_evaluation model-inputs --output reports/collections-reference-model-inputs-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/collections-reference-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/collections-reference-regression-110-repeat.jsonl `
  --reference reports/exam-eve-regression-110-final-scored.jsonl `
  --output reports/collections-reference-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
python -B -c "from pathlib import Path; from hashlib import sha256; print(sha256(Path('data/corpus.sqlite3').read_bytes()).hexdigest())"
```

实答执行器逐题启动 `python -B -m swpurag ask 原问句 --json`，没有指定 `--db`、拆问或注入证据。实际问句、范围、候选池、最终证据、答案、耗时及校验均保存在前后 JSONL。模型输入文件是在同代码的请求边界离线重放，单独标注，不作为第二次实答。
