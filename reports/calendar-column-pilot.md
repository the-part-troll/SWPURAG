# 学工部「推荐阅读」校级放假通知接入试点

2026 年 11 月 28 日。问答代码固定在 `dfd03d30d5d6360f095ee85a367d673c79562768`。对照为 19 篇默认库的只读 SQLite 备份，候选从同一默认库备份增量导入。两份库使用相同的默认 `ask`、词法检索、共享 Top 5 和 `deepseek-flash`。默认库未切换。[原 110 题回归基线](library-service-regression-110-scored.jsonl)

## 换栏目需要改多少代码

**指定正文 URL 后，生产代码改动为 0。** 本轮新增两条正文清单和段落适用范围标注，沿用现有 HTTPS 采集、原件哈希归档、正文解析、离线导入、校历检索和引文定位。正文继续登记在已有 `portal-notices` 的 `/info/1312/` 来源内。学工部 `/xgb/tjgz/` 列表只作为发现出处。此次增加的两份 Python 脚本用于离线核验列表和对照评测。[采集计划](../samples/calendar-column/acquisition.json) · [入库清单](../samples/calendar-column/pages.json)

**现有自动发现器不能直接切换到该栏目。** 把已有招生栏目配置替换成这个首页 URL 后，旧 `read_listing` 在「通知公告」标题校验处拒收。真实列表使用 `ul.list-ul > li`、`a[href]` 和 `span.fr`，并链接到门户 `/info/1312/`。它与现有招生表格及图书馆首页列表的布局、日期格式和允许的正文路径都不同。要接入自动发现，最小改动是给栏目增加标题、列表区域、日期和允许正文路径的适配，复用现有树解析、URL 解析和清单去重。本轮用只读探针从原件定位两条预选链接，记录到第 345 和 349 行。[栏目原件](../data/raw/327a9c2d69dc500450b12136cf75d8512da7541008838c90c644de1021e5a936.html) · [离线发现核验](../samples/calendar-column/listing-check.json) · [官网栏目](https://www.swpu.edu.cn/xgb/tjgz/tjyd.htm)

栏目首页与两份门户正文各归档一次，均在原 URL 返回 HTTP 200。`pages.json` 按门户发布字段登记日期。只保留五段校级日期证据，完整公告仍可查验。暑假段落分别标注学生和教职工。轮休后的正式上班及学生正式行课日期保留于原段，调休日期字段仅用于原文明确的调休上班上课。[栏目收据](../samples/calendar-column/listing.json) · [正文收据与 SHA-256](../samples/calendar-column/captures.json)

| 公告 | 栏目显示日期 | 门户发布日期 | 归档证据 |
| --- | --- | --- | --- |
| 2025 年暑假 | 2025-07-08 | 2025-06-18 | 第 4 段为学生 7 月 3 日至 8 月 28 日暑假及新学期报到、鉴定和行课安排。第 5 段为教职工 7 月 9 日至 8 月 25 日轮休及 8 月 26 日正式上班。两个段落均在归档第 145 行，列号不同。[归档](../data/raw/bdfb74a76fcccdafa196ac017adf6affbc86c1b10a8c17fc7142c3efb6d44480.html) · [官网](https://www.swpu.edu.cn/info/1312/24828.htm) |
| 2026 年春季法定节假日 | 2026-04-23 | 2026-03-27 | 正文落款为 3 月 26 日。第 3–5 段分别覆盖 4 月 4–6 日清明、5 月 1–5 日劳动节和 6 月 19–21 日端午。5 月 9 日正常上班上课仅与劳动节段关联。三段均在归档第 145 行，列号不同。[归档](../data/raw/5d058587ba5d97735bccef298360bc85c46b103feeaf65df9b94db1fb2941e8e.html) · [官网](https://www.swpu.edu.cn/info/1312/38638.htm) |

两份公告均由党政办公室（校地合作办公室）落款。校级通知可以证实全校安排，被问到个人课表、实际值班或馆舍时另按对应证据核验。暑假 `audience` 标注随段落保留；原版检索按年份、假期和日期筛选，没有根据师生身份硬过滤。

## 入库与旧题回归

| 库 | 文档 | 版本 | 正文块 | 导入记录 |
| --- | ---: | ---: | ---: | ---: |
| 19 篇对照 | 19 | 19 | 828 | 34 |
| 新资料首次导入 | 21 | 21 | 833 | 36 |
| 候选库，离线重复回放完成 | 21 | 21 | 833 | 38 |

两份原件重放均返回 `unchanged`。候选库保留最初 34 条记录、旧版本及旧正文，SQLite 完整性和外键检查通过。模拟访问失败与正文提取失败在隔离副本执行，原有效版和证据仍可用。同一默认库重建第二次，候选库整文件 SHA-256 一致。[入库、重放和隔离失败记录](calendar-column-import.jsonl)

原 110 题以候选库全部复跑。应用与上一轮一致的 T01 判据后，**80/81** 找齐必要证据，**已标注错范围命中 0**。逐题 Top 5、实际附加上下文、必要证据、错范围标注和状态与 19 篇库记录一致。新公告没有出现在这 110 题的证据中，本轮无需另立旧题判据。原始输出保留应用现行 T01 判据前的 79/81。69 项离线测试通过。[原始 110 题结果](calendar-column-regression-110.jsonl) · [现行判据逐题对照](calendar-column-regression-110-scored.jsonl) · [汇总](calendar-column-regression-110-scored.summary.json)

## 新增原文实际多答对了哪些问题

先固定代码与库，由未参与采集、配置及导入的独立协作者只依据原件和来源清单编写 9 题，封存前未查看旧题问法或运行检索、作答。题集覆盖新增暑假和春季公告、旧招生和图书馆的新场景、跨主题合问及身份和个人课表边界。首跑前原件定位核验发现 U05、U06 的原始 HTML 段号与索引段号口径不同，由出题人独立确认映射。U07 的 PDF 专业行通过方向块保留的合并单元格出处核验。原题、结论和判据原件保持原字节，实验脚本只应用段号映射。映射文件 SHA-256 为 `72aba8165e94d5197c629014a8451ec1e3dd44358fd3c6c84b459a07753b4de3`。[冻结题与判据](../samples/calendar-column/unseen.json) · [封存记录](../samples/calendar-column/freeze.json) · [段号映射](../samples/calendar-column/locator-corrections.json)

两份库各运行 9 次原始 `ask`，题内交替先跑哪份库。范围检查直接给出缺口或澄清时保持该行为。严格通过要求命中规定出处、答案保留必要结论和适用条件、状态与缺口符合判据，事实性引文须支持结论。7 题标注必需证据，另 2 题只考查缺口或澄清，因此证据分母为 7。[18 条首跑原始输出](calendar-column-unseen-first.jsonl) · [逐题人工评分、引文计数和耗时](calendar-column-unseen-scores.csv)

| 指标 | 19 篇对照 | 21 篇候选 |
| --- | ---: | ---: |
| 严格通过 | 4/9 | **7/9** |
| Top 5 找齐必要证据 | 3/7 | **6/7** |
| 正式引文原件定位和逐字核验 | 8/8 | 16/16 |
| 模型连接失败或格式拒收 | 0 | 0 |

无重试。表中「有」表示必要证据在 Top 5 找齐，「—」表示该题没有必需证据判据。

| 题号与事项 | 19 篇对照 | 21 篇候选 |
| --- | --- | --- |
| U01 师生暑假安排 | 未通过，证据无。明确缺 2025 年暑假通知。 | **通过，证据有。** 据第 4、5 段分别确认 8 月 26 日教职工已正式上班、学生仍放假，学生 8 月 29–30 日报到、9 月 1 日行课。 |
| U02 春季假期与调休 | 未通过，证据无。现有学校通知未覆盖三个日期。 | **通过，证据有。** 据第 3、4 段确认 4 月 6 日和 5 月 5 日仍放假，5 月 9 日正常上班上课。 |
| U03 端午放假与成都分馆时段 | 未通过，证据无。缺校级端午通知，馆舍只有常规表。 | 未通过，**证据有**。据第 5 段新增学校 6 月 19–21 日放假结论。附注指出缺 6 月 20 日馆舍公告，但馆舍与总状态仍为 `answered`，未在答复正文明确当天开闭馆无法确认。常规表原文不能支持当日钟点。 |
| U04 两个国庆日期择日进总馆 | 未通过，证据无。整题只走图书馆，要求只给一个日期。 | 未通过，证据无。学校事项未路由，馆舍也未逐日比较。 |
| U05 校外数据库认证 | 通过，证据有。指南第 23 段支持三种认证方式。 | 通过，证据有。同段支持统一身份认证、校园 VPN、CARSI。 |
| U06 四小时科目与 5110 报考点 | 通过，证据有。第 27 段支持 5110 不接收及改选所报招生单位的报考点。 | 通过，证据有。同段支持两项结论。 |
| U07 非全日制 025200 初试科目 | 通过，证据有。第 3 页第 35 行回查第 32 行合并格。 | 通过，证据有。同一方向答出 303 数学三和 432 统计学。 |
| U08 5 月 9 日的个人《工程制图》 | 未通过，证据—。仅称通知没覆盖日期，未说明个人课表缺口和查询途径。 | **通过，证据—。** 春季公告第 4 段证实校级正常上课。个人是否有课、节次和教室仍需本人课表或学院安排。 |
| U09 一本书能否续借第二次 | 通过，证据—。先追问读者类型。 | 通过，证据—。仍先确认身份，未断言能否续借。 |

新增资料直接使 U01、U02 从缺资料转为完整作答。U08 原判据只要求正确处理个人课表缺口，新增原文让系统能把公开安排与个人缺口分开说明，计入第三道严格增益。U03 补齐校级证据和有据结论，仍未达到部分可答的严格判据。下一轮需分别处理 U03 的馆舍日期缺口状态和 U04 的两日期校馆合问路由。本轮保留两项失败输出供复审。

## 离线复跑命令

下面的 `-replay` 路径是复跑使用的新文件。原记录采用同一命令，路径分别为 `data/local/calendar-column-19.sqlite3`、`data/local/calendar-column-21.sqlite3` 和下列报告名去掉 `-replay`。先核对与冻结时相同的 19 篇默认库及源码，再建立复跑副本。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
git diff --exit-code dfd03d3 -- swpurag
Get-FileHash data/corpus.sqlite3
$baseline = 'data/local/calendar-column-19-replay.sqlite3'
$candidate = 'data/local/calendar-column-21-replay.sqlite3'
@'
from contextlib import closing
from pathlib import Path
import sqlite3

target = Path("data/local/calendar-column-19-replay.sqlite3")
target.parent.mkdir(parents=True, exist_ok=True)
with target.open("xb"):
    pass
with closing(sqlite3.connect(Path("data/corpus.sqlite3").resolve().as_uri() + "?mode=ro", uri=True)) as source:
    with closing(sqlite3.connect(target)) as backup:
        source.backup(backup)
'@ | python -B -

python -B -m samples.calendar-column.inspect_listing --output reports/calendar-column-listing-replay.json
python -B -m swpurag.discovery_import --db $candidate --output reports/calendar-column-import-replay.jsonl --records samples/calendar-column --snapshot data/corpus.sqlite3
python -B -m swpurag --db $candidate stats
python -B -m swpurag.routing_eval --db $candidate --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday `
  --school-calendar samples/school-calendar --school-calendar-boundary `
  --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/calendar-column-regression-110-replay.jsonl
python -B -m swpurag.mixed_eval regression --results reports/calendar-column-regression-110-replay.jsonl `
  --reference reports/library-service-regression-110-scored.jsonl `
  --output reports/calendar-column-regression-110-scored-replay.jsonl
python -B -m unittest discover -s tests
```

实答复跑需要在终端配置 DeepSeek 密钥。脚本按题交替先跑哪份库，保存真实 CLI 首次输出、耗时、证据名次和与原件逐字核对的引文。单题重试可追加 `--only <题号> --corpus <baseline 或 candidate>` 并另写新文件。手工抽查可用 `python -B -m swpurag --db $candidate ask '<原问句>' --json`。

```powershell
$env:SWPURAG_BASE_URL = 'https://api.deepseek.com'
$env:SWPURAG_MODEL = 'deepseek-flash'
python -B -m samples.calendar-column.run_comparison --baseline $baseline --candidate $candidate `
  --output reports/calendar-column-unseen-first-replay.jsonl
```

试点使用的默认库 SHA-256 为 `ce6398eb8e7b51486b6fda80dd344c6198179b0a20d38a8c6c09939cc4ad9580`。如果复跑时默认库已更新，请使用保存的 19 篇库快照。候选库为本地复审产物，SQLite 文件遵循项目的 Git 忽略规则。归档和配置可以单独离线重建候选库。
