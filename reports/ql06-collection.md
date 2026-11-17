# QL06 馆藏位置和外借限制修复

2026 年 11 月 17 日使用 `SWPU_RAG`、当前 19 篇默认库、默认词法 `scoped`、共享 Top 5 和 `deepseek-flash`。在检索和实答前核对官网归档并冻结 4 道对照题。冻结文件按 LF 计算的 SHA-256 为 `8444c9fe7fb1abace3ce7bef2077379c11487e422c3eb3c1eb8e8d4efc7d00df`。[冻结题与必要证据](../samples/ql06-acceptance.json)

馆藏位置与外借条件从同一馆舍、同一文档版本的区域原文取证。楼层与分类分段时，两段一同参与该区域排序并占用各自的 Top 5 名额。专项作答提示要求保留楼层、外借限制和完整分类行的原文上下文。现有逐字比对及长度校验继续执行。离线复现时，单引「3楼」或「TP」被拒收，完整楼层限制段和「TP 计算机技术」通过。历史日志只保留长度错误，无法确定当时触发校验的摘录。

| 冻结题 | 修复前 → 修复后 Top 5 | 默认 `ask` 实答与核验 |
| --- | --- | --- |
| QL06 二期 TP | 读者指南第 18 段 → 文献分布第 29、28 段，分别排第 1、2 | `answered`。成都分馆 TP（计算机技术）类在三楼，该区所列馆藏不外借。两段均进入模型证据，答复引用完整分类行及楼层与限制段，分别回查原件第 230、228 行起。 |
| C01 一期 TP | 无 → 文献分布第 17 段 | `answered`。成都总馆五楼 A505，所列 TP 类中文图书可外借。引用段落包含位置、分类和外借范围，可回查原件第 170 行起。 |
| C02 手机续借 | 无 → 读者指南第 18 段 | `answered`。「再续一下」进入续借操作取证。回答可用移动图书馆或我的图书馆，引用可回查原件第 129 行起。 |
| C03 南充 TP | 无 → 无 | `insufficient`。明确归档缺南充馆藏分布及区域外借规则，楼层和能否外借均无法核实。 |

4/4 符合冻结判据。3 道可答题实际调用模型，南充题由范围检查说明缺口。逐次计数 6 条正式引文均通过摘录、原件哈希和段落回查，人工复核确认引文支持对应结论。[修复前检索](ql06-retrieval-before.jsonl) · [修复后检索与候选轨迹](ql06-retrieval-after.jsonl) · [实际答复与引文核验](ql06-ask.jsonl)

原 110 题与上轮结果逐题比较，Top 5、必要证据、适用范围评分和主题状态一致，错范围命中为 0。旧标注仍为 **79/81**，现行 19 篇库判据仍为 **80/81**。H08 沿用既有表头计分口径。默认库和 24 题首跑基线的 SHA-256 与上轮一致，62 项离线测试全部通过。[旧标注回归](ql06-regression-110.jsonl) · [现行判据回归](ql06-regression-110-scored.jsonl) · [24 题首跑基线](qa-independent-first.jsonl)

## 复跑命令

在 PowerShell 使用当前默认库，按已有方式加载 DeepSeek 凭据。以下实答会保留原问句、原始 `ask` JSON、耗时和引文回查结果。再次复跑时使用新的输出目录。[凭据配置](admissions-evaluation.md)

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$work = 'reports/local/ql06-replay'
New-Item -ItemType Directory -Path $work

@'
import json, sys
from pathlib import Path
from swpurag.qa_eval import first_response, qa_archive, read_json

archive = qa_archive()
with Path(sys.argv[1]).open('x', encoding='utf-8') as output:
    for case in read_json(Path('samples/ql06-acceptance.json')):
        result = first_response(case['question'], archive)
        output.write(json.dumps(dict(id=case['id'], question=case['question'], **result), ensure_ascii=False) + '\n')
'@ | python -B - "$work/answers.jsonl"

python -B -m swpurag.routing_eval --boundary --discovery --expansion --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json --output "$work/regression.jsonl"
python -B -m swpurag.library_update_eval --results "$work/regression.jsonl" --output "$work/regression-scored.jsonl"
python -B -m unittest discover -s tests
```
