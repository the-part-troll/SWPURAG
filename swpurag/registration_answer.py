"""Retain explicit source actions and calendar dates after model synthesis."""

from datetime import date
import re


def _add_claim(part, text, row, quote):
    part['claims'].append({'text': text, 'citations': [{'id': row['id'], 'quote': quote}]})


def complete_registration_actions(question, answer, evidence, tasks):
    if answer['status'] == 'unavailable':
        return
    parts = answer.get('parts') or [answer]
    for part in parts:
        if part['status'] == 'unavailable':
            continue
        cited = {citation['id'] for claim in part['claims'] for citation in claim['citations']}
        for row in evidence:
            # 只补实际引用过的同一原段，不能给未取得的材料制造后续动作。
            if row['id'] not in cited:
                continue
            body = row['text']
            if 'site_restriction' in tasks:
                action = re.search(r'请该类考生选择[^。]+。', body)
                texts = ' '.join(claim['text'] for claim in part['claims'])
                if action and not re.search(r'(?:选|选择).{0,12}招生单位.{0,5}报考点', texts):
                    _add_claim(part, action[0], row, action[0])

            # 正式报名的月日属于原公告发布日期所处的报名年，不等于招生届次。
            closing = re.search(r'报名通道将于(\d{1,2}月\d{1,2}日\d{1,2}:\d{2})准时关闭', body)
            published = row.get('published_at') or ''
            if 'formal_deadline' in tasks and closing and re.match(r'^\d{4}-', published):
                year = published[:4]
                for claim in part['claims']:
                    if (any(c['id'] == row['id'] for c in claim['citations'])
                            and not re.search(re.escape(year + '年' + closing[1]), claim['text'])):
                        claim['text'] = re.sub(r'(?:\d{4}年)?' + re.escape(closing[1]),
                                               year + '年' + closing[1], claim['text'])

            cutoff = re.search(r'报名截止时间[（(](\d{4})年(\d{1,2})月(\d{1,2})日(\d{1,2}:\d{2})[）)]', body)
            if 'cancel_refund' in tasks and cutoff and '取消已缴费的报名信息' in body:
                year, month, day, clock = cutoff.groups()
                deadline = date(int(year), int(month), int(day))
                days = re.findall(r'(?:(\d{4})年)?\s*(\d{1,2})月\s*(\d{1,2})日', question)
                if len(days) != 1:
                    continue
                actual_year, actual_month, actual_day = days[0]
                try:
                    actual = date(int(actual_year or year), int(actual_month), int(actual_day))
                except ValueError:
                    continue
                texts = ' '.join(claim['text'] for claim in part['claims'])
                if actual < deadline and not re.search(r'尚未|仍在.*截止|未到.*截止', texts):
                    _add_claim(part, f'按题设{actual.year}年{actual.month}月{actual.day}日，尚未到'
                               f'{year}年{month}月{day}日{clock}的取消退费截止时间，须在此前登录网报系统'
                               '取消已缴费的报名信息，由系统统一处理退费。', row, body)
    if answer.get('parts'):
        answer['claims'] = [claim for part in parts for claim in part['claims']]
