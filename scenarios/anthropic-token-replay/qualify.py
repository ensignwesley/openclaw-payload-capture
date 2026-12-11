#!/usr/bin/env python3
"""Independent read-only qualification; emits new derived evidence, keeps raw runs."""
import argparse,hashlib,json,re,sys
from pathlib import Path
from analyze import measure,consecutive,classify,exact_diff,spans,threshold_status

def compact_event(e):
 if e.get('type')!='event':return False
 ev=e.get('event',{});p=ev.get('payload',{});d=p.get('data',{})
 identifiers=[ev.get('event',''),p.get('stream',''),d.get('phase',''),d.get('type','')]
 return any('compact' in str(x).lower() for x in identifiers)

def compact_log(line):
 # Stage timing metrics do NOT assert that a compaction started. Keep all raw
 # mentions separately; only classify timing-only mentions as non-events.
 try:
  record=json.loads(line);message=record.get('message')
  if isinstance(message,str):line=message
 except (ValueError,TypeError):pass
 if line.startswith('preflightCompaction check:'):
  match=re.search(r'tokenCount=(\d+) contextWindow=(\d+) threshold=(\d+)',line)
  if match and int(match[1])<int(match[3]):return False
 if re.fullmatch(r'tool-search: cataloged \d+ tools behind compact prompt surface',line):return False
 cleaned=re.sub(r'detail\.[A-Za-z0-9_.-]*compact[A-Za-z0-9_.-]*=\d+(?:\.\d+)?ms','',line,flags=re.I)
 return bool(re.search('compact',cleaned,re.I))

def qualify(run):
 run=Path(run);frozen=json.loads((run/'frozen-inputs.json').read_text());fixture=Path(frozen['fixture']);manifest=json.loads((fixture/'manifest.json').read_text());receipts=json.loads((run/'terminal-receipts.json').read_text());storage=json.loads((run/'storage.json').read_text());rawrows=json.loads((run/'rows.json').read_text());rows=[]
 expected=[r['sha256'] for r in manifest['turns'] if 'sha256' in r]
 for r in rawrows:
  raw=(run/r['file']).read_bytes();x=measure(raw);assert x['requestSha256']==r['requestSha256'];x.update(n=r['n'],file=r['file']);rows.append(x)
 images_exact=all([im['sha256'] for im in r['images']]==expected[:min(r['n'],15)] and all(im['mimeType']=='image/png' for im in r['images']) for r in rows)
 ws=[json.loads(line) for line in (run/'ws-events.jsonl').read_text().splitlines()]
 mentions=[{'line':i+1,'type':e.get('type'),'event':e.get('event',{}).get('event'),'isActualCompactionEvent':compact_event(e),'nonEventReason':None if compact_event(e) else 'metadata/capability advertisement, not compaction lifecycle'} for i,e in enumerate(ws) if re.search('compact',json.dumps(e),re.I)]
 actual=[e for e in ws if compact_event(e)];logmentions=[]
 for name in ('gateway.log','gateway-file.log'):
  p=run/name
  if not p.exists():continue
  for i,line in enumerate(p.read_text(errors='replace').splitlines()):
   if re.search('compact',line,re.I):logmentions.append({'file':name,'line':i+1,'sha256':hashlib.sha256(line.encode()).hexdigest(),'actualOrUnresolved':compact_log(line),'reason':'actual/unresolved mention' if compact_log(line) else 'non-event: timing-only metric, exact tool-search compact-surface notice, or preflight check explicitly below threshold; original line retained'})
 phases={r['start']['runId']:[] for r in receipts};sessionids=set()
 for e in ws:
  ev=e.get('event',{});p=ev.get('payload',{})
  if ev.get('event')=='agent' and p.get('runId') in phases:
   if p.get('sessionId'):sessionids.add(p['sessionId'])
   if p.get('stream')=='lifecycle':phases[p['runId']].append(p.get('data',{}).get('phase'))
 counts=[{'turn':s['turn'],'values':[f['value'] for f in s['compactionFields'] if f['path'].lower().endswith('/compactioncount')]} for s in storage if s['turn']>0]
 allzero=bool(counts) and all(c['values'] and all(v==0 for v in c['values']) for c in counts)
 lifecycle=all('start' in v and 'end' in v for v in phases.values()) and len(phases)==17
 compact={'qualifiedAbsent':not actual and not any(l['actualOrUnresolved'] for l in logmentions) and not storage[-1]['compactionEntries'] and allzero and lifecycle,'wsActualEvents':actual,'wsAllMentions':mentions,'debugLogAllMentions':logmentions,'perRunLifecyclePhases':phases,'all17HaveStartAndEnd':lifecycle,'compactionCounts':counts,'initialCompactionFields':storage[0]['compactionFields'],'finalCompactionFields':storage[-1]['compactionFields'],'durableCompactionEntries':storage[-1]['compactionEntries'],'retainedBoundaries':storage[-1]['retainedBoundaries'],'sameSessionIds':sorted(sessionids)}
 comparisons=[consecutive(a,b,a['file'],b['file']) for a,b in zip(rows,rows[1:])]
 # A complete exact diff can be reconstructed from each retained pair. Explicit
 # span references retain ALL bytes instead of dropping a large common prefix.
 for pair,a,b in zip(comparisons,rows,rows[1:]):
  rawleft=(run/a['file']).read_bytes();rawright=(run/b['file']).read_bytes()
  requestdiff=exact_diff(rawleft,rawright,a['file'],b['file']);arrleft,firstleft,_=spans(rawleft);arrright,firstright,_=spans(rawright)
  diff={'request':requestdiff,'messages':exact_diff(arrleft,arrright,a['file']+'#original-messages-array',b['file']+'#original-messages-array'),'firstMessage':exact_diff(firstleft,firstright,a['file']+'#original-first-message',b['file']+'#original-first-message')}
  diffname=f"{a['n']:02d}-to-{b['n']:02d}.raw-diff.json";(run/diffname).write_text(json.dumps(diff,indent=2)+'\n');pair['fullRawDiffReference']=diffname
  pair['rawDiff'].update(leftMessagesSha256=a['messagesSha256'],rightMessagesSha256=b['messagesSha256'],leftFirstMessageSha256=a['firstMessageSha256'],rightFirstMessageSha256=b['firstMessageSha256'])
 reader_bound=json.loads((Path(__file__).parent/'reader-bounds.json').read_text()).get(frozen['version'],{'verified':False})
 thresholds=threshold_status(storage,reader_bound)
 verdict=classify(rows,receipts,storage,compact,reader_bound)
 if not images_exact or len(sessionids)!=1:verdict='SETUP_UNQUALIFIED'
 snapshotbytes=sum(len(line.rstrip(b'\n')) for path in (run/'final-durable').glob('*events.jsonl') for line in path.open('rb'))
 if snapshotbytes:assert snapshotbytes==storage[-1]['transcriptBytes'],'durable UTF-8 bytes mismatch'
 q={'readerBound':reader_bound,'thresholdQualification':thresholds,'qualifiedReaderBoundNegative':verdict=='NEGATIVE_NO_PREFIX_DRIFT' and thresholds['actualReaderBoundKnown'] and thresholds['actualReaderBoundExercisedBeforePlaintext'],'exitCodeMeaning':'0 means capture/analysis completed without execution error; NOT a qualified negative or reader-bound guard pass. Inspect verdict and thresholdQualification.','durableSnapshotUtf8Bytes':snapshotbytes,'version':frozen['version'],'verdict':verdict,'requests':len(rows),'terminalOK':sum(r['wait'].get('status')=='ok' for r in receipts),'sameSessionIds':sorted(sessionids),'exactExpectedImagesEveryRequest':images_exact,'firstMessageChangeCount':sum(x['firstMessageChanged'] for x in comparisons),'messageCountDropCount':sum(x['messageCountDelta']<0 for x in comparisons),'oldestSourceTurnChangeCount':sum(x['oldestSourceTurnChanged'] for x in comparisons),'sourceImageLossPairCount':sum(bool(x['lostSourceImages']) for x in comparisons),'firstMessageHashes':[r['firstMessageSha256'] for r in rows],'messageCounts':[r['messageCount'] for r in rows],'messagesBytes':[r['messagesBytes'] for r in rows],'finalDecodedImageBytes':rows[-1]['decodedImageBytes'],'finalEncodedImageBytes':rows[-1]['encodedImageBytes'],'finalRequestBytes':rows[-1]['requestBytes'],'transcriptBytes':storage[-1]['transcriptBytes'],'eventCount':storage[-1]['eventCount'],'storedDecimalThresholdCrossedBeforePlaintext':any(s['turn']<=15 and s['transcriptBytes']>10000000 for s in storage),'storedBinaryThresholdCrossedBeforePlaintext':any(s['turn']<=15 and s['transcriptBytes']>10485760 for s in storage),'wireDecimalAndBinaryThresholdCrossedBeforePlaintext':any(r['n']<=15 and r['encodedImageBytes']>10485760 for r in rows),'noCompactionQualified':compact['qualifiedAbsent'],'fixtureManifestSha256':frozen['fixtureManifestSha256'],'responseSha256':frozen['responseSha256'],'comparisonCount':len(comparisons),'externalProviderCalls':0,'cacheCostClaim':False,'rawEvidence':'All request bodies, response bodies, WS events, debug logs and durable final snapshots retained. No raw bytes normalized.'}
 (run/'qualified-compaction.json').write_text(json.dumps(compact,indent=2)+'\n');(run/'qualified-consecutive.json').write_text(json.dumps(comparisons,indent=2)+'\n');(run/'qualification.json').write_text(json.dumps(q,indent=2)+'\n');return q
def analysis_warning(q):
 if q['verdict'] in ('THRESHOLD_UNEXERCISED','READER_BOUND_UNEXERCISED') or 'READER_BOUND_UNVERIFIED' in q['verdict']:
  return 'WARNING: '+q['verdict']+'; NOT a qualified reader-bound negative/guard pass. Exit 0 means capture/analysis completed, not qualification.'
 return None

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--out',required=True,type=Path);a=p.parse_args();q=qualify(a.out);print(json.dumps(q,indent=2));warning=analysis_warning(q)
 if warning:print(warning,file=sys.stderr)
