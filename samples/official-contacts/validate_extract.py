from pathlib import Path
import sys,json,re,collections
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from swpurag.ingest import extract_document
from swpurag.capture import read_archive
folder=ROOT/'samples/official-contacts'
pages=json.loads((folder/'pages.json').read_text(encoding='utf-8'));caps={r['url']:r for r in json.loads((folder/'captures.json').read_text(encoding='utf-8'))}
bad=[];count=0
for sample in pages:
    r=caps[sample['url']];_,chunks,_=extract_document(read_archive(ROOT/'data',r,'html'),r.get('charset'),sample)
    original=collections.Counter(s for c in chunks for s in re.findall(r'(?<!\d)\d{7,11}(?!\d)',c['text']))
    fields=collections.Counter(s for c in chunks for channel in c['locator']['contact_scope']['channels'] for s in re.findall(r'(?<!\d)\d{7,11}(?!\d)',channel['raw']))
    if original!=fields:bad.append(dict(unit=sample['contact_unit'],missing=dict(original-fields),extra=dict(fields-original)))
    count+=sum(len(c['locator']['contact_scope']['channels']) for c in chunks)
print(json.dumps(dict(channels=count,mismatches=bad),ensure_ascii=False))
assert not bad
