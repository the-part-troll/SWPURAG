"""Keep applicant-specific paragraphs tied to the task and people they cover."""

import re

from .preregistration import preregistration_request


_FRESH = re.compile(
    r"(?<!非)(?<!不是)(?<!不属)应届|(?:本科|高校|大学).{0,12}(?:届时|预计|将于|明年)(?:20\d{2}年)?毕业"
)
_OTHER = re.compile(r"(?:非|不是|不属)应届|往届|已经毕业|已毕业|毕业.{0,8}(?:在上班|工作)")
_SITE = re.compile(r"报考点|考点|选点|选哪.{0,4}考试|去哪.{0,3}考试")
_MATERIAL = re.compile(r"材料|提交|上传|要传|证明|证件|户口簿|社保")
_SELF_STUDY = re.compile(r"自考|自学考试")
_COLLEGE_AGE = re.compile(r"(?:专科|大专).{0,20}(?:毕业|学历|文凭)|(?:专科|大专).{0,9}(?:年限|满|同等学力)")
_ADMISSION_REQUIREMENT = re.compile(r"年限|要满|满多久|几年|同等学力|报考资格|报考条件|能报考|能报吗")
_SPECIAL_REQUIREMENT = re.compile(r"单独考试|单考|专项|工商管理|公共管理|工程管理|旅游管理|教育管理|竞赛组织|125[1-6]\d{2}")
_PROVINCE = re.compile(r"四川|川内|全省|省内")
_PROVINCE_CAPACITY = re.compile(r"考位.{0,8}(?:够|紧张|充足|多少|容量)|(?:有|设|总共|整体).{0,10}考位")
_OVERALL_PROVINCE = re.compile(r"全省|省内.*整体|全四川")
_PROCESS_CLAUSE = re.compile(r"[，,。；;？！?!]")
_FIRST_EXAM_DATE = re.compile(r"初试.{0,16}(?:哪(?:一|两|几)?[年天日]|几月|几号|何时|什么时候|日期|时间|定在|安排在)")
_ENTRANCE_DOCUMENTS = re.compile(r"准考证|(?:带|出示|凭|携带).{0,12}(?:证件|身份证|学生证)|进考场")
_RETEST_ARRANGEMENTS = re.compile(
    r"复试.{0,36}(?:确切日期|具体时间|日期|时间|定在|哪(?:一|两|几)?[天日]|几月|几号|何时|什么时候|地点|在哪|哪栋|哪里|哪儿)"
)
_OTHER_ADMISSION_TASK = re.compile(
    r"报考资格|报考条件|同等学力|学历|年限|加试|加考|科目|第四门|考什么|考啥|专业课|综合测试|"
    r"招生计划|人数|费用|学费|退费|取消|缺考|网报|报名|确认|缴费|照片|审核|材料|证明|选点|考位|"
    r"几点|上午|下午|第[一二三四1234]天|开考|时长|小时|各科|每科|"
    r"座号|座位号|哪间考场|考场分配|考场安排"
)
_PROCESS_PARAGRAPHS = {
    "first_exam_date": re.compile(r"初试时间[:：].*\d{4}年\d{1,2}月"),
    "entrance_documents": re.compile(r"准考证.*下载打印.*有效居民身份证.*参加初试和复试"),
    "retest_arrangements": re.compile(r"复试时间.*地点.*研究生院网站.*相关学院"),
}

# 只给具有明确对象/用途的问答段落加限制。标题与回答分别按原文识别，段落换位置仍可校验。
_FAQ_PARAGRAPHS = {
    "fresh_materials": re.compile(r"在我省报名参加考试的应届生需要提供哪些材料|(?<!非)应届生不需要提供户口证明"),
    "other_materials": re.compile(r"非应届毕业的其他考生在我省报名时需要提供哪些材料|户口在我省的应提供本人有效居民户口簿"),
    "fresh_site": re.compile(r"哪些应届生可以在四川省报名参加考试|在川高校应届毕业生.*外省高校应届毕业生"),
    "self_study_site": re.compile(r"四川省内参加自学考试届时可毕业的考生"),
    "province_capacity": re.compile(r"我省研招考试报考点考位容量是否充足|我省已设置近.*整体考位充足"),
}
_FULL_SITE_RULE = re.compile(r"应届本科毕业生.*教学点所在地.*其他考生.*工作或户籍所在地.*招生单位有特殊要求")
_JUNIOR_COLLEGE_RULE = re.compile(r"国家承认的高职\(专科\)毕业学历.*满2年.*毕业后到录取当年入学前.*同等学力身份报考")

# 用正文用途定位条款，段落序号只用于验收，不作为生产规则。
REGISTRATION_PARAGRAPHS = {
    'credential_report': ('exam_site', re.compile(r'学历\(学籍\)网上校验未通过.*上传学信网学历')),
    'credential_change': ('exam_site', re.compile(r'因姓名、身份证号变更导致学历学籍校验失败.*身份信息变更证明')),
    'identity_check': ('exam_site', re.compile(r'身份证鉴证比对不通过.*人像面、国徽面照片')),
    'photo_capture': ('provincial_general', re.compile(r'必须通过学信网APP在线拍摄上传', re.I)),
    'photo_background': ('provincial_general', re.compile(r'背景统一为白色')),
    'formal_deadline': ('provincial_general', re.compile(r'报名通道将于.*准时关闭.*无法补报')),
    'site_restriction': ('exam_site', re.compile(r'我报考点不接收招生单位要求使用画板类.*选择所报招生单位的报考点')),
    'cancel_refund': ('exam_site', re.compile(r'报名截止时间.*取消已缴费的报名信息.*统一进行退费处理')),
    'preregistration_general': ('provincial_general', re.compile(r'预报名时间是.*面向省内普通高校应届本科毕业生')),
    'preregistration_other': ('provincial_general', re.compile(r'非应届毕业的其他考生只要符合我省报名条件.*参加预报名')),
}


def registration_purposes(question, exam_site):
    identity = bool(re.search(r'身份证.{0,8}(?:鉴证|比对|人像|国徽)|非居民身份证', question))
    credential = bool(re.search(r'学历|学籍', question) and re.search(r'校验|验证', question))
    photo = bool(re.search(r'蓝底|白底|报名照片|本人照片|学信网APP|拍摄|照相馆', question, re.I)
                 or re.search(r'照片|证件照', question) and not identity)
    return {
        'credential_report': exam_site and credential,
        'credential_change': exam_site and credential and bool(re.search(r'改.{0,3}名|姓名|名字|曾用名', question)),
        'identity_check': exam_site and identity,
        'photo_capture': photo,
        'photo_background': photo,
        'formal_deadline': bool('正式报名' in question and re.search(r'截止|关闭|几点关|哪天.{0,5}关|结束', question)),
        'site_restriction': exam_site and bool(re.search(r'画板|非常规考试用纸|超过三小时', question)),
        'cancel_refund': exam_site and bool(re.search(r'取消|撤单|撤销|放弃', question) and re.search(r'退费|退钱|退报名费|退吗', question)),
        'preregistration_general': preregistration_request(question),
        'preregistration_other': preregistration_request(question),
    }


def admission_process_purposes(question):
    """Identify the requested exam step without treating all exam mentions as dates."""
    purposes = []
    if any(_FIRST_EXAM_DATE.search(clause) and not re.search(r"准考证|打印|出分|成绩|查分|考场|座号|座位号|考位", clause)
           for clause in _PROCESS_CLAUSE.split(question)):
        purposes.append("first_exam_date")
    if re.search(r"初试|复试|考试|考场|准考证", question) and _ENTRANCE_DOCUMENTS.search(question):
        purposes.append("entrance_documents")
    retest = _RETEST_ARRANGEMENTS.search(question)
    if retest and not re.search(r"毕业|加试|加考|同等学力|资格", retest.group()):
        purposes.append("retest_arrangements")
    return purposes


def admission_process_only(question):
    """Keep procedure-only questions out of catalog and registration evidence."""
    return bool(admission_process_purposes(question) and not _OTHER_ADMISSION_TASK.search(question))


def applicable_admission_paragraphs(rows, question, *, own_unit, exam_site):
    """Filter narrow FAQ paragraphs and identify evidence that covers a complete policy branch."""
    fresh = bool(_FRESH.search(question))
    older = bool(_OTHER.search(question))
    site = bool(_SITE.search(question)) or exam_site
    materials = bool(_MATERIAL.search(question))
    self_study = bool(_SELF_STUDY.search(question))
    ordinary_qualification = bool(_COLLEGE_AGE.search(question) and _ADMISSION_REQUIREMENT.search(question)
                                   and not _SPECIAL_REQUIREMENT.search(question))
    # 在川自考届时可毕业的考点材料，与已取得专科学历后的同等学力资格是不同用途。
    self_study_materials = self_study and site and materials and not ordinary_qualification
    allowed = {
        "fresh_materials": fresh and materials,
        "other_materials": materials and (older or not fresh or self_study),
        "fresh_site": fresh and site,
        "self_study_site": self_study and (site or materials),
        "province_capacity": bool(_PROVINCE.search(question) and _PROVINCE_CAPACITY.search(question)
                                  and (not exam_site or _OVERALL_PROVINCE.search(question))),
    }
    process_purposes = admission_process_purposes(question)
    process_only = admission_process_only(question)
    candidates = []
    priority = {purpose: [] for purpose in process_purposes}
    priority.update({"site_branches": [], "fresh_site": [], "self_study_site": [], "junior_college": []})
    registration = registration_purposes(question, exam_site)
    priority.update({purpose: [] for purpose, requested in registration.items() if requested})
    for row in rows:
        role = row.get("role")
        body = re.sub(r"\s+", "", row["text"]).replace("（", "(").replace("）", ")")
        purpose = next((name for name, (source_role, pattern) in REGISTRATION_PARAGRAPHS.items()
                        if role == source_role and pattern.search(body)), None)
        if purpose == 'identity_check' and not registration[purpose]:
            continue
        if registration['identity_check'] and not registration['credential_report'] and purpose in (
                'credential_report', 'credential_change'):
            continue
        if purpose and registration[purpose]:
            priority[purpose].append(row)
        processes = [purpose for purpose in process_purposes if role == "admission_unit"
                     and "招生章程" in row["title"] and _PROCESS_PARAGRAPHS[purpose].search(body)]
        if process_only and not processes:
            continue
        for purpose in processes:
            priority[purpose].append(row)
        if role == "provincial_general":
            purpose = next((name for name, pattern in _FAQ_PARAGRAPHS.items() if pattern.search(body)), None)
            if purpose and not allowed[purpose]:
                continue
            if purpose == "fresh_site" and body.startswith(("答:", "答：")) and (older or _PROVINCE.search(question)):
                priority["fresh_site"].append(row)
            if purpose == "self_study_site" and body.startswith(("答:", "答：")):
                priority["self_study_site"].append(row)
        elif role == "exam_site" and fresh and older and site and _FULL_SITE_RULE.search(body):
            priority["site_branches"].append(row)
        elif role == "admission_unit" and _JUNIOR_COLLEGE_RULE.search(body):
            if self_study_materials:
                continue
            if ordinary_qualification and (own_unit or "章程" in question):
                priority["junior_college"].append(row)
        candidates.append(row)
    return candidates, priority
