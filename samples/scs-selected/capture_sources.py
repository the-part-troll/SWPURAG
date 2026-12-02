"""Capture the approved entries and their directly embedded PDF files into a new batch."""
import argparse
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urljoin,urlsplit
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from swpurag.capture import capture,read_archive
from swpurag.collect import write_json
from swpurag.html import decode_html
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--output',type=Path,required=True)
args=parser.parse_args()
if args.output.exists():parser.error('Use a new output folder to preserve existing batches.')
args.output.mkdir(parents=True)
scope=json.loads((ROOT/'samples/scs-selected/input-scope.json').read_text(encoding='utf-8'))
entries=[];attachments=[]
for url in scope['urls']:
    receipt=capture(dict(url=url,host='www.swpu.edu.cn',path_prefix=urlsplit(url).path),ROOT/'data')
    entries.append(receipt);write_json(args.output/'html-captures.json',entries);time.sleep(1)
    if receipt.get('error'):continue
    text=decode_html(read_archive(ROOT/'data',receipt,'html'),receipt.get('charset'))
    links=list(dict.fromkeys(urljoin(url,v) for v in re.findall(r"[\"']([^\"']+\.pdf(?:\?[^\"']*)?)[\"']",text,re.I)))
    for link in links:
        parts=urlsplit(link)
        if parts.scheme!='https' or parts.netloc!='www.swpu.edu.cn' or parts.path!='/virtual_attach_file.vsb':continue
        result=capture(dict(url=link,host=parts.netloc,path_prefix=parts.path,format='pdf'),ROOT/'data')
        attachments.append(dict(result,publication_url=url))
        write_json(args.output/'attachment-captures.json',attachments);time.sleep(1)
print('Entry receipts',len(entries),'Attachment receipts',len(attachments))
print('Review titles, versions, dates and attachment replacements before importing this new batch.')
