# 图书馆资料更新验收与切换

## 日期依据与边界验收

2025 年校级放假通知 30378 已归档。党政办公室（校地合作办公室）发布的通知在第 3 段明确假期为 10 月 1–8 日，可定位到 HTML 第 145 行第 2212 列。图书馆公告第 2 段引用该通知，第 3、4 段分别明确 10 月 1–3 日、10 月 6 日闭馆。第 5 段的正常开放对应 **10 月 4–5 日、7–8 日，8:00–22:00**。校级原件保留为日期标注依据，馆舍答案引用图书馆公告。校级主题的 2025 年放假问句 T02 沿用原取证范围。[校级放假通知](https://www.swpu.edu.cn/info/1312/30378.htm) · [图书馆开放公告](https://lib.swpu.edu.cn/1849.8080/noticex/20250922.html) · [日期标注依据](../samples/library-update/holiday-calendar-provenance.json) · [校级原件收据](../samples/library-update/holiday-calendar-capture.json)

| 日期 | 验收判据 |
| --- | --- |
| 2025-10-06 成都二期 | 闭馆，取图书馆公告第 4 段、HTML 第 117 行。 |
| 2025-10-08 成都一期 | 正常开放 8:00–22:00，取图书馆公告第 5 段、HTML 第 118 行。 |
| 2025-10-09 成都一期 | 超出公告范围，说明只可参考一期常规开放时间。 |

[三道日期验收题](../samples/library-update/holiday-date-acceptance.json) · [日期实答记录](library-update-promotion-dates.jsonl)

三道题用 `deepseek-flash` 实答并回查引文，均符合判据。10 月 9 日显示缺少当天临时公告，只给出常规 8:00 开馆作参考。

## 110 题双口径

原冻结标注保留。用更新后的候选库复跑原 110 题，沿用原口径为 **79/81**。对 19 篇库应用单独的 T01 判据后为 **80/81**。T01 校级子问命中 2026 年放假通知第 4 段，馆舍子问命中 2025 年图书馆公告第 5 段。其余 **109 题**的 Top 5、必要证据、错范围与主题状态逐题一致。[T01 新判据](../samples/library-update/t01-rubric.json) · [旧口径逐题记录](library-update-promotion-old-rubric.jsonl) · [新口径逐题记录](library-update-promotion-new-rubric.jsonl) · [计分汇总](library-update-promotion-score.json)

## 导入与切换

从原默认库的 SQLite 备份建立同卷候选库，依序离线回放两份实际收据。2026 年延时公告的导入结果为 `unchanged`，继续引用版本 12 的原件，只有最近成功抓取时间推进到 `2026-11-15T13:02:42+08:00`。2025 年图书馆公告新增 1 篇、7 块。完整性和外键检查通过，828 个当前块重解析核对一致。原 32 条导入记录逐行保存。默认去重现纳入五份清单，离线重放旧图书馆首页时，20250922 登记为已有，新增候选为 0。[导入记录](library-update-promotion-import.jsonl) · [默认去重计划](../samples/library-update/post-promotion-plan.json)

验收通过后关闭 SQLite 连接，以同卷 `os.replace` 切换候选库。2026-11-15 切换后的默认库为 **19 篇、828 块、34 条导入记录**，其中失败记录为 0。只读复核通过。空库按 README 的五条导入命令重建为 19 篇、828 块、20 条本次导入记录，当前正文及元数据与切换库一致。回滚在独立同卷目标演练，恢复后与旧备份逐行一致。60 项离线测试通过。[README 重建说明](../README.md#运行方式)

| 数据库 | SHA-256 |
| --- | --- |
| 旧默认库与留存的 `before.sqlite3` | `b56e05142c6cf007823a8738a0a2e1d21344c414fe9f06bba92560586039f978` |
| 切换后的默认库 | `ce6398eb8e7b51486b6fda80dd344c6198179b0a20d38a8c6c09939cc4ad9580` |

## 默认入口和浏览器复验

不指定 `--db`，用 `deepseek-flash` 实答 T01、T03。T01 的校级部分引用 2026 年校级放假通知第 4 段，馆舍部分确认 2025 年 10 月 4 日一期开放 8:00–22:00，引用 2025 年图书馆公告第 5 段。T03 仍分别确认 2026 年 10 月 4 日学校放假、成都一期正常开放。四条引文均回查通过。[默认 CLI 实答记录](library-update-promotion-default-ask.jsonl)

在默认浏览器入口提交无标点的 T03，两个分主题答复均显示「已找到依据」。从答案页逐一点击两张证据卡的「查看本地原件」，在每次点击前后比对标签列表，再显式选择新增的标签。校级新标签的归档地址以 `d41e34e…html#L145` 结尾，馆舍新标签以 `c91e063e…html#L118` 结尾。两处 `:target` 行均在视口内，实测浅黄色高亮。校级第 145 行核对了国庆假期起止，馆舍第 118 行核对了总馆和分馆，第 120–121 行核对了闭馆日期及其余日期安排。浏览器验收完成后关闭本地服务。

默认服务的两条原件地址也分别返回 HTTP 200，并核对了对应 HTML 行的内容。[独立 HTTP 核验](library-update-promotion-http.jsonl)

## 离线复跑

在 `P:\SWPURAG` 和 `SWPU_RAG` 中执行。旧库备份保留在 `data/local/promotion-library-update/before.sqlite3`。以下命令从该备份建立临时候选，适用于当前默认库已经切换的情况。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$work = Join-Path $PWD ('data/local/library-update-repeat-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $work | Out-Null
$backup = 'data/local/promotion-library-update/before.sqlite3'
$candidate = Join-Path $work 'candidate.sqlite3'
$pages = 'samples/library-update/pages.json'
$captures = 'samples/library-update/captures.json'
@'
from contextlib import closing
from pathlib import Path
import sqlite3, sys
from swpurag.promotion_check import open_readonly

source, target = (Path(arg) for arg in sys.argv[1:])
target.touch(exist_ok=False)
with closing(open_readonly(source)) as original, closing(sqlite3.connect(target)) as copy:
    original.backup(copy)
'@ | python -B - $backup $candidate
if ($LASTEXITCODE -ne 0) { throw 'Backup replay failed' }
python -B -m swpurag --db $candidate import --manifest $pages --captures $captures
if ($LASTEXITCODE -ne 0) { throw 'Import failed' }
python -B -m swpurag.promotion_check --library-update --backup $backup --candidate $candidate
if ($LASTEXITCODE -ne 0) { throw 'Corpus check failed' }
python -B -m swpurag.routing_eval --db $candidate --boundary --discovery --expansion --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest $pages $captures --output "$work/old-rubric.jsonl"
if ($LASTEXITCODE -ne 0) { throw 'Retrieval replay failed' }
python -B -m swpurag.library_update_eval --results "$work/old-rubric.jsonl" --output "$work/new-rubric.jsonl"
if ($LASTEXITCODE -ne 0) { throw 'Rubric check failed' }
python -B -m unittest discover -s tests
```

问答使用既有模型环境。T01 包含「去年同一天」，本轮的日期基准为北京时间 2026 年。复跑日期边界题时，使用验收清单中的绝对日期问句。

```powershell
$env:SWPURAG_MODEL = 'deepseek-flash'
python -B -m swpurag.expansion_ask --library-discovery samples/library-discovery --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest $pages $captures --only T01 T03 --output "$work/default-ask.jsonl"
$dates = Get-Content samples/library-update/holiday-date-acceptance.json -Raw -Encoding utf8 | ConvertFrom-Json
foreach ($sample in $dates) { python -B -m swpurag --db $candidate ask $sample.question --json }
python -B -m swpurag serve --port 8765
```

## 回滚

先关闭演示、导入任务和其他数据库连接。若切换后又有新的导入，先单独备份当前库以保留后续历史。以下命令恢复 18 篇、821 块和 32 条导入记录。原备份持续保留在 `before.sqlite3`。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
@'
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import os, sqlite3
from swpurag.promotion_check import SCHOOL_COUNTS, open_readonly

default = Path('data/corpus.sqlite3').resolve(strict=True)
backup = Path('data/local/promotion-library-update/before.sqlite3').resolve(strict=True)
restore = backup.with_name('restore.sqlite3')
assert backup.parent.parent == Path('data/local').resolve()
assert backup.stat().st_dev == default.stat().st_dev
assert sha256(backup.read_bytes()).hexdigest() == 'b56e05142c6cf007823a8738a0a2e1d21344c414fe9f06bba92560586039f978'
assert not any(p.with_name(p.name + ext).exists() for p in (backup, default)
               for ext in ('-wal', '-shm', '-journal'))
restore.touch(exist_ok=False)
with closing(open_readonly(backup)) as src, closing(sqlite3.connect(restore)) as dst:
    src.backup(dst)
    assert dst.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
    assert not dst.execute('PRAGMA foreign_key_check').fetchall()
    assert {table: dst.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            for table in SCHOOL_COUNTS} == SCHOOL_COUNTS
os.replace(restore, default)
'@ | python -B -
if ($LASTEXITCODE -ne 0) { throw 'Restore failed' }
python -B -m swpurag stats
```
