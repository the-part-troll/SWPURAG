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
    section = 'profile'
    for chunk in chunks:
        text = re.sub(r'\s+', '', chunk['text']).strip('：:').casefold()
        heading = text in SECTIONS
        if heading:
            section = SECTIONS[text]
        chunk['locator']['faculty_scope'] = dict(name=title, college=sample['unit'],
            directory_category=sample.get('directory_category'), section=section, heading=heading)


def faculty_names(store):
    return sorted({row['title'] for row in store.current_chunks()
                   if row.get('topic') == 'faculty' and 1 < len(row['title']) <= 12}, key=lambda name: (-len(name), name))


def search_faculty(store, question, limit, *, ranker=None, trace=None):
    from .topics import interleave_hits
    rows = list(store.current_chunks(topic='faculty'))
    titles = sorted({r['title'] for r in rows}, key=lambda title: (-len(title), title))
    pattern = '|'.join(re.escape(title) for title in titles)
    explicit = list(dict.fromkeys(match[0] for match in re.finditer(pattern, question))) if pattern else []
    names = sorted({title for title in titles if title in explicit or
                    (re.sub(r'[（(].*?[）)]', '', title) in explicit and title not in explicit)})
    if any('（' in name or '(' in name for name in explicit):
        names = sorted(explicit)
    canonical = Counter(re.sub(r'[（(].*?[）)]', '', name) for name in names)
    ambiguous = [name for name, count in canonical.items() if count > 1]
    if ambiguous and not re.search(r'两位|分别|对比|比较', question):
        return [], dict(topic='faculty', names=names, clarification='同名简介包括' + '、'.join(names) + '，请确认要查询哪一位。')
    facets = [section for section, pattern in FACETS if re.search(pattern, question)]
    query = question
    for name in names:
        query = query.replace(name, '')
    groups = []
    gaps = []
    for name in names or [None]:
        selected = [r for r in rows if name is None or r['title'] == name]
        for facet in facets or ['basic', 'research']:
            pool = [r for r in selected if r['locator'].get('faculty_scope', {}).get('section') == facet
                    and not r['locator']['faculty_scope']['heading']]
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
updated_at 是简介更新时间，只用于核对时效。不要把仅由日期元数据证明的日期写成引用正文的 claim；正文引文必须实际支持该 claim。
未指名的方向查找只列本轮证据支持的教师，明确为已收录简介中的匹配例子，不声称完整名单。
"""
