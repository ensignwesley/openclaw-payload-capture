"""Execution evidence, not advertisements or timing labels. Unknown log hits block."""
import json,re

def actual_ws_compaction(row):
 event=row.get('event',{}) if row.get('type')=='event' else row
 if not isinstance(event,dict):return False
 payload=event.get('payload',{})
 return event.get('event') in ('compaction','session.compaction') or (event.get('event')=='agent' and payload.get('stream')=='compaction')

def benign_log_hit(line):
 # Strip only a named timing metric. Any other compact hit on the line still blocks.
 rest=re.sub(r'detail\.reply\.preflight_compaction=\d+(?:\.\d+)?ms','',line)
 if not re.search('compact',rest,re.I):return True
 try:obj=json.loads(line)
 except ValueError:return False
 messages=[]
 for key in ('0','1','message'):
  value=obj.get(key)
  if isinstance(value,dict):value=value.get('message')
  if isinstance(value,str) and re.search('compact',value,re.I):messages.append(value)
 return bool(messages) and all(v.startswith('preflightCompaction check: ') or re.fullmatch(r'tool-search: cataloged \d+ tools behind compact prompt surface',v) for v in messages)

def evidence(ws,logs,storage,receipts):
 actual=[e for e in ws if actual_ws_compaction(e)]
 loghits=[l for l in logs.splitlines() if re.search('compact',l,re.I)]
 ignored=[l for l in loghits if benign_log_hit(l)];unknown=[l for l in loghits if not benign_log_hit(l)]
 lifecycle=[e for e in ws if e.get('event',{}).get('event')=='agent' and e['event'].get('payload',{}).get('stream')=='lifecycle']
 phases={r['start']['runId']:sorted({e['event']['payload'].get('data',{}).get('phase','') for e in lifecycle if e['event']['payload'].get('runId')==r['start']['runId']}) for r in receipts}
 counts=[{'turn':s['turn'],'counts':[f['value'] for f in s['compactionFields'] if f['path'].lower().endswith('/compactioncount')]} for s in storage if s['turn']>0]
 zero=bool(counts) and all(c['counts'] and all(v==0 for v in c['counts']) for c in counts)
 complete=bool(phases) and all('start' in p and 'end' in p for p in phases.values())
 durable=storage[-1]['compactionEntries']
 return {'schema':'execution-compaction-v2','wsCompactionEvents':actual,'unresolvedOrExecutionLogLines':unknown,'ignoredLogLines':ignored,'durableCompactionEntries':durable,'perRunLifecyclePhases':phases,'allRunsHaveStartAndEnd':complete,'perTurnCompactionCounts':counts,'explicitCountsAllZero':zero,'qualifiedAbsent':not actual and not unknown and not durable and complete and zero,'scope':'Only this synthetic usage fixture; no real-provider scheduling inference.'}
