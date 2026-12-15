"""Validate only archived college captures and prepare a replayable batch."""
from pathlib import Path
import sys,json,re,hashlib,sqlite3,argparse,gzip,os
from collections import Counter
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
os.environ.setdefault('SWPURAG_PDF_POSITION_CACHE',str(ROOT/'data/local/college-expansion/pdf-positions'))
from swpurag.capture import read_archive
from swpurag.html import TreeParser,decode_html,elements,plain_text,blocks,extract
from swpurag.ingest import extract_document,import_capture
from swpurag.collect import write_json
from swpurag.college_info import PUBLIC_PROGRAMS
from swpurag.store import Store
OUT=ROOT/'samples/college-expansion'
PARSER_HASH=hashlib.sha256(b''.join(p.read_bytes() for p in sorted((ROOT/'swpurag').glob('*.py')))).hexdigest()

def parse_validated(body,receipt,sample):
    if sample.get('format')!='pdf':return extract_document(body,receipt.get('charset'),sample)
    key=hashlib.sha256(json.dumps(dict(raw=receipt['raw_sha256'],sample=sample,parser=PARSER_HASH),ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    path=ROOT/'data/local/college-expansion/validated-extractions'/(key+'.json.gz')
    if path.exists():
        try:
            value=json.loads(gzip.decompress(path.read_bytes()))
            payload=json.dumps(value['result'],ensure_ascii=False,sort_keys=True).encode()
            if value['key']==key and hashlib.sha256(payload).hexdigest()==value['result_sha256']:
                return value['result']
        except (OSError,ValueError,KeyError):pass
    result=extract_document(body,receipt.get('charset'),sample)
    payload=json.dumps(result,ensure_ascii=False,sort_keys=True).encode()
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_bytes(gzip.compress(json.dumps(dict(key=key,result=result,result_sha256=hashlib.sha256(payload).hexdigest()),ensure_ascii=False).encode()))
    return result

def selector(nodes,faculty=False):
    choices=[]
    ids=Counter(n.attrs.get('id') for n in nodes if n.attrs.get('id'))
    classes=Counter(v for n in nodes for v in n.attrs.get('class','').split())
    for n in nodes:
        if n.tag not in ('div','article','section','main','td','table'):continue
        content=plain_text(n);size=len(re.sub(r'\s+','',content))
        if size<45:continue
        selectors=[]
        ident=n.attrs.get('id','')
        if ids.get(ident)==1 and re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9-]*',ident):selectors.append('#'+ident)
        selectors.extend('.'+c for c in n.attrs.get('class','').split() if classes[c]==1 and re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9-]*',c))
        for s in selectors:
            if re.search(r'vsb_content|v_news_content',s):score=100000
            else:
                score=0
                if s=='#page':score+=3500
                if re.search(r'content|con|detail|article|text|intro|nr|teacher|zwnr',s,re.I):score+=1500
                if re.search(r'研究方向|研究领域|电子邮件|教育经历|工作经历|个人简介|Email|E-mail',content,re.I):score+=1200 if faculty else 100
                if re.search(r'copyright|版权所有|学校首页|网站导航',content,re.I):score-=10000
                if '首页' in content[:100] and '师资队伍' in content[:200]:score-=2000
                alen=sum(len(plain_text(a)) for a in elements(n) if a.tag=='a')
                if alen/max(size,1)>.35:score-=3000
                score-=size*.02
            choices.append((score,s,n))
    if not choices:raise ValueError('没有唯一且可定位的正文容器')
    score,s,node=max(choices,key=lambda x:x[0])
    if score<0:raise ValueError('候选容器主要是导航或链接，未证明存在有效正文')
    return s,node

def title_for(nodes):
    meta=next((n.attrs.get('content','') for n in nodes if n.tag=='meta' and n.attrs.get('name','').lower()=='pagetitle'),'')
    browser=next((plain_text(n).strip() for n in nodes if n.tag=='title'),'')
    return (meta or browser.split('-')[0]).strip(),browser

def kind_for(title,fallback):
    if re.search(r'领导|院长|书记',title):return 'leadership'
    if re.search(r'培养方案|毕业要求|人才培养|课程体系',title):return 'curriculum'
    if re.search(r'学位授权|学科概况|学位点|学科介绍',title):return 'degree'
    if re.search(r'推免|免试',title):return 'recommendation'
    if re.search(r'复试|调剂',title):return 'retest'
    if '博士' in title and '招生' in title:return 'doctorate'
    if re.search(r'专业介绍|专业设置|专业简介',title):return 'program'
    if '招生' in title:return 'admission'
    if '团队' in title:return 'team'
    return fallback if fallback not in ('retest','recommendation','curriculum') else fallback

def prepare():
    plan=json.loads((OUT/'discovery.json').read_text(encoding='utf-8'))
    captures=json.loads((OUT/'all-captures.json').read_text(encoding='utf-8'))
    byurl={r['url']:r for r in captures}
    with sqlite3.connect(f'file:{ROOT}/data/corpus.sqlite3?mode=ro',uri=True) as baseline:
        known=dict(baseline.execute('select d.url,v.topic from documents d join versions v on v.id=d.current_version_id'))
        sources={r[0]:r[1] for r in baseline.execute("select path_prefix,source_key from sources where host='www.swpu.edu.cn'")}
    pages=[];issues=[];inventory=[]
    for position,row in enumerate(plan,1):
        if position%200==0:print('validated candidates',position,flush=True)
        url=row['url'];receipt=byurl.get(url)
        if not receipt:continue
        fmt='pdf' if row['mode']=='pdf' else 'html'
        sample=dict(id='college-'+hashlib.sha256(url.encode()).hexdigest()[:18],url=url,host='www.swpu.edu.cn',
              source_key=('graduate-catalog-attachments' if '/virtual_attach_file.vsb' in url else row['slug']+'-public-html'),
              path_prefix=('/virtual_attach_file.vsb' if '/virtual_attach_file.vsb' in url else '/'+row['slug']+'/'),
              unit='西南石油大学'+row['college'],topic='faculty' if row['mode']=='profile' else 'college_info',
              page_type='教师简介' if row['mode']=='profile' else row['title'],minimum_body_chars=50,
              discovered_from=row['discovered_from'],collection='college-expansion-2026-12-08')
        sample['source_key']=sources.get(sample['path_prefix'],sample['source_key'])
        if row['slug']=='ipv':sample['unit']='西南石油大学光伏产业技术研究院'
        try:
            if row['mode'] in ('article','pdf') and re.search(r'新增.*[硕博]导.*遴选|岗位资格审定|教师评聘|会议室.*智慧屏|智慧屏使用指南|工作会|研讨会|交流会|座谈会|论坛|获奖|总结会',row['title']):
                raise ValueError('教师岗位遴选或内部会议设备资料，不属于本轮学生服务和教师简介范围')
            if row['mode']=='pdf' and re.search(r'录取名单|复试名单|调剂名单|考生成绩|成绩公示|人员公示|拟录取',title:=row['title']):
                raise ValueError('人员名单或成绩公示不属于本轮公开规则范围')
            if receipt.get('error') or receipt.get('http_status')!=200:raise ValueError(receipt.get('error','未取得正文'))
            body=read_archive(ROOT/'data',receipt,fmt)
            title=row['title'];whole='';images=[]
            if fmt=='html':
                tree=TreeParser();tree.feed(decode_html(body,receipt.get('charset')));tree.close();nodes=list(elements(tree.root))
                actual,browser=title_for(nodes)
                if '系统提示' in browser or '您无权访问此页面' in plain_text(tree.root):raise ValueError('权限提示页')
                sel,region=selector(nodes,row['mode']=='profile')
                whole=plain_text(region)
                if re.match(r'^内容更新中',whole) or whole.strip() in ('暂无内容','内容更新中...'):raise ValueError('占位内容')
                images=[n.attrs.get('src') for n in elements(region) if n.tag=='img' and n.attrs.get('src')]
                sample['body_selector']=sel;title=actual
                if row['mode']=='faculty_dir':raise ValueError('教师栏目只用于发现，不以名录代替简介')
                if row['mode']=='content_dir':
                    linked=sum(len(plain_text(n)) for n in elements(region) if n.tag=='a')
                    if linked/max(1,len(whole))>.35:raise ValueError('列表页仅用于发现，未作为正文入库')
                    if re.search(r'共\d+条|首页.*尾页',whole) and '/info/' not in url:raise ValueError('栏目分页列表')
                if row['mode']=='profile':
                    person=re.sub(r'\s+','',actual)
                    hint=re.sub(r'教师简介|导师简介','',re.sub(r'\s+','',row['title']))
                    if re.fullmatch(r'[\u4e00-\u9fff·]{2,12}(?:[（(].{1,8}[）)])?',hint) and hint in re.sub(r'\s+','',browser+whole):person=hint
                    person=re.sub(r'(?:老师|教师)(?:简介)?$','',person)
                    if not re.fullmatch(r'[\u4e00-\u9fff·]{2,12}(?:[（(].{1,8}[）)])?|[A-Za-z][A-Za-z .-]{2,60}',person) or re.search(r'学院|教研|师资|简介|名录|名单|工程|科学|研究所',person):raise ValueError('未核实到单一教师姓名：'+actual)
                    sample.update(title_override=person,verified_browser_title=browser,profile_schema='multi_college_v1',
                                  directory_category=row.get('category') or '官网教师/导师简介')
                    if len(re.sub(r'\s+','',whole))<70:raise ValueError('简介文字不足，可能主要为图片或空白')
                    if re.search(r'教学秘书|教学干事|行政干事',whole[:500]) and not re.search(r'研究方向|研究领域|主讲课程',whole):raise ValueError('行政或教学管理岗位，未证实属于教师简介范围')
                published=next((n.attrs.get('content','') for n in nodes if n.tag=='meta' and n.attrs.get('name','').lower()=='pubdate'),'')
                if re.match(r'\d{4}-\d{2}-\d{2}',published):sample['published_at']=published[:10]
                sample['date_labels']={'updated_at':'更新时间'}
            else:
                sample.update(format='pdf',pdf_layout='public_text',title_hint=title)
                print('Parsing PDF',title,flush=True)
                # Inspect the first original page for explicit title/version, never infer a cohort from upload date.
                import pdfplumber
                from io import BytesIO
                with pdfplumber.open(BytesIO(body)) as pdf:
                    sample['pdf_page_count']=len(pdf.pages)
                    whole='\n'.join((p.extract_text() or '') for p in pdf.pages[:2])
                if len(re.sub(r'\s+','',whole))<60:raise ValueError('PDF前两页无足够文本，扫描或损坏文件需另行处理')
            if sample['topic']=='college_info':
                scope_title=title+' '+row['title']
                years=[int(y) for y in re.findall(r'(?<!\d)(20\d{2})(?=\s*[年级版])',scope_title)]
                if fmt=='pdf' and not years:
                    years=[int(y) for y in re.findall(r'(?<!\d)(20\d{2})(?=\s*[级版])',whole[:1600])]
                programs=[p for p in PUBLIC_PROGRAMS if p in re.sub(r'\s+','',scope_title)]
                clean_title=re.sub(r'20\d{2}\s*[年级版]',' ',scope_title)
                named_program=re.search(r'([\u4e00-\u9fff]{2,18})(?:专业(?:[（(][^）)]*[）)])?(?:人才)?培养方案|(?:硕士|博士)(?:研究生)?培养方案)',clean_title)
                if named_program and not re.search(r'学院|研究生|全日制|学位|本科|本专业',named_program[1]):
                    programs.append(named_program[1])
                programs=list(dict.fromkeys(programs))
                if not programs and fmt=='pdf':programs=[p for p in PUBLIC_PROGRAMS if p in re.sub(r'\s+','',whole[:650])]
                kind=kind_for(scope_title,row['kind'])
                sample['college_scope']=dict(college=row['college'],kind=kind,programs=programs,
                    applicable_years=sorted(set(years)),publication_url=row['discovered_from'][0] if row['mode']=='pdf' and row['discovered_from'] else url,
                    campus='南充' if '南充校区' in title else None,document_level='研究生' if re.search(r'硕士|博士|研究生',scope_title) else ('本科' if '本科' in scope_title else None))
                kinds=[kind]
                if re.search(r'培养方案',scope_title+whole[:1000]):kinds.append('curriculum')
                if programs and any(p in title for p in programs) and not re.search(r'招生|复试|推免|规定|办法|通知',title):kinds.append('program')
                sample['college_scope']['kinds']=list(dict.fromkeys(kinds))
                sample['college_scope']['semester']=next((s for s in ('春季','秋季') if s in scope_title),None)
                sample['college_scope']['publisher']=sample['unit']
                sample['college_scope']['cohort_years']=sorted({int(y) for y in re.findall(r'(20\d{2})\s*(?:年级|级)',scope_title)})
                sample['college_scope']['version_years']=sorted({int(y) for y in re.findall(r'(20\d{2})\s*(?:年版|版)',scope_title)})
                level_text=scope_title+whole[:1200]
                if kind in ('recommendation','retest','doctorate','admission','degree') or re.search(r'硕士|博士|研究生',scope_title):sample['college_scope']['document_level']='研究生'
                elif re.search(r'本科|学士',level_text):sample['college_scope']['document_level']='本科'
                elif re.search(r'硕士|博士|研究生',level_text):sample['college_scope']['document_level']='研究生'
                sample['college_scope']['study_mode']='非全日制' if '非全日制' in scope_title else ('全日制' if '全日制' in scope_title else None)
                from_year=re.search(r'(20\d{2})级起(?:执行|实施|适用)',scope_title)
                if from_year:sample['college_scope']['applies_from_year']=int(from_year[1])
            resolved,chunks,dates=parse_validated(body,receipt,sample)
            sample.update(dates,verified_title=resolved,extracted_blocks=len(chunks))
            count=sum(len(re.sub(r'\s+','',c['text'])) for c in chunks)
            if count<70:raise ValueError('有效正文不足70字符，链接或空白信息不入库')
            pages.append(sample)
            inventory.append(dict(url=url,college=row['college'],decision='admit',title=resolved,topic=sample['topic'],
                format=fmt,body_chars=count,chunks=len(chunks),selector=sample.get('body_selector'),images_not_indexed=len(images),raw_sha256=receipt['raw_sha256']))
        except Exception as error:
            issue=dict(url=url,college=row['college'],title=row['title'],mode=row['mode'],reason=str(error))
            issues.append(issue);inventory.append(dict(issue,decision='hold'))
    write_json(OUT/'pages.json',pages)
    write_json(OUT/'captures.json',[byurl[s['url']] for s in pages])
    write_json(OUT/'issues.json',issues);write_json(OUT/'inventory.json',inventory)
    print(json.dumps(dict(accepted=len(pages),chunks=sum(p['extracted_blocks'] for p in pages),topics=dict(Counter(p['topic'] for p in pages)),
          by_college=dict(Counter(r['college'] for r in inventory if r['decision']=='admit')),held=len(issues),existing=sum(r['decision']=='existing' for r in inventory)),ensure_ascii=False),flush=True)

if __name__=='__main__':prepare()
