#!/usr/bin/env python3
"""One stock requester -> spawn -> yield -> child completion -> announce handoff."""
import argparse, base64, ctypes, sqlite3, datetime, hashlib, http.server, json, os, shutil, subprocess, sys, threading, time, traceback, urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT)); import capture
sys.path.insert(0,str(ROOT/'scenarios/scheduled-widget')); from compare_blocks import compare,cache_paths

def require(c,m):
    if not c: raise RuntimeError(m)
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(b): return hashlib.sha256(b).hexdigest()
def sse(model,number,tool=None,params=None,text='SYNTHETIC_COMPLETION_DONE'):
    content={'type':'tool_use','id':f'synthetic-{number}','name':tool,'input':{}} if tool else {'type':'text','text':''}
    events=[{'type':'message_start','message':{'id':f'synthetic-{number}','type':'message','role':'assistant','model':model,'content':[],'stop_reason':None,'stop_sequence':None,'usage':{'input_tokens':100,'output_tokens':0}}},
      {'type':'content_block_start','index':0,'content_block':content},
      {'type':'content_block_delta','index':0,'delta':{'type':'input_json_delta','partial_json':json.dumps(params)} if tool else {'type':'text_delta','text':text}},
      {'type':'content_block_stop','index':0},
      {'type':'message_delta','delta':{'stop_reason':'tool_use' if tool else 'end_turn','stop_sequence':None},'usage':{'output_tokens':20}}, {'type':'message_stop'}]
    return ''.join('event: '+e['type']+'\ndata: '+json.dumps(e)+'\n\n' for e in events).encode()

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--cli',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--mode',choices=['tools','directory'],default='tools');a=p.parse_args()
    run=a.out.resolve();run.mkdir(parents=True,exist_ok=False);cli=a.cli.resolve();node=shutil.which('node')
    package=json.loads((cli.parent/'package.json').read_text());scenario=json.loads((HERE/'scenario.json').read_text())
    require(package['version'] in scenario['versions'],'unsupported published version')
    capture.verify_rig();rows=[];errors=[];root_count=0;lock=threading.Lock();release=threading.Event();completion=threading.Event();child_seen=threading.Event();gateway=None
    def save(name,value): (run/name).write_bytes(value if isinstance(value,bytes) else (json.dumps(value,indent=2)+'\n').encode())
    def database_snapshot(dest):
        output={}
        allowed={'subagent_runs','task_runs','session_state_events','session_nodes','session_windows','session_pending_inputs','session_input_completions','message_tool_run_outcomes','transcript_events'}
        for path in (run/'state').rglob('*.sqlite'):
            if path.name not in ('openclaw.sqlite','openclaw-agent.sqlite'):continue
            source=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);source.row_factory=sqlite3.Row
            dbname=str(path.relative_to(run/'state')).replace('/','--')
            target=sqlite3.connect(dest/(dbname+'.snapshot'));source.backup(target);target.close()
            tables={}
            for table, in source.execute("select name from sqlite_master where type='table'"):
                if table not in allowed:continue
                values=[]
                for row in source.execute('select * from '+table):
                    value=dict(row)
                    if table=='transcript_events' and value.get('event_zstd'):
                        z=ctypes.CDLL('libzstd.so.1');z.ZSTD_decompress.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t];z.ZSTD_decompress.restype=ctypes.c_size_t
                        blob=value['event_zstd'];size=value['event_utf8_bytes'];buf=ctypes.create_string_buffer(size);actual=z.ZSTD_decompress(buf,size,blob,len(blob));require(actual==size,'zstd event length mismatch')
                        value['decoded_event_json']=buf.raw[:actual].decode()
                    for key,v in list(value.items()):
                        if isinstance(v,bytes):value[key]={'base64':base64.b64encode(v).decode()}
                    values.append(value)
                tables[table]=values
            source.close();output[dbname]=tables
        (dest/'database-rows.json').write_text(json.dumps(output,indent=2)+'\n')
        return output
    def snapshot(label):
        dest=run/label;dest.mkdir(exist_ok=True)
        database_snapshot(dest)
        for path in (run/'state').rglob('*'):
            if path.is_file() and (path.suffix in ('.json','.jsonl') or 'log' in path.name):
                target=dest/path.relative_to(run/'state');target.parent.mkdir(parents=True,exist_ok=True)
                try: shutil.copyfile(path,target)
                except FileNotFoundError: pass
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            nonlocal root_count
            raw=self.rfile.read(int(self.headers['Content-Length']))
            try:
                require(self.path in ('/v1/messages','/messages'),'unexpected upstream path')
                body=json.loads(raw);model=body['model'];require(model in ('requester-fixture','child-fixture'),'unexpected model')
                with lock:
                    n=len(rows)+1;require(n<=6,'request ceiling exceeded')
                    if model=='requester-fixture': root_count+=1
                    step=root_count if model=='requester-fixture' else None
                    phase=('ordinary-spawn' if step==1 else 'ordinary-yield' if step==2 else 'candidate-announce') if step else 'real-child'
                    row={'n':n,'receivedAt':now(),'model':model,'phase':phase,'file':f'{n:02d}-request.body','toolCount':len(body.get('tools',[])),'toolNames':[x['name'] for x in body.get('tools',[])],'rawSha256':sha(raw)}
                    rows.append(row);save(row['file'],raw);save('rows.json',rows)
                if model=='child-fixture':
                    child_seen.set();require(release.wait(100),'parent yield release timeout');text='SYNTHETIC_CHILD_RESULT';tool=None;params=None
                elif step==1:
                    tool='dispatch_action';params={'id':'sessions_spawn','args':scenario['spawn']};require(tool in row['toolNames'],'actual deferred dispatcher not available');require('id' in next(t for t in body['tools'] if t['name']==tool)['input_schema']['properties'],'dispatcher schema not observed');text=''
                elif step==2:
                    require('childSessionKey' in raw.decode(),'spawn result absent before yield');tool='sessions_yield';params={'message':'Waiting for the one synthetic child.'};require(tool in row['toolNames'],'sessions_yield not available');text=''
                else:
                    require(step==3 and release.is_set(),'unexpected root provider turn before genuine child completion')
                    require('SYNTHETIC_CHILD_RESULT' in raw.decode(),'child result absent from candidate announce')
                    snapshot('at-announce-capture');save('announce-capture.json',{'capturedAt':now(),'request':n,'phase':phase,'ordinaryEndedBeforeChildRelease':True,'deliveryVerifiedBeforeCapture':'to be qualified from unmodified Gateway registry and transcript snapshots'})
                    tool=None;params=None;text='SYNTHETIC_COMPLETION_DONE'
                response=sse(model,n,tool,params,text);save(f'{n:02d}-response.body',response)
                self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(response)));self.end_headers();self.wfile.write(response);self.wfile.flush()
                if phase=='candidate-announce': completion.set()
                row['responseSentAt']=now();save('rows.json',rows)
            except BaseException as ex:
                errors.append({'at':now(),'error':str(ex),'trace':traceback.format_exc()});save('errors.json',errors)
                try:self.send_response(400);self.end_headers()
                except OSError:pass
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start();gp=capture.free_port()
    home,state,work=[run/n for n in ('home','state','workspace')]
    for d in (home,state,work):d.mkdir(mode=0o700)
    models=[{'id':m,'name':'Synthetic '+m,'contextWindow':200000,'maxTokens':2048,'input':['text'],'cost':{'input':0,'output':0,'cacheRead':0,'cacheWrite':0}} for m in ('requester-fixture','child-fixture')]
    config={'gateway':{'mode':'local','bind':'loopback','port':gp,'auth':{'mode':'token','token':'synthetic-only'}},
      'agents':{'defaults':{'workspace':str(work),'skipBootstrap':True,'utilityModel':'','timeoutSeconds':180,'model':{'primary':'fixture/requester-fixture','fallbacks':[]},'subagents':{'model':'fixture/child-fixture','maxConcurrent':1}}},
      'models':{'mode':'replace','catalogRefresh':{'enabled':False},'providers':{'fixture':{'baseUrl':f'http://127.0.0.1:{server.server_port}','api':'anthropic-messages','apiKey':'synthetic-only','models':models}}},
      'tools':{'profile':'full','codeMode':False,'toolSearch':{'enabled':True,'mode':a.mode}},
      'plugins':{'enabled':False,'slots':{'memory':'none'}},'update':{'checkOnStart':False},'cron':{'enabled':False},'browser':{'enabled':False},'discovery':{'mdns':{'mode':'off'}},'logging':{'level':'debug','file':str(run/'gateway-file.log')}}
    save('state/openclaw.json',config);save('scenario.json',scenario)
    frozen={str(p.relative_to(ROOT)):sha(p.read_bytes()) for p in [HERE/'run.py',HERE/'qualify.py',HERE/'test_qualify.py',HERE/'scenario.json',HERE/'README.md',ROOT/'run-restricted-settle',ROOT/'capture.py',ROOT/'rig.py',ROOT/'provenance.json',ROOT/'scenarios/scheduled-widget/compare_blocks.py',cli.parents[2]/'package.json',cli.parents[2]/'package-lock.json']}
    frozen['generated-config']=sha((state/'openclaw.json').read_bytes());save('frozen-inputs.json',frozen);save('build-info.json',json.loads((cli.parent/'dist/build-info.json').read_text()))
    env={'HOME':str(home),'PATH':str(Path(node).parent)+':/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC','SHELL':'/bin/bash','OPENCLAW_STATE_DIR':str(state),'OPENCLAW_CONFIG_PATH':str(state/'openclaw.json'),'OPENCLAW_AGENT_DIR':str(state/'agents/main/agent'),'OPENCLAW_GATEWAY_TOKEN':'synthetic-only','OPENCLAW_NO_RESPAWN':'1'};save('isolated-env.json',env)
    counter=0
    def rpc(method,params,label):
        nonlocal counter
        counter+=1;label=f'{counter:02d}-{label}';proc=subprocess.run([node,str(cli),'gateway','call',method,'--params',json.dumps(params),'--timeout','110000','--json'],env=env,cwd=run,capture_output=True,timeout=120)
        save(label+'.stdout',proc.stdout);save(label+'.stderr',proc.stderr);require(proc.returncode==0,label+' RPC failed')
        return json.loads(proc.stdout[proc.stdout.index(b'{'):])
    try:
        proc=subprocess.run([node,str(cli),'config','validate'],env=env,cwd=run,capture_output=True,timeout=30);save('config-validate.stdout',proc.stdout);save('config-validate.stderr',proc.stderr);require(proc.returncode==0,'config validation failed')
        with (run/'gateway.log').open('wb') as log:gateway=subprocess.Popen([node,str(cli),'gateway','run','--bind','loopback','--port',str(gp)],env=env,cwd=run,stdout=log,stderr=subprocess.STDOUT)
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}));deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            require(gateway.poll() is None,'Gateway startup failed')
            try:
                with opener.open(f'http://127.0.0.1:{gp}/readyz',timeout=.5) as r:
                    if r.status==200:break
            except OSError:time.sleep(.5)
        else:raise RuntimeError('readiness timeout')
        session='agent:main:main';start=rpc('chat.send',{'sessionKey':session,'message':scenario['ordinaryMessage'],'deliver':False,'idempotencyKey':'restricted-settle'},'ordinary-start')
        done=rpc('agent.wait',{'runId':start['runId'],'timeoutMs':90000},'ordinary-yield-wait');require(done.get('status')=='ok','ordinary requester did not finish normally')
        require(child_seen.wait(20),'no actual child request');require(root_count==2,'ordinary spawn and yield sequence incomplete')
        snapshot('after-yield-before-child-result')
        transcript=(run/'after-yield-before-child-result/database-rows.json').read_text()+'\n'+'\n'.join(p.read_text() for p in state.rglob('*.jsonl'))
        dbrows=json.loads((run/'after-yield-before-child-result/database-rows.json').read_text())
        events=[json.loads(r.get('event_json') or r.get('decoded_event_json')) for tables in dbrows.values() for r in tables.get('transcript_events',[]) if r.get('event_json') or r.get('decoded_event_json')]
        require(any(e.get('message',{}).get('toolName')=='sessions_yield' and e['message'].get('details',{}).get('status')=='yielded' for e in events),'no persisted genuine yielded tool result')
        save('child-release.json',{'releasedAt':now(),'ordinaryRunId':start['runId'],'ordinaryWait':done,'reason':'real requester yielded and ordinary run terminal; child fake response may now finish'})
        release.set();require(completion.wait(100),'no requester completion request captured');require(not errors,'fake upstream handler error')
        time.sleep(3);snapshot('terminal-state')
        rootrows=[r for r in rows if r['model']=='requester-fixture'];childrows=[r for r in rows if r['model']=='child-fixture'];require(len(rootrows)==3 and len(childrows)==1,'unexpected provider sequence')
        left,right=[run/r['file'] for r in (rootrows[0],rootrows[2])];bodies=[json.loads(p.read_bytes()) for p in (left,right)]
        blocks=compare(left,right)
        exact=[]
        for i in range(max(len(b.get('system',[])) for b in bodies)):
            pair=[]
            for b in bodies:
                block=b.get('system',[])[i] if i<len(b.get('system',[])) else None
                text=block.get('text','') if isinstance(block,dict) else ''
                require(isinstance(text,str) and bool(text),'system text must be actual nonempty string')
                pair.append({'exactText':text,'textUtf8Bytes':len(text.encode()),'textSha256':sha(text.encode()),'cache_control':block.get('cache_control')})
            exact.append({'block':i+1,'ordinary':pair[0],'announce':pair[1],'rawTextUtf8ByteDelta':pair[1]['textUtf8Bytes']-pair[0]['textUtf8Bytes']})
        result={'qualification':'PENDING_PROVENANCE_REVIEW','version':package['version'],'mode':{'toolSearchEnabled':True,'configuredMode':a.mode,'codeMode':False,'profile':'full'},'sessionKey':session,'ordinaryRunId':start['runId'],'requests':rows,'toolCounts':[len(b.get('tools',[])) for b in bodies],'toolDefinitionsEqual':bodies[0].get('tools')==bodies[1].get('tools'),'zeroToolsObserved':len(bodies[1].get('tools',[]))==0,'blocks':blocks,'exactSystemBlocks':exact,'cacheBreakpoints':[cache_paths(b) for b in bodies],'normalization':'none','externalProviderCalls':0,'limitations':['fake upstream does not prove cache read/write cost','canned scenario-specific SSE differs from sealed original rig: exactly spawn, yield, child result, announce text; no sealed recorder edits','qualification requires genuine announce provenance plus delivery timing review, not merely child-result substring']}
        save('complete.json',result)
        import qualify
        save('qualification.json',qualify.qualify(run))
        qualified=json.loads((run/'qualification.json').read_text());print(json.dumps({k:qualified[k] for k in ('qualification','zeroToolsQualification','sourceTool','toolCounts','toolDefinitionsEqual')},indent=2),flush=True)
    except BaseException as ex:
        save('STOP.json',{'qualification':'SETUP_INVALID','error':str(ex),'trace':traceback.format_exc(),'rows':rows});raise
    finally:
        release.set()
        if gateway is not None:
            gateway.terminate()
            try:gateway.wait(15)
            except subprocess.TimeoutExpired:gateway.kill();gateway.wait()
        server.shutdown();server.server_close();snapshot('stopped-state')
if __name__=='__main__':main()
