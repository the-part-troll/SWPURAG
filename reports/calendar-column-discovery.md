# 学工部「推荐阅读」离线发现验收

2026 年 11 月 28 日，以 `4b46bfeb7b0f92d89b04dad307ef314e9c45e593` 为基线。使用既有首页归档、收据及六份现行清单离线生成计划。默认库仍为 **21 篇、833 块、38 条导入记录**，运行前后 SHA-256 一致，均为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`。[切换后的数据库记录](calendar-column-promotion-switch.jsonl)

## 栏目适配与取证边界

`NoticeColumn` 保存网页标题匹配词、列表定位、日期格式及正文 URL 路径。`school-calendar` 读取 `推荐阅读-学工部` 页面的 `ul.list-ul > li`，从直属 `a` 和 `span.fr` 取得标题、链接、日期和原件行号。正文必须为 `https://www.swpu.edu.cn/info/1312/<数字>.htm`，复用链接检查和正文 URL、附件发布页去重。学校栏目只按标题筛选待核对的放假、节假日和调休公告，最终发布机关、适用对象和生效日期仍须查正文。[栏目归档收据](../samples/calendar-column/listing.json) · [归档首页](../data/raw/327a9c2d69dc500450b12136cf75d8512da7541008838c90c644de1021e5a936.html) · [默认计划样本](../samples/calendar-column/plan-current.json)

归档首页的 15 条列表记录有 11 条在允许的校级正文路径内，其中两条命中现有清单，另九条属于其他事项。**默认待抓取为 0**。省略第六份清单时，只有两份校历通知进入待核对计划。使用 `--review` 指定已入库 `38638.htm` 时，只有该正文被列为复核。栏目采集与正文接入均未联网重抓，也未写入数据库。[原件和正文清单](../samples/calendar-column/pages.json)

| 正文 | 栏目转载日期 `listing_date` | 正文发布日期 `published_at` | 默认计划 |
| --- | --- | --- | --- |
| `38638.htm` 春季法定节假日 | 2026-04-23 | 2026-03-27 | 登记，`school-calendar-2026-spring-holidays` |
| `24828.htm` 暑假放假 | 2025-07-08 | 2025-06-18 | 登记，`school-calendar-2025-summer` |

## 对照结果

在相同的归档收据上，用 `git show 4b46bfe:swpurag/discover.py` 调用修改前的解析及计划函数，对比当前 CLI 输出。招生、图书馆及图书馆更新计划逐行逐字段一致，包括顺序、原件行号、栏目日期、计划决定、原因和既有样本 ID。另对比了仅使用基础清单和旧四份清单的四份既有样本，以及图书馆显式复核加新增的现行、历史组合。[既有计划样本](../samples/library-update/baselines/) · [原显式复核计划](../samples/library-update/post-promotion-plan.json)

| 离线回放 | 条目数 | 登记 | 待抓取 | 显式复核 |
| --- | ---: | ---: | ---: | ---: |
| 招生通知首页，默认清单 | 20 | 20 | 0 | 0 |
| 图书馆通知首页，默认清单 | 28 | 28 | 0 | 0 |
| 图书馆更新首页，显式复核 `20261019.html` | 28 | 27 | 0 | 1 |
| 学工部推荐阅读，默认清单 | 11 | 11 | 0 | 0 |
| 学工部推荐阅读，显式复核 `38638.htm` | 11 | 10 | 0 | 1 |

合成归档中的未登记寒假通知进入计划一次，相对与绝对 URL 去重。外部主机、近似域名、HTTP、查询参数和片段、分页、越界路径、非数字正文地址、列表外及嵌套列表均未被选入。符合 URL 边界的寒假财务工作通知只登记。合成条目仅用于离线测试。[测试](../tests/test_discover.py)

## 独立浏览器补验

应用内浏览器打开默认库的本地演示，使用 `deepseek-flash` 提交两道原问题。U03 显示「部分已回答」，校级子问确认 6 月 19–21 日放假，馆舍子问显示「证据不足」。U04 显示「已找到依据」，按两个日期分别说明校级放假、总馆 2 日闭馆与 6 日正常开放，选择 6 日。

从答案页进入证据卡，逐一点击「查看本地原件」并显式选中新标签。实测 U03 春季校级公告、第 145 行，U04 秋季校级公告、第 145 行，以及 U04 图书馆公告、第 118 行均定位并高亮。馆舍原件第 120–121 行同时核对了闭馆和正常开放条款。测试标签和本地服务均已关闭。[浏览器观察记录](calendar-column-discovery-browser.json)

## 复跑命令

在 `SWPU_RAG` 中执行。以下命令使用新记录目录，保留已有归档和计划。`plan` 从已有收据读取归档，默认加载六份清单。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$work = Join-Path $PWD ('reports/local/calendar-discovery-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
foreach ($case in @(
    @{ name='admissions'; column='admissions'; source='samples/discovery/listing.json'; options=@() },
    @{ name='library'; column='library'; source='samples/library-discovery/listing.json'; options=@() },
    @{ name='library-review'; column='library'; source='samples/library-update/listing.json'; options=@('--review','https://lib.swpu.edu.cn/1849.8080/noticex/20261019.html') },
    @{ name='school-calendar'; column='school-calendar'; source='samples/calendar-column/listing.json'; options=@() },
    @{ name='school-review'; column='school-calendar'; source='samples/calendar-column/listing.json'; options=@('--review','https://www.swpu.edu.cn/info/1312/38638.htm') }
)) {
    $folder = Join-Path $work $case.name
    New-Item -ItemType Directory -Path $folder | Out-Null
    Copy-Item -LiteralPath $case.source -Destination (Join-Path $folder 'listing.json')
    $extra = $case.options
    python -B -m swpurag.discover plan --column $case.column --records $folder @extra
    if ($LASTEXITCODE -ne 0) { throw 'Offline discovery plan failed' }
}
git diff --no-index --ignore-cr-at-eol --exit-code samples/calendar-column/plan-current.json (Join-Path $work 'school-calendar/plan.json')
if ($LASTEXITCODE -ne 0) { throw 'School calendar plan differs' }
@'
from pathlib import Path
import subprocess
import sys
from types import ModuleType

old = ModuleType("swpurag._discovery_baseline")
sys.modules[old.__name__] = old
exec(subprocess.check_output(["git", "show", "4b46bfe:swpurag/discover.py"]), old.__dict__)
work = Path(sys.argv[1])
manifests = [old.read_json(path) for path in old.CURRENT_MANIFESTS]
for name, column, archive, options in (
    ("admissions", old.ADMISSIONS, "discovery", {}),
    ("library", old.LIBRARY, "library-discovery", {}),
    ("library-review", old.LIBRARY, "library-update",
     {"review": "https://lib.swpu.edu.cn/1849.8080/noticex/20261019.html"}),
):
    rows = old.read_listing(Path("data"), Path("samples") / archive / "listing.json", column)
    assert old.make_plan(rows, manifests, column, **options) == old.read_json(work / name / "plan.json"), name
    print(name, "matches 4b46bfe")
'@ | python -B - $work
if ($LASTEXITCODE -ne 0) { throw 'Baseline plan differs' }
python -B -m unittest discover -s tests
python -B -m swpurag stats
Get-FileHash -Algorithm SHA256 data/corpus.sqlite3
```
