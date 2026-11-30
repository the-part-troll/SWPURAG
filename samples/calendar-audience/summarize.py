"""Save the original-criteria manual development review and retrieval differences."""

import json
from pathlib import Path

from swpurag.answer import prepare_retrieval
from swpurag.qa_eval import DB, read_json
from swpurag.routing_eval import read_only_store


REPORTS = Path('reports')


def rows(name):
    return [json.loads(line) for line in (REPORTS / name).read_text(encoding='utf-8').splitlines()]


def write(name, data):
    with (REPORTS / name).open('x', encoding='utf-8') as stream:
        for record in data:
            stream.write(json.dumps(record, ensure_ascii=False) + '\n')


# 根据冻结结论逐项核对正文、适用条件和引文。未列出的必要结论不计通过。
SUPPORTED = {'P02': [1, 2], 'P03': [2], 'P07': [2], 'P08': [1, 2], 'P09': [1, 2],
             'P13': [1, 2], 'P14': [1, 2], 'P15': [1, 2], 'P16': [1], 'P19': [1, 2],
             'P20': [1, 2], 'P22': [1, 2], 'P23': [1], 'P24': [1]}
PASS = {'P02', 'P04', 'P06', 'P08', 'P09', 'P13', 'P14', 'P15', 'P16', 'P17',
        'P18', 'P19', 'P20', 'P22', 'P23'}
REVIEW = {
    'P01': ('跌出Top5', '照片的白底、在线拍摄漏答；改名材料未写学信网，另引用身份证鉴证分支。'),
    'P02': ('', '两方向第四门及加试有据，引用正确的非全日制方向行。'),
    'P03': ('作答遗漏', '画板不接收和取消退费正确，漏说应选所报招生单位报考点；原句仅留在引文中。'),
    'P04': ('', '最终只追问专业类别，不把特殊工作年限当成全部专硕的要求。首次开发输出状态为insufficient，另计未通过。'),
    'P05': ('作答遗漏', '答12月20日14:00，仍漏公历2026年及核实个人考场的路径。'),
    'P06': ('资料缺失，已说明', '说明没有2028年度补件截止原文。'),
    'P07': ('未进入候选', 'D类五楼可借保留，数字分类旧书A107未答。'),
    'P08': ('', '两人权限与剩余次数、30天完整，未套假期延期。'),
    'P09': ('', '校外三种认证和文献传递流程均有引用。'),
    'P10': ('未进入候选', '8月26/27日分馆安排和查收查引预约服务未取得；不能据此称归档原文没有这些事项。'),
    'P11': ('澄清遗漏', '追问校区/馆舍，未追问未定的到馆日期。'),
    'P12': ('未进入候选', '纸本标准规范所在馆舍未答，也未给另查馆藏状态路径。'),
    'P13': ('', '9月20日正常上课、26日假期正确。'),
    'P14': ('', '两假期日期和劳动节后的5月9日调休完整。'),
    'P15': ('', '学生两日均在暑假；教职工7月8日未轮休、8月25日仍轮休，分别引4、5段。'),
    'P16': ('', '端午6月21日假期有据，签到与时刻未知。'),
    'P17': ('', '只追问年份或可识别通知的信息，无擅定日期。'),
    'P18': ('资料缺失，已说明', '明确缺2026年暑假校级通知，未使用2025年安排填补。'),
    'P19': ('', '三天均在中秋假期；25日闭馆，26和27日正常开放，逐日核对两份公告。'),
    'P20': ('', '校历10月10日正常上课与四川往届11–12日预报名有据。'),
    'P21': ('未进入候选', '初试管理类开考日期和前一晚推算未取证，整题转成馆舍日期追问。'),
    'P22': ('', '学生8月29–30日报到、9月1日行课及已持证校外读者3本30天均有据。馆舍身份条件承接题设。'),
    'P23': ('', '清明假期有据，馆舍当天缺公告，子问insufficient。'),
    'P24': ('未进入候选且跌出Top5', '调休日有据；四川正式报名截止跌出Top5，分馆延时末日未进候选。'),
}


def main():
    cases = {c['id']: c for c in read_json(Path('samples/stage-21/acceptance.json'))}
    before = rows('library-services-retrieval-24-final.jsonl')
    after = rows('calendar-audience-retrieval-24-final.jsonl')
    ranking = {r['id']: r for r in after}
    diff = []
    for old, new in zip(before, after):
        assert old['id'] == new['id']
        keys = ('top5', 'required', 'all_required', 'wrong_scope_ranks', 'scopes', 'batches')
        diff.append(dict(id=new['id'], before={k: old[k] for k in keys}, after={k: new[k] for k in keys}))
    write('calendar-audience-retrieval-diff.jsonl', diff)
    totals = {}
    for suffix in ('after', 'after-final'):
        records = rows('calendar-audience-' + suffix + '.jsonl')
        scored = []
        with read_only_store(DB) as store:
            for record in records:
                if record['id'] not in cases:
                    continue
                id_ = record['id']
                case, answer = cases[id_], record['result']
                assert record['archive_verified'] and all(c['archive_verified'] and c['quote_verified'] for c in record['citation_checks'])
                if suffix == 'after-final':
                    evidence, routes, scopes = prepare_retrieval(store, record['question'], limit=5)
                    assert evidence == record['evidence'] and routes == record['routes'] and scopes == record['scopes']
                supported = SUPPORTED.get(id_, [])
                passed = id_ in PASS and not (suffix == 'after' and id_ == 'P04')
                scored.append(dict(id=id_, question=record['question'], phase='development_' + suffix,
                                   answerability=case['answerability'], expected_status=case['expected_status'],
                                   actual_status=answer['status'], strict_pass=passed,
                                   required_claims=[dict(claim=c, supported=i in supported)
                                                    for i, c in enumerate(case['required_claims'], 1)],
                                   supported_claims=len(supported), total_claims=len(case['required_claims']),
                                   gap_complete=passed if case['required_gap'] else None,
                                   required_evidence=ranking[id_]['required'],
                                   wrong_scope_ranks=ranking[id_]['wrong_scope_ranks'],
                                   formal_citations=len(record['citation_checks']),
                                   stage=REVIEW[id_][0] if not passed else '', review=REVIEW[id_][1]))
        write('calendar-audience-' + suffix + '-scores.jsonl', scored)
        totals[suffix] = dict(strict_pass=sum(r['strict_pass'] for r in scored), total=len(scored),
                             supported_claims=sum(r['supported_claims'] for r in scored),
                             total_claims=sum(r['total_claims'] for r in scored),
                             formal_citations=sum(r['formal_citations'] for r in scored),
                             failures=[r['id'] for r in scored if not r['strict_pass']])
    with (REPORTS / 'calendar-audience-summary.json').open('x', encoding='utf-8') as stream:
        json.dump(totals, stream, ensure_ascii=False, indent=2)
    print(json.dumps(totals, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
