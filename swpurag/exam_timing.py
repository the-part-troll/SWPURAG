"""Read named exam dates from the retrieved charter year and timetable paragraphs."""

from datetime import date
import re


SUBJECTS = {
    '管理类综合能力': re.compile(r'管理类综合(?:能力)?'),
    '思想政治理论': re.compile(r'思想政治理论'),
    '外国语': re.compile(r'外国语'),
    '业务课（一）': re.compile(r'业务课[（(]?一[）)]?'),
    '业务课（二）': re.compile(r'业务课[（(]?二[）)]?'),
    '专业基础综合': re.compile(r'专业基础综合'),
}
_TIME_REQUEST = re.compile(r'哪.{0,3}天|几点|何时|开考|日期|时间|什么时候')
YEAR_PARAGRAPH = re.compile(r'初试时间[:：]\s*((?:19|20)\d{2})年')


def non_admission_exam(question):
    """An explicit course examination cannot inherit a masters entrance timetable."""
    return bool(re.search(r'本科.{0,8}(?:期末|期中)|(?:课程|期末|期中)考试', question)
                and not re.search(r'研考|考研|硕士(?:招生|初试|考试)|研究生(?:招生|初试|考试)', question))


def requested_subjects(question):
    if non_admission_exam(question):
        return []
    clauses = re.split(r'[，,。？！?；;]', question)
    # 钟点问法和科目必须属于同一事项，馆舍“几点关门”不激活前句的备考背景。
    return [name for name, pattern in SUBJECTS.items()
            if any(pattern.search(clause) and _TIME_REQUEST.search(clause) for clause in clauses)]


def schedule_facts(question, evidence):
    anchors = [(row, YEAR_PARAGRAPH.search(row['text'])) for row in evidence
               if row.get('role') == 'admission_unit' and '招生章程' in row['title']]
    anchors = [(row, match) for row, match in anchors if match]
    if len(anchors) != 1:
        return []
    year_row, year_match = anchors[0]
    facts = []
    for subject in requested_subjects(question):
        for row in evidence:
            if row.get('version_id') != year_row.get('version_id') or not SUBJECTS[subject].search(row['text']):
                continue
            match = re.search(r'(\d{1,2})月(\d{1,2})日(?:上午|下午)?\s*(\d{1,2}:\d{2})', row['text'])
            if match:
                day = date(int(year_match[1]), int(match[1]), int(match[2]))
                facts.append(dict(subject=subject, date=day.isoformat(), clock=match[3],
                                  year_row=year_row, subject_row=row))
    return facts
