"""Native tool response and retained raw/storage qualification; no normalization."""
import base64,hashlib,json,re
from pathlib import Path
from analyze import spans,sha,exact_diff

def tool_response(path,turn):
 content={'type':'tool_use','id':f'synthetic-read-{turn:02d}','name':'read','input':{'path':path}}
 out=[{'type':'message_start','message':{'id':f'synthetic-tool-{turn}','type':'message','role':'assistant','model':'repro','content':[],'stop_reason':None,'stop_sequence':None,'usage':{'input_tokens':100,'output_tokens':0}}},{'type':'content_block_start','index':0,'content_block':{**content,'input':{}}},{'type':'content_block_delta','index':0,'delta':{'type':'input_json_delta','partial_json':json.dumps(content['input'])}},{'type':'content_block_stop','index':0},{'type':'message_delta','delta':{'stop_reason':'tool_use','stop_sequence':None},'usage':{'output_tokens':20}},{'type':'message_stop'}]
 return ''.join('event: '+e['type']+'\ndata: '+json.dumps(e)+'\n\n' for e in out).encode()

def walk(value,path=''):
 yield path,value
 if isinstance(value,dict):
  for k,v in value.items():yield from walk(v,path+'/'+str(k))
 elif isinstance(value,list):
  for i,v in enumerate(value):yield from walk(v,path+'/'+str(i))

def finish(run,version,manifest,rows,receipts,storage,compact,cli):
 capability=json.loads((run/'source-capability.json').read_text());profile=capability['profile']
 sources=[];dest=run/'published-source';dest.mkdir()
 entry=dest/'entrypoint';entry.mkdir();(entry/'openclaw.mjs').write_bytes(cli.read_bytes());assert sha(cli.read_bytes())==profile['entryPointSha256']
 for name,digest in profile['sources'].items():
  f=cli.parent/'dist'/name;raw=f.read_bytes();assert sha(raw)==digest
  target=dest/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
  sources.append({'file':name,'sha256':sha(raw),'bytes':len(raw),'retained':str(target)})
 (run/'reader-sources.json').write_text(json.dumps(sources,indent=2)+'\n')
 bounds={'normalInitialReader':profile['initialMaxBytes'],'settledToolFinalization':profile['settledMaxBytesAtFixtureBudget'],'maxEvents':profile['maxEvents'],'contextBudget':profile['contextWindow'],'bytesPerBudgetToken':8,'rule':profile['operation'],'verified':capability['qualified'],'sourceProfile':profile['id']}
 (run/'reader-bounds.json').write_text(json.dumps(bounds,indent=2)+'\n')
 stored=[]
 for f in (run/'final-durable').rglob('*.jsonl'):
  for lineindex,line in enumerate(f.read_text().splitlines()):
   try:e=json.loads(line)
   except ValueError:continue
   for p,v in walk(e):
    if isinstance(v,dict) and v.get('type')=='image':
     data=v.get('data') or v.get('source',{}).get('data');stored.append({'file':str(f),'line':lineindex+1,'path':p,'keys':list(v),'representation':'inline-base64' if data else 'reference-or-other','base64Bytes':len(data) if data else 0,'decodedSha256':sha(base64.b64decode(data)) if data else None,'blockWithoutData':{k:x for k,x in v.items() if k!='data'}})
    elif isinstance(v,str) and (v.startswith('media://') or v.startswith('artifact://')):stored.append({'file':str(f),'line':lineindex+1,'path':p,'representation':'reference','value':v})
 # Never copy large inline fields into the summary (original durable retained).
 for s in stored:
  if 'blockWithoutData' in s and isinstance(s['blockWithoutData'].get('source'),dict):s['blockWithoutData']['source']={k:v for k,v in s['blockWithoutData']['source'].items() if k!='data'}
 (run/'stored-image-content.json').write_text(json.dumps(stored,indent=2)+'\n')
 diffs=[]
 for a,b in zip(rows,rows[1:]):
  aa,af,_=spans((run/a['file']).read_bytes());bb,bf,_=spans((run/b['file']).read_bytes())
  if af!=bf:
   diffs.append({'left':a['file'],'right':b['file'],'first':exact_diff(af,bf,a['file']+'#first-message',b['file']+'#first-message'),'firstByteDelta':len(bf)-len(af),'expected37ByteMarkerRemoval':af.replace(b',"cache_control":{"type":"ephemeral"}',b'')==bf and len(af)-len(bf)==37})
 (run/'first-message-diffs.json').write_text(json.dumps(diffs,indent=2)+'\n')
 lost=[{'left':a['n'],'right':b['n'],'lostMarkers':list(set(a['sourceTurnMarkers'])-set(b['sourceTurnMarkers'])),'messageCountDrop':b['messageCount']<a['messageCount']} for a,b in zip(rows,rows[1:]) if set(a['sourceTurnMarkers'])-set(b['sourceTurnMarkers']) or b['messageCount']<a['messageCount']]
 crossed=any(s['turn']<=manifest['imageTurns'] and s['transcriptBytes']>bounds['normalInitialReader'] for s in storage)
 complete=len(rows)==manifest['expectedRequests'] and len(receipts)==len(manifest['turns']) and all(r['wait']['status']=='ok' for r in receipts)
 verdict='SETUP_UNQUALIFIED' if not complete or not bounds['verified'] else 'HISTORY_LOSS_OBSERVED' if lost else 'THRESHOLD_UNEXERCISED_EXTERNALIZED' if not crossed and any(x['representation']=='reference' for x in stored) else 'THRESHOLD_UNEXERCISED' if not crossed else 'NO_HISTORY_LOSS_AT_EXERCISED_BOUND'
 return {'version':version,'verdict':verdict,'requests':len(rows),'terminalOK':len(receipts),'sessionKey':'agent:main:main','readerBounds':bounds,'actualReaderBoundCrossedBeforePlain':crossed,'projectedEncodedFixtureVolume':manifest['nominalEncodedImageVolume'],'storedTranscriptBytes':storage[-1]['transcriptBytes'],'storedEventCount':storage[-1]['eventCount'],'storedInlineImages':sum(s['representation']=='inline-base64' for s in stored),'storedImageReferences':sum(s['representation']=='reference' for s in stored),'wireImageCounts':[len(r['images']) for r in rows],'firstMessageChanges':len(diffs),'expected37ByteMarkerRemovals':sum(d['expected37ByteMarkerRemoval'] for d in diffs),'realHistoryLoss':lost,'compactionQualifiedAbsent':compact['qualifiedAbsent'],'compactionEvidence':'compaction.json','sourceEvidence':'reader-sources.json','storedContentEvidence':'stored-image-content.json','externalProviderCalls':0,'usage':'synthetic100-input/20-output can affect compaction scheduling; no-compaction applies only to fixture, no real-provider/cost/cache-hit claims','qualification':'Only actual serialized transcript volume establishes reader-bound exercise; cumulative wire image volume is not persisted volume.'}
