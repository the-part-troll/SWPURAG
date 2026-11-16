# 图书馆资料更新试验

本报告记录首次试验。日期依据已在后续验收中补齐，最新覆盖和默认库状态见 [图书馆资料更新验收与切换](library-update-promotion.md)。使用当前五份默认清单时，20250922 已登记为入库正文。重现首次试验的采集计划时，可显式传入当时的四份 `--existing` 清单。

2026-11-15 在 `SWPU_RAG` 中执行。默认库为 18 篇、821 块、32 条导入记录，文件 SHA-256 前后均为 `b56e05142c6cf007823a8738a0a2e1d21344c414fe9f06bba92560586039f978`。更新写入同卷候选库 `data/local/library-update/candidate.sqlite3`，快照为同目录的 `before.sqlite3`。候选库有 **19 篇、828 块、34 条导入记录**，供复审。两次实际导入各增加一条记录，原 32 条逐行保留。SQLite 完整性和外键检查通过，828 块逐块与归档重解析结果一致。58 项离线单元测试通过。 [入库清单](../samples/library-update/pages.json) · [实际导入记录](library-update-import.jsonl)

## 采前去重和官网实跑

`discover plan` 默认读取基础、四川网报、图书馆发现、校级放假四份现行清单，按 `url` 和 `source_page` 登记已入库正文及附件发布页。`--review` 可显式选择一条已入库正文，`--new` 可从图书馆已归档首页选择一条未入库正文并记录理由。采集执行前再次校验栏目、首页、当前清单和数量上限。更新试验的候选清单独立保留，用于本次复审。

| 历史首页 | 只读基础清单时待新增 | 读取四份现行清单时待新增 | 逐条计划 |
| --- | --- | --- | --- |
| 招生通知 | 2 条，8760、8710 | 0 条 | [旧口径](../samples/library-update/baselines/admissions-legacy.json) · [现行口径](../samples/library-update/baselines/admissions-current.json) |
| 图书馆通知 | 2 条，20260915、20251020 | 0 条 | [旧口径](../samples/library-update/baselines/library-legacy.json) · [现行口径](../samples/library-update/baselines/library-current.json) |

图书馆首页只访问一次，归档哈希与旧首页相同。计划落盘后依次访问一条复核正文和一条新增正文，各请求一次，均以原址返回 HTTP 200。首页的 28 条可解析候选均在计划内。挑选 20250922 是因为标题对应 2025 年国庆、中秋两馆开放，可核验 T01 此前缺少的历史日期。 [栏目首页](https://lib.swpu.edu.cn/1849.8080/noticex/index.html) · [首页收据](../samples/library-update/listing.json) · [带理由的计划](../samples/library-update/plan.json) · [正文收据](../samples/library-update/captures.json)

| 北京时间 | 正文 | 归档与入库结果 |
| --- | --- | --- |
| 13:02:42 | [20261019 · 2026 年延时](https://lib.swpu.edu.cn/1849.8080/noticex/20261019.html) | SHA-256 `3b8bd6329b4fab91e9ca6f3c0c8f7f87f67ebc7be12e6eb137f8489e77136eb9`，原件逐字节一致，复用版本 12 并更新最近成功抓取时间。 |
| 13:02:43 | [20250922 · 2025 年国庆、中秋开放](https://lib.swpu.edu.cn/1849.8080/noticex/20250922.html) | SHA-256 `55815352f61c5d4fe9308afa9085dd3c78f2d4fcf6601b3c16b8e0d73c77a6a8`，新增版本 19，归档 7 个正文块，第 3–5 段用于开放安排。 |

2025 年公告明确总馆和分馆在 10 月 1–3 日、10 月 6 日闭馆。公告还为假期内其余日期写明 8:00–22:00。以原文明确的两段闭馆为界，登记中间的 10 月 4–5 日正常开放。当前归档缺少该公告所引用的学校 2025 年假期起止通知，10 月 7 日以后的日期未扩入本公告的适用标注。 [2025 年公告原件](../data/raw/55815352f61c5d4fe9308afa9085dd3c78f2d4fcf6601b3c16b8e0d73c77a6a8.html)

## 同 URL 验收与 110 题回归

在独立临时库复用 20261019 原件。仅增加 HTML 包装注释时，原件哈希改变，正文哈希不变，复用版本 12。合成正文变更形成新版本，旧版本、原件和段落完整保留。随后模拟 HTTP 403 和 HTTP 200 缺正文容器，均保留最近有效版本及其成功时间。重放较早原件后仍使用更新的有效版本。合成数据仅用于临时库。 [生命周期逐案记录](library-update-lifecycle.jsonl)

原 110 题使用同一套冻结题和词法 Top 5。**109 题**的 Top 5、必要证据、错范围及检索可答性一致；**T01 是唯一有排名与证据组变化的题**。旧题标注要求用一期常规表作回退，候选库直接命中新归档 2025 年公告第 5 段。旧口径的可评分题覆盖为 **79/81**，此前为 **80/81**。旧标注保留，T01 按实际更新后的证据单独验收。所有题的错范围命中与候选统计均一致，H08 原表头计分保持不变。 [110 题逐题结果](library-update-retrieval.jsonl) · [旧基线](school-calendar-promotion-after.jsonl)

`deepseek-flash` 实答 T01、T03 及三道日期单问，7 条引文均可回查。 [合问实答](library-update-ask.jsonl) · [日期单问实答](library-update-affected-dates.jsonl)

| 验证题 | 实答结论 | 归档出处 |
| --- | --- | --- |
| T01 跨年合问 | 2026-10-04 学校仍在放假，2025-10-04 成都一期正常开放 8:00–22:00 | 校级通知第 4 段、2025 馆舍公告第 5 段 |
| T03 同年合问 | 2026-10-04 学校仍在放假，成都一期正常开放 | 校级通知第 4 段、2026 馆舍公告第 2 段 |
| U01 2025-10-04 一期 | 正常开放 8:00–22:00 | 2025 馆舍公告第 5 段，HTML 118 行 |
| U02 2025-10-06 二期 | 中秋闭馆一天 | 2025 馆舍公告第 4 段，HTML 117 行 |
| U03 2025-10-02 一期 | 国庆闭馆 | 2025 馆舍公告第 3 段，HTML 116 行 |

## T03 浏览器和归档验证

| 验证途径 | 实际结果 |
| --- | --- |
| 默认库 Edge 界面 | 重新提交 T03，两个主题分别显示「已找到依据」。点击正文引文 `[1]` 成功跳到校级证据卡 `#evidence-1`，两张卡分别显示 HTML 第 145 行第 7492 列和第 118 行第 1 列。 |
| 点击本地原件 | 点击校级卡的「查看本地原件」时，浏览器控制因无法可靠确认当前 URL 而停止。无法确认这次操作打开了校级原件；图书馆卡的本地原件点击未执行。 |
| 默认服务 HTTP | 用两张卡对应的本地地址分别请求，均返回 200。校级对应 `#L145`；馆舍对应 `#L118`，核到第 118、120、121 行。归档哈希与引用一致。 [HTTP 验证记录](library-update-t03-http.jsonl) |

验收后关闭本地服务。浏览器内实际打开两个原件标签仍待复核。

## 离线复跑命令

以下命令使用新的本地输出路径复跑旧首页、候选导入和评测，全程复用归档。真实模型实答需当前终端已有模型凭据。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$run = Join-Path $PWD ('data/local/library-update-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
New-Item -ItemType Directory -Path $run | Out-Null
foreach ($test in @(@('admissions','samples/discovery/listing.json'), @('library','samples/library-discovery/listing.json'))) {
    foreach ($mode in @('legacy', 'current')) {
        $records = Join-Path $run ($test[0] + '-' + $mode)
        New-Item -ItemType Directory -Path $records | Out-Null
        Copy-Item -LiteralPath $test[1] -Destination (Join-Path $records 'listing.json')
        $existing = if ($mode -eq 'legacy') { @('--existing', 'samples/pages.json') } else { @() }
        python -B -m swpurag.discover plan --column $test[0] --records $records @existing
        if ($LASTEXITCODE -ne 0) { throw 'Plan replay failed' }
    }
}

$candidate = Join-Path $run 'candidate.sqlite3'
@'
from contextlib import closing
from pathlib import Path
import sqlite3, sys
from swpurag.promotion_check import open_readonly

source = Path('data/corpus.sqlite3').resolve(strict=True)
target = Path(sys.argv[1])
target.touch(exist_ok=False)
with closing(open_readonly(source)) as original, closing(sqlite3.connect(target)) as copy:
    original.backup(copy)
    assert [copy.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
            for table in ('documents', 'chunks', 'attempts')] == [18, 821, 32]
'@ | python -B - $candidate
if ($LASTEXITCODE -ne 0) { throw 'Snapshot failed' }
$pages = 'samples/library-update/pages.json'
$captures = 'samples/library-update/captures.json'
python -B -m swpurag --db $candidate import --manifest $pages --captures $captures
python -B -m swpurag.update_probe --snapshot data/corpus.sqlite3 --output "$run/lifecycle.jsonl"
python -B -m swpurag.routing_eval --db $candidate --boundary --discovery --expansion --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest $pages $captures --output "$run/retrieval.jsonl"
python -B -m unittest discover -s tests

$env:SWPURAG_MODEL = 'deepseek-flash'
python -B -m swpurag.expansion_ask --db $candidate --library-discovery samples/library-discovery --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest $pages $captures --only T01 T03 --output "$run/ask.jsonl"
python -B -m swpurag --db $candidate ask '2025 年 10 月 4 日成都一期图书馆开门吗，从几点到几点？' --json
python -B -m swpurag --db $candidate ask '2025 年 10 月 6 日成都二期图书馆开放吗？' --json
python -B -m swpurag --db $candidate ask '2025 年 10 月 2 日成都一期图书馆开门吗？' --json
```

## 本次联网采集命令

以下命令用于说明实际请求顺序。执行新一轮时选新目录，先离线筛选已归档首页，再查看保存的计划并调用 `fetch`。没有合适的新公告时省略 `--new` 与 `--new-reason`。使用本轮候选库作快照时，可重复传入 `--existing` 并列出原四份清单及本轮已验收入库清单，计划和执行使用同一组清单。

```powershell
$records = 'samples/library-update'
python -B -m swpurag.discover listing --column library --records $records
python -B -m swpurag.discover plan --column library --records $records --review 'https://lib.swpu.edu.cn/1849.8080/noticex/20261019.html' --new 'https://lib.swpu.edu.cn/1849.8080/noticex/20250922.html' --new-reason '标题是2025年国庆节、中秋节馆舍开放安排，尚未入库，可核验是否覆盖成都一期和二期及2025年10月4日；入库前另核对馆舍与具体时段。'
Get-Content (Join-Path $records 'plan.json')
python -B -m swpurag.discover fetch --column library --records $records
```
