#!/usr/bin/env python3
"""Deterministic valid PNG inputs; no model, image API, or padding."""
import base64,hashlib,json,struct,zlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
sha=lambda x:hashlib.sha256(x).hexdigest()
def png(i):
    rgb=hashlib.shake_256(f'anthropic-token-replay-v1-image-{i:02d}'.encode()).digest(480*480*3)
    def chunk(t,v):return struct.pack('!I',len(v))+t+v+struct.pack('!I',zlib.crc32(t+v)&0xffffffff)
    scan=b''.join(b'\0'+rgb[j:j+1440] for j in range(0,len(rgb),1440))
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!IIBBBBB',480,480,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(scan,9))+chunk(b'IEND',b'')
def freeze(out):
    out=Path(out);out.mkdir(exist_ok=False,parents=True)
    rows=[]
    for i in range(1,18):
        r={'turn':i,'message':f'ROW3_IMAGE_{i:02d}' if i<=15 else f'ROW3_PLAIN_{i:02d}','idempotencyKey':f'row3-turn-{i:02d}'}
        if i<=15:
            raw=png(i);name=f'row3-{i:02d}.png';(out/name).write_bytes(raw)
            r.update(file=name,mimeType='image/png',bytes=len(raw),base64Bytes=len(base64.b64encode(raw)),sha256=sha(raw),pixelBytes=480*480*3)
        rows.append(r)
    # Identical sealed rig.events() bytes are materialized by the caller before versions.
    manifest={'schema':1,'width':480,'height':480,'rgb':True,'filter':0,'generatorSha256':sha(Path(__file__).read_bytes()),'turns':rows,'contextWindow':200000,'maxTokens':2048,'input':['text','image'],'imageTokenEstimateEach':2000,'expectedRequests':17,'hardRequestCeiling':19,'encodedImageRange':[800000,1000000]}
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest
if __name__=='__main__':
    import sys
    freeze(sys.argv[1])
