"""Identity and source-section aware retrieval over archived faculty biographies."""

import re
from collections import Counter

from .retrieval import rank_candidates


SECTIONS = {'基本信息': 'basic', '个人简历': 'biography', '主要研究方向': 'research',
            '研究方向': 'research', '代表性成果': 'publications', '科研成果': 'publications',
            '主要研究项目': 'publications', '科研项目': 'publications',
            '主要讲授课程': 'teaching', '主讲课程': 'teaching', '教学课程': 'teaching',
            'essentialinformation': 'basic', 'curriculumvitae': 'biography',
            'researchfield': 'research', 'teachingcourses': 'teaching'}
FACETS = (
    ('basic', r'邮箱|邮件|联系|电话|办公室|职称|教授|讲师|研究员|导师|基本信息'),
    ('biography', r'经历|简历|毕业|教育背景|工作经历|任职|教研室|团队'),
    ('research', r'研究方向|研究领域|研究兴趣|做什么研究|从事|研究什么|哪些.*(?:做|研究)|谁.*研究'),
    ('publications', r'论文|成果|项目|专利|获奖|发表'),
    ('teaching', r'主讲|课程|授课|教学|教什么'),
)


def annotate_profile(title, chunks, sample):
    if sample.get('profile_schema') == 'multi_college_v1':
        from .multi_faculty import annotate_profile as annotate_multi
        return annotate_multi(title,chunks,sample)
    section = 'profile'
    for chunk in chunks:
        text = re.sub(r'\s+', '', chunk['text']).strip('：:').casefold()
        heading = text in SECTIONS
        if heading:
            section = SECTIONS[text]
        chunk['locator']['faculty_scope'] = dict(name=title, college=sample['unit'],
            directory_category=sample.get('directory_category'), section=section, heading=heading)


def faculty_names(store):
    if not hasattr(store, 'db'):
        return sorted({r['title'] for r in store.current_chunks() if r.get('topic')=='faculty' and 1<len(r['title'])<=12},key=lambda name:(-len(name),name))
    return sorted({r[0] for r in store.db.execute("SELECT DISTINCT v.title FROM versions v JOIN documents d ON d.current_version_id=v.id WHERE v.topic='faculty'") if 1<len(r[0])<=12},key=lambda name:(-len(name),name))


def search_faculty(store, question, limit, *, ranker=None, trace=None):
    from .topics import interleave_hits
    from .multi_college import colleges_in, COLLEGES
    colleges = colleges_in(question)
    identities = [(r[0],r[1]) for r in store.db.execute("SELECT DISTINCT v.title,v.unit FROM versions v JOIN documents d ON d.current_version_id=v.id WHERE v.topic='faculty'")]
    if colleges:
        identities = [(n,u) for n,u in identities if set(colleges) & set(colleges_in(u))]
    titles = sorted({n for n,u in identities},key=lambda title:(-len(title),title))
    pattern = '|'.join(re.escape(title) for title in titles)
    explicit = list(dict.fromkeys(match[0] for match in re.finditer(pattern, question))) if pattern else []
    names = sorted({title for title in titles if title in explicit or
                    (re.sub(r'[（(].*?[）)]', '', title) in explicit and title not in explicit)})
    if any('（' in name or '(' in name for name in explicit):
        names = sorted(explicit)
    units = sorted({u for n,u in identities}) if colleges else None
    rows = list(store.current_chunks(topic='faculty',units=units,titles=names or None))
    if not names and re.search(r'邮箱|邮件|联系|电话',question) and not re.search(r'研究方向|研究领域|哪些|哪位|谁',question):
        named=re.search(r'(?:教师|老师|教授|导师)\s*([\u4e00-\u9fff·]{2,12}?)(?=的|[，。？！?]|$)',question)
        if named:
            return [],dict(topic='faculty',names=[],unsupported=['当前收录中未找到'+named[1]+'的教师简介，不能使用其他教师的联系方式。'])
        return [],dict(topic='faculty',names=[],clarification='请提供教师姓名及所在学院，以便核对其公开联系方式。')
    canonical = Counter(re.sub(r'[（(].*?[）)]', '', name) for name in names)
    ambiguous = [name for name, count in canonical.items() if count > 1]
    if ambiguous and not re.search(r'两位|分别|对比|比较', question):
        return [], dict(topic='faculty', names=names, clarification='同名简介包括' + '、'.join(names) + '，请确认要查询哪一位。')
    identities = {(r['title'],r['unit']) for r in rows if r['title'] in names}
    if len({unit for name,unit in identities})>1 and names and not colleges and not re.search(r'分别|比较|对比|两位',question):
        return [],dict(topic='faculty',names=names,clarification='已收录多个学院的同名简介，请明确学院：'+'、'.join(sorted({u for n,u in identities}))+'。')
    facets = [section for section, pattern in FACETS if re.search(pattern, question)]
    query = question
    for name in names:
        query = query.replace(name, '')
    from .faculty_fields import requested_fields, field_strength, distinct_profile_blocks
    fields = requested_fields(question)
    groups = []
    gaps = []
    for name in names or [None]:
        selected = distinct_profile_blocks([r for r in rows if name is None or r['title'] == name])
        for facet in facets or ['basic', 'research']:
            pool = [r for r in selected if (r['locator'].get('faculty_scope', {}).get('section') == facet
                        or facet in r['locator'].get('faculty_scope',{}).get('facets',[]))
                    and not r['locator']['faculty_scope']['heading']]
            if facet == 'basic' and fields and name:
                for field,label in fields:
                    strengths=[(field_strength(r,field),r) for r in pool]
                    best=max((score for score,r in strengths),default=0)
                    field_pool=[r for score,r in strengths if best and score==best]
                    if not field_pool:
                        gaps.append(f'{name}的本轮归档未检出可核对的{label}字段，不能据此断言官网未公开。')
                    groups.append(rank_candidates(store,label,limit,rows=field_pool,
                        ranker=ranker,trace=trace,topic='faculty',stage='faculty_'+field,fallback=True))
                continue
            if not pool and name:
                label = {'basic': '基本信息', 'biography': '个人简历', 'research': '研究方向', 'publications': '成果', 'teaching': '教学课程'}[facet]
                gaps.append(f'{name}的归档简介没有可用的{label}正文。')
            # 人名已经限定资料，明确字段则在该字段取证。未指名的主题查找需正文匹配。
            groups.append(rank_candidates(store, query or '基本信息', limit, rows=pool,
                ranker=ranker, trace=trace, topic='faculty', stage='faculty_' + facet,
                fallback=bool(name)))
    return interleave_hits(groups, limit), dict(topic='faculty', names=names, facets=facets,
        unsupported=gaps, result_is_exhaustive=False)


FACULTY_PROMPT = """
本次只根据学院教师简介回答教师相关事项。faculty_scope 给出教师姓名、学院及正文分区。
directory_category 只是网站栏目归类。职称、导师资格和任职必须由基本信息或简历原文支持。
保持每项信息与同一位教师的原文对应，比较两人时分别引用，禁止互借邮箱、经历和研究方向。
邮件地址保留页面原样，包括 at、dot 等写法。没有明确写出的联系信息不能推算。
明确的研究方向须由 research 分区支持，单篇论文题目不能证明该教师的主要研究方向。
没有给出招生名额、在岗状态、当前招收意愿时，说明这些信息的缺口，不能保证可以报考或录取。
已知教师的某个字段为空时，保留其他有据字段并说明该字段缺资料。
取证缺口只写在follow_up，返回insufficient；不能把“本次证据没出现”说成“官网未公开”。不能为缺口建立claim，更不能用无关项目或论文片段作为缺口的引文。
updated_at 是简介更新时间，只用于核对时效。不要把仅由日期元数据证明的日期写成引用正文的 claim；正文引文必须实际支持该 claim。
未指名的方向查找只列本轮证据支持的教师，明确为已收录简介中的匹配例子，不声称完整名单。
"""
