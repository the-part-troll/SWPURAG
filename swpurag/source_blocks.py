"""Bound new heterogeneous HTML blocks without losing the original element locator."""
import re

def segment_blocks(chunks,maximum=1200):
    result=[]
    for source in chunks:
        text=source['text'];parts=[]
        while len(text)>maximum:
            choices=[text.rfind(mark,maximum//2,maximum) for mark in ('\n','。','；',';')]
            cut=max(choices)
            cut=cut+1 if cut>=0 else maximum
            parts.append(text[:cut].strip());text=text[cut:]
        if text.strip():parts.append(text.strip())
        for segment,part in enumerate(parts,1):
            locator=dict(source['locator'])
            if len(parts)>1:locator.update(source_paragraph=locator.get('paragraph'),segment=segment)
            result.append(dict(text=part,locator=locator))
    for number,chunk in enumerate(result,1):chunk['locator']['paragraph']=number
    chunks[:]=result
