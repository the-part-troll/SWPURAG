"""Check an explicit Sichuan non-fresh graduate preregistration date against retrieved rules."""

from datetime import date
import re


_OTHER_TASK = re.compile(r'准考证|退费|科目|学费|报考资格|报考条件|考场|座号|复试|选择.*报考点|选哪个考点')
_WINDOW = re.compile(r'可在(\d{4})年(\d{1,2})月(\d{1,2})日至(\d{1,2})日每天(\d{1,2}:\d{2})[—–-](\d{1,2}:\d{2})')


def preregistration_request(question):
    return bool('四川' in question and '预报名' in question
                and re.search(r'(?<!不是)往届|非应届|已经毕业|已毕业', question)
                and not _OTHER_TASK.search(question))


def admission_role_unclear(question):
    """A bare request to apply to the school has two distinct administrative meanings."""
    return bool(re.search(r'西南石油大学|西南石大|西油', question)
                and re.search(r'(?:怎么|如何|怎样).{0,4}(?:报名|报考)', question)
                and not re.search(r'招生单位|报考点|考点|5110|10615|四川|预报名|\d{6}|全日制|准考证|材料', question))


def checked_preregistration(question, evidence):
    if not preregistration_request(question):
        return None
    dates = re.findall(r'(?:(\d{4})年)?\s*(\d{1,2})月\s*(\d{1,2})日', question)
    if len(dates) != 1:
        return None
    general = next((r for r in evidence if r.get('role') == 'provincial_general'
                    and '预报名时间是' in r['text'] and '面向省内普通高校应届本科毕业生' in r['text']), None)
    other = next((r for r in evidence if r.get('role') == 'provincial_general'
                  and '非应届毕业的其他考生只要符合我省报名条件' in r['text']), None)
    if general is None or other is None:
        return None
    match = _WINDOW.search(re.sub(r'\s+', '', other['text']))
    if not match:
        return None
    year, month, first, last, opens, closes = match.groups()
    actual_year, actual_month, actual_day = dates[0]
    try:
        actual = date(int(actual_year or year), int(actual_month), int(actual_day))
        start, end = date(int(year), int(month), int(first)), date(int(year), int(month), int(last))
    except ValueError:
        return None
    # 没有该年度原文时继续走原缺口流程，不借其他年份的窗口确定个人结论。
    if actual.year != start.year:
        return None
    in_window = start <= actual <= end
    conclusion = ('可在当日公布的办理时段内预报名' if in_window else '不能在该日预报名')
    text = (f'按题设{actual.year}年{actual.month}月{actual.day}日，作为符合四川省报名条件的非应届考生，'
            f'{conclusion}。适用预报名时段为{year}年{month}月{first}日至{last}日每天{opens}—{closes}，'
            '请在该时段内登录研招网系统办理。')
    return {'status': 'answered', 'claims': [{'text': text, 'citations': [
        {'id': r['id'], 'quote': r['text']} for r in (general, other)]}], 'follow_up': '',
        'answer_origin': 'retrieved_rule_check'}
