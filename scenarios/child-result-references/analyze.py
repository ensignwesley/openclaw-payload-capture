"""Read-only qualification; raw ASCII counts and every decoded string occurrence."""
import json
from pathlib import Path

def require(c,m):
 if not c:raise RuntimeError(m)
def occurrences(raw, marker, body):
 obj=json.loads(raw);found=[];keys=[]
 def walk(v,path='$',role=None):
  if isinstance(v,dict):
   role=v.get('role',role)
   for k,x in v.items():
    if marker in k:keys.append({'path':path,'key':k,'count':k.count(marker)})
    walk(x,path+'['+json.dumps(k)+']',role)
  elif isinstance(v,list):
   for i,x in enumerate(v):walk(x,f'{path}[{i}]',role)
  elif isinstance(v,str):
   start=0
   while (pos:=v.find(marker,start))>=0:
    found.append({'path':path,'role':role,'position':pos,'snippet':v[max(0,pos-180):pos+len(marker)+180],'bodyAtPosition':v.startswith(body,pos),'section':('system' if path.startswith('$["system"]') else 'schema' if path.startswith('$["tools"]') else 'message'),'nearbyAwaitingDelivery': 'Child results awaiting delivery' in v[max(0,pos-2500):pos]});start=pos+len(marker)
 walk(obj)
 return {'rawAsciiCount':raw.count(marker.encode('ascii')),'decodedJsonStringOccurrences':len(found),'keyOccurrences':keys,'occurrences':found,'fullBodyDecodedCount':sum(x['bodyAtPosition'] for x in found)}
def events(snapshot):
 return [(r['session_id'],r['seq'],json.loads(r.get('event_json') or r['decoded_event_json'])) for tables in snapshot.values() for r in tables.get('transcript_events',[]) if r.get('event_json') or r.get('decoded_event_json')]
def children(snapshot):
 return [json.loads(r['payload_json']) for tables in snapshot.values() for r in tables.get('subagent_runs',[])]
def qualified_batch(cs, ev, legacy):
 require(len(cs)==2,'registry must contain exactly two real children');ids={c['runId'] for c in cs};sessions={c['childSessionKey'] for c in cs}
 require(len(ids)==len(sessions)==2,'child identities not distinct')
 require(all(c['execution']['status']=='terminal' and c['execution']['outcome']['status']=='ok' for c in cs),'children not both terminal OK')
 envelopes=[]
 for _,_,e in ev:
  m=e.get('message',{});prov=m.get('provenance',{})
  if prov.get('kind')!='inter_session':continue
  require(prov.get('sourceTool')=='subagent_settle' and prov.get('sourceChannel')=='internal','unexpected completion provenance')
  require(prov.get('sourceSessionKey') in sessions,'unregistered completion source')
  require(m.get('idempotencyKey','').startswith('announce:requester-settle:'),'not actual requester-settle completion')
  typed=m.get('__openclaw',{}).get('subagentCompletions')
  if not legacy:
   require(typed is not None,'current typed completion envelopes missing');require({v['runId'] for v in typed}==ids,'not exact-two typed envelope batch');require({v['sessionKey'] for v in typed}==sessions,'typed child session mismatch')
  else:
   require(typed is None,'unexpected legacy adapter shape')
  require(all(c['completion']['resultText'] in m['content'] for c in cs),'both real result envelopes not in completion message')
  require(all(set(c.get('requesterSettleWake',{}).get('batchRunIds',[]))==ids for c in cs),'registry wake is not exact-two batch')
  envelopes.append(m)
 require(len(envelopes)==1,'combined completion envelope not qualified; preserve separate requests without merging')
 return {'childRunIds':sorted(ids),'childSessionKeys':sorted(sessions),'sourceTool':'subagent_settle','message':envelopes[0],'typedEnvelopesPresent':not legacy}
def delivery_ready(cs,entry):
 return len(cs)==2 and all(c['execution']['status']=='terminal' and c['execution']['outcome']['status']=='ok' and c['delivery']['status']=='delivered' for c in cs) and entry.get('status')=='done' and entry.get('abortedLastRun') is False and entry.get('lastRunId','').startswith('announce:requester-settle:')
def analyze_run(run):
 run=Path(run);c=json.loads((run/'complete.json').read_text());scenario=json.loads((run/'scenario.json').read_text());rows=c['requests'];marks=scenario['markers'];bodies=scenario['childResults'];read=lambda label:json.loads((run/label/'database-rows.json').read_text())
 pre=read('after-yield-before-child-result');precs=children(pre);require(len(precs)==2 and all(x['execution']['status']!='terminal' for x in precs),'children ended before persisted yield')
 pe=events(pre);calls=[v for _,_,e in pe for v in (e.get('message',{}).get('content',[]) if isinstance(e.get('message',{}).get('content'),list) else []) if isinstance(v,dict) and v.get('type')=='toolCall']
 require([v['name'] for v in calls]==['dispatch_action','dispatch_action','sessions_yield'],'actual two spawn then yield tool sequence absent')
 require(all(v['arguments']['id']=='sessions_spawn' for v in calls[:2]),'not real deferred spawn dispatch')
 require(any(e.get('message',{}).get('toolName')=='sessions_yield' and e['message']['details']['status']=='yielded' for _,_,e in pe),'persisted yield missing')
 for r in rows:
  if r['phase'].startswith('ordinary-') or r['phase']=='real-child':require(all(m.encode() not in (run/r['file']).read_bytes() for m in marks),'input echo invalidates fixture')
 completions=[r for r in rows if r['phase']=='candidate-announce'];nexts=[r for r in rows if r['phase']=='next-ordinary'];require(len(nexts)==1,'exactly one next ordinary request required')
 measured=[];batchproof=None
 for r in completions:
  snap=read(f"at-completion-{r['n']:02d}");cs=children(snap);batchproof=qualified_batch(cs,events(snap),c['version']=='2026.10.33')
  require({x['completion']['resultText'] for x in cs}==set(bodies),'genuine child results differ')
  measured.append({'file':r['file'],'counts':{m:occurrences((run/r['file']).read_bytes(),m,b) for m,b in zip(marks,bodies)},'deliveryAtCapture':[x['delivery'] for x in cs]})
 require(len(completions)==1,'actual separate partial completion requests, not combined batch; not silently merged')
 before=read('before-next-ordinary');bc=children(before);require(all(x['delivery']['status']=='delivered' for x in bc),'normal logical delivery not updated before next')
 require({x['runId'] for x in bc}==set(batchproof['childRunIds']),'registry identity changed')
 ns=[r for tables in before.values() for r in tables.get('session_nodes',[]) if r['session_key']==c['sessionKey']];entry=json.loads(ns[0]['entry_json']);require(entry['status']=='done' and entry.get('abortedLastRun') is False,'completion not terminal normally')
 nxt=nexts[0];nr={'file':nxt['file'],'counts':{m:occurrences((run/nxt['file']).read_bytes(),m,b) for m,b in zip(marks,bodies)}}
 duplication=any(x['fullBodyDecodedCount']>1 for x in measured[0]['counts'].values()) or any(x['fullBodyDecodedCount']>1 for x in nr['counts'].values())
 return {'qualification':'QUALIFIED_TWO_REAL_CHILD_BATCH','verdict':'BODY_DUPLICATION_OBSERVED' if duplication else 'ONE_COPY_OR_REFERENCE_NO_DUPLICATION','version':c['version'],'mode':c['mode'],'sequence':[r['phase'] for r in rows],'completion':measured,'nextOrdinary':nr,'batchProof':batchproof,'deliveryBeforeNext':[x['delivery'] for x in bc],'completionTerminal':entry,'externalProviderCalls':0,'limitations':['Logical registry delivered state only; no physical channel delivery claimed.','Fake upstream usage is synthetic; no provider cost measurement.','Raw requests counted without normalization or deduplication.','Legacy adapter reads stored metadata without inventing typed envelopes.']}
