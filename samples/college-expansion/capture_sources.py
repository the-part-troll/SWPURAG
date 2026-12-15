"""Resume the user-approved college survey, preserving every discovery and capture."""
import argparse
from collections import Counter, deque
from datetime import datetime, timezone, timedelta
import hashlib
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from swpurag.capture import archive, capture, read_archive
from swpurag.collect import write_json
from swpurag.html import TreeParser, elements, plain_text, decode_html

CACHE = None
OUT = ROOT/'samples/college-expansion'
APPROVAL = OUT/'approved-scope.json'
NEWS = re.compile(r'召开|举行|开展|获奖|喜报|走访|慰问|签约|座谈|讲座|论坛|招聘|公示|录取名单|拟录取|复试名单|调剂名单|成绩公示|结果公示|遴选结果|奖学金评审|学术报告|竞赛获奖|毕业生合影')
RULE = re.compile(r'培养|方案|专业|毕业要求|学位|招生|推免|复试|调剂|报考|考试科目|开题|答辩|规定|办法|细则|制度|流程|指南|预约|开放|健身跑|体质|体测|保健班|测试|免测|补测|研究方向|学科|研究团队|科研团队|课程|通知|硕士|博士|实验室')
BAD_CATEGORY = re.compile(r'学工团队|管理团队|校机关|学院管理|办公室|教学干事|教学秘书|学生工作|行政|退休|离退休|机关')
NAME = re.compile(r'^[\u4e00-\u9fff·]{2,12}(?:[（(][\u4e00-\u9fff]{1,4}[）)])?$|^[A-Z][a-zA-Z .-]{2,60}$')

def norm(url, base):
    p=urlsplit(urljoin(base,url.strip()))
    if p.scheme not in ('http','https') or p.netloc.lower()!='www.swpu.edu.cn':return None
    if p.path.endswith(('.css','.js','.png','.jpg','.gif','.zip','.rar')):return None
    return urlunsplit(('https',p.netloc.lower(),p.path,p.query,''))

def tree_for(receipt):
    if receipt.get('error') or receipt.get('http_status')!=200:return None,[]
    body=read_archive(ROOT/'data',receipt,'html')
    t=TreeParser();t.feed(decode_html(body,receipt.get('charset')));t.close()
    return t,list(elements(t.root))

def links(nodes,base):
    result=[];seen=set()
    for n in nodes:
        if n.tag!='a' or not n.attrs.get('href'):continue
        url=norm(n.attrs['href'],base)
        if not url:continue
        label=re.sub(r'\s+',' ',plain_text(n)).strip(' -\t\n')
        if not label:
            label=n.attrs.get('title','') or ' '.join(x.attrs.get('alt','') for x in elements(n) if x.tag=='img')
        label=label.strip()
        if (url,label) not in seen:
            seen.add((url,label));result.append(dict(url=url,title=label,line=n.line))
    return result

def faculty_seed(row):return bool(re.search(r'教师|师资|导师|名单',row['title'])) and not re.search(r'招生|制度|办法|要求',row['title'])

def kind_for(title):
    if re.search(r'领导|院长|书记',title):return 'leadership'
    if re.search(r'培养方案|毕业要求|人才培养|课程体系',title):return 'curriculum'
    if re.search(r'学位授权|学科|学位点',title):return 'degree'
    if re.search(r'推免|免试',title):return 'recommendation'
    if '复试' in title or '调剂' in title:return 'retest'
    if '博士' in title and '招生' in title:return 'doctorate'
    if re.search(r'专业介绍|专业设置|专业简介',title):return 'program'
    if '招生' in title:return 'admission'
    if '团队' in title:return 'team'
    return 'policy'

def main():
    global CACHE
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--survey-cache',type=Path,help='Optional local cache from the original survey')
    args=parser.parse_args();CACHE=args.survey_cache
    OUT.mkdir(parents=True,exist_ok=True)
    approved=dict(files=json.loads(APPROVAL.read_text(encoding='utf-8'))['scope'])
    write_json(OUT/'approved-scope.json',dict(authorization='用户确认：不错，就按你的推荐收录范围来',scope=approved['files']))
    receipts=json.loads((OUT/'all-captures.json').read_text(encoding='utf-8')) if (OUT/'all-captures.json').exists() else []
    by_url={r['url']:r for r in receipts}
    plan=json.loads((OUT/'discovery.json').read_text(encoding='utf-8')) if (OUT/'discovery.json').exists() else []
    planned={r['url']:r for r in plan}
    queue=deque();queued=set();deferred=[]
    def enqueue(url,college,slug,mode,title,parent=None,depth=0,category=None):
        if url in queued:
            old=planned.get(url)
            if old and parent and parent not in old['discovered_from']:old['discovered_from'].append(parent)
            return
        queued.add(url)
        row=dict(url=url,college=college,slug=slug,mode=mode,title=title,depth=depth,
                 category=category,kind=kind_for(title),discovered_from=[parent] if parent else [])
        if url in planned:
            row=planned[url]
            if mode=='faculty_dir' and row['mode']=='profile':row['mode']='faculty_dir'
        else:planned[url]=row;plan.append(row)
        queue.append(row)
    for f in approved['files']:
        slug=urlsplit(f['home']).path.strip('/').split('/')[0]
        for r in f['recommendations']:
            if '暂缓' in r['status']:
                deferred.append(dict(college=f['college'],**r,reason='推荐清单明确暂缓'))
                continue
            enqueue(r['url'],f['college'],slug,'faculty_dir' if faculty_seed(r) else 'content_dir',r['title'])
        for r in f['examples']:
            mode='profile' if re.search(r'教师简介|导师简介',r['title']) else 'article'
            enqueue(r['url'],f['college'],slug,mode,r['title'])
    fetched=0;last=0
    while queue:
        row=queue.popleft();url=row['url']
        if url not in by_url:
            cache=CACHE/(hashlib.sha256(url.encode()).hexdigest()+'.json') if CACHE else None
            cached=json.loads(cache.read_text(encoding='utf-8')) if cache and cache.exists() else None
            if cached and cached.get('status')==200 and Path(cached.get('raw_file','_missing')).is_file():
                p=Path(cached['raw_file']);body=p.read_bytes()
                observed=datetime.fromtimestamp(p.stat().st_mtime,timezone(timedelta(hours=8))).isoformat(timespec='seconds')
                receipt=dict(url=url,final_url=url,http_status=200,fetched_at=observed,charset=None,
                             content_type='text/html',reuse='2026-12-08推荐核查原件',**archive(ROOT/'data',body))
            else:
                wait=1-(time.monotonic()-last)
                if wait>0:time.sleep(wait)
                last=time.monotonic()
                fmt='pdf' if row['mode']=='pdf' else 'html'
                receipt=capture(dict(url=url,host='www.swpu.edu.cn',path_prefix=urlsplit(url).path,format=fmt),ROOT/'data')
                fetched+=1
            by_url[url]=receipt;receipts.append(receipt)
            write_json(OUT/'all-captures.json',receipts)
        receipt=by_url[url]
        if receipt.get('error'):
            row['capture_error']=receipt['error'];continue
        if row['mode']=='pdf':continue
        tree,nodes=tree_for(receipt)
        title=next((plain_text(n) for n in nodes if n.tag=='title'),'')
        if '系统提示' in title or '您无权访问此页面' in plain_text(tree.root):
            row['capture_error']='页面权限提示';continue
        found=links(nodes,url)
        # Only directory pages discover new HTML; article recommendations never open arbitrary related news.
        if row['mode']=='faculty_dir':
            for a in found:
                p=urlsplit(a['url']);path=p.path
                if not path.startswith('/'+row['slug']+'/') or BAD_CATEGORY.search(a['title']):continue
                name=NAME.fullmatch(a['title']) and not re.search(r'首页|上一页|下一页|下一条|上一条|末页|学院|学校|教师|教授|讲师|研究员|助教|博士|硕士|学科|专业|教研|中心|团队|师资|名单|名录|工程|科学|设计|基础|力学|研究所|实验',a['title'])
                article='/info/' in path or re.search(r'/szdw[^/]*/.+/.+\.htm$',path)
                # Art faculty links can be image-only; the short URL text comes from the target's PageTitle.
                if article and (name or not a['title']):
                    enqueue(a['url'],row['college'],row['slug'],'profile',a['title'],url,row['depth']+1,row.get('category') or row['title'])
                elif (re.search(r'/szdw[^/]*/|/dsxx/|/yjsds/|/dsfc/',path)
                      and '/info/' not in path and row['depth']<5
                      and not re.search(r'/jcsz/|szgk|bssdszg',path)):
                    enqueue(a['url'],row['college'],row['slug'],'faculty_dir',a['title'],url,row['depth']+1,a['title'])
        elif row['mode']=='content_dir':
            seedpath=urlsplit(url).path
            for a in found:
                p=urlsplit(a['url']);path=p.path;label=a['title']
                functional=bool(re.search(r'^关于(?:开展|举行|组织).{0,45}(?:体质健康测试|体测|免测|补测|健身跑|毕业论文|开题|中期|学位论文|转专业|研究生复试)',label))
                if not path.startswith('/'+row['slug']+'/') or (NEWS.search(label) and not functional) or not RULE.search(label):continue
                if '南充' in label:continue
                if '/info/' in path:
                    years=[int(v) for v in re.findall(r'(?<!\d)(20\d{2})',label)]
                    if years and max(years)<2026 and re.search(r'招生|推免|复试|调剂|网上确认|报考',label):continue
                    if years and max(years)<2023 and re.search(r'通知|安排',label) and not re.search(r'方案|制度|规定|标准|细则|办法',label) and not functional:continue
                    enqueue(a['url'],row['college'],row['slug'],'article',label,url,row['depth']+1)
                elif row['depth']<2 and (path.startswith(seedpath[:-4]+'/') or
                     (path.rsplit('/',1)[0]==seedpath.rsplit('/',1)[0] and re.search(r'专业|学位|培养方案|团队',label))):
                    enqueue(a['url'],row['college'],row['slug'],'content_dir',label,url,row['depth']+1)
        # Direct attachments of admitted public material, with original publisher relationship.
        if row['mode'] not in ('faculty_dir','profile'):
            raw=decode_html(read_archive(ROOT/'data',receipt,'html'),receipt.get('charset'))
            attachment_links=[a for a in found if re.search(r'\.pdf(?:$|[?])',a['url'],re.I)]
            for value in re.findall(r'''["']([^"']+\.pdf(?:\?[^"']*)?)["']''',raw,re.I):
                target=norm(value,url)
                if target:attachment_links.append(dict(url=target,title=row['title']))
            for a in attachment_links:
                p=urlsplit(a['url'])
                if p.path!='/virtual_attach_file.vsb' and not p.path.startswith('/'+row['slug']+'/'):continue
                enqueue(a['url'],row['college'],row['slug'],'pdf',a['title'] or row['title'],url,row['depth']+1)
        if len(receipts)%20==0 or not queue:
            write_json(OUT/'discovery.json',plan)
            write_json(OUT/'deferred.json',deferred)
            print(json.dumps(dict(captured=len(receipts),network_requests=fetched,pending=len(queue),modes=dict(Counter(r['mode'] for r in plan))),ensure_ascii=False),flush=True)
    write_json(OUT/'discovery.json',plan);write_json(OUT/'deferred.json',deferred)
    print('DONE',len(plan),'URLs',fetched,'new requests',flush=True)

if __name__=='__main__':main()
