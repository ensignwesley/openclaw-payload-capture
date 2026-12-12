#!/usr/bin/env python3
import hashlib,json,struct,zlib,sys
from pathlib import Path
sha=lambda x:hashlib.sha256(x).hexdigest()
def png(i):
 rgb=hashlib.shake_256(f'native-image-result-v1-{i}'.encode()).digest(576*576*3)
 def chunk(t,v):return struct.pack('!I',len(v))+t+v+struct.pack('!I',zlib.crc32(t+v)&0xffffffff)
 scan=b''.join(b'\0'+rgb[j:j+1728] for j in range(0,len(rgb),1728))
 return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!IIBBBBB',576,576,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(scan,9))+chunk(b'IEND',b'')
def freeze(out):
 out=Path(out);out.mkdir(parents=True,exist_ok=False);turns=[]
 for i in range(1,21):
  row={'turn':i,'message':f'ROW3_{"IMAGE" if i<=18 else "PLAIN"}_{i:02d}','idempotencyKey':f'native-image-v1-{i:02d}'}
  if i<=18:
   data=png(i);name=f'noise-{i:02d}.png';(out/name).write_bytes(data);row.update(file=name,bytes=len(data),base64Bytes=4*((len(data)+2)//3),sha256=sha(data))
  turns.append(row)
 manifest={'schema':1,'turns':turns,'imageTurns':18,'plainTurns':2,'contextWindow':200000,'maxTokens':2048,'input':['text','image'],'expectedRequests':38,'hardRequestCeiling':42,'generatorSha256':sha(Path(__file__).read_bytes()),'imageDimensions':[576,576],'nominalEncodedImageVolume':sum(r.get('base64Bytes',0) for r in turns),'scenario':'fake tool_use -> stock local read -> ordinary followup; never channel attachments'}
 (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
if __name__=='__main__':freeze(sys.argv[1])
