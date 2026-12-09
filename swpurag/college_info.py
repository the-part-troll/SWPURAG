"""Source scope and retrieval for a college's programs, plans and public notices."""
import re

from .public_services import service_ranker
from .retrieval import rank_candidates

PROGRAMS=('计算机科学与技术','信息管理与信息系统','数据科学与大数据技术','网络空间安全','电子与计算机工程','数字媒体技术','物联网工程','网络工程','软件工程','低空技术与工程','计算机技术','网络与信息安全')
PATTERN=re.compile(r'推免招生办法|推荐免试资格|学位点|学位授权|专业介绍|专业设置|本科专业|培养方案|培养目标|培养特色|毕业要求|课程体系|主干课程|主要课程|领导班子|学院领导|院长|党委书记|党委副书记|副院长|推免.*(?:申请|接收|条件|程序|材料|专业)|(?:申请|接收).*推免|免试攻读|直博|博士.*(?:招生|报考)|(?:专业课|科目).{0,8}调整|复试录取(?:工作)?办法')


def is_college_question(question):
    college=bool(re.search(r'计算机(?:与软件)?学院|计软(?:学院)?',question))
    graduate=college and re.search(r'推免|推荐免试|博士|直博|复试.*(?:线上|线下|方式|总成绩|录取|比例|资格审查)',question)
    program=any(name in question for name in PROGRAMS) and re.search(r'学分|学制|授予.*学位|课程|什么课|学什么|就业|培养',question)
    degree=college and re.search(r'(?<![0-9A-Za-z])0[0-9]{3}[0-9A-Z][0-9]',question) and '研究方向' in question
    from .multi_college import is_public_question
    return bool(PATTERN.search(question) or graduate or program or degree or is_public_question(question))


def annotate(chunks,sample):
    section=''
    for chunk in chunks:
        text=chunk['text']
        if len(text)<40 and re.match(r'^(?:[一二三四五六七八九十]+[、.．]|培养目标|主要课程|就业|专业简介)',text):
            section=text
        scope=dict(sample['college_scope'])
        scope['section']=section
        if scope.get('college'):
            from .multi_college import PROGRAMS as PUBLIC_PROGRAMS
            compact=re.sub(r'\s+','',text)
            campus=[c for c in ('成都','南充') if c+'校区' in compact]
            if campus:scope['campus']=campus[0] if len(campus)==1 else 'mixed'
            if scope['kind']=='program' and not scope.get('programs'):
                scope['programs']=[p for p in PUBLIC_PROGRAMS if compact.startswith(p+'（') or compact.startswith(p+'专业（')]
        if scope['kind']=='degree':
            match=re.match(r'([0-9]{4}[0-9A-Z][0-9])',re.sub(r'\s+','',text))
            if match:
                scope['program_code']=match[1]
            scope['programs']=[name for name in PROGRAMS if name in text] if not scope.get('college') else scope.get('programs',[])
            scope['study_mode']='非全日制' if '非全日制' in text else ('全日制' if '全日制' in text else None)
        if scope['kind']=='leadership':
            scope['person']=text.split('\n')[0].split('：')[-1]
        chunk['locator']['college_scope']=scope


def college_ranker(query,candidates,limit,lexical):
    # A verified program/year pool may need source rows even when the question uses different wording.
    selected={}
    for row in service_ranker(query,candidates,limit,lexical)+lexical(limit):
        selected.setdefault(row['chunk_id'],row)
        if len(selected)==limit:break
    return list(selected.values())


def search_college(store,question,limit,*,ranker=None,trace=None):
    from .topics import interleave_hits
    from .multi_college import colleges_in, is_public_question, search_public
    if (any(c!='计算机与软件学院' for c in colleges_in(question)) or is_public_question(question)):
        return search_public(store,question,limit,ranker=ranker,trace=trace)
    if (not colleges_in(question) and not any(p in question for p in PROGRAMS)
            and store.db.execute("SELECT 1 FROM versions v JOIN documents d ON d.current_version_id=v.id WHERE v.topic='college_info' AND v.unit NOT LIKE '%计算机与软件学院' LIMIT 1").fetchone()):
        return search_public(store,question,limit,ranker=ranker,trace=trace)
    rows=[r for r in store.current_chunks(topic='college_info') if not r['locator'].get('college_scope',{}).get('college')]
    names=[name for name in PROGRAMS if name in question]
    names=[name for name in names if not any(name!=other and name in other for other in names)]
    years=re.findall(r'(?<!\d)((?:19|20)\d{2})\s*[年级版]',question)
    if re.search(r'领导|院长|党委书记|党委副书记|纪委书记',question):
        kind='leadership'
    elif re.search(r'培养方案|毕业要求|毕业学分|学分|课程体系|学制|授予.*学位',question):
        kind='curriculum'
    elif re.search(r'学位点|学位授权',question) or (re.search(r'(?<![0-9A-Za-z])0[0-9]{3}[0-9A-Z][0-9]',question) and '研究方向' in question):
        kind='degree'
    elif re.search(r'推免|推荐免试|免试攻读|直博',question):
        kind='recommendation'
    elif re.search(r'博士',question):
        kind='doctorate'
    elif re.search(r'调整',question):
        kind='exam_change'
    elif re.search(r'复试',question):
        kind='retest'
    else:
        kind='program'
    kind_label={'curriculum':'本科培养方案','retest':'硕士复试办法','recommendation':'推免招生办法','doctorate':'博士招生细则','exam_change':'专业课调整通知','degree':'学位点','program':'本科专业介绍','leadership':'学院领导信息'}[kind]
    scope=dict(topic='college_info',college='计算机与软件学院',kind=kind,programs=names,years=years)
    if re.search(r'石油与天然气工程学院|机电工程学院|地球科学与技术学院|经管学院|经济管理学院',question):
        scope['unsupported']=['当前学院专题仅收录计算机与软件学院，本题指定学院的对应资料未收录。']
        return [],scope
    pool=[r for r in rows if r['locator'].get('college_scope',{}).get('kind')==kind]
    if years and kind in ('curriculum','recommendation','doctorate','exam_change','retest'):
        pool=[r for r in pool if all(int(year) in r['locator']['college_scope'].get('applicable_years',[]) for year in years)]
    if re.search(r'非全日制',question) and kind=='degree':
        pool=[r for r in pool if r['locator']['college_scope'].get('study_mode')=='非全日制']
    elif '全日制' in question and kind=='degree':
        pool=[r for r in pool if r['locator']['college_scope'].get('study_mode')=='全日制']
    codes=re.findall(r'(?<![0-9A-Za-z])([0-9]{4}[0-9A-Z][0-9])(?![0-9A-Za-z])',question,re.I)
    if codes and kind=='degree':
        pool=[r for r in pool if r['locator']['college_scope'].get('program_code') in codes]
    if kind=='leadership' and not re.search(r'副院长|副书记',question):
        if '院长' in question:
            pool=[r for r in pool if re.search(r'(?:^|/)院长：',r['text'].split('\n')[0])]
        elif '党委书记' in question:
            pool=[r for r in pool if r['text'].startswith('党委书记：')]
    persons=list({r['locator']['college_scope'].get('person') for r in pool if kind=='leadership'})
    requested_persons=[person for person in persons if person and person in question]
    if requested_persons:
        pool=[r for r in pool if r['locator']['college_scope']['person'] in requested_persons]
    if kind=='curriculum' and not names:
        scope['clarification']='请说明要查询哪个专业，以及适用年级或培养方案版本。'
        return [],scope
    if kind=='leadership' and re.search(r'邮箱|邮件',question):
        missing=[r['locator']['college_scope']['person'] for r in pool if re.search(r'邮箱：\s*$',r['text'])]
        if missing:
            scope.setdefault('unsupported',[]).append('学院领导页中'+'、'.join(missing)+'的邮箱栏为空，无法确认其公开邮箱。')
    groups=[]
    for name in names or [None]:
        selected=[r for r in pool if name is None or name in r['locator']['college_scope'].get('programs',[])]
        if not selected:
            scope.setdefault('unsupported',[]).append(f'当前归档没有与本题专业、年度或学习方式相符的{kind_label}资料，不能用其他版本代替。')
        query=question
        for word in names:
            query=query.replace(word,'')
        query=re.sub(r'计算机与软件学院|计软学院|西南石油大学|计算机学院',' ',query)
        groups.append(rank_candidates(store,query,limit,rows=selected,ranker=ranker or college_ranker,trace=trace,topic='college_info',stage='college_'+kind,fallback=True))
    return interleave_hits(groups,limit),scope


PROMPT='''
本次只回答计算机与软件学院公开资料。college_scope 给出资料类型、专业、适用年份与发布页。
依据旧版培养方案或旧年招生办法时，在事实中明确版本或年度，不能称为最新通用规定。
curriculum是本科培养方案；recommendation是推免；retest是特定年度硕士复试；doctorate是博士招生；这些资料不能相互替代。
适用年级按文件明示或发布页标题记录，不能把2019版方案推广到未明确的入学年级。
本科专业介绍中的课程清单不等于某学生个人课表，学位点授权也不等于某年度实际招生。
领导班子按学院领导页作答，不从旧招生小组或教师简介推断现任院长；空白邮箱不得推算。
若邮箱栏为空，只将有据电话或地点写为claim，把邮箱缺口写在follow_up。不要为缺失邮箱建立事实claim，也不要引用只有三个字符的“邮箱：”。每条引文仍须4至500字符。
PDF页码是文件页序，与印刷页码可能不同。表格按同一行、列标题和合并单元格引用，不将调整前和调整后倒置。
只依据一份预告不能否定正式目录，科目调整通知如保留“最终以简章及专业目录为准”应同时说明。
跨页接续条款须分别引用，不能省略影响结论的适用条件。query_scope.unsupported表示缺口，其他有据部分保留。
'''
