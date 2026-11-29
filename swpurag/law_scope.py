"""Keep law-degree entry requirements separate from catalog exam subjects."""

import re

from .store import _search_text


LAW_PRIOR_STUDY_REQUEST = "请问您报考前所学专业是法学还是非法学？如果已获得法学第二学士学位，也请说明。"

_LAW_PROGRAM = re.compile(r"法律(?:硕士|\((?:非)?法学\))|法硕|(?<!\d)03510[12](?!\d)")
_SUBJECT_REQUEST = re.compile(r"科目|专业课|(?<!报)考(?:什么|哪|啥)|第[一二三四1234]门")
_QUALIFICATION = re.compile(
    r"报考(?:条件|资格|要求|限制)|(?:报考|报名)前|(?:所学|原|前置|本科)专业|本科(?:是|为|读|学)|第二学士学位"
)
_OPTION = re.compile(
    r"(?:该|应该|到底|怎么|如何)(?:选|报)|(?:选|报)(?:哪(?:一)?[个项类种]|哪边|哪门)|"
    r"(?:能(?:不能|否)?|可(?:不可以|以|否))报(?:考|名)?|报(?:考|名)?得了|我.{0,8}(?:适合|符合|属于)"
)
_PERSONAL = re.compile(r"我(?!校)|本人|自己")
_LAW_SECOND_DEGREE = re.compile(r"(?:已(?:经)?(?:获得|取得|拿到|有)|获得了|取得了|拿到了|我(?:持)?有)法学第二学士学位")
_PREVIOUS_FIELD = re.compile(
    r"(?:报考前|报名前|本科|此前|之前|原先|原来)(?:的|所学|所读|专业|是|为|读的|学的|读|学){0,5}"
    r"(非法学|法学)(?:专业)?"
)
_OTHER_FIELD = re.compile(r"(?:和|或|与|还是|、|/)(?:非)?法学")
_LAW_CODES = {"法学": "035102", "非法学": "035101"}
_LAW_VARIANT = re.compile(r"法律(?:硕士)?\((法学|非法学)\)|(?<!\d)(03510[12])(?!\d)")
_LAW_RULE = re.compile(r"报考法律\((法学|非法学)\)专业学位的,?须符合第十条中的各项要求")


def law_program_codes(question):
    """Match explicit law-degree variants by their official name or program code."""
    query = re.sub(r"\s+", "", _search_text(question))
    return {code or _LAW_CODES[field] for field, code in _LAW_VARIANT.findall(query)}


def law_qualification(question, *, allow_subjects=False):
    """Return the eligibility scope only when the question asks how to qualify or choose."""
    query = re.sub(r"\s+", "", _search_text(question))
    choice = _OPTION.search(query)
    if (not _LAW_PROGRAM.search(query) or (not allow_subjects and _SUBJECT_REQUEST.search(query))
            or not (choice or _QUALIFICATION.search(query))):
        return None

    prior = None
    if _LAW_SECOND_DEGREE.search(query):
        prior = "second_law_degree"
    else:
        fields = {match[1] for match in _PREVIOUS_FIELD.finditer(query) if not _OTHER_FIELD.match(query, match.end())}
        if len(fields) == 1:
            prior = "non_law" if "非法学" in fields else "law"

    scope = {"law_qualification": True, "prior_study": prior}
    if codes := law_program_codes(query):
        scope["law_program_codes"] = sorted(codes)
    # 只有替本人选择时才需补充学历背景。一般报考条件可直接引用公开条款。
    if prior is None and choice and _PERSONAL.search(query):
        scope["clarification"] = LAW_PRIOR_STUDY_REQUEST
    return scope


def law_qualification_rows(rows, scope=None):
    """Match the applicable rules by their text and authority."""
    codes = (scope or {}).get("law_program_codes")
    return [row for row in rows if row.get("role") == "admission_unit" and "招生章程" in row["title"]
            and (match := _LAW_RULE.search(re.sub(r"\s+", "", _search_text(row["text"]))))
            and (not codes or _LAW_CODES[match[1]] in codes)]
