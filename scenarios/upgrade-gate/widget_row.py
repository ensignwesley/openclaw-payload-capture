"""Scheduled-widget row: stock core, actual scheduled grant, both same-session orders.

No capture-completion/exit-zero shortcut can produce fixed. Unknown source,
missing trigger/grant/session/mode evidence or unexercised widget is inconclusive.
"""
import hashlib,importlib.util,json,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];NATIVE=ROOT/'scenarios/scheduled-widget'
spec=importlib.util.spec_from_file_location('widget_compare_blocks',NATIVE/'compare_blocks.py');blocks=importlib.util.module_from_spec(spec);spec.loader.exec_module(blocks)
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
load=lambda p:json.loads(Path(p).read_text())
def save(p,d):
 with Path(p).open('x') as out:json.dump(d,out,indent=2);out.write('\n')
def require(c,m):
 if not c:raise ValueError(m)
def inspect_widget_runtime(cli,version):
 cli=Path(cli).resolve();package=load(cli.parent/'package.json');require(package.get('name')=='openclaw' and package.get('version')==version,'widget runtime identity/version mismatch')
 attempts=[]
 for profile in load(HERE/'widget-source-profiles.json')['profiles']:
  files=[{'file':n,'sha256':sha(cli.parent/'dist'/n) if (cli.parent/'dist'/n).is_file() else None,'expectedSha256':h} for n,h in profile['sources'].items()]
  matched=all(f['sha256']==f['expectedSha256'] for f in files) and sha(cli)==profile['entryPointSha256']
  attempts.append({'id':profile['id'],'matched':matched,'files':files})
  if matched:return {'schema':'scheduled-widget-source-capability-v1','qualified':True,'version':version,'profile':profile,'attempts':attempts}
 return {'schema':'scheduled-widget-source-capability-v1','qualified':False,'version':version,'reason':'unknown-stock-widget-grant/trigger/prompt/tools-selector-source','attempts':attempts}

CHECKS=('sourceQualified','completeFourRequests','bothOrders','realScheduledGrant','sameSessionPerPair','actualTriggersAndTerminals','toolsModeSelected','coreWidgetExercised','frozenScenarioAndConfig','rawBodiesAndResponsesQualified','earlierHistoryRetained')
def adapt_widget(evidence):
 checks=evidence.get('checks',{});missing=[name for name in CHECKS if checks.get(name) is not True]
 if evidence.get('schema')!='scheduled-widget-audit-v1':missing.append('unrecognized-audit')
 pairs=evidence.get('pairs',[])
 if len(pairs)!=2 or any(not p.get('blocks') for p in pairs):missing.append('missing-block-comparisons')
 if missing:return {'verdict':'inconclusive','reasons':['missing/unexercised/unknown: '+','.join(missing)]}
 drift=any(b.get('textEqual') is not True for p in pairs for b in p['blocks'])
 return {'verdict':'present' if drift else 'fixed','reasons':['qualified-system-block-text-drift' if drift else 'qualified-no-system-block-text-drift-in-both-orders']}

def qualify_trigger_receipts(receipts,scenario):
 expected=[]
 for pair,order in enumerate(scenario['orders'],1):
  prefix=f'pair{pair}';expected.append(prefix+'-reset')
  for kind in order:
   expected.extend([prefix+'-scheduled-'+suffix for suffix in ('add','run','receipt','remove')] if kind=='scheduled' else [prefix+'-ordinary-'+suffix for suffix in ('start','wait')])
 actual=[]
 for receipt in receipts:
  label=receipt.get('label')
  if actual and label==actual[-1] and label.endswith('-scheduled-receipt'):continue
  actual.append(label)
 require(actual==expected,'concurrent/extra/misordered trigger receipts')
 terminals=[];sessionProof=[]
 def selected(label,method):return [r for r in receipts if r.get('label')==label and r.get('method')==method]
 for pair,order in enumerate(scenario['orders'],1):
  prefix=f'pair{pair}';reset=selected(prefix+'-reset','sessions.reset');require(len(reset)==1 and reset[0]['result'].get('ok') is True and reset[0]['result'].get('key')=='agent:main:main' and reset[0]['params']=={'key':'agent:main:main','reason':'new'},'missing actual pair reset');sid=reset[0]['result']['entry']['sessionId']
  add=selected(prefix+'-scheduled-add','cron.add');run=selected(prefix+'-scheduled-run','cron.run');done=selected(prefix+'-scheduled-receipt','cron.runs');start=selected(prefix+'-ordinary-start','chat.send');wait=selected(prefix+'-ordinary-wait','agent.wait')
  require(len(add)==len(run)==len(start)==len(wait)==1,'missing actual trigger receipts');add=add[0];job=add['result'];jid=job['id']
  for data in (add['params'],job):require(data['sessionTarget']=='session:agent:main:main' and data['payload']['kind']=='agentTurn' and data['payload']['message']==scenario['message'] and data['payload']['toolsAllow']==scenario['scheduledToolsAllow'] and data['delivery']['mode']=='none','actual scheduled core grant/session target missing')
  require(run[0]['params']=={'id':jid,'mode':'force'},'not a real forced cron occurrence')
  entries=[entry for receipt in done for entry in receipt['result'].get('entries',receipt['result'].get('runs',[]))]
  require(len(entries)==1,'missing/ambiguous scheduled terminal');terminal=entries[0]
  require(terminal.get('jobId')==jid and terminal.get('action')=='finished' and terminal.get('status')=='ok' and terminal.get('sessionKey')=='agent:main:main','unqualified cron terminal/target')
  require(start[0]['params'].get('sessionKey')=='agent:main:main' and start[0]['params'].get('message')==scenario['message'] and start[0]['params'].get('deliver') is False,'not ordinary frozen chat.send')
  ordinary=wait[0]['result'];require(ordinary.get('status')=='ok' and ordinary.get('runId')==start[0]['result'].get('runId') and wait[0]['params']['runId']==ordinary['runId'],'ordinary terminal run mismatch')
  require(sid and terminal.get('sessionId')==ordinary.get('terminalReceipt',{}).get('sessionId')==sid,'both pair turns not on actual same session')
  require(selected(prefix+'-scheduled-remove','cron.remove')[0]['params']=={'id':jid},'synthetic job not removed')
  terminals.extend([terminal['runId'],ordinary['runId']]);sessionProof.append({'order':order,'sessionKey':'agent:main:main','sessionId':sid,'jobId':jid,'scheduledRunId':terminal['runId'],'ordinaryRunId':ordinary['runId'],'grant':job['payload']['toolsAllow']})
 require(len(set(terminals))==4,'duplicate run terminals')
 return sessionProof


def widget_contrast_exercised(bodies):
 if len(bodies)!=4:return False
 text=lambda body:'\n'.join(block.get('text','') for block in body.get('system',[]) if isinstance(block,dict))
 scheduled=text(bodies[0]);ordinary=text(bodies[2])
 return ('show_widget' in scheduled and 'Inline availability is per turn' in scheduled
         and 'Custom authoring is unavailable' not in scheduled
         and 'Custom authoring is unavailable' in ordinary)


def earlier_history_retained(bodies):
 if len(bodies)!=4:return False
 for offset in (0,2):
  left=bodies[offset].get('messages',[]);right=bodies[offset+1].get('messages',[])
  if not left or len(right)<=len(left) or right[0]!=left[0]:return False
  if not any(m.get('role')=='assistant' and (m.get('content')=='OK' or any(isinstance(c,dict) and c.get('type')=='text' and c.get('text')=='OK' for c in m.get('content',[]) if isinstance(m.get('content'),list))) for m in right):return False
 return True


def audit_widget(capture,version):
 capture=Path(capture).resolve();checks={k:False for k in CHECKS};e={'schema':'scheduled-widget-audit-v1','version':version,'checks':checks,'pairs':[],'capture':str(capture),'scope':'Only stock scheduled show_widget grant vs ordinary same-session, tools enabled, both orders. Marker drift separate; no real cache/cost claim.'}
 try:
  complete=load(capture/'complete.json');provenance=load(capture/'capture-provenance.json');scenario=load(capture/'scenario.json');config=load(capture/'state/openclaw.json');capability=load(capture/'source-capability.json')
  require(complete.get('version')==provenance.get('version')==capability.get('version')==version,'captured widget release mismatch')
  profiles=load(HERE/'widget-source-profiles.json')['profiles'];matches=[p for p in profiles if p==capability.get('profile')]
  require(capability.get('schema')=='scheduled-widget-source-capability-v1' and capability.get('qualified') is True and len(matches)==1,'unrecognized widget source capability')
  profile=matches[0];require(all(sha(capture/'published-source'/n)==h for n,h in profile['sources'].items()),'retained widget owner source hash mismatch');require(sha(capture/'published-source/openclaw-entrypoint.mjs')==profile['entryPointSha256'],'retained entrypoint mismatch');checks['sourceQualified']=True
  require(scenario==load(NATIVE/'scenario.json') and sha(capture/'scenario.json')==provenance['scenarioSha256'],'widget frozen scenario mismatch')
  require(sha(capture/'state/openclaw.json')==provenance['configSha256'] and provenance['driverSha256'] in {sha(HERE/'widget-v1/run.py'),sha(HERE/'widget-v2/run.py')} and provenance['rigSha256']==sha(ROOT/'rig.py'),'widget config/driver/rig changed')
  model=config['models']['providers']['fixture'];require(model['api']=='anthropic-messages' and model['apiKey']=='synthetic-only' and model['baseUrl'].startswith('http://127.0.0.1:') and config['plugins']['enabled'] is False and config['models']['catalogRefresh']['enabled'] is False and config['cron']['enabled'] is True,'fixture isolation/grant configuration incomplete');checks['frozenScenarioAndConfig']=True
  rows=load(capture/'rows.json');require(len(rows)==4 and [r.get('n') for r in rows]==[1,2,3,4],'incomplete widget request count');checks['completeFourRequests']=True
  expected=['pair1-scheduled','pair1-ordinary','pair2-ordinary','pair2-scheduled'];require([r.get('phase') for r in rows]==expected,'wrong widget turn order');checks['bothOrders']=True
  receipts=load(capture/'rpc-receipts.json');calls=load(capture/'cli-processes.json');require(calls and all(c['exitCode']==0 for c in calls),'CLI setup/run failure')
  require(not (capture/'STOP.json').exists() and not (capture/'errors.json').exists(),'capture contains setup/handler failure')
  bodies=[]
  sys.path.insert(0,str(ROOT));import rig
  for n in range(1,5):
   name=f'{n:02d}-request.body';response=f'{n:02d}-response.body';require(sha(capture/name)==complete['rawHashes'][name] and sha(capture/response)==complete['rawHashes'][response],'raw widget body changed')
   require((capture/response).read_bytes()==rig.events(),'nonfrozen widget fake response')
   body=load(capture/name);require(body.get('model')=='repro' and body.get('stream') is True and scenario['message'] in json.dumps(body.get('messages')),'fixture not actually in provider request')
   require(isinstance(body.get('system'),list) and body['system'] and all(b.get('type')=='text' and isinstance(b.get('text'),str) and b['text'] for b in body['system']),'unknown/empty actual system block schema');bodies.append(body)
  checks['rawBodiesAndResponsesQualified']=True
  require(earlier_history_retained(bodies),'earlier user/assistant history missing from second request');checks['earlierHistoryRetained']=True
  selector=load(capture/'mode-selector.json');require(selector.get('schema')=='widget-tools-selector-v1' and selector.get('profile')==profile['id'] and selector.get('version')==version and selector.get('module')==profile['modeSelectorModule'] and selector.get('moduleSha256')==profile['sources'][profile['modeSelectorModule']] and selector.get('configSha256')==provenance['configSha256'] and selector.get('qualified') is True and selector.get('mode')=='tools' and selector.get('enabled') is True and selector.get('codeMode') is False,'tools selector unqualified')
  require(config['tools']=={'profile':'full','codeMode':False,'toolSearch':{'enabled':True,'mode':'tools'}} and all({'tool_search','dispatch_action'}<=set(t['name'] for t in b['tools']) for b in bodies),'tools mode not exercised on wire');checks['toolsModeSelected']=True;e['modeSelector']=selector
  # Tie each structured RPC receipt to its actual CLI stdout and command/params.
  rpc_calls=[c for c in calls if c.get('command',[])[:2]==['gateway','call']]
  require(len(rpc_calls)==len(receipts),'missing raw RPC command receipts')
  for call,receipt in zip(rpc_calls,receipts):
   command=call['command'];raw=(capture/(call['label']+'.stdout')).read_bytes()
   require(command[2]==receipt['method'] and json.loads(command[command.index('--params')+1])==receipt['params'] and json.loads(raw[raw.index(b'{'):])==receipt['result'],'raw RPC stdout/params disagree with structured receipt')
   require((capture/(call['label']+'.stderr')).is_file(),'missing RPC stderr receipt')
  e['sessionAndTriggerProof']=qualify_trigger_receipts(receipts,scenario)
  checks['realScheduledGrant']=checks['sameSessionPerPair']=checks['actualTriggersAndTerminals']=True
  for pair,order in enumerate(scenario['orders'],1):
   left,right=(capture/f'{(pair-1)*2+i:02d}-request.body' for i in [1,2]);comparison=blocks.compare(left,right)
   e['pairs'].append({'order':order,'blocks':comparison,'toolDefinitionsEqual':bodies[(pair-1)*2].get('tools')==bodies[(pair-1)*2+1].get('tools'),'markerOnlyBlocks':[b['block'] for b in comparison if b['textEqual'] and not b['equal']],'normalization':'none'})
  require(widget_contrast_exercised(bodies),'stock scheduled-first widget grant / ordinary-first unavailable contrast not both exercised');checks['coreWidgetExercised']=True
 except Exception as error:e['qualificationError']=type(error).__name__+': '+str(error)
 e.update(adapt_widget(e));return e

def run_widget_row(version,out,release,cli=None,review=None):
 out=Path(out);out.mkdir(parents=True,exist_ok=False)
 try:
  if review:result=audit_widget(Path(review),version)
  else:
   if cli is None:
    from compatibility import install_runtime
    cli=install_runtime(out/'installed-release',release)
   capability=inspect_widget_runtime(cli,version);save(out/'actual-source-capability.json',capability);require(capability['qualified'],'unsupported actual widget source/grant/selector contract')
   capture=out/'capture';command=[sys.executable,str(HERE/'widget-v2/run.py'),'--cli',str(cli),'--mode','tools','--out',str(capture)]
   with (out/'driver.stdout').open('wb') as stdout,(out/'driver.stderr').open('wb') as stderr:code=subprocess.run(command,stdout=stdout,stderr=stderr).returncode
   save(out/'driver-process.json',{'command':command,'exitCode':code,'zeroIsNotFixed':True});require(code==0,'widget capture failed exit '+str(code))
   command=[shutil.which('node'),str(HERE/'widget-v1/selector_mode.mjs'),str(cli),str(capture)]
   with (out/'selector.stdout').open('wb') as stdout,(out/'selector.stderr').open('wb') as stderr:code=subprocess.run(command,env=load(capture/'isolated-env.json'),cwd=capture,stdout=stdout,stderr=stderr).returncode
   save(out/'selector-process.json',{'command':command,'exitCode':code});require(code==0,'actual widget tools-mode selector failed')
   result=audit_widget(capture,version)
  save(out/'audit.json',result)
 except Exception as error:result={'verdict':'inconclusive','reasons':[type(error).__name__+': '+str(error)]}
 result.update(id='scheduled-widget',implemented=True,evidencePath=str(out/'row.json'));save(out/'row.json',result);return result
