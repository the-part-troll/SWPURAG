# 校历资料验收与默认库切换

2026 年 11 月 28 日，以 `391c49f2fd5931a9b781d9ae8d7c03eb672d2333`、19 篇对照库及 21 篇候选库为基线。继续使用默认 `ask`、词法检索、共享 Top 5 和 `deepseek-flash`。原 9 题、两道首跑失败和原评分均保留。V01–V05 在修改代码前冻结，补验馆舍自带年份、日期换序、一日缺公告、平时开放及单日公告。[原冻结题](../samples/calendar-column/unseen.json) · [原首跑评分](calendar-column-unseen-scores.csv) · [本轮对照题](../samples/calendar-column/promotion-acceptance.json) · [冻结哈希](../samples/calendar-column/promotion-freeze.json)

## 两道修复题

- **U03 端午合问**。馆舍子问保留自己的 6 月 20 日，继承校级子问明确的 2026 年。候选库校级回复引用春季公告第 5 段，确认 6 月 19–21 日放假。成都分馆子问状态为 `insufficient`，说明无法确认 6 月 20 日是否开放和开闭馆钟点，常规表仅作参考。V01 将馆舍指定为 2025 年 10 月 6 日，两库均取 2025 年图书馆公告第 4 段确认闭馆，候选库仍以 2026 年春季公告回答校级端午子问。
- **U04 两日期择日**。两库均引用校级秋季公告第 4 段，确认 2026 年 10 月 2 日和 6 日均在国庆假期。图书馆公告第 2 段同时覆盖两天，2 日成都总馆闭馆，6 日正常开放，应选 6 日。同一正文段落只占一个证据名额，加上校级公告共用两条证据。V02 交换问句日期顺序后结论不变。V03 明确 10 月 2 日学校放假且总馆闭馆，10 月 10 日学校正常上课，但总馆无适用公告，不能确认当天开不开。

第一次修复复测，候选 U04 及两库 V04 遇到引文格式拒收。诊断复现了 V04 的具体原因：模型在同一条答复中引用单一证据段落的两处不同原句，旧校验按证据块数限制引用条数。现允许同一段的两处摘录，摘录格式、编号和逐字校验仍保留。U04 单独诊断通过，初次被拒条目的具体引文未保存。随后复跑 28 条，未再发生格式拒收或模型连接失败。[首次修复复测](calendar-column-promotion-ask.jsonl) · [引文诊断](calendar-column-promotion-diagnostic.jsonl) · [最终双库实答](calendar-column-promotion-ask-final.jsonl)

## 逐题结果

原 9 题首跑为对照 **4/9**、候选 **7/9**。本轮最终实答为 **5/9** 和 **9/9**，有必要证据标注的 7 题中，两库分别找齐 **4/7** 和 **7/7**。新对照为 **4/5** 和 **5/5**，V01 的对照库缺校级春季公告，仍正确保留有据的馆舍闭馆结论。最终两库正式引文分别回查通过 **25/25** 和 **34/34**。[逐题评分](calendar-column-promotion-scores.csv)

| 题号 | 19 篇对照 | 21 篇候选 |
| --- | --- | --- |
| U01 师生暑假 | 缺原文 | 通过，保留师生各自日期 |
| U02 春季放假与上课 | 缺原文 | 通过，4 月 6 日与 5 月 5 日放假、5 月 9 日正常上课 |
| U03 端午校馆合问 | 缺校级端午公告 | 通过，保留校级答复，馆舍标作 `insufficient` |
| U04 两日期择日 | 通过，选 10 月 6 日 | 通过，选 10 月 6 日 |
| U05 校外认证 | 通过，三种认证方式 | 同左 |
| U06 四小时初试与 5110 | 通过，5110 不接收，应选招生单位报考点 | 同左 |
| U07 非全日制 025200 科目 | 通过，数学三和统计学，PDF 第 3 页第 35 行回查第 32 行合并格 | 同左 |
| U08 个人课表 | `insufficient`，泛称缺校级覆盖，未说清个人缺口 | 通过，区分学校正常上课与个人课程、节次及教室 |
| U09 续借第二次 | 通过，先确认读者类别 | 同左 |
| V01 馆舍自带年份 | 缺校级端午资料，馆舍为 2025-10-06 闭馆 | 通过，两个年份各归其主题 |
| V02 日期反序 | 通过，10 月 6 日正常开放且 2 日闭馆 | 同左 |
| V03 只有一日有馆舍公告 | 通过，2 日闭馆，10 日需当日公告 | 同左 |
| V04 常规开门时间 | 通过，平时 8:00 开门，引用同馆常规表 | 同左 |
| V05 日期已命中公告 | 通过，10 月 2 日闭馆，引用节假日公告 | 同左 |

原 110 题在两库分别复跑，沿用现行 T01 判据，两库皆为 **80/81，已标注错范围命中 0**，各题 Top 5、必要证据分组、错范围和状态保持一致。H08 的表头仍仅作为附加上下文。最终代码另复跑核对同一结果，72 项离线测试通过。[19 篇库逐题回归](calendar-column-promotion-regression-19-scored.jsonl) · [21 篇库逐题回归](calendar-column-promotion-regression-21-scored.jsonl)

## 切换与离线重建

验收后先以 SQLite Backup API 保存 19 篇默认库，再在同卷复制验收候选。关闭 SQLite 连接并核验无 WAL、SHM 或 journal 后，以 `os.replace` 将副本替换默认路径。默认 `stats` 确认 **21 篇、833 块、38 条导入记录**，原 34 条及关联旧数据逐行核对一致，833 个块全部回查原件。CIM 进程检查在当前终端不可用；此前本轮验收进程已退出，演示端口未监听，文件切换通过 Windows 的文件占用限制和 SQLite 检查。[切换记录](calendar-column-promotion-switch.jsonl)

| 数据库 | SHA-256 |
| --- | --- |
| 切换前的默认库 | `ce6398eb8e7b51486b6fda80dd344c6198179b0a20d38a8c6c09939cc4ad9580` |
| SQLite 备份 `data/local/calendar-column-promotion/before.sqlite3` | `d57cfdca30aadd6947723c546a215b5d56c32138678e680ee5427c3eda45161b` |
| 切换后的默认库与留存的 21 篇候选 | `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19` |

从空库复跑六份清单，得到 **21 篇、833 块、22 条本次导入记录**，所有当前块及元数据与切换库一致。备份和数据库按 Git 忽略规则保留在本地。切换与回滚已在独立同卷目标演练，回滚结果为 19 篇、828 块、34 条记录。[离线重建步骤](../README.md#运行方式) · [隔离演练](calendar-column-promotion-drill.json)

## 默认入口实测与浏览器阻塞

切换后用不带数据库参数的默认 `ask` 实答 U03、U04，两题均通过。默认网页服务的 HTTP 问答入口实答结果与 CLI 的分主题状态和证据定位一致。U03 校级有据、馆舍 `insufficient`，按现有前端逻辑应显示「部分已回答」。U04 分别引用校级安排和图书馆公告。三个本地引文地址 HTTP 200，U03 春季公告和 U04 校级秋季公告命中 `#L145`，U04 图书馆公告命中 `#L118`，该公告的第 120–121 行核对了闭馆与正常开放条文。[默认 CLI](calendar-column-promotion-default-ask.jsonl) · [HTTP 问答](calendar-column-promotion-api.jsonl) · [HTTP 原件](calendar-column-promotion-http.jsonl)

浏览器工具列出的浏览器为空。尝试选择运行中的 Edge 时，Windows 工具因无法可靠确认当前网址而中止，停在打开本地页面之前。「部分已回答」的实际界面显示和三处引文点击均待浏览器核验，HTTP 核验结果单独保留。[浏览器核验记录](calendar-column-promotion-browser.json)

## 复跑命令

在项目目录使用已配置 DeepSeek 环境变量的 `SWPU_RAG`。所有复跑输出使用新文件名。19 篇与 21 篇快照文件须匹配冻结记录。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$baseline = 'data/local/calendar-column-19.sqlite3'
$candidate = 'data/local/calendar-column-21.sqlite3'
python -B -m samples.calendar-column.run_comparison --promotion --baseline $baseline --candidate $candidate `
  --output reports/calendar-column-promotion-ask-repeat.jsonl
foreach ($n in 19,21) {
  $db = "data/local/calendar-column-$n.sqlite3"
  $raw = "reports/calendar-column-promotion-regression-$n-repeat.jsonl"
  $archives = @('samples/library-update/pages.json','samples/library-update/captures.json')
  if ($n -eq 21) { $archives += @('--extra-manifest','samples/calendar-column/pages.json','samples/calendar-column/captures.json') }
  python -B -m swpurag.routing_eval --db $db --boundary --discovery --expansion `
    --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
    --school-calendar-boundary --extra-manifest @archives --output $raw
  if ($LASTEXITCODE -ne 0) { throw 'Retrieval replay failed' }
  python -B -m swpurag.mixed_eval regression --results $raw --reference reports/library-service-regression-110-scored.jsonl `
    --output "reports/calendar-column-promotion-regression-$n-scored-repeat.jsonl"
  if ($LASTEXITCODE -ne 0) { throw 'Frozen regression check failed' }
}
python -B -m unittest discover -s tests
```

以下切换命令适用于冻结的 19 篇旧默认库和一个未用过的工作目录。关闭演示及导入进程后执行。切换后的默认入口实答命令不向 `ask` 传入数据库参数。

```powershell
python -B -m samples.calendar-column.switch_corpus promote --work data/local/calendar-column-promotion --candidate $candidate
python -B -m swpurag stats
python -B -m samples.calendar-column.run_comparison --promotion --baseline $baseline --candidate $candidate `
  --corpus candidate --only U03 U04 --use-default --output reports/calendar-column-promotion-default-ask-repeat.jsonl
python -B -m swpurag serve --port 8765
```

在演示窗口按 `Ctrl+C` 停止服务。

## 回滚

关闭演示、导入等数据库连接。回滚脚本仅接受本次切换的 21 篇快照，若后来又有写入，应先另存后续库及导入历史。脚本从同卷工作目录的 `before.sqlite3` 建立恢复副本，检查完整性后替换当前库，继续保留原备份。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
python -B -m samples.calendar-column.switch_corpus rollback --work data/local/calendar-column-promotion
python -B -m swpurag stats
```
