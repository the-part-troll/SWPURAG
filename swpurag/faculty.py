"""从教师主页的原文标题标注段落所属栏目。"""

import re


SECTIONS = {'基本信息': 'basic', '个人简历': 'biography', '主要研究方向': 'research',
            '研究方向': 'research', '代表性成果': 'publications', '科研成果': 'publications',
            '主要研究项目': 'publications', '科研项目': 'publications',
            '主要讲授课程': 'teaching', '主讲课程': 'teaching', '教学课程': 'teaching',
            'essentialinformation': 'basic', 'curriculumvitae': 'biography',
            'researchfield': 'research', 'teachingcourses': 'teaching'}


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
