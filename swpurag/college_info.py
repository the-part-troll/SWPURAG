"""在学院网页与培养方案的原文块上保留专业、校区和章节出处。"""

import re


PROGRAMS=('计算机科学与技术','信息管理与信息系统','数据科学与大数据技术','网络空间安全','电子与计算机工程','数字媒体技术','物联网工程','网络工程','软件工程','低空技术与工程','计算机技术','网络与信息安全')

PUBLIC_PROGRAMS = ('石油工程','油气储运工程','海洋油气工程','资源勘查工程','勘查技术与工程','地质学','地球信息科学与技术',
 '机械工程','机械设计制造及其自动化','过程装备与控制工程','测控技术与仪器','工业设计','机器人工程','化学工程与工艺',
 '应用化学','环境工程','安全工程','新能源材料与器件','材料科学与工程','高分子材料与工程','材料成型及控制工程',
 '电气工程及其自动化','自动化','通信工程','电子信息工程','土木工程','测绘工程','工程管理','建筑环境与能源应用工程',
 '智能建造','城市地下空间工程','数学与应用数学','信息与计算科学','人工智能','光电信息科学与工程','应用物理学',
 '工商管理','会计学','市场营销','经济学','国际经济与贸易','电子商务','公共事业管理','财务管理','酒店管理','大数据管理与应用',
 '法学','社会工作','社会学','法律','马克思主义理论','思想政治教育','英语','俄语','日语','翻译','体育教育','社会体育指导与管理',
 '播音与主持艺术','广播电视编导','表演','戏剧与影视')


def annotate(chunks,sample):
    section=''
    for chunk in chunks:
        text=chunk['text']
        if len(text)<40 and re.match(r'^(?:[一二三四五六七八九十]+[、.．]|培养目标|主要课程|就业|专业简介)',text):
            section=text
        scope=dict(sample['college_scope'])
        scope['section']=section
        if scope.get('college'):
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
