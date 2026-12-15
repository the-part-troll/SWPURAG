# 官方通讯录采集与清洗记录

2026-12-09 从官网目录归档了 1 个列表页和 53 个详情页。其中 53 个详情页写入数据库，提取 935 个正文块，包括 920 条联系条目和 15 个分组标题。原件中有 918 个电话和 3 个传真，843 个渠道按用户确定的规则补全区号。

- 确认某单位的原页面、表格行或采集结果，可查阅[采集清单和原表解析结果](../samples/official-contacts/)。
- 查阅号码原文、规范值和出处，可打开[结构化条目](../samples/official-contacts/contacts.json)。[字段说明](../收录范围/已收录/官方电话信箱-收录说明.md)
- 复现提取时用[导出程序](../samples/official-contacts/export_contacts.py)从数据库生成两份 JSON，用[原号覆盖检查](../samples/official-contacts/validate_extract.py)核对官网原文中的号码。
