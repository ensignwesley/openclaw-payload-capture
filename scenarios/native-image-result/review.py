#!/usr/bin/env python3
"""Additive audit of immutable native-image capture. Never overwrites capture."""
import argparse,json,re
from pathlib import Path
from analyze import measure,spans,sha,consecutive
from compaction import evidence

def response_usage(raw):
 values=[];events=[]
 for line in raw.decode().splitlines():
  if line.startswith('data: '):
   v=json.loads(line[6:]);events.append(v);u=v.get('usage') or v.get('message',{}).get('usage')
   if u:values.append(u)
 if any(sum(e.get('type')==kind for e in events)!=1 for kind in ('message_start','message_delta','message_stop')):raise ValueError('Incomplete streamed response')
 if not any('input_tokens' in e.get('message',{}).get('usage',{}) for e in events if e.get('type')=='message_start') or not any('output_tokens' in e.get('usage',{}) for e in events if e.get('type')=='message_delta'):raise ValueError('Missing explicit start/delta usage')
 if any(not isinstance(value,int) or isinstance(value,bool) or value<0 for u in values for value in u.values()):raise ValueError('Invalid usage counter')
 if not values or not any('input_tokens' in v for v in values) or not any('output_tokens' in v for v in values):raise ValueError('Missing explicit streamed input/output usage')
 return {key:max([v.get(key,0) for v in values] or [0]) for key in ('input_tokens','output_tokens','cache_read_input_tokens','cache_creation_input_tokens')}

def budget_rows(storage):
 out=[]
 for s in storage:
  for source in s['sources']:
   for row in source.get('tables',{}).get('session_nodes',{}).get('rows',[]):
    e=row['entry_json'];b=e.get('contextBudgetStatus',{})
    out.append({'turn':s['turn'],'sessionId':e.get('sessionId'),'totalTokens':e.get('totalTokens'),'inputTokens':e.get('inputTokens'),'outputTokens':e.get('outputTokens'),'contextBudgetStatus':b})
 return out

def qualify_evidence(rows,receipts,usage,budgets,compact,window,has_drops):
 """Fail closed for this pinned18-image/20-turn fixture; never label high/unknown usage low."""
 integer=lambda v:isinstance(v,int) and not isinstance(v,bool) and v>=0
 keys=('input_tokens','output_tokens','cache_read_input_tokens','cache_creation_input_tokens')
 window_known=integer(window) and window>0
 expected=[(turn,phase) for turn in range(1,21) for phase in (('tool-use','tool-result') if turn<=18 else ('plain',))]
 request_complete=len(rows)==38 and [r.get('n') for r in rows]==list(range(1,39)) and [(r.get('activeTurn'),r.get('phase')) for r in rows]==expected
 receipt_complete=len(receipts)==20 and [r.get('turn') for r in receipts]==list(range(1,21))
 run_ids=[r.get('start',{}).get('runId') for r in receipts]
 receipt_complete=receipt_complete and all(run_ids) and len(set(run_ids))==20 and all(r.get('wait',{}).get('status')=='ok' and r.get('wait',{}).get('runId')==r.get('start',{}).get('runId') for r in receipts)
 reads_complete=receipt_complete and all(('read' in r.get('wait',{}).get('terminalReceipt',{}).get('successfulToolNames',[]))==(r['turn']<=18) for r in receipts)
 usage_complete=len(usage)==38 and [u.get('request') for u in usage]==list(range(1,39)) and all(all(integer(u.get(k)) for k in keys) for u in usage)
 perturn={i:[] for i in range(1,21)}
 for b in budgets:
  if b.get('turn') in perturn:perturn[b['turn']].append(b)
 def known_budget(b):
  status=b.get('contextBudgetStatus',{})
  return isinstance(status,dict) and status.get('source')=='pre-prompt-estimate' and status.get('contextTokenBudget')==window and integer(status.get('estimatedPromptTokens')) and isinstance(status.get('shouldCompact'),bool) and status.get('route') in ('fits','compact','overflow') and integer(status.get('promptBudgetBeforeReserve')) and 0<status['promptBudgetBeforeReserve']<=window and integer(b.get('totalTokens'))
 budget_complete=window_known and all(perturn.values()) and all(known_budget(b) for b in budgets if b.get('turn') in perturn)
 session_ids={b.get('sessionId') for b in budgets if b.get('turn') in perturn}
 budget_complete=budget_complete and len(session_ids)==1 and None not in session_ids
 budget_fits=budget_complete and all(b['contextBudgetStatus']['route']=='fits' and b['contextBudgetStatus']['shouldCompact'] is False for bs in perturn.values() for b in bs)
 valid_usage=[u for u in usage if all(integer(u.get(k)) for k in keys)]
 response_max=max((sum(u[k] for k in keys) for u in valid_usage),default=None)
 total=sum(sum(u[k] for k in keys) for u in valid_usage) if valid_usage else None
 stored_max=max((b['totalTokens'] for b in budgets if integer(b.get('totalTokens'))),default=None)
 estimate_max=max((b.get('contextBudgetStatus',{}).get('estimatedPromptTokens') for b in budgets if integer(b.get('contextBudgetStatus',{}).get('estimatedPromptTokens'))),default=None)
 lifecycle_complete=compact.get('allRunsHaveStartAndEnd') is True
 complete=bool(request_complete and receipt_complete and reads_complete and usage_complete and budget_complete and lifecycle_complete)
 low=bool(complete and budget_fits and response_max<window/100 and total<window/10 and stored_max<window/10 and estimate_max<window/10)
 absence=compact.get('qualifiedAbsent') is True and compact.get('allRunsHaveStartAndEnd') is True
 if not lifecycle_complete:verdict='COMPACTION_OBSERVED_OR_UNRESOLVED'
 elif not complete:verdict='REVIEW_REQUIRED_INCOMPLETE_EVIDENCE'
 elif not absence:verdict='COMPACTION_OBSERVED_OR_UNRESOLVED'
 elif has_drops:verdict='HISTORY_LOSS_WITHOUT_OBSERVED_COMPACTION_LOW_REPORTED_USAGE' if low else 'HISTORY_LOSS_WITHOUT_OBSERVED_COMPACTION_USAGE_NOT_LOW'
 else:verdict='NO_HISTORY_LOSS_OBSERVED_LOW_REPORTED_USAGE' if low else 'NO_HISTORY_LOSS_OBSERVED_USAGE_NOT_LOW'
 maxima={k:max((u[k] for u in valid_usage),default=None) for k in keys}
 return {'checks':{'requestsComplete':request_complete,'terminalReceiptsComplete':bool(receipt_complete),'stockReadReceiptsComplete':bool(reads_complete),'responseUsageComplete':usage_complete,'perTurnBudgetsComplete':bool(budget_complete),'evidenceComplete':complete,'lifecycleComplete':lifecycle_complete},'usageProof':{'configuredWindow':window,'maxResponseFields':maxima,'maxSingleResponseTotal':response_max,'sumAllResponseUsageFields':total,'sumFractionOfWindow':total/window if window_known and total is not None else None,'maxStoredTotalTokens':stored_max,'maxEstimatedPromptTokens':estimate_max,'maxEstimateFractionOfWindow':estimate_max/window if window_known and estimate_max is not None else None,'allStoredBudgetFits':bool(budget_fits),'alreadyLowNoNewCaptureRequired':low,'policy':'Requires complete38responses/20OKturns/18stockreads/per-turn known budgets; per-response<1%, summedreported/stored/pre-prompt each<10%window and allbudgets fits/noCompact.','caveat':'Fake usage can affect scheduling. Sum is conservative reported fields, NOT true session token consumption or provider validation.'},'verdict':verdict}

def audit(p):
 rows=json.loads((p/'rows.json').read_text());storage=json.loads((p/'storage.json').read_text());receipts=json.loads((p/'terminal-receipts.json').read_text());usage=[];metrics=[];drops=[]
 for row in rows:
  raw=(p/row['file']).read_bytes();m=measure(raw);assert m['requestSha256']==row['requestSha256'];m.update(n=row['n'],file=row['file']);metrics.append(m)
  usage.append({'request':row['n'],'responseSha256':sha((p/f"{row['n']:02d}-response.body").read_bytes()),**response_usage((p/f"{row['n']:02d}-response.body").read_bytes())})
 for a,b in zip(metrics,metrics[1:]):
  if b['messageCount']<a['messageCount'] or set(a['sourceTurnMarkers'])-set(b['sourceTurnMarkers']):
   first=[]
   for r in (a,b):
    _,f,_=spans((p/r['file']).read_bytes());first.append({'request':r['n'],'messageCount':r['messageCount'],'requestBytes':r['requestBytes'],'messagesBytes':r['messagesBytes'],'firstMessageSha256':sha(f),'firstMessageBytes':len(f),'firstMessageUtf8':f.decode(),'oldestSourceTurn':r['oldestSourceTurn'],'images':len(r['images'])})
   drops.append({'pair':[a['n'],b['n']],'evidence':first,'lostMarkers':[x for x in a['sourceTurnMarkers'] if x not in b['sourceTurnMarkers']]})
 ws=[json.loads(l) for l in (p/'ws-events.jsonl').read_text().splitlines()];logs='\n'.join(f.read_text(errors='replace') for f in (p/'gateway.log',p/'gateway-file.log') if f.exists());compact=evidence(ws,logs,storage,receipts)
 budgets=budget_rows(storage);model=json.loads((p/'state/openclaw.json').read_text())['models']['providers']['fixture']['models'][0];window=model.get('contextWindow')
 qualification=qualify_evidence(rows,receipts,usage,budgets,compact,window,bool(drops))
 stored=json.loads((p/'stored-image-content.json').read_text())
 return {'schema':'native-image-additive-audit-v3','capture':str(p),'originalResultSha256':sha((p/'result.json').read_bytes()),'version':json.loads((p/'result.json').read_text())['version'],'requests':len(rows),'terminalOK':sum(r.get('wait',{}).get('status')=='ok' for r in receipts),'sessionIds':sorted({b['sessionId'] for b in budgets if b['sessionId']}),'wireMetrics':metrics,'rawHistoryDrops':drops,'responsesUsage':usage,'usageProof':qualification['usageProof'],'qualificationChecks':qualification['checks'],'budgets':budgets,'compaction':compact,'storedInlineImages':sum(v['representation']=='inline-base64' for v in stored),'storedImageReferences':sum(v['representation']=='reference' for v in stored),'finalTranscriptBytes':storage[-1]['transcriptBytes'],'finalEventCount':storage[-1]['eventCount'],'providerInventory':[{'n':r['n'],'turn':r['activeTurn'],'phase':r['phase']} for r in rows],'correctedVerdict':qualification['verdict']}
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--capture',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
 with a.out.open('x') as out:json.dump(audit(a.capture.resolve()),out,indent=2);out.write('\n')
