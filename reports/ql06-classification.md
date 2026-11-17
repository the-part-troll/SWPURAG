# 成都分馆双列馆藏分类修复

2026 年 11 月 17 日，以原 QL06 修复 `18010226fcd530f0a4ea10f0a73219c2c13387dc` 为修复前基线。使用 19 篇默认库、默认词法、共享 Top 5、`deepseek-flash`。四道新题在检索和实答前冻结，判据文件按 LF 计算的 SHA-256 为 `f4f16171076d1a1b0f7c87a8d69901da5b95b752f24fb074025290b6990533de`。[冻结题](../samples/ql06-classification-acceptance.json)

二期文献分布第 31 段的每行由两个独立 HTML `span` 排成双列。原检索按压平后的文本行识别分类，右列的 TU、TH 无法独立匹配；相反，一楼 G 类条款中的「科学」被当作「建筑科学」的匹配。修复后，检索按当前馆舍与已入库版本读取经 SHA-256 验证的归档，利用原件的列边界识别分类，再关联同馆同版本的楼层和外借条款。明确类号优先匹配；共享词不能确定具体分类时追问。模型收到独立分类项，引用仍指向现有完整原段和定位。[修复前候选与证据](ql06-classification-before.jsonl) · [修复后候选与证据](ql06-classification-after.jsonl)

| 题号 | 修复前 Top 5 | 修复后 Top 5 | 默认 `ask` 复核 |
| --- | --- | --- | --- |
| CL01 建筑科学 | 一楼第 24、25 段 | 四楼第 31、30 段 | 答 TU 建筑科学在四楼，该区域所列图书不外借。 |
| CL02 TU | 无 | 四楼第 30、31 段 | 答 TU 建筑科学在四楼，该区域所列图书不外借。 |
| CL03 TH | 无 | 四楼第 31、30 段 | 答 TH 机械、仪表工业在四楼，该区域所列图书不外借。 |
| CL04 科学类 | 一楼第 24、25 段 | 无 | 追问具体类别或索书号，未推定楼层或外借规则。 |

修复前以原问实答，模型只收到一楼 A 至 G 类原文，返回证据不足。修复过程中，CL01 和 CL03 各出现一次摘录长度拒收。对照实测抓到 TH 的楼层引用只有「4楼」。现在对馆藏证据中的短摘录，只在同一编号的已核对原文中确实出现时补入楼层条款或完整分类项，然后执行原有引文校验。离线测试确认错误楼层摘录仍被拒收。[修复前实答](ql06-classification-ask-before.jsonl) · [首次修复实答](ql06-classification-ask.jsonl) · [摘录收窄后的迭代记录](ql06-classification-ask-final.jsonl) · [TH 原始模型摘录](ql06-classification-th-citation-diagnostic.jsonl)

最终新题 **4/4**、原 QL06 四题 **4/4**，共 14 条正式引文均通过逐字、原件哈希与定位核对，并支持相应结论。四楼与不外借在第 30 段、归档第 239–240 行；分类证据是第 31 段、归档第 241 行起，其中 TU 是第 248 行右列，TH 是第 243 行右列。旧题继续答对二期 TP 三楼不外借、一期 TP 五楼 A505 的所列中文馆藏可外借、手机续借及南充资料缺口。[新题最终实答](ql06-classification-ask-verified.jsonl) · [原四题最终实答](ql06-classification-ql06-regression-ask-verified.jsonl)

原 110 题逐题比较，Top 5、必要证据、错范围评分和主题状态一致。现行口径 **80/81**，旧口径 **79/81**，错范围命中 **0**。64 项离线测试全部通过。19 篇默认库和 24 题首跑基线的 SHA-256 与修复前一致。[现行口径逐题记录](ql06-classification-regression-110-scored.jsonl) · [旧口径逐题记录](ql06-classification-regression-110.jsonl)

## 复跑

在 PowerShell 使用 `SWPU_RAG` 环境，按已有方式载入 DeepSeek 凭据。修复前对照在 `1801022` 运行第一条 `ask`，修复后用当前代码运行整组。另选一个新的输出目录以保留既有结果。[凭据配置](admissions-evaluation.md)

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
python -B -m swpurag ask '成都二期图书馆想看建筑科学类的书，在哪层，能借走吗？' --json

$work = 'reports/local/ql06-classification-replay'
New-Item -ItemType Directory -Path $work
@'
import json, sys
from pathlib import Path
from swpurag.qa_eval import first_response, qa_archive, read_json

archive = qa_archive()
with Path(sys.argv[1]).open('x', encoding='utf-8') as output:
    for suite in ('samples/ql06-classification-acceptance.json', 'samples/ql06-acceptance.json'):
        for case in read_json(Path(suite)):
            row = first_response(case['question'], archive)
            output.write(json.dumps(dict(id=case['id'], question=case['question'], **row), ensure_ascii=False) + '\n')
'@ | python -B - "$work/answers.jsonl"

python -B -m swpurag.routing_eval --boundary --discovery --expansion --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json --output "$work/regression.jsonl"
python -B -m swpurag.library_update_eval --results "$work/regression.jsonl" --output "$work/regression-scored.jsonl"
python -B -m unittest discover -s tests
```
