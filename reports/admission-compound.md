# 招生合问取证与实答回归

2026 年 11 月 29 日，以 `441e349a1fdbb91589b2e1423146289f91bc023b` 为修复前代码。两侧使用同一份 **21 篇、833 块**默认库，SHA-256 为 `574a66bd74f29a3466604f010015370a39a016a545449382beb9768d27dccf19`，继续使用默认 `ask`、词法检索、共享 Top 5 和 `deepseek-flash`。先封存 J01–J11，再记录基线实答。上一轮及更早的冻结题、首跑结果和评分保留。[冻结题与判据](../samples/admission-compound/acceptance.json) · [冻结记录](../samples/admission-compound/freeze.json) · [上一轮验收](answer-gaps.md)

## 修复与结果

同库离线复算 `93e19bc` 的招生范围检索，J01–J02 同时召回 5110 缺考退费和章程下载条款，J03–J05 同时召回全日制目录专业行和章程下载条款。`441e349` 的考试分支提前返回，J01–J05 的默认 `ask` 都只剩章程第 82 段。J06 也取到该段，但输出来的是下载打印规则，漏了入场证件。J10–J11 属于原有的合问缺口，命中法学科目而漏掉法律（法学）资格第 31 段，J11 还召回了不适用的非法学第 32 段。[93e19bc 离线逐题取证](admission-compound-93e19bc-retrieval.jsonl) · [441e349 实答与取证](admission-compound-before.jsonl)

修复后，考试流程、考点退费、目录科目、法硕资格分别限范围，再轮取合并和去重。同一原文只占一个名额，每项作答只使用实际进共享 Top 5 且属于该事项的证据。相同两项换序时保留问句顺序。具体开放时点缺证据时，准考证仍可给出约十天的规则，有据的科目子问完整保留。入场问法按证件识别，单独的 5110 退费和单独的专业科目仍沿用既有范围。

J11 在第一次修复实答中已检索到两项证据，模型科目引文被拒，法学资格答复仍保留。日志保存了拒收原因，未保存被拒摘录。最终对明确第几门且范围只命中一行的合问，直接从目录的考试科目单元格截取对应原文，继续校验引文编号和逐字内容。退费和法硕资格等事项仍使用现有模型及引文校验。最终 25 条实答无调用失败或引文拒收。四份正式运行记录分开保存。[第一次修复实答](admission-compound-after.jsonl) · [最终实答与取证](admission-compound-final.jsonl)

| 题号 | 修复前 | 最终答案与原文 |
| --- | --- | --- |
| J01 下载＋缺考退费 | 只答下载。 | 章程第 82 段给出下载打印规则，5110 第 44 段支持网上确认后缺考不退费。 |
| J02 退费＋下载 | 倒序同样漏退费。 | 先答 5110 缺考不退，再答考前约十天从研招网下载。 |
| J03 科目＋下载 | 目录行漏检。 | 全日制目录第 6 页第 22 行支持 **408 计算机学科专业基础**，章程第 82 段支持考前约十天下载。 |
| J04 下载＋科目 | 倒序也只答准考证。 | 同两处证据，先答下载，再答 408。 |
| J05 科目＋精确时刻 | 只保留准考证相关答复。 | 答 408 及考前约十天下载。单独标出 **2026 年 12 月 9 日 8:00** 是否开放无法确认。 |
| J06 入场证件单问 | 章程命中，输出误作下载打印。 | 引第 82 段入场原句，携带打印的准考证及有效居民身份证。 |
| J07 下载单问 | 通过。 | 仍引章程第 82 段下载打印条款。 |
| J08 缺考退费单问 | 通过。 | 仍按 5110 第 44 段说明确认后缺考不退费。 |
| J09 目录科目单问 | 通过。 | 仍从全日制目录第 6 页第 22 行引用 408。 |
| J10 法学资格＋科目 | 科目有据，资格漏答。 | 章程第 31 段支持报名前所学专业、第二学士学位例外及仍须符合第十条。全日制目录第 10 页第 15 行支持 **497 法律硕士综合（法学）**。 |
| J11 科目＋法学资格 | 科目有据，资格召回另一类。 | 先答 497，再答法律（法学）资格，分别引用目录该行和章程第 31 段。 |

新冻结题从 **3/11** 提升到 **11/11**，上一轮 14 道实答全部通过，原命中证据位置和状态一致。最终 **50/50 条**正式引文经存档哈希、原段或页行、逐字检查，另人工核对引文支持的结论与适用范围。原 110 道检索题计分仍为 **80/81**，已标注错范围命中 **0**，Top 5、附加上下文和必要证据逐题一致。**81 项离线测试通过**。[25 道逐题前后评分](admission-compound-scores.csv) · [110 道逐题回归](admission-compound-regression-110-scored.jsonl) · [回归汇总](admission-compound-regression-110-scored.summary.json)

## 复跑命令

默认模型凭据沿用服务端设置。`before` 校验生产源码与 `441e349` 一致，可以在独立基线工作树运行该步骤，并复制本轮 `samples/admission-compound/`、本轮 `samples/answer-gaps/run_evaluation.py` 和哈希一致的 `data/corpus.sqlite3`。`after` 在本次修复代码上执行，`--previous` 加入上一轮 14 题。输出均用新文件名。T01 沿用现行判据和北京时间 2026 年的「去年」解释。

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
python -B -m samples.admission-compound.run_evaluation before --output reports/admission-compound-before-repeat.jsonl
```

```powershell
Set-Location 'P:\SWPURAG'
python -B -m samples.admission-compound.run_evaluation after --previous --output reports/admission-compound-after-repeat.jsonl
python -B -m swpurag.routing_eval --db data/corpus.sqlite3 --boundary --discovery --expansion `
  --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar `
  --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json `
  --extra-manifest samples/calendar-column/pages.json samples/calendar-column/captures.json `
  --output reports/admission-compound-regression-110-repeat.jsonl
python -B -m swpurag.mixed_eval regression --results reports/admission-compound-regression-110-repeat.jsonl `
  --reference reports/answer-gaps-regression-110-final-scored.jsonl `
  --output reports/admission-compound-regression-110-scored-repeat.jsonl
python -B -m unittest discover -s tests
Get-FileHash -Algorithm SHA256 data/corpus.sqlite3
```
