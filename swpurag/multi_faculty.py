"""Identify explicit headings and inline fields in heterogeneous public biographies."""
import re

PATTERNS={
 'research':r'研究方向|研究领域|研究兴趣|研究内容|research (?:area|interest|field)|research interests',
 'basic':r'邮箱|邮件|电子信箱|联系方式|电话|办公室|职称|教授|讲师|研究员|导师|基本信息|个人简介|个人介绍|简介|E-?mail|@',
 'teaching':r'讲授|主讲|授课|教学课程|承担课程|teaching|courses',
 'biography':r'教育经历|教育背景|工作经历|学习经历|个人简历|工作简历|教育工作经历|履历|curriculum|education|experience',
 'publications':r'科研成果|代表.*(?:论文|成果)|科研项目|承担项目|发表论文|代表性论文|科研情况|publications|projects',
}

def annotate_profile(title,chunks,sample):
    section='basic'
    for chunk in chunks:
        text=chunk['text'];compact=re.sub(r'\s+','',text)
        matches=[facet for facet,pattern in PATTERNS.items() if re.search(pattern,text,re.I) or re.search(pattern,compact,re.I)]
        if len(compact)<45 and matches:
            section=matches[0]
        facets=list(dict.fromkeys([section,*matches]))
        # A research field stated inline remains retrievable even without a separate heading.
        chunk['locator']['faculty_scope']=dict(name=title,college=sample['unit'],
            directory_category=sample.get('directory_category'),section=section,facets=facets,
            heading=bool(len(compact)<15 and compact.rstrip('：:、.') in ('基本信息','个人简介','研究方向','研究领域','教育经历','工作经历','主要成果','科研项目','主讲课程')),
            affiliation_basis='官网简介发布机构；不推断专任、在岗或当前招生状态',
            source_category=sample.get('directory_category'))
