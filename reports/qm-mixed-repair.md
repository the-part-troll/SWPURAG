# 混合问句事项拆分与取证修复

2026 年 11 月 18 日，以 `c4eaca9096fd7f570d51add29fa4fe9583fed16c` 为代码基线，使用当前 19 篇默认库、词法 `scoped`、共享 Top 5 和 `deepseek-flash`。先核对归档并冻结 MB01、MB02，再记录修复前检索和真实默认入口答复。新题按 LF 计算的 SHA-256 为 `0880a17d7dd83f4d71ea0495ccb0f2c350a7ac8933ea2aa5b890fd5e8a5d8ced`。相对日期按北京时间 2026 年 11 月 18 日解释。[新冻结题](../samples/qm-boundary-acceptance.json) · [原混合题与判据](../samples/qa-independent/mixed.json)

路由现在识别「还是国庆假期吗」和复试日期的明确请求，允许请求与招生事项被逗号分开。图书馆的「进得去吗」进入开放查询。「准备复试」的背景不产生额外招生子问。同日指代仍以能确定的日期作锚点，本子问已有的日期和年份优先保留。招生检索按章程原句识别初试日期、入场证件和复试安排，给各用途留证据名额；纯流程问题排除目录与网报材料，兼问资格、材料、科目或考试时刻时保留其他候选。复试只有后续查询渠道时，渠道本身须给正式引文，确切日期的缺口另行说明。

## 逐题对照

下表的段数指必要原文段落，包含本轮要求的复试查询指引。所有修复后问题都以原问句走 `ask`，拆分与取证由系统执行。

| 题号 | 修复前 | 修复后 | 实答及引文核对 |
| --- | --- | --- | --- |
| QM01 | 仅答学校上课，章程第 76 段未进 Top 5，`insufficient` | 两段找齐，`answered` | 9 月 20 日正常上课；2027 年招生的初试在 2026 年 12 月 19–20 日。各引对应通知和章程。 |
| QM02 | 未识别馆舍开放，只有校级证据，`insufficient` | 两段找齐，`answered` | 9 月 27 日仍是中秋假期；10 月 1 日二期闭馆。两个日期分别属于各自子问。 |
| QM04 | 整题只路由图书馆，缺校级假期和复试指引，`insufficient` | 四段找齐，`insufficient` | 10 月 7 日仍放假；二期按公告正常开放，常规表给出 8:00；章程第 86 段正式引用研究生院及相关学院查询渠道，明确确切复试日期未知。 |
| QM05 | 第 82 段未进 Top 5，招生部分漏答，`insufficient` | 第 82 段命中，`clarify` | 答清须携带下载打印的准考证及有效居民身份证，学生证不够；只追问一期或二期。 |
| QM03 | 两项均有据且回答正确 | 两项原文仍在 Top 5；首跑引文拒收，单独复跑 `answered` | 5110 不接收超三小时初试科目的考生，须选所报招生单位报考点；校外持证读者 3 本、30 天。考生与读者身份未串用。 |
| QM06 | 已拒绝个人座号，但馆舍缺口只说服务未覆盖 | `insufficient` | 拒绝推断个人考场座号，明确没有实时余座信息。模型附带给出的 5110 地址有原文依据，未作为个人考室或座号。 |
| MB01 | 仅图书馆路由，但不识别开放请求，`insufficient` | 仅图书馆路由，公告第 2 段命中，`answered` | 复试只是背景，答 2026 年 10 月 1 日二期闭馆，未产生招生子问或把招生年度移给馆舍。 |
| MB02 | 整题路由图书馆，日期混在一起，`clarify` | 招生、馆舍、校级三主题，四段找齐，`insufficient` | 换序后仍逐项答复：复试日期缺失并引用查询渠道；二期 8:00 开馆；学校仍在 2026 年国庆假期。 |
| H07 | 第 86 段在候选但未进 Top 5；答了目录复试专业课及日期缺口 | 第 86 段唯一命中，`insufficient` | 正式引用复试查询指引；未混入初试日期或 5110 地址，也未推断具体日期、楼栋。 |

主修四题 **4/4**、新增两题 **2/2** 均符合本轮判据。QM04 与 MB02 额外提及常规表的「法定节日闭馆，具体安排以公告为准」，同时明确所问日期按临时公告正常开放，这段附带说明较为冗余。

[修复前取证](qm-retrieval-before.jsonl) · [修复前默认实答](qm-ask-before.jsonl) · [最终取证与候选轨迹](qm-retrieval-final.jsonl) · [修复后默认实答与实际模型输入](qm-ask-after.jsonl)

## 模型失败与实际入模证据

QM03 修复后首跑实际取得模型响应，但模型为额外的发布范围说明引用了标题和适用对象元数据，摘录不在对应正文中，返回 `引用编号或摘录不在本次检索证据中`。原校验拒收招生部分，图书馆部分仍保留。对相同原问句、相同自动检索单独复跑一次后，两项结论均正确，两个引用可回查。该拒收记录保留于首跑文件。此次无网络调用失败。[QM03 单独复跑](qm-ask-qm03-retry.jsonl)

评测记录器调用与命令行相同的 `main()`，传入 `ask <原问句> --json`；它只旁录 `request_model` 的实际参数和原始响应。`model_inputs` 保存各自动子问、发送给模型的证据正文、元数据、提示词参数、子问列表及查询范围。模型请求函数会按 `subquestions` 追加项目既有的格式约束。记录器没有替换路由、候选、模型输出或答案校验。逐项对比确认入模证据来自该次检索，QM03 单独复跑的证据也与首次检索一致。

## 回归

原 110 题沿现行 19 篇库口径为 **80/81**，旧口径 **79/81**，无新增必要证据漏检，错范围命中 **0**。Top 5 仅 H07 变化，第 86 段从漏检恢复；其余 109 题的排名、必要证据及错范围评分一致。H08 继续沿用表头作为上下文的既有评分。T01 通过既有 19 篇库判据评分，评分工具允许本轮有意改善的证据排序，并检查每项原来已命中的必要证据仍能命中。

两组馆藏验收共 **8/8** 符合判据。二期 TP 三楼不外借、一期 TP 五楼 A505 所列中文馆藏可外借、手机续借、南充缺口，以及建筑科学/TU/TH 四楼不外借和科学类澄清均保留。修复后首跑、QM03 单独复跑和馆藏回归共 **35/35** 条正式引文通过归档与摘录回查，人工核对适用条件与结论相符。66 项离线测试通过。

[110 题现行口径逐题记录](qm-regression-110-final-scored.jsonl) · [计分汇总](qm-regression-110-final-scored.summary.json) · [110 题旧口径](qm-regression-110-final.jsonl) · [馆藏候选与取证](qm-collections-retrieval.jsonl) · [馆藏实答与实际模型输入](qm-collections-ask.jsonl)

默认数据库 SHA-256 仍为 `ce6398eb8e7b51486b6fda80dd344c6198179b0a20d38a8c6c09939cc4ad9580`，24 题首跑文件 SHA-256 仍为 `efc82835eeca74bfc29b134864bb146caf1dd52638b672faab3b37c5835ad8c6`。本轮结果单独保存。

## 复跑

使用 Anaconda `SWPU_RAG`，按已有方法加载 DeepSeek 凭据，选择一个新输出目录。修复前的同命令可在 `c4eaca9` 的独立代码副本加载本轮旁录模块和冻结题后复算；本轮修复前输出已在修改生产代码前保存。[凭据配置](admissions-evaluation.md)

```powershell
Set-Location 'P:\SWPURAG'
conda activate SWPU_RAG
$env:PYTHONIOENCODING = 'utf-8'
$env:SWPURAG_MODEL = 'deepseek-flash'
$work = 'reports/local/qm-replay'
New-Item -ItemType Directory -Path $work

python -B -m swpurag.mixed_eval retrieve --output "$work/retrieval.jsonl"
python -B -m swpurag.mixed_eval ask --output "$work/answers.jsonl"
python -B -m swpurag.mixed_eval ask --only QM03 --output "$work/qm03-repeat.jsonl"
python -B -m swpurag.mixed_eval retrieve --collections --output "$work/collections-retrieval.jsonl"
python -B -m swpurag.mixed_eval ask --collections --output "$work/collections-answers.jsonl"
python -B -m swpurag.routing_eval --boundary --discovery --expansion --library-discovery samples/library-discovery --library-holiday --school-calendar samples/school-calendar --school-calendar-boundary --extra-manifest samples/library-update/pages.json samples/library-update/captures.json --output "$work/regression.jsonl"
python -B -m swpurag.mixed_eval regression --results "$work/regression.jsonl" --output "$work/regression-scored.jsonl"
python -B -m unittest discover -s tests
```
