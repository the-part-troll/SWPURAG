from pathlib import Path
import json,sys,time,re
from urllib.parse import urljoin,urlsplit
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from swpurag.capture import capture,read_archive
from swpurag.html import TreeParser,decode_html,elements,plain_text,find_region
from swpurag.collect import write_json
OUT=ROOT/'samples/official-contacts'
receipts=json.loads((OUT/'captures-all.json').read_text(encoding='utf-8'));byurl={r['url']:r for r in receipts}
rooturl='https://www.swpu.edu.cn/dzb/index/dhyx.htm'
tree=TreeParser();tree.feed(decode_html(read_archive(ROOT/'data',byurl[rooturl],'html'),None));tree.close()
entries={}
for node in elements(tree.root):
    if node.tag!='a':continue
    url=urljoin(rooturl,node.attrs.get('href',''));name=plain_text(node).strip()
    if urlsplit(url).hostname=='www.swpu.edu.cn' and re.fullmatch('/dzb/info/1031/[0-9]+.htm',urlsplit(url).path):
        entries[url]=dict(url=url,name=name,excluded=bool(re.search('幼儿园|资产经营有限公司',name)))
write_json(OUT/'directory.json',list(entries.values()))
print('directory',len(entries),'excluded',sum(e['excluded'] for e in entries.values()),flush=True)
for e in entries.values():
    if e['excluded']:continue
    url=e['url']
    if url not in byurl:
        r=capture(dict(url=url,host='www.swpu.edu.cn',path_prefix='/dzb/'),ROOT/'data')
        byurl[url]=r;receipts.append(r);write_json(OUT/'captures-all.json',receipts);time.sleep(1)
    r=byurl[url];print(e['name'],r.get('http_status'),r.get('error',''),flush=True)
summaries=[]
for e in entries.values():
    if e['excluded']:continue
    r=byurl[e['url']]
    if r.get('error') or r.get('http_status')!=200:summaries.append(dict(e,error=r));continue
    tree=TreeParser();tree.feed(decode_html(read_archive(ROOT/'data',r,'html'),r.get('charset')));tree.close();nodes=list(elements(tree.root))
    body=find_region(nodes,'#vsb_content')
    tables=[n for n in elements(body) if n.tag=='table']
    rows=[]
    for ti,t in enumerate(tables,1):
        for ri,tr in enumerate([n for n in elements(t) if n.tag=='tr'],1):
            cells=[dict(text=plain_text(n),rowspan=n.attrs.get('rowspan'),colspan=n.attrs.get('colspan')) for n in tr.children if getattr(n,'tag',None) in ('td','th')]
            rows.append(dict(table=ti,row=ri,line=tr.line,cells=cells))
    summaries.append(dict(e,title=next((plain_text(n) for n in nodes if n.tag=='title'),''),rows=rows,text=plain_text(body)))
write_json(OUT/'parsed-source.json',summaries)
print('finished',len(receipts),len(summaries),flush=True)
