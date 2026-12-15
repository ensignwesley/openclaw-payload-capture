"""Child-result row, exact existing gate format. Real two-child batch only."""
import datetime,hashlib,importlib.util,json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];NATIVE=ROOT/'scenarios/child-result-references'
spec=importlib.util.spec_from_file_location('original_child_analyze',NATIVE/'analyze.py');original=importlib.util.module_from_spec(spec);spec.loader.exec_module(original)
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
load=lambda p:json.loads(Path(p).read_text())
def save(p,d):
 with Path(p).open('x') as out:json.dump(d,out,indent=2);out.write('\n')
def require(c,m):
 if not c:raise ValueError(m)
def inspect_child_runtime(cli,version):
 cli=Path(cli).resolve();package=load(cli.parent/'package.json');require(package.get('name')=='openclaw' and package.get('version')==version,'child runtime identity/version mismatch');attempts=[]
 for p in load(HERE/'child-source-profiles.json')['profiles']:
  files=[{'file':n,'actualSha256':sha(cli.parent/'dist'/n) if (cli.parent/'dist'/n).is_file() else None,'expectedSha256':h} for n,h in p['sources'].items()];ok=all(f['actualSha256']==f['expectedSha256'] for f in files) and sha(cli)==p['entryPointSha256'];attempts.append({'id':p['id'],'qualified':ok,'files':files})
  if ok:return {'schema':'child-source-capability-v1','qualified':True,'version':version,'profile':p,'attempts':attempts}
 return {'schema':'child-source-capability-v1','qualified':False,'version':version,'reason':'unknown-actual-spawn/yield/settle/envelope/preview-source-contract','attempts':attempts}

CHECKS=('sourceQualified','fixtureFrozen','inputMarkersZero','actualTwoSpawnsAndYield','pendingBeforeCompletion','twoTerminalChildren','genuineExactBatch','requesterChildIdentity','nextSameSession','deliveredBeforeNext','rawBodiesAndResponses','toolsMode','ordering')
def adapt_child(e):
 reasons=[k for k in CHECKS if e.get('checks',{}).get(k) is not True]
 if e.get('schema')!='child-result-audit-v1':reasons.append('unrecognized-audit')
 markers=e.get('markers',[]);captures=e.get('captures',{})
 if len(markers)!=2 or len(set(markers))!=2:reasons.append('missing/nonunique-markers')
 values=[]
 for stage in ('completion','nextOrdinary'):
  counts=captures.get(stage,{})
  if set(counts)!=set(markers):reasons.append('missing/foreign-'+stage+'-marker')
  for marker in markers:
   c=counts.get(marker,{})
   nums=[c.get(k) for k in ('rawAsciiCount','decodedJsonStringOccurrences','fullBodyDecodedCount')]
   if any(type(n) is not int or n<1 for n in nums):reasons.append('zero/unexercised/unknown-'+stage+'-'+marker)
   elif c.get('keyOccurrences'):reasons.append('unknown-marker-key-occurrence')
   else:values.extend(nums)
 if reasons:return {'verdict':'inconclusive','reasons':['missing/unexercised/unknown: '+','.join(reasons)]}
 duplicate=any(n>1 for n in values)
 return {'verdict':'present' if duplicate else 'fixed','reasons':['qualified-duplicate-result-marker/body' if duplicate else 'qualified-exactly-one-each-completion-and-next']}

def strict_batch(cs,ev,root_sid,markers,bodies):
 # Reuse published batch qualifier, then close set-equality/typed-length gaps.
 q=original.qualified_batch(cs,ev,False);require(len(cs)==2,'not exactly two registered children')
 ids={c['runId'] for c in cs};sessions={c['childSessionKey'] for c in cs};require(len(ids)==len(sessions)==2,'duplicate child identity')
 child_ids=[c.get('childSessionIdentity',{}).get('sessionId') for c in cs];require(all(child_ids) and len(set(child_ids))==2 and root_sid not in child_ids,'missing/duplicate child session identity')
 for c in cs:
  require(c.get('requesterSessionKey')=='agent:main:main' and c.get('controllerSessionKey')=='agent:main:main' and c.get('completionRequesterSessionId')==root_sid,'foreign requester identity')
  batch=c.get('requesterSettleWake',{}).get('batchRunIds',[]);require(len(batch)==2 and len(set(batch))==2 and set(batch)==ids,'duplicate/missing/mismatched batch occurrence')
  require(c.get('model') in ('fixture/child-a','fixture/child-b'),'foreign child model')
  require(c['completion']['resultText']==bodies[0 if c['model']=='fixture/child-a' else 1],'child model/result pairing mismatch')
 require({c['model'] for c in cs}=={'fixture/child-a','fixture/child-b'} and {c['completion']['resultText'] for c in cs}==set(bodies),'child model/result identity mismatch')
 m=q['message'];typed=m.get('__openclaw',{}).get('subagentCompletions');require(isinstance(typed,list) and len(typed)==2,'missing/repeated typed child envelope')
 require(len({x.get('runId') for x in typed})==len({x.get('sessionKey') for x in typed})==2,'duplicate typed identity')
 require({x['runId']:x['sessionKey'] for x in typed}=={c['runId']:c['childSessionKey'] for c in cs},'mismatched typed run/session pairs')
 require(all(sid==root_sid for sid,_,e in ev if e.get('message') is m),'completion appended in foreign requester session')
 return q

def require_frozen_response_usage(events):
 starts=[e for e in events if e.get('type')=='message_start'];deltas=[e for e in events if e.get('type')=='message_delta']
 require(len(starts)==len(deltas)==1,'missing/ambiguous frozen streamed response usage')
 a=starts[0].get('message',{}).get('usage',{});b=deltas[0].get('usage',{})
 require(a.get('input_tokens')==100 and a.get('output_tokens')==0 and b.get('output_tokens')==20,'nonfrozen/high/unknown synthetic response counters')
 require(all(type(v) is int and v>=0 for usage in (a,b) for v in usage.values()),'unknown counter type')
 require(all(usage.get(k,0)==0 for usage in (a,b) for k in ('cache_read_input_tokens','cache_creation_input_tokens')),'nonfrozen cache usage')


def audit_child(capture,version):
 C=Path(capture).resolve();e={'schema':'child-result-audit-v1','version':version,'checks':{k:False for k in CHECKS},'captures':{},'capture':str(C),'scope':'Synthetic real two-child requester-settle batch and next ordinary same-session request; logical delivery only, not physical channel delivery or provider cost.'};checks=e['checks']
 try:
  complete=load(C/'complete.json');scenario=load(C/'scenario.json');provenance=load(C/'capture-provenance.json');cap=load(C/'source-capability.json');config=load(C/'state/openclaw.json');marks=scenario['markers'];bodies=scenario['childResults'];e['markers']=marks
  require(complete.get('version')==provenance.get('version')==cap.get('version')==version,'child capture release mismatch')
  profiles=load(HERE/'child-source-profiles.json')['profiles'];matched=[p for p in profiles if p==cap.get('profile')];require(cap.get('schema')=='child-source-capability-v1' and cap.get('qualified') is True and len(matched)==1,'unrecognized child source capability');p=matched[0]
  require(all(sha(C/'published-source'/n)==h for n,h in p['sources'].items()) and sha(C/'published-source/openclaw-entrypoint.mjs')==p['entryPointSha256'],'actual child source/entrypoint hash mismatch');checks['sourceQualified']=True
  require(scenario==load(NATIVE/'scenario.json') and sha(C/'scenario.json')==provenance['scenarioSha256'] and sha(C/'state/openclaw.json')==provenance['configSha256'],'frozen child scenario/config changed')
  require(provenance['driverSha256']==sha(HERE/'child-v1/run.py') and provenance['originalAnalyzeSha256']==sha(NATIVE/'analyze.py') and provenance['rigSha256']==sha(ROOT/'rig.py'),'capture adapter/original analyzer/rig changed')
  require(config['plugins']['enabled'] is False and config['models']['catalogRefresh']['enabled'] is False and config['update']['checkOnStart'] is False and config['cron']['enabled'] is False,'isolation incomplete')
  provider=config['models']['providers']['fixture'];require(provider['baseUrl'].startswith('http://127.0.0.1:') and provider['apiKey']=='synthetic-only' and provider['api']=='anthropic-messages' and config['agents']['defaults']['subagents']['maxConcurrent']==2,'wrong fake provider/two-child fixture');checks['fixtureFrozen']=True
  selector=load(C/'mode-selector.json');require(selector.get('schema')=='child-tools-selector-v1' and selector.get('qualified') is True and selector.get('version')==version and selector.get('profile')==p['id'] and selector.get('configSha256')==provenance['configSha256'] and selector.get('module')==p['modeSelectorModule'] and selector.get('moduleSha256')==p['sources'][p['modeSelectorModule']] and selector.get('mode')=='tools' and selector.get('enabled') is True and selector.get('codeMode') is False and complete.get('mode')=='tools','child tools selector unqualified');checks['toolsMode']=True;e['modeSelector']=selector
  require(not (C/'STOP.json').exists() and not (C/'errors.json').exists(),'capture setup/handler failed')
  require(len(marks)==len(set(marks))==len(bodies)==2 and all(m in b for m,b in zip(marks,bodies)),'nonunique/unexercised frozen markers')
  require(all(m not in json.dumps([scenario['ordinaryMessage'],scenario['nextMessage'],scenario['spawn']]) for m in marks),'markers present in original inputs')
  rows=load(C/'rows.json');require(rows==complete['requests'] and len(rows)==7 and [r['n'] for r in rows]==list(range(1,8)),'missing/extra/repeated provider requests')
  require([r['phase'] for r in rows if r['model']=='requester-fixture']==['ordinary-spawn-a','ordinary-spawn-b','ordinary-yield','candidate-announce','next-ordinary'],'unexpected requester occurrence/order')
  children_rows=[r for r in rows if r['phase']=='real-child'];require(len(children_rows)==2 and {r['model'] for r in children_rows}=={'child-a','child-b'},'missing/repeated/foreign real child request')
  for r in rows:
   name=r['file'];raw=(C/name).read_bytes();require(sha(C/name)==r['rawSha256']==complete['rawHashes'][name],'raw request hash changed');response=C/f"{r['n']:02d}-response.body";require(sha(response)==complete['rawHashes'][response.name],'raw response hash changed');body=json.loads(raw);require(body['model']==r['model'] and body.get('stream') is True,'unexpected wire model/route')
   if r['phase'].startswith('ordinary-') or r['phase']=='real-child':require(all(original.occurrences(raw,m,b)['decodedJsonStringOccurrences']==0 and raw.count(m.encode())==0 for m,b in zip(marks,bodies)),'marker in original input/request/schema')
   events=[json.loads(line[6:]) for line in response.read_text().splitlines() if line.startswith('data: ')];require(sum(x.get('type')=='message_stop' for x in events)==1,'incomplete fake response');require_frozen_response_usage(events)
   if r['phase']=='ordinary-spawn-a':require(scenario['ordinaryMessage'] in json.dumps(body.get('messages')),'original requester input not actually on wire')
   if r['phase']=='next-ordinary':require(scenario['nextMessage'] in json.dumps(body.get('messages')),'next ordinary input not actually on wire')
   text=''.join(x.get('delta',{}).get('text','') for x in events)
   if r['phase']=='real-child':require(text==bodies[0 if r['model']=='child-a' else 1],'child response not actual frozen result')
   elif r['phase'] in ('candidate-announce','next-ordinary'):require(all(m not in text for m in marks),'neutral requester reply echoed marker')
  checks['inputMarkersZero']=checks['rawBodiesAndResponses']=True
  receipts=load(C/'rpc-receipts.json');calls=load(C/'cli-processes.json');require([r['method'] for r in receipts]==['chat.send','agent.wait','chat.send','agent.wait'] and len(calls)==4,'missing/misordered requester RPC receipts')
  for call,r in zip(calls,receipts):
   raw=(C/(call['label']+'.stdout')).read_bytes();require(call['exitCode']==0 and call['method']==r['method'] and call['params']==r['params'] and json.loads(raw[raw.index(b'{'):])==r['result'] and (C/(call['label']+'.stderr')).is_file(),'actual RPC stdout/params disagree')
  start,yieldwait,nextstart,nextwait=receipts;sid=yieldwait['result'].get('terminalReceipt',{}).get('sessionId');require(yieldwait['result'].get('status')=='ok' and start['result']['runId']==yieldwait['params']['runId']==yieldwait['result']['runId']==complete['ordinaryRunId'],'requester yield terminal mismatch')
  require(nextwait['result'].get('status')=='ok' and nextstart['result']['runId']==nextwait['params']['runId']==nextwait['result']['runId']==complete['nextRunId'] and nextwait['result']==complete['nextWait'],'next terminal mismatch')
  require(start['params']['sessionKey']==nextstart['params']['sessionKey']==complete['sessionKey']=='agent:main:main' and nextwait['result'].get('terminalReceipt',{}).get('sessionId')==sid and sid,'next ordinary not same actual requester session')
  require(start['params']['message']==scenario['ordinaryMessage'] and nextstart['params']['message']==scenario['nextMessage'] and start['params']['deliver'] is nextstart['params']['deliver'] is False,'ordinary frozen input/delivery mismatch');checks['nextSameSession']=True
  read=lambda label:load(C/label/'database-rows.json');pre=read('after-yield-before-child-result');precs=original.children(pre)
  require(len(precs)==2 and len({c['runId'] for c in precs})==len({c['childSessionKey'] for c in precs})==2 and all(c['execution']['status']!='terminal' and c['delivery']['status']=='pending' for c in precs),'not two real pending children before completion')
  preevents=original.events(pre);toolcalls=[v for parent,_,event in preevents if parent==sid for v in (event.get('message',{}).get('content',[]) if isinstance(event.get('message',{}).get('content'),list) else []) if isinstance(v,dict) and v.get('type')=='toolCall']
  require([v['name'] for v in toolcalls]==['dispatch_action','dispatch_action','sessions_yield'],'missing actual two spawn then yield tool sequence')
  require([v['arguments'] for v in toolcalls[:2]]==[{'id':'sessions_spawn','args':s} for s in scenario['spawn']],'actual spawn task/model/grant differs from frozen input')
  require(any(parent==sid and event.get('message',{}).get('toolName')=='sessions_yield' and event['message'].get('details',{}).get('status')=='yielded' for parent,_,event in preevents),'no genuine persisted requester yield');checks['actualTwoSpawnsAndYield']=checks['pendingBeforeCompletion']=True
  # Original read-only analyzer is reused unchanged; no count/verdict shortcut.
  originalAudit=original.analyze_run(C);completion_rows=[r for r in rows if r['phase']=='candidate-announce'];require(len(completion_rows)==1 and complete['completionRequests']==[completion_rows[0]['n']],'partial/multiple completion occurrences not silently merged')
  completion_row=completion_rows[0];snap=read(f"at-completion-{completion_row['n']:02d}");cs=original.children(snap);batch=strict_batch(cs,original.events(snap),sid,marks,bodies)
  child_nodes={r['session_key']:json.loads(r['entry_json']).get('sessionId') for t in snap.values() for r in t.get('session_nodes',[])}
  require(all(child_nodes.get(c['childSessionKey'])==c['childSessionIdentity']['sessionId'] for c in cs),'actual child session node identity mismatch')
  require({c['runId'] for c in precs}=={c['runId'] for c in cs},'child identities changed across completion');checks['twoTerminalChildren']=checks['genuineExactBatch']=checks['requesterChildIdentity']=True
  before=read('before-next-ordinary');bc=original.children(before);require(len(bc)==2 and {c['runId'] for c in bc}==set(batch['childRunIds']) and all(c['delivery']['status']=='delivered' for c in bc),'children not logically delivered before next')
  nodes=[r for t in before.values() for r in t.get('session_nodes',[]) if r.get('session_key')=='agent:main:main'];require(len(nodes)==1,'requester session node missing/ambiguous');entry=json.loads(nodes[0]['entry_json']);base=batch['message']['idempotencyKey'];require(base.endswith(':user'),'unknown requester-settle occurrence id');base=base[:-5]
  require(entry.get('sessionId')==sid and entry.get('status')=='done' and entry.get('abortedLastRun') is False and entry.get('lastRunId')==base,'actual completion not terminal for this requester occurrence')
  require(all(c['delivery'].get('requesterDelivery',{}).get('runId')==base and c['delivery']['requesterDelivery'].get('state')=='consumed' for c in bc),'delivery occurrence mismatch');checks['deliveredBeforeNext']=True
  release=load(C/'child-release.json');ms=lambda s:datetime.datetime.fromisoformat(s).timestamp()*1000;release_ms=ms(release['releasedAt']);completion_ms=ms(completion_row['receivedAt']);nextrow=next(r for r in rows if r['phase']=='next-ordinary');next_ms=ms(nextrow['receivedAt'])
  require(release['ordinaryRunId']==start['result']['runId'] and release['ordinaryWait']==yieldwait['result'] and yieldwait['result']['endedAt']<=release_ms<=completion_ms<next_ms,'pending/release/completion/next ordering not qualified')
  require(all(ms(r['receivedAt'])<=release_ms<=ms(r['responseSentAt']) for r in children_rows),'child result released before genuine yield barrier')
  require(all(c['delivery'].get('deliveredAt',float('inf'))<=next_ms for c in bc),'logical delivery after next ordinary');checks['ordering']=True
  e['captures']={'completion':originalAudit['completion'][0]['counts'],'nextOrdinary':originalAudit['nextOrdinary']['counts']};e['requestMarkerCounts']=[{'n':r['n'],'phase':r['phase'],'model':r['model'],'counts':{m:original.occurrences((C/r['file']).read_bytes(),m,b) for m,b in zip(marks,bodies)}} for r in rows]
  e['batchProof']=batch;e['pendingChildren']=[{'runId':c['runId'],'sessionKey':c['childSessionKey'],'execution':c['execution']['status'],'delivery':c['delivery']['status']} for c in precs];e['completionDeliveryAtCapture']=[c['delivery'] for c in cs];e['deliveryBeforeNext']=[c['delivery'] for c in bc];e['completionTerminal']=entry;e['requesterSessionId']=sid;e['originalVerdict']=originalAudit['verdict'];e['sequence']=[r['phase'] for r in rows]
 except Exception as error:e['qualificationError']=type(error).__name__+': '+str(error)
 e.update(adapt_child(e));return e

def run_child_row(version,out,release,cli=None,review=None):
 out=Path(out);out.mkdir(parents=True,exist_ok=False)
 try:
  if review:result=audit_child(review,version)
  else:
   if cli is None:
    from compatibility import install_runtime
    cli=install_runtime(out/'installed-release',release)
   cap=inspect_child_runtime(cli,version);save(out/'actual-source-capability.json',cap);require(cap['qualified'],'unsupported actual child source contract')
   C=out/'capture';command=[sys.executable,str(HERE/'child-v1/run.py'),'--cli',str(cli),'--mode','tools','--out',str(C)]
   with (out/'driver.stdout').open('wb') as stdout,(out/'driver.stderr').open('wb') as stderr:code=subprocess.run(command,stdout=stdout,stderr=stderr).returncode
   save(out/'driver-process.json',{'command':command,'exitCode':code,'zeroIsNotFixed':True});require(code==0,'child capture failed exit '+str(code))
   command=[shutil.which('node'),str(HERE/'child-v1/selector_mode.mjs'),str(cli),str(C)]
   with (out/'selector.stdout').open('wb') as stdout,(out/'selector.stderr').open('wb') as stderr:code=subprocess.run(command,env=load(C/'isolated-env.json'),cwd=C,stdout=stdout,stderr=stderr).returncode
   save(out/'selector-process.json',{'command':command,'exitCode':code});require(code==0,'child actual tools selector failed')
   result=audit_child(C,version)
  save(out/'audit.json',result)
 except Exception as error:result={'verdict':'inconclusive','reasons':[type(error).__name__+': '+str(error)]}
 result.update(id='child-result-duplicates',implemented=True,evidencePath=str(out/'row.json'));save(out/'row.json',result);return result
