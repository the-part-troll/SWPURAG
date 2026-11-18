# 图书馆服务取证修复与 24 题复评

2026 年 11 月 18 日，以 `8aaf2608dcdd5826294db4400eebb6e72fe962b9` 为修复前代码基线。使用 Anaconda `SWPU_RAG`、19 篇默认库、默认 `ask`、共享 Top 5 和 `deepseek-flash`。新三题先按归档冻结，再运行对照。冻结文件按 LF 计算的 SHA-256 为 `ab70acabdb1c8cc97f1acb1dd234c2a58243a500cb88e6ee3a312f5cf83047aa`。[新冻结题](../samples/library-service-acceptance.json) · [原 24 题冻结记录](../samples/qa-independent/freeze.json) · [L1 判据](../samples/library-eval.json)

## 图书馆原题和对照题

校外联网认证用读者指南的对应段落。账号权限与指定数据库的登录状态按其各自证据回答。设备服务取证与馆舍开放时间分开判断。外借复印的归还规则用借阅权限原文，办理方式未确认时以条件句引用。

| 题号 | 修复前 | 修复后回答及归档定位 |
| --- | --- | --- |
| QL02 | 无适用段落，未覆盖所问服务 | `answered`。说明校外访问电子资源功能和统一身份认证、校园 VPN、CARSI 三种方式。引用读者指南第 23 段，归档第 136 行。无需追问读者类别或馆舍。 |
| QL03 | 误追问读者类别，延时公告未命中 | `insufficient`。引用 2026 年延时公告第 2 段，归档第 116 行，确认成都总馆 11 月 16 日开放至 22:30。另说明无法确认当晚 22:20 自助还书机是否可用。 |
| QL04 | 询问办理方式，未追问普通借阅所需信息，复印说明无正式引文 | `clarify`。先确认普通借阅还是外借复印。普通借阅需补充读者类别、当前到期日及是否续借。引用借阅权限第 9 段、归档第 108 行，有条件地说明复印资料须当天闭馆前还。 |
| L1 | 常规开放表已命中 | `answered`。继续引用总馆开放表第 1 段、归档第 97 行，说明通常周一至周日 8:00–22:00、所有常规开放时段提供自助借还，节假日以公告为准。 |
| LS01 | 无认证指引和个人登录范围说明 | `insufficient`。引用指南第 23 段答出三种认证方式，明确个人账号权限及能否登录知网无法确认。 |
| LS02 | 已提示所问时段设备缺证据 | `insufficient`。只答成都总馆 11 月 17 日 22:20 自助还书机是否可用无法确认。延时开放公告不证明设备可用，答复未推测设备状态。 |
| LS03 | 已命中外借复印归还条款 | `answered`。明确不能留十天，须当天闭馆前还。引用借阅权限第 9 段，未推测闭馆钟点。 |

7/7 符合本轮判据，11/11 条正式引文通过归档与逐字核对。QL04 的条件说明由范围检查引用原文，LS02 的设备缺口由范围检查返回。其余五题获得实际模型答复。[修复前检索](library-service-before-retrieval.jsonl) · [修复前实答](library-service-before-ask.jsonl) · [修复后检索](library-service-after-retrieval.jsonl) · [修复后实答及入模证据](library-service-after-ask.jsonl)

## 原 24 题首跑评分

使用原冻结判据逐题复评。严格通过要求状态、必要结论、适用条件及缺口均符合判据，有事实性结论时引文须支持结论。QA、QL、QC、QM 分别是招生、图书馆、校级日历和混合问题。[本轮 24 题首跑](library-service-independent-first.jsonl) · [逐题人工评分](library-service-independent-scores.csv) · [原首跑评分](qa-independent-scores.csv)

| 题组 | 原首跑严格通过 | 本轮首跑严格通过 | 本轮有据必要结论 |
| --- | --- | --- | --- |
| 招生 QA | 2/6 | 3/6 | 8/8 |
| 图书馆 QL | 2/6 | 6/6 | 7/7 |
| 校级日历 QC | 5/6 | 5/6 | 5/5 |
| 混合 QM | 1/6 | 4/6 | 8/9 |
| 合计 | **10/24** | **18/24** | **28/29** |

本轮首跑共 44/44 条正式引文通过归档和逐字检查。五道部分可答题都保留了全部七项有据结论。

| 部分可答题 | 首跑保留的有据答复 | 缺口或澄清 |
| --- | --- | --- |
| QA04 | 章程第 82 段支持考前约十天下载准考证及 A4 白纸双面禁写 | 未给出 12 月 9 日 8:00 的确定结论，但把缺少确切开通时间归因于缺初试日期。严格未通过。 |
| QL03 | 2026 年延时公告第 2 段确认成都总馆开放至 22:30 | 明确 22:20 自助还书机无法确认。 |
| QC03 | 校级通知第 4 段确认 10 月 7 日放假 | 具体校区或学院补课及个人课表需另查。 |
| QM04 | 同时确认校级放假与二期 8:00 开馆，正式引用章程第 86 段给出复试查询渠道 | 明确复试确切日期未知。 |
| QM05 | 章程第 82 段支持下载打印的准考证和有效居民身份证是初试所需证件 | 只追问成都一期总馆或二期分馆。 |

其余严格未通过题为 QA05、QA06、QC04、QM02、QM06。QA05 未追问报考前所学专业。QA06 正确说明查分时点未知，遗漏章程给出的后续查询渠道。QC04 正确指出课表缺口，又误称归档缺 2026 年国庆校级通知。QM06 明确个人座号与实时余座缺口，附带的单独考试选点提醒超出该题冻结范围。

QM02 首跑的馆舍子问发生 `IncompleteRead(0 bytes read)`，校级子问仍给出 9 月 27 日在中秋假期的有据答复。按原问句单独重试，校级结论和 10 月 1 日成都二期闭馆均答对，两条引文均通过核对。重试未计入 18/24。首跑无引文格式拒收。[QM02 单独重试](library-service-independent-retry.jsonl)

## 110 题检索回归与复跑

与 `8aaf260` 的现行口径记录逐题对照，110 题的 Top 5、必要证据和错范围结果一致。现行口径 **80/81**，错范围命中 **0**，69 项离线测试通过。已核验默认库、原 24 题首跑文件及冻结记录的 SHA-256。[110 题检索](library-service-regression-110.jsonl) · [现行口径逐题评分](library-service-regression-110-scored.jsonl) · [回归汇总](library-service-regression-110-scored.summary.json)

使用 `SWPU_RAG`，按已有方法加载 DeepSeek 凭据。修复前对照在 `8aaf260` 的独立代码副本下加载本轮新冻结题和记录器后运行相同 `retrieve`、`ask` 命令。复跑时另选新的输出目录。[凭据配置](admissions-evaluation.md)

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$work = 'reports/local/library-service-replay'
New-Item -ItemType Directory -Path $work

python -B -m swpurag.library_service_eval retrieve --output "$work/retrieval.jsonl"
python -B -m swpurag.library_service_eval ask --output "$work/answers.jsonl"
python -B -m swpurag.qa_eval run --output "$work/independent-first.jsonl"
python -B -m swpurag.library_service_eval ask --only QM02 --output "$work/independent-retry.jsonl"
python -B -m swpurag.routing_eval --boundary --discovery --expansion --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json --output "$work/regression.jsonl"
python -B -m swpurag.mixed_eval regression --results "$work/regression.jsonl" --reference reports/qm-regression-110-final-scored.jsonl --output "$work/regression-scored.jsonl"
python -B -m unittest discover -s tests
```
