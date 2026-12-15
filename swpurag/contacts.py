"""从通讯录原文提取电话和信箱，同时保留原写法与来源位置。"""

import re
import unicodedata


EXCLUDED = re.compile(r'幼儿园|资产经营有限公司')
EMAIL = re.compile(r'[A-Za-z0-9.!#$%&\'*+/=?^_`{|}~-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
PHONE = re.compile(r'(?<![\dA-Za-z])(?:0\d{2,3}[- ]?\d{7,8}|1[3-9]\d{9}|\d{7,8})(?:\s*(?:转|-)\s*\d{1,6})?(?!\d)')
RULE = 'user-confirmed-830-local-add-028-v1'


def compact(text):
    return re.sub(r'[\s、,，。.…·：:（）()/\\-]', '', unicodedata.normalize('NFKC', text)).casefold()


def clean_label(text):
    return re.sub(r'[.…．]{2,}', '', unicodedata.normalize('NFKC', text)).strip(' \n\t:：')


def normalize_phone(raw):
    """Only the user-confirmed eight-digit 830 rule adds an area code."""
    value = re.sub(r'\s+', '', unicodedata.normalize('NFKC', raw))
    match = re.fullmatch(r'(830\d{5})((?:转|-)\d{1,6})?', value)
    if match:
        return dict(raw=raw, normalized='028' + value, normalization_rule=RULE,
                    rule_basis='用户确认的区号补全规则', derived=True)
    return dict(raw=raw, normalized=value.replace('-', '') if re.fullmatch(r'0\d{2,3}-\d{7,8}', value) else value,
                normalization_rule='format-only' if '-' in value and value.startswith('0') else 'unchanged',
                rule_basis='原文已含区号或不符合830八位补全规则', derived=False)


def annotate(chunks, sample, body, charset):
    from .html import TreeParser, decode_html, elements, plain_text
    if EXCLUDED.search(sample['contact_unit']):
        raise ValueError('Excluded contact directory unit')
    tree = TreeParser(); tree.feed(decode_html(body, charset)); tree.close()
    by_line = {}
    for node in elements(tree.root):
        by_line.setdefault(node.line, []).append(node)
    section, section_paragraph, section_line = '', None, None
    for chunk in chunks:
        text = chunk['text']; locator = chunk['locator']
        nodes = [n for n in by_line.get(locator['line'], ()) if n.tag == 'tr' and n.column == locator['column']]
        cells = [n for n in nodes[0].children if getattr(n, 'tag', None) in ('td', 'th')] if nodes else []
        if cells:
            values = [plain_text(n) for n in cells]
            label = clean_label(values[0]); value = '\n'.join(values[1:])
        else:
            match = re.search(r'(?:[…．.]{2,}|\s+(?=\d{7,}))', text)
            if match:
                label = clean_label(text[:match.start()]); value = text[match.end():].lstrip('…．. ')
            else:
                label, value = clean_label(text), ''
        channels = []
        phone_value = EMAIL.sub(lambda m: ' ' * len(m.group()), value)
        for match in PHONE.finditer(phone_value):
            raw = match.group()
            item = normalize_phone(raw)
            item['kind'] = 'fax' if '传真' in compact(label) else 'phone'
            channels.append(item)
        channels.extend(dict(kind='email', raw=m.group(), normalized=m.group(), derived=False,
                             normalization_rule='unchanged') for m in EMAIL.finditer(value))
        # A colspan section heading has no contact value. Blank table values are not headings.
        header = not channels and (len(cells) == 1 or (not cells and not value))
        if header:
            section, section_paragraph, section_line = label, locator['paragraph'], locator['line']
        campus_text = sample['contact_unit'] + ' ' + section + ' ' + label
        campus = '南充' if '南充' in campus_text else '成都' if '成都' in campus_text else None
        locator['contact_scope'] = dict(unit=sample['contact_unit'], office=label, section=section,
            section_paragraph=section_paragraph, section_line=section_line, campus=campus,
            is_header=header, channels=channels, value_raw=value,
            excluded=bool(EXCLUDED.search(label + section)), schema_version=1)
