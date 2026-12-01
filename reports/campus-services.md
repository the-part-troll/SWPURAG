# 教务与学生资助扩栏

2026 年 12 月 1 日至 2 日。基线 `59c4822`，开发分支 `codex/campus-services`。

## 本轮成果

已将本科教务和学生资助接入默认 `ask` 与本地网页。默认库由 21 篇、833 块、38 条导入记录增加到 **49 篇、1,820 块、66 条导入记录**。教务新增 14 篇、616 块，资助新增 14 篇、371 块。

教务覆盖课程成绩核查、选课、课程考核与缓考、辅修、微专业、第二课堂、学士学位、毕业论文、实验选课及证书补办。资助覆盖本科和研究生政策简介、奖助金额和资格、贷款、勤工助学、三助、社保卡、服兵役资助、基层就业学费奖补、专项困难资助等已收录资料。具体文件见 [新增来源清单](campus-services-sources.md)。

我依照接手规划选择了教务处学生服务及校级文件、学工部资助政策指南及部分专项通知作为两次扩栏。采集限定在这些公开入口的首页条目，原件保持字节级存档。共 42 个不同 URL 的成功 HTTP 采集，包含 4 个栏目或部门首页、38 个正文候选，复用采前已归档的请求。28 个正文进入知识库，另外 10 个因正文为空、过短或正文区域不匹配保留在问题清单。

## 复用与开发改动

两个部门使用相同的 `swpurag.collect`，分别读取 `academic-profile.json` 和 `aid-profile.json`。配置指定来源路径、标题范围、单位、主题及正文区域。采集复用既有 HTTPS 请求、哈希归档和 HTML 解析，导入复用现有版本、失败保留和 SQLite 数据结构。

旧入口会将未识别的教务问题默认送入硕士招生。本轮增加可配置的领域识别，并为两个领域共用词法排序、章节标题关联和公开办事作答规则。原文段落、HTML 行列及逐字引文继续由已有逻辑保存与校验。

接入中实际修改了共用问答路径。词法排序采用中文二元/三元词组、BM25 权重、标题中的项目名称匹配和相邻标题关联，基础词汇归一化支持“查重”等日常问法。相同代码服务两个部门，领域名称与识别词保存在 `swpurag/service_domains.json`。新增领域仍需结合实际问题核验识别范围，当前结果只覆盖已接入的两部门。

## 接入验收

17 道题在调用前保存问句和判据，包含两个新领域各 8 题及 1 道教务与图书馆合问。出题者参与实现，这组题用于开发验收。模型沿用 `deepseek-flash`，使用默认入口和共享 Top 5。

| 运行 | 严格通过 | 实际引文 |
| --- | ---: | ---: |
| 相同最终代码，21 篇旧库 | 2/17 | 2 |
| 新库首次实答 | 13/17 | 56 |
| 新库最终整组复验 | 16/17 | 44 |

旧库通过的两题都是个人结果无法确认的缺口题。新资料使成绩核查、证书效力、实验选课入口、每学期学分上限、缓考手续、辅修成绩要求、论文检测、勤工助学条件、贷款首续贷、三助资格、奖学金标准、社保卡激活及研究生助学金等题目获得对应依据。合问保留了成绩核查与图书馆常规时间的分别引用。

首轮失败包括论文检测次数漏取、个人改分结果的状态处理、三助回答额外泛化了某次灾害通知，以及圆梦基金题的信息不完整。首轮输出保留。最终复验的 44 条引文均通过原件重解析、逐字摘录及人工结论支持核验，无模型连接失败或引文拒收。

**剩余 SA07 未通过。** 最终答出了圆梦基金的对象，但金额段未进入 Top 5，按缺证据处理。金额原文已经归档，属于检索遗漏。本轮将这一失败留作后续共性改进样例。

[接入题与判据](../samples/campus-services/acceptance.json) · [冻结记录](../samples/campus-services/freeze.json) · [同代码旧库](campus-services-before-final-code.jsonl) · [新库首跑](campus-services-first.jsonl) · [最终实答](campus-services-final.jsonl) · [逐题评分与引文](campus-services-scores.jsonl) · [汇总](campus-services-summary.json)

## 回归、更新与重建

原 110 题与已知 24 题共 134 题的最终证据 ID 和名次逐题与扩栏前一致，原件核验全部通过。原 110 题仍为 80/81，已标注错范围为 0，沿用既有 H14 复审批注。已知 24 题检索保持 19/19，其既有 P01 辅助证据计分口径继续沿用。此次没有重答整套旧生成问答。[默认库 134 题检索对照](campus-services-default-regression-134.jsonl)

123 项离线测试通过。重复导入 28 篇均为 `unchanged`，文档、版本与正文块数量一致。两个部门分别在隔离库验证访问和提取失败时保留最近有效版本。新教务原件的合成更新另外验证了旧版保留及更新后访问失败仍使用新有效版。合成数据仅位于 `data/local/campus-services`。[重复导入](campus-services-lifecycle.json) · [更新验证](campus-services-update-probe.json)

八份现行清单从空库离线重建得到 49 篇、1,820 块、50 条本次导入记录。重建库和默认库的正文、内容哈希及定位逐项一致。默认库 66 条记录包含继承的历史尝试。SQLite 完整性与外键核验通过。[重建核验](campus-services-rebuild.json) · [切换记录](campus-services-promotion.json)

扩栏前 21 篇默认库保存在 `data/local/campus-services/before.sqlite3`。恢复时先关闭正在使用默认库的服务，通过 SQLite backup 生成待恢复文件，关闭连接后原子替换默认库。本轮 Windows 切换第一次因待替换文件的备份连接尚未关闭而失败，默认库当时未改变。关闭连接后重试成功。

## 网页实测与资料缺口

默认网页实测了成绩核查与本科国家奖学金，正确显示教务、资助主题及答案。分别从证据卡点击本地原件，在新标签核对教务第 364 行、资助第 340 行的原文。测试标签和服务已关闭。[浏览器记录](campus-services-browser.json)

8 篇已入库资料的正文包含图片，部分申请步骤仍只存在于图片中。图片网址与原件已登记，当前作答只能使用提取到的文字。空页、过短页、未提取的附件与未覆盖分页均属于后续补充范围。发布日未能从正文或元信息确认的字段保持为空。已收录制度和年度通知的现行有效性仍须按原文及更新公告核对。[图片缺口](../samples/campus-services/image-gaps.json) · [教务排除项](../samples/campus-services/academic/issues.json) · [资助排除项](../samples/campus-services/aid/issues.json)

## 运行与继续采集

在 `SWPU_RAG` 环境配置既有模型密钥后使用默认入口。

```powershell
Set-Location 'P:\SWPURAG'
python -B -m swpurag serve --port 8765
python -B -m swpurag ask "本科课程成绩如何申请核查？"
python -B -m swpurag ask "研究生三助岗位指什么，哪些人可以申请？"
```

采集程序可用同一 profile 生成下一批独立记录。选一个新的输出目录，便于比较资料变化。

```powershell
python -B -m swpurag.collect --profile samples/campus-services/academic-profile.json --output data/local/academic-next
python -B -m swpurag.collect --profile samples/campus-services/aid-profile.json --output data/local/aid-next
```

只重放现有原件时使用 `--offline`。命令行 `import` 接受输出目录的 `pages.json` 和 `captures.json`，可以先导入独立候选库再比较新增和更新。原件重放与默认库完整重建步骤见 [README](../README.md)。验收复跑使用新的输出名。

```powershell
python -B samples/campus-services/run_acceptance.py ask --db data/corpus.sqlite3 --output reports/local/campus-services-repeat.jsonl
python -B samples/campus-services/run_acceptance.py regression --db data/corpus.sqlite3 --output reports/local/campus-services-regression-repeat.jsonl
python -B -m unittest discover -s tests
```

## 到达的决策节点

已完成两部门实质接入及共同流程的首轮验证。下一项需要用户确定最终内容范围及论文主张。我的建议是以本科教务、学生资助、硕士招生、图书馆、校级日历五类公开学生事项为交付范围，继续补齐这些事项的资料和维护能力。实验主线可以比较通用检索与加入适用范围判定的问答质量，最终是否采纳由用户拍板。
