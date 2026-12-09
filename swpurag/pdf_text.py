"""Positioned text and table extraction for public plans and notices."""
from io import BytesIO
import re
import os
import json
import gzip
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile


def _extract_pdf_text(body,sample):
    import pdfplumber
    chunks=[]
    with pdfplumber.open(BytesIO(body)) as pdf:
        for page_number,page in enumerate(pdf.pages,1):
            tables=page.find_tables()
            boxes=[t.bbox for t in tables]
            def outside(obj):
                x=(obj.get('x0',0)+obj.get('x1',0))/2
                y=(obj.get('top',0)+obj.get('bottom',0))/2
                return not any(a<=x<=c and b<=y<=d for a,b,c,d in boxes)
            lines=page.filter(outside).extract_text_lines(x_tolerance=2,y_tolerance=3,return_chars=False)
            group=[]
            def flush():
                if not group:return
                chunks.append(dict(text='\n'.join(r['text'] for r in group),locator=dict(kind='pdf',page=page_number,bbox=[round(v,3) for v in (min(r['x0'] for r in group),group[0]['top'],max(r['x1'] for r in group),group[-1]['bottom'])],bbox_origin='top-left',bbox_unit='pt',row_type='text')))
                group.clear()
            for line in lines:
                text=line['text'].strip()
                if not text or re.fullmatch(r'[-—\s]*\d{1,3}[-—\s]*',text):continue
                # Keep readable source paragraphs and section boundaries within each original page.
                if group and (re.match(r'^[一二三四五六七八九十]+[、．.]',text) or sum(len(r['text']) for r in group)+len(text)>900):flush()
                group.append(line)
            flush()
            for table_number,table in enumerate(tables,1):
                values=table.extract(x_tolerance=2,y_tolerance=3)
                previous={}
                header='\n'.join(v for v in values[0] if v) if values else ''
                for row_number,(values_row,geometry) in enumerate(zip(values,table.rows),1):
                    cells={}
                    for column,(value,bbox) in enumerate(zip(values_row,geometry.cells),1):
                        if value and bbox:
                            cell=dict(text=value,page=page_number,row=row_number,bbox=[round(v,3) for v in bbox])
                            previous[column]=cell;cells[str(column)]=cell
                        elif bbox is None and column in previous:
                            cell=previous[column]
                            if cell['bbox'][1]<=geometry.bbox[1] and cell['bbox'][3]>=geometry.bbox[3]:cells[str(column)]=cell
                        elif bbox is not None:previous.pop(column,None)
                    text='\n'.join(c['text'] for c in cells.values())
                    if not text.strip():continue
                    if row_number>1 and header:text=header+'\n'+text
                    chunks.append(dict(text=text,locator=dict(kind='pdf',page=page_number,table=table_number,row=row_number,bbox=[round(v,3) for v in geometry.bbox],bbox_origin='top-left',bbox_unit='pt',cells=cells,row_type='table')))
            page.close()
    if not chunks:raise ValueError('PDF没有可定位的文本，需单独处理扫描件')
    return chunks


def extract_pdf_text(body,sample):
    from pdfminer.psparser import PSException
    from pdfplumber.utils.exceptions import MalformedPDFException, PdfminerException
    try:
        cache_dir = os.environ.get('SWPURAG_PDF_POSITION_CACHE')
        chunks = None
        cache_path = None
        if cache_dir:
            # Cache only source text and geometry. College/year/person scopes are applied afresh.
            raw_digest = hashlib.sha256(body).hexdigest()
            parser_digest = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            cache_path = Path(cache_dir) / (raw_digest + '-' + parser_digest + '.json.gz')
            try:
                record = json.loads(gzip.decompress(cache_path.read_bytes()))
                encoded = json.dumps(record['chunks'],ensure_ascii=False,sort_keys=True).encode()
                if (record['raw_sha256']==raw_digest and record['parser_sha256']==parser_digest
                        and hashlib.sha256(encoded).hexdigest()==record['chunks_sha256']):
                    chunks=record['chunks']
            except (OSError,ValueError,KeyError,EOFError):
                pass
        if chunks is None:
            chunks = _extract_pdf_text(body,sample)
            if cache_path:
                temporary=None
                try:
                    cache_path.parent.mkdir(parents=True,exist_ok=True)
                    encoded=json.dumps(chunks,ensure_ascii=False,sort_keys=True).encode()
                    record=dict(raw_sha256=raw_digest,parser_sha256=parser_digest,
                                chunks_sha256=hashlib.sha256(encoded).hexdigest(),chunks=chunks)
                    with NamedTemporaryFile(dir=cache_path.parent,delete=False) as stream:
                        temporary=Path(stream.name)
                        stream.write(gzip.compress(json.dumps(record,ensure_ascii=False).encode()))
                    os.replace(temporary,cache_path)
                except OSError:
                    pass
                finally:
                    if temporary and temporary.exists():
                        try:temporary.unlink()
                        except OSError:pass
        from .college_info import annotate
        annotate(chunks,sample)
        return sample['title_hint'],chunks,{}
    except (PSException,MalformedPDFException,PdfminerException) as error:
        raise ValueError('PDF文件无法解析：'+str(error)) from error
