# 校历问答边界验收与默认库切换

本轮使用 `SWPU_RAG`，复用校历试点候选库和已归档原件。原候选库保留在 `data/local/school-calendar-pilot/candidate.sqlite3`。切换工作库由 SQLite 备份 API 从该候选库复制，保留全部 32 条导入记录。原默认库的备份保留在 `data/local/promotion-school-calendar/before.sqlite3`。[离线入库清单](../samples/school-calendar/pages.json) · [归档收据](../samples/school-calendar/captures.json)

## 冻结题与评分口径

T01–T08 于首次检索和问答运行前冻结，按 LF 计算 SHA-256 为 `d4fcd239119d57c7758716a6c79820e3ed899dc0b4ee6f30b7aca084c1d55b72`。两边均用同一份 18 篇候选库、默认词法和共享 Top 5。基线代码为 `b0172a8`，因此本轮对照只涉及问句处理与取证逻辑。T01 的「去年」和 T05 的省略年份以北京时间当前年为基准，本轮运行年份为 2026。[冻结题与判据](../samples/school-calendar/boundary-acceptance.json) · [基线逐题检索](school-calendar-promotion-before.jsonl)

原 **102 题**的 Top 5 排名、必要证据、错范围及各主题可答性逐题一致。按原评分，78 道可评分题中 77 道找齐必要证据。H08 收费表头仍作为作答上下文。8 道校历原题另用 `deepseek-flash` 重新实答，状态均一致，13 条引文可回查。新增 **8/8** 题达到冻结判据，错范围候选和命中均为零，11 条引文可回查。56 项离线单元测试通过。[110 题逐题检索](school-calendar-promotion-after.jsonl) · [校历实答回归](school-calendar-promotion-regression-ask-final.jsonl) · [边界实答与引文](school-calendar-promotion-boundary-ask-final.jsonl)

| 题目 | 修复前 | 修复后及对应证据 |
| --- | --- | --- |
| T01 `去年同一天` | 把学校的 2026 年日期直接传给馆舍，误引 2026 年假期公告 | 校级按 2026-10-04，引用校级通知第 4 段。馆舍按 2025-10-04，说明缺少适用公告，只列一期常规表第 1 段。 |
| T02 `2025 和 2026 年国庆各放几天` | 只解析出 2026 年 | 2026 年放假 7 天，引用校级通知第 4 段。2025 年缺少适用校级通知。 |
| T03 无标点合问 | 只进入图书馆 | 两部分分别回答。学校仍在国庆假期，成都一期正常开放。分别引用校级通知第 4 段、图书馆公告第 2 段。 |
| T04 `学校放假时` | 馆舍单问，追问日期 | 保持馆舍单问。放假是开放查询的时间条件。 |
| T05 `我下午有课吗` | 取到校级通知，未标个人课表缺口 | 校级安排为当天正常上课，引用校级通知第 4 段。个人下午课表缺证据。 |
| T06 `2027 年国庆学校怎么放` | 进入招生路由 | 进入校级主题，说明缺少 2027 年国庆的校级通知。 |
| T07 `去年同一天` 缺唯一月日 | 图书馆追问日期 | 只澄清馆舍日期，仍回答 2026 年学校国庆假期区间并引用校级通知第 4 段。 |
| T08 两个明确年月日 | 取到两份适用证据 | 仍分别保留 2026-10-04 学校假期及 2025-11-10 馆舍时间。馆舍引用 2025 年延时公告第 2 段，开放截至 22:30。 |

首跑与复测都保留。首跑部分答复额外列出未被问到的调休上课日期。复测收紧校级作答范围，核对假期天数和调课日期各自适用的原句。T08 实测核对公告所述截止时刻，公告未单独规定最后入馆时间。[边界实答首跑](school-calendar-promotion-boundary-ask.jsonl) · [校历回归实答首跑](school-calendar-promotion-regression-ask.jsonl)

## 默认库切换与默认 CLI

候选验收和实际模型核验通过后，确认演示端口无监听、SQLite 无附属文件、路径均在同一卷，再用 `os.replace` 切换。默认库 `stats` 返回 18 篇、821 块、32 条导入记录和 0 条失败记录。重新以只读方式核验默认库，原 31 条导入记录及旧来源、文档、版本、正文块逐行一致，821 块均通过原件重解析。独立空库按四条命令重建，正文和元数据与候选库一致。回滚在独立同卷目标上演练，复原后的 17 篇、819 块、31 条记录与备份逐表一致。

| 数据库 | SHA-256 |
| --- | --- |
| 切换前默认库 | `92f9b0e53141c0732bcb3501bac6c088eeaade7ade9ab4827beaab34892e1847` |
| 保留的旧库备份 | `f9511ff4c105ffb1630532d72751a877317ea47e6672ff6daccb7b660576de84` |
| 本轮切换后的默认库 | `b56e05142c6cf007823a8738a0a2e1d21344c414fe9f06bba92560586039f978` |

默认 CLI 未指定 `--db`。实答 T01、T03、T05 的适用范围、回答状态及归档引文与候选库一致。[默认入口实答](school-calendar-promotion-default-ask.jsonl)

默认浏览器实测使用 Windows Edge，在 `http://127.0.0.1:8765/` 提交无标点合问 T03。校级与馆舍分区均显示「已找到依据」，分别确认 10 月 4 日学校仍在国庆假期、成都一期总馆正常开放。两张证据卡显示校级通知第 4 段（HTML 第 145 行）和图书馆公告第 2 段（第 118 行）。尝试点击校级原件链接时，浏览器控制因无法可靠确认当前网址而停止。通过默认服务直接请求两张证据卡的原件地址，均返回 HTTP 200，校级第 145 行及馆舍第 118、120、121 行核对通过。浏览器内点击打开原件仍待复核。实测服务已关闭。[两份原件的 HTTP 核验记录](school-calendar-promotion-archive-http.jsonl)

## 复跑命令

下列命令验证已保留的旧库备份和现有 18 篇候选库。在 `P:\SWPURAG` 激活 `SWPU_RAG`。每次复跑使用新的报告文件名。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$work = 'data/local/promotion-school-calendar'
$candidate = 'data/local/school-calendar-pilot/candidate.sqlite3'
$run = Get-Date -Format 'yyyyMMdd-HHmmss'
$beforeCode = Join-Path $work "before-code-$run"
git archive --format=zip --output="$work/before-$run.zip" b0172a8 swpurag
Expand-Archive -LiteralPath "$work/before-$run.zip" -DestinationPath $beforeCode
$suites = @('--boundary', '--discovery', '--expansion', '--library-discovery', 'samples/library-discovery',
            '--library-holiday', '--school-calendar', 'samples/school-calendar', '--school-calendar-boundary')
python -B -m swpurag.routing_eval --db $candidate @suites --baseline-source (Join-Path $beforeCode 'swpurag') --output "$work/before-$run.jsonl"
python -B -m swpurag.routing_eval --db $candidate @suites --output "$work/after-$run.jsonl"
python -B -m swpurag.promotion_check --school-calendar --backup "$work/before.sqlite3" --candidate $candidate --results "$work/after-$run.jsonl"
python -B -m unittest discover -s tests

# 沿用当前终端中配置的模型凭据。
$env:SWPURAG_MODEL = 'deepseek-flash'
python -B -m swpurag.expansion_ask --db $candidate --library-discovery samples/library-discovery --school-calendar samples/school-calendar --school-calendar-boundary --output "$work/ask-$run.jsonl"
python -B -m swpurag.expansion_ask --db $candidate --library-discovery samples/library-discovery --school-calendar samples/school-calendar --output "$work/regression-ask-$run.jsonl"
```

空库离线重建使用 README 的四条导入命令。重建时会产生本次的新导入记录。保留历史的切换流程使用旧默认库备份及既有候选库。[README 离线重建步骤](../README.md#运行方式)

通过代码和候选库验收后，从保留的候选重新创建 SQLite 工作副本，再做切换。以下代码使用上方已有的 `$work`、`$candidate`。通过文件哈希确认当前默认库还是本轮校验过的旧版本。原候选库仍可复跑。

```powershell
@'
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import os, sqlite3, sys
from swpurag.promotion_check import check_databases, open_readonly

default = Path('data/corpus.sqlite3').resolve(strict=True)
work, candidate = (Path(arg).resolve(strict=True) for arg in sys.argv[1:])
backup = work / 'before.sqlite3'
ready = work / 'candidate-to-replace.sqlite3'
assert work.parent == Path('data/local').resolve()
assert work.stat().st_dev == default.stat().st_dev == candidate.stat().st_dev
assert sha256(default.read_bytes()).hexdigest() == '92f9b0e53141c0732bcb3501bac6c088eeaade7ade9ab4827beaab34892e1847'
assert not any(p.with_name(p.name + ext).exists() for p in (default, backup, candidate)
               for ext in ('-wal', '-shm', '-journal'))
ready.touch(exist_ok=False)
with closing(open_readonly(candidate)) as src, closing(sqlite3.connect(ready)) as dst:
    src.backup(dst)
with closing(open_readonly(backup)) as before, closing(open_readonly(ready)) as after:
    check_databases(before, after, school_calendar=True)
os.replace(ready, default)
'@ | python -B - $work $candidate
if ($LASTEXITCODE -ne 0) { throw 'Switch failed' }
python -B -m swpurag stats
python -B -m swpurag.expansion_ask --library-discovery samples/library-discovery --school-calendar samples/school-calendar --school-calendar-boundary --only T01 T03 T05 --output "$work/default-ask-$run.jsonl"
python -B -m swpurag serve --port 8765
```

浏览器提交冻结的 T03，查看「校级放假与调休」和「图书馆服务」分区。两个证据卡的「查看本地原件」分别定位到学校通知第 145 行及图书馆公告第 118 行。验收后在服务终端按 `Ctrl+C`。

## 回滚命令

先关闭本地服务和其他数据库连接。如果切换后又做过导入，先另存一次当前库，保留后续历史。以下命令从保留的 SQLite 备份创建同卷副本并校验，再原子替换默认库。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
@'
from contextlib import closing
from hashlib import sha256
from pathlib import Path
import os, sqlite3
from swpurag.promotion_check import LIBRARY_COUNTS, open_readonly

default = Path('data/corpus.sqlite3').resolve(strict=True)
backup = Path('data/local/promotion-school-calendar/before.sqlite3').resolve(strict=True)
restore = backup.with_name('restore.sqlite3')
assert backup.parent.parent == Path('data/local').resolve()
assert backup.stat().st_dev == default.stat().st_dev
assert sha256(backup.read_bytes()).hexdigest() == 'f9511ff4c105ffb1630532d72751a877317ea47e6672ff6daccb7b660576de84'
assert not any(p.with_name(p.name + ext).exists() for p in (backup, default)
               for ext in ('-wal', '-shm', '-journal'))
restore.touch(exist_ok=False)
with closing(open_readonly(backup)) as src, closing(sqlite3.connect(restore)) as dst:
    src.backup(dst)
    assert dst.execute('PRAGMA integrity_check').fetchall() == [('ok',)]
    assert not dst.execute('PRAGMA foreign_key_check').fetchall()
    assert {table: dst.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            for table in LIBRARY_COUNTS} == LIBRARY_COUNTS
os.replace(restore, default)
'@ | python -B -
if ($LASTEXITCODE -ne 0) { throw 'Restore failed' }
python -B -m swpurag stats
```
