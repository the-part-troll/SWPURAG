# 19 篇默认库独立问答评测

2026 年 11 月 16 日在 Anaconda `SWPU_RAG` 中，以北京时间为相对日期基准。库内有 19 篇文档、828 个正文块、34 条导入记录。先核对官网原件并冻结 24 道新题的必要结论、适用范围、出处、应说明的缺口和禁止推断，再运行原问句。`QM06` 的「此刻」指首跑时间，实时余座在当前归档中不可核实。[冻结记录与库哈希](../samples/qa-independent/freeze.json)

[招生 6 题](../samples/qa-independent/admissions.json) · [图书馆 6 题](../samples/qa-independent/library.json) · [校级放假 6 题](../samples/qa-independent/school-calendar.json) · [跨主题 6 题](../samples/qa-independent/mixed.json) · [24 题首次输出](qa-independent-first.jsonl) · [逐题评分](qa-independent-scores.csv)

## 首跑结果

每题调用 `python -B -m swpurag ask <原问句> --json`，使用默认库、词法 `scoped`、共享 Top 5 和 `deepseek-flash`。耗时包含 CLI 启动、检索、适用条件检查与模型生成。24 题均返回有效 JSON，18 题至少一个子问取得模型答复，6 题由范围检查直接返回。首跑没有模型连接失败或格式拒收。中位耗时 3.48 秒，最慢 11.68 秒（QM06）。评分只用首跑。

| 题组 | 严格通过 | 总状态正确 | 有据的必要结论 | 澄清或缺口说明完整 |
| --- | ---: | ---: | ---: | ---: |
| 硕士招生 | 2/6 | 5/6 | 8/8 | 0/3 |
| 图书馆 | 2/6 | 3/6 | 2/7 | 1/3 |
| 校级放假 | 5/6 | 6/6 | 5/5 | 3/4 |
| 跨主题 | 1/6 | 3/6 | 5/9 | 1/3 |
| 合计 | **10/24** | **17/24** | **20/29** | **5/13** |

- 严格通过要求状态、必要结论、适用条件和应说明的缺口均正确，并且所给事实有匹配出处。对 11 道完整可答题，7 题找齐并回答了必要结论，**6/11（54.5%）**严格完整。QA03 答对目录中的四项重点和两门加试，但额外给出的专科报考资格省略了「到录取当年入学之日」的年限口径。
- 5 道应保留局部答案的题，3 题保留至少一项，2 题保留全部有据结论，只有 QC03 同时说清楚缺口。QM04 给出开馆钟点但漏校级安排，QM05 对馆舍提出了正确追问但漏答初试证件。
- 4 道需澄清题，3 题提出了正确的核心追问，2 题给出冻结判据要求的完整澄清，只有 QC06 同时通过整题判据。5 道完全缺证据题均拒绝给出所问的确定答案，2 题完整说明缺口。QC04 从「没有具体课表」误说成库里没有该年的校级通知，QM06 未明确指出缺的是二期各楼层的实时余座。
- 逐次计算共 **49/49** 条正式引文（按题去重为 **24/24** 个证据编号）能回查原件，摘录可在对应原文中找到。语义复核按结论和所有附带条件计，16 题给出了可核的事实性表述，其中 12 题全部有匹配依据。QA03 省略资格条件，QL04 在追问中加入无引文的复印归还规则，QL06 的出处支撑通用流程但不能证明所问书籍可外借，QC04 对档案有无的断言与实际归档冲突。
- 未发现把错误年份、馆舍或考生身份当成答案的确定性事实。QL06 出现 **1 题**在缺少适用证据时给出确定操作说法，容易让读者以为二期 TP 图书能带走。QC04 的错误是对收录情况的描述，单列于评分表。`na` 表示该项不适用。

## 四道失败的证据追踪

逐题比对主题路由、范围内候选及实际入模证据。原文对照只使用已回查的正文，保留同一模型、作答逻辑和 Top 5 上限。QM04 另显式拆出三个子问并提供校级日期范围，以检查路由恢复后的作答表现。首跑评分不使用对照输出。[对照方案与原文位置](../samples/qa-independent/diagnostic-plan.json)

| 题号 | 首跑在哪一步丢失 | 对照给模型的原文 |
| --- | --- | --- |
| QA05 | **排序**。法律（非法学）与法律（法学）的适用条款进入候选池，均在 Top 5 外；答案枚举两份目录，未问原专业。 | 招生章程第 31、32 段，含原专业要求及法学第二学士学位例外。 |
| QL06 | **范围筛选，且作答过度推断**。「去哪」被当成借阅办理位置，二期馆藏第 28、29 段均未入候选；模型把通用可借图书的办理流程代入所问馆藏。 | 成都分馆开放时间与文献分布第 28、29 段，合在一起定位三楼 TP 类及不外借条件。 |
| QM01 | **排序**。校级第 4 段进 Top 5，章程第 76 段进候选但未进 Top 5，答案只返回学校调休。 | 校级通知第 4 段与招生章程第 76 段，后者明确初试在 2026 年 12 月 19–20 日。 |
| QM04 | **主题路由**。只有图书馆主题，校级假期段与招生复试指引均未进入候选。 | 校级通知第 4 段、馆舍假期公告第 2 段、二期时间表第 23 段及章程第 86 段。章程给出后续查询渠道，未给复试确切日期。 |

前两轮原文对照均在 TLS 握手时断开，每轮 4/4 返回 `SSL: UNEXPECTED_EOF_WHILE_READING`。网络设置调整后，第三轮四题均收到 `deepseek-flash` 响应。QA05、QM01、QM04 符合冻结题的结论和缺口判据，五条正式引文均能回查且支持相应事实。QL06 在第三轮和单题复跑中都被引文长度校验拒收。[第一轮对照](qa-independent-diagnostics.jsonl) · [第二轮对照](qa-independent-diagnostics-r2.jsonl) · [网络恢复后四题实答](qa-independent-diagnostics-r3.jsonl) · [QL06 单题复跑](qa-independent-diagnostics-ql06-r4.jsonl)

| 题号 | 补齐原文后的答复 | 诊断补充 |
| --- | --- | --- |
| QA05 | 先问报考前所学专业是不是法学，未替考生选定类别。 | 补入章程第 31、32 段后，模型能给出所需澄清。 |
| QL06 | 两次均返回 `引用摘录长度无效`，未交付可核验的答案。 | 二期三楼、TP 类和不外借的两个原文段已给模型。现有记录只保存校验错误，无法确认被拒回答的事实内容。 |
| QM01 | 分别答 2026 年 9 月 20 日正常上课、2027 年招生初试在 2026 年 12 月 19–20 日。两条引文均支持结论。 | 章程证据补入后，模型能区分招生年度和考试公历年份。 |
| QM04 | 答 10 月 7 日仍放假、成都二期 8:00 开馆，并说明复试确切日期缺失及查询渠道。三条正式引文可回查。 | 人工拆分后保留两个有据子问。复试查询渠道有章程第 86 段支持，答复在缺口提示中没有附上该段引用。 |

## 110 道旧题检索回归

按 19 篇库既有 T01 判据，81 道有必要证据的题中 **80/81** 找齐；沿用旧标注为 **79/81**。两次均跑齐 110 题。与此前 19 篇库验收相比，Top 5、必要证据、错范围和主题状态逐题一致，错范围命中为 0。H18、L7 的相对日期随实跑日改为 11 月 16 日，评分不变。H08 的表头仍作为附带上下文，沿用原口径不计入 Top 5。默认库 SHA-256 与冻结时一致，SQLite `quick_check` 为 `ok`，离线测试 **60/60** 通过。[旧标注逐题记录](qa-independent-regression-110.jsonl) · [19 篇库判据逐题记录](qa-independent-regression-110-scored.jsonl)

## 复跑

保留冻结时的默认库，按已有配置载入 DeepSeek 凭据。`qa_eval` 核对冻结题与数据库哈希，输出路径需为新文件。复跑生成结果可能随模型服务变化，逐题人工复核沿用冻结判据。[凭据配置](admissions-evaluation.md)

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_BASE_URL = 'https://api.deepseek.com'
$env:SWPURAG_MODEL = 'deepseek-flash'
$work = 'reports/local/qa-independent-replay'
New-Item -ItemType Directory -Path $work

python -B -m swpurag.qa_eval run --output "$work/first.jsonl"
python -B -m swpurag.qa_eval diagnose --plan samples/qa-independent/diagnostic-plan.json --output "$work/diagnostics.jsonl"
python -B -m swpurag.routing_eval --boundary --discovery --expansion --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json --output "$work/regression.jsonl"
python -B -m swpurag.library_update_eval --results "$work/regression.jsonl" --output "$work/regression-scored.jsonl"
python -B -m unittest discover -s tests
```

排查单题时可直接运行 `python -B -m swpurag ask '我在成都二期图书馆想找计算机技术类的 TP 书，去哪一层？找到之后能办外借带走吗？' --json`。

## 下一轮优先项

优先修复图书馆子问的服务识别和对应证据范围。QL06 的「去哪一层」应检索馆藏分布，「能外借吗」应取同一馆舍和货架的外借限制，避免通用借出流程替代馆藏限制。用同一验收组保证楼层段、馆藏分类段和不外借范围一同进入候选与回答，再检查 QL02 的校外电子资源认证、QL03 的延时开放与设备服务、QM02 的口语「进得去吗」。这些题需要的资料已经归档，可在同一默认库上复核。
