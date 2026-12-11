#!/usr/bin/env python3
"""Stock 17-turn image history scenario against bounded loopback canned upstream."""
import argparse,datetime,hashlib,http.server,json,os,re,shutil,subprocess,sys,threading,time,traceback,urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT));import capture,rig
from analyze import measure,consecutive,classify
from storage import read_storage
sha=lambda x:hashlib.sha256(x).hexdigest()
def require(c,m):
 if not c:raise RuntimeError(m)
def main():
 p=argparse.ArgumentParser();p.add_argument('--cli',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--fixture',type=Path,required=True);a=p.parse_args()
 run=a.out.resolve();run.mkdir(parents=True,exist_ok=False);cli=a.cli.resolve();fixture=a.fixture.resolve();node=shutil.which('node');version=json.loads((cli.parent/'package.json').read_text())['version']
 require(version in ('2026.12.8','2026.10.33'),'unsupported version');capture.verify_rig()
 manifest=json.loads((fixture/'manifest.json').read_text());response=(fixture/'response.body').read_bytes();require(response==rig.events(),'frozen canned response differs');require(json.loads(response.decode().split('data: ',1)[1].split('\n',1)[0])['message']['model']=='repro','canned model mismatch')
 for row in manifest['turns']:
  if 'file' in row:raw=(fixture/row['file']).read_bytes();require(sha(raw)==row['sha256'] and len(raw)==row['bytes'],'frozen image differs')
 def save(name,value):
  target=run/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(value if isinstance(value,bytes) else (json.dumps(value,indent=2)+'\n').encode())
 rows=[];receipts=[];storage=[];errors=[];active=0;gateway=None;observer=None;lock=threading.Lock()
 class Handler(http.server.BaseHTTPRequestHandler):
  def log_message(self,*args):pass
  def do_POST(self):
   raw=self.rfile.read(int(self.headers.get('Content-Length',0)))
   with lock:
    n=len(rows)+1;file=f'{n:02d}-request.body';save(file,raw)
    record={'n':n,'file':file,'activeTurn':active,'path':self.path,'receivedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'requestBytes':len(raw),'requestSha256':sha(raw)};rows.append(record);save('rows.json',rows)
   try:
    require(n<=manifest['hardRequestCeiling'],'hard bounded request ceiling')
    require(self.path in ('/v1/messages','/messages'),'unexpected path')
    body=json.loads(raw);require(body['model']=='repro','unknown model')
    require(active>=1 and active<=17,'background request')
    require(sum(r['activeTurn']==active for r in rows)==1,'extra request within turn rejected')
    require(manifest['turns'][active-1]['message'] in raw.decode(),'expected ordinary source turn absent')
    require(body.get('stream') is True,'expected streaming Messages route')
    record.update(measure(raw));record['toolCount']=len(body.get('tools',[]));record['syntheticUsage']=True
    save('rows.json',rows);save(f'{n:02d}-response.body',response)
    self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(response)));self.end_headers();self.wfile.write(response);self.wfile.flush()
   except BaseException as ex:
    errors.append({'request':n,'error':str(ex),'trace':traceback.format_exc()});save('errors.json',errors)
    try:self.send_response(400);self.end_headers()
    except OSError:pass
 server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start();gp=capture.free_port()
 home,state,work=[run/n for n in ('home','state','workspace')]
 for d in (home,state,work):d.mkdir(mode=0o700)
 config={'gateway':{'mode':'local','bind':'loopback','port':gp,'auth':{'mode':'token','token':'synthetic-only'}},'agents':{'defaults':{'workspace':str(work),'skipBootstrap':True,'utilityModel':'','timeoutSeconds':120,'model':{'primary':'fixture/repro','fallbacks':[]}}},'models':{'mode':'replace','catalogRefresh':{'enabled':False},'providers':{'fixture':{'baseUrl':f'http://127.0.0.1:{server.server_port}','api':'anthropic-messages','apiKey':'synthetic-only','models':[{'id':'repro','name':'Synthetic image replay','contextWindow':200000,'maxTokens':2048,'input':['text','image'],'cost':{'input':0,'output':0,'cacheRead':0,'cacheWrite':0}}]}}},'tools':{'profile':'full','codeMode':False,'toolSearch':{'enabled':True,'mode':'tools'}},'plugins':{'enabled':False,'slots':{'memory':'none'}},'update':{'checkOnStart':False},'cron':{'enabled':False},'browser':{'enabled':False},'discovery':{'mdns':{'mode':'off'}},'logging':{'level':'debug','file':str(run/'gateway-file.log')}}
 save('state/openclaw.json',config)
 env={'HOME':str(home),'PATH':str(Path(node).parent)+':/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC','SHELL':'/bin/bash','OPENCLAW_STATE_DIR':str(state),'OPENCLAW_CONFIG_PATH':str(state/'openclaw.json'),'OPENCLAW_AGENT_DIR':str(state/'agents/main/agent'),'OPENCLAW_GATEWAY_TOKEN':'synthetic-only','OPENCLAW_NO_RESPAWN':'1'};save('isolated-env.json',env)
 save('frozen-inputs.json',{'fixtureManifestSha256':sha((fixture/'manifest.json').read_bytes()),'fixture':str(fixture),'responseSha256':sha(response),'sourceFiles':{str(f.relative_to(ROOT)):sha(f.read_bytes()) for f in HERE.rglob('*') if f.is_file() and '__pycache__' not in f.parts},'sealedFiles':{n:sha((ROOT/n).read_bytes()) for n in ('capture.py','rig.py','provenance.json')},'version':version,'configSha256':sha((state/'openclaw.json').read_bytes())})
 def snapshot(turn,archive=False):
  target=run/('initial-durable' if turn==0 else 'final-durable') if archive else None
  if target:target.mkdir(exist_ok=True)
  value=read_storage(state,turn,target);storage.append(value);save('storage.json',storage);return value
 try:
  proc=subprocess.run([node,str(cli),'config','validate'],env=env,cwd=run,capture_output=True,timeout=40);save('config-validate.stdout',proc.stdout);save('config-validate.stderr',proc.stderr);require(proc.returncode==0,'config validation failed')
  with (run/'gateway.log').open('wb') as log:gateway=subprocess.Popen([node,str(cli),'gateway','run','--bind','loopback','--port',str(gp)],env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT)
  opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+90
  while time.monotonic()<deadline:
   require(gateway.poll() is None,'Gateway startup failed')
   try:
    with opener.open(f'http://127.0.0.1:{gp}/readyz',timeout=.5) as r:
     if r.status==200:break
   except OSError:time.sleep(.5)
  else:raise RuntimeError('Gateway readiness timeout')
  with (run/'observer.log').open('wb') as log:observer=subprocess.Popen([node,str(HERE/'observe.mjs'),str(cli),f'ws://127.0.0.1:{gp}',str(run/'ws-events.jsonl')],env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT)
  deadline=time.monotonic()+25
  while time.monotonic()<deadline:
   require(observer.poll() is None,'WS observer exited')
   if (run/'ws-events.jsonl').exists() and '"type":"hello"' in (run/'ws-events.jsonl').read_text():break
   time.sleep(.25)
  else:raise RuntimeError('WS observer handshake failed')
  snapshot(0,True)
  for turn in range(1,18):
   active=turn
   proc=subprocess.run([node,str(HERE/'driver.mjs'),str(cli),f'ws://127.0.0.1:{gp}',str(fixture),str(turn)],env=env,cwd=run,capture_output=True,timeout=125)
   save(f'turn-{turn:02d}.stdout',proc.stdout);save(f'turn-{turn:02d}.stderr',proc.stderr);require(proc.returncode==0,f'turn {turn} driver failed exit {proc.returncode}')
   lines=[l for l in proc.stdout.decode().splitlines() if l.startswith('ROW3_RECEIPT ')];require(len(lines)==1,'missing actual terminal receipt');receipt=json.loads(lines[0][len('ROW3_RECEIPT '):]);receipts.append(receipt);save('terminal-receipts.json',receipts)
   require(receipt['wait'].get('status')=='ok','run not terminal OK');require(len(rows)==turn and not errors,'unexpected provider sequence');snapshot(turn)
   print(json.dumps({'turn':turn,'requestBytes':rows[-1]['requestBytes'],'images':len(rows[-1]['images']),'transcriptBytes':storage[-1]['transcriptBytes'],'eventCount':storage[-1]['eventCount']}),flush=True)
  active=0;time.sleep(2);snapshot(17,True)
  ws=[json.loads(l) for l in (run/'ws-events.jsonl').read_text().splitlines()];wscompact=[e for e in ws if re.search('compact',json.dumps(e),re.I)]
  logs='\n'.join(p.read_text(errors='replace') for p in (run/'gateway.log',run/'gateway-file.log') if p.exists());logcompact=[line for line in logs.splitlines() if re.search(r'compact',line,re.I)]
  lifecycle=[e for e in ws if e.get('event',{}).get('event')=='agent' and e['event'].get('payload',{}).get('stream')=='lifecycle']
  lifecycle_ids={e['event']['payload'].get('runId') for e in lifecycle}
  compact={'wsCompactionEvents':wscompact,'logCompactionLines':logcompact,'durableCompactionEntries':storage[-1]['compactionEntries'],'initialFields':storage[0]['compactionFields'],'finalFields':storage[-1]['compactionFields'],'lifecycleEvents':lifecycle,'all17RunIdsInLifecycle':all(r['start']['runId'] in lifecycle_ids for r in receipts)}
  compact['perRunLifecyclePhases']={r['start']['runId']:sorted({e['event']['payload'].get('data',{}).get('phase','') for e in lifecycle if e['event']['payload'].get('runId')==r['start']['runId']}) for r in receipts}
  compact['all17HaveStartAndEnd']=all('start' in phases and 'end' in phases for phases in compact['perRunLifecyclePhases'].values())
  compact['perTurnCompactionCounts']=[{'turn':s['turn'],'counts':[f['value'] for f in s['compactionFields'] if f['path'].lower().endswith('/compactioncount')]} for s in storage if s['turn']>0]
  compact['explicitCountsAllZero']=bool(compact['perTurnCompactionCounts']) and all(c['counts'] and all(v==0 for v in c['counts']) for c in compact['perTurnCompactionCounts'])
  compact['qualifiedAbsent']=not wscompact and not logcompact and not compact['durableCompactionEntries'] and compact['all17HaveStartAndEnd'] and compact['explicitCountsAllZero']
  save('compaction.json',compact)
  comparisons=[consecutive(a,b,a['file'],b['file']) for a,b in zip(rows,rows[1:])];save('consecutive.json',comparisons)
  result={'version':version,'verdict':classify(rows,receipts,storage,compact),'requests':len(rows),'terminalOK':len(receipts),'sessionKey':'agent:main:main','fixtureManifestSha256':sha((fixture/'manifest.json').read_bytes()),'firstMessageChangeCount':sum(x['firstMessageChanged'] for x in comparisons),'messageCountDropCount':sum(x['messageCountDelta']<0 for x in comparisons),'oldestSourceTurnChangeCount':sum(x['oldestSourceTurnChanged'] for x in comparisons),'logicalImageLossCount':sum(bool(x['lostSourceImages']) for x in comparisons),'finalDecodedImageBytes':rows[-1]['decodedImageBytes'],'finalEncodedImageBytes':rows[-1]['encodedImageBytes'],'storedTranscriptBytes':storage[-1]['transcriptBytes'],'storedEventCount':storage[-1]['eventCount'],'storedDecimalThresholdCrossedBeforePlaintext':any(s['turn']<=15 and s['transcriptBytes']>10000000 for s in storage),'storedBinaryThresholdCrossedBeforePlaintext':any(s['turn']<=15 and s['transcriptBytes']>10485760 for s in storage),'noCompactionQualified':compact['qualifiedAbsent'],'externalProviderCalls':0,'usage':'explicitly synthetic canned100input/20output; no actual cache write/read or cost proven','limits':'raw request ceiling19 (17 expected), unknown model/path/background/extra per turn rejected; sealed recorder definitions unchanged'}
  save('result.json',result);print(json.dumps(result,indent=2),flush=True)
 except BaseException as ex:
  save('STOP.json',{'verdict':'SETUP_UNQUALIFIED','error':str(ex),'trace':traceback.format_exc(),'requests':len(rows),'terminalOK':len(receipts)});raise
 finally:
  active=0
  for proc in (observer,gateway):
   if proc:
    proc.terminate()
    try:proc.wait(15)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
  server.shutdown();server.server_close();snapshot(len(receipts),True)
if __name__=='__main__':main()
