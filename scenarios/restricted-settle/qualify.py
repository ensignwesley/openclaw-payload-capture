#!/usr/bin/env python3
"""Post-capture qualification of raw synthetic Gateway snapshots; never fabricates inputs."""
import argparse,datetime,hashlib,json
from pathlib import Path

def require(c,m):
    if not c:raise RuntimeError(m)
def events(tables):
    return [(r['session_id'],r['seq'],json.loads(r.get('event_json') or r['decoded_event_json'])) for r in tables.get('transcript_events',[]) if r.get('event_json') or r.get('decoded_event_json')]
def system_spans(path):
    # JSON decoder locates top-level system array then original element byte spans.
    raw=Path(path).read_bytes();s=raw.decode();dec=json.JSONDecoder();i=1
    while True:
        while s[i].isspace() or s[i]==',':i+=1
        if s[i]=='}':raise RuntimeError('missing system')
        key,i=dec.raw_decode(s,i)
        while s[i].isspace():i+=1
        require(s[i]==':','JSON key separator');i+=1
        while s[i].isspace():i+=1
        if key!='system':_,i=dec.raw_decode(s,i);continue
        require(s[i]=='[','expected system array');i+=1;out=[]
        while True:
            while s[i].isspace() or s[i]==',':i+=1
            if s[i]==']':return out
            start=i;_,i=dec.raw_decode(s,i);block=s[start:i].encode();out.append({'byteStart':len(s[:start].encode()),'byteEnd':len(s[:i].encode()),'rawBytes':len(block),'rawSha256':hashlib.sha256(block).hexdigest(),'rawUtf8':block.decode()})

def qualify(run):
    c=json.loads((run/'complete.json').read_text());at=json.loads((run/'at-announce-capture/database-rows.json').read_text());before=json.loads((run/'after-yield-before-child-result/database-rows.json').read_text());release=json.loads((run/'child-release.json').read_text())
    state=at['state--openclaw.sqlite'];agent=at['agents--main--agent--openclaw-agent.sqlite'];es=events(agent)
    require(len(state['subagent_runs'])==1,'must have exactly one actual subagent')
    child=json.loads(state['subagent_runs'][0]['payload_json']);parentid=child['completionRequesterSessionId'];childkey=child['childSessionKey'];childrun=child['runId'];childid=child['childSessionIdentity']['sessionId']
    require(child['requesterSessionKey']==c['sessionKey']=='agent:main:main','wrong requester')
    require(child['execution']['status']=='terminal' and child['execution']['outcome']['status']=='ok','child not terminal OK before capture')
    require(child['completion']['resultText']=='SYNTHETIC_CHILD_RESULT','result mismatch')
    require(child['delivery']['status']=='pending','delivery not pending at capture')
    require(not any(k in child['delivery'] for k in ('verifiedAt','deliveredAt','deliveryVerifiedAt','requesterVisibleFinalDeliveredAt')),'delivery verification already recorded')
    require(child['requesterSettleWake']['batchRunIds']==[childrun],'not a single-child batch')
    turns=[(seq,e) for sid,seq,e in es if sid==parentid and e.get('message',{}).get('role')=='user']
    require(len(turns)==2,'ordinary plus one genuine completion expected');ordinary,completion=[e for seq,e in turns]
    legacy=c['version']=='2026.10.33'
    if legacy:
        require('provenance' not in ordinary['message'],'unexpected legacy ordinary provenance shape')
        require(ordinary['message']['idempotencyKey']==c['ordinaryRunId']+':user','legacy ordinary RPC identity mismatch')
        require(ordinary['message']['content']==json.loads((run/'scenario.json').read_text())['ordinaryMessage'],'legacy ordinary text mismatch')
        require(any(v.get('id')=='cli' and v.get('mode')=='cli' for v in ordinary['message']['__openclaw']['transport']['clients']),'legacy ordinary not CLI transport')
        ordinaryOriginProof='Actual chat.send RPC, matching persisted idempotency key/text and CLI transport; this published version omits external_user provenance. No provenance synthesized.'
    else:
        require(ordinary['message']['provenance']['kind']=='external_user','ordinary provenance wrong')
        ordinaryOriginProof='Persisted external_user provenance and supported chat.send RPC.'
    prov=completion['message']['provenance'];require(prov['kind']=='inter_session' and prov['sourceChannel']=='internal' and prov['sourceSessionKey']==childkey,'completion provenance mismatch')
    require(prov['sourceTool'] in ('subagent_announce','subagent_settle'),'not a real subagent completion route')
    envelope=completion['message'].get('__openclaw',{}).get('subagentCompletions')
    if legacy:
        require(envelope is None,'unexpected legacy typed envelope shape')
        require(completion['message']['idempotencyKey'].startswith('announce:requester-settle:') and childrun in completion['message']['idempotencyKey'],'legacy completion run link mismatch')
        require(child['completion']['resultText'] in completion['message']['content'] and child['label'] in completion['message']['content'],'legacy completion result envelope mismatch')
        completionEnvelopeProof='Persisted inter_session provenance names exact child session; real admitted result envelope contains captured child result/label; completion idempotency key and singleton requesterSettleWake batch link exact child run. This version omits newer typed subagentCompletions field.'
    else:
        require(envelope is not None and len(envelope)==1 and envelope[0]['runId']==childrun and envelope[0]['sessionKey']==childkey,'completion envelope identity mismatch')
        completionEnvelopeProof='Persisted subagentCompletions typed envelope matches exact child session/run.'
    parent_events=[e for sid,seq,e in es if sid==parentid]
    toolcalls=[v['name'] for e in parent_events for v in e.get('message',{}).get('content',[]) if isinstance(v,dict) and v.get('type')=='toolCall']
    require(toolcalls==['dispatch_action','sessions_yield'],'unexpected executed tools')
    dispatches=[v for e in parent_events for v in e.get('message',{}).get('content',[]) if isinstance(v,dict) and v.get('type')=='toolCall' and v.get('name')=='dispatch_action']
    require(len(dispatches)==1 and dispatches[0]['arguments']['id']=='sessions_spawn','dispatcher did not target genuine spawn')
    yielded=[e for e in parent_events if e.get('message',{}).get('toolName')=='sessions_yield'];require(len(yielded)==1 and yielded[0]['message']['details']['status']=='yielded','yield not verified')
    old_agent=before['agents--main--agent--openclaw-agent.sqlite'];require(any(e.get('message',{}).get('toolName')=='sessions_yield' and e['message']['details']['status']=='yielded' for sid,seq,e in events(old_agent)),'yield not persisted before child response release')
    require(release['ordinaryWait']['status']=='ok','ordinary wait not OK')
    before_child=json.loads(before['state--openclaw.sqlite']['subagent_runs'][0]['payload_json']);require(before_child['execution']['status']!='terminal','child finished too early')
    parent_node=next(r for r in agent['session_nodes'] if r['session_key']==c['sessionKey']);entry=json.loads(parent_node['entry_json']);require(parent_node['current_session_id']==parentid,'parent session changed')
    completionrun=entry['activeWriterRunId']
    if legacy:
        require(completion['message']['idempotencyKey']==completionrun+':user' and childrun in completionrun,'legacy active requester completion run mismatch')
    else:require(completionrun==child['delivery']['requesterDelivery']['runId'],'completion run identity mismatch')
    require(c['mode']['toolSearchEnabled'] is True and c['mode']['configuredMode'] in ('tools','directory'),'explicit enabled tool-search mode not qualified')
    requests=[r for r in c['requests'] if r['model']=='requester-fixture'];require(len(requests)==3,'wrong root sequence')
    left,right=[run/r['file'] for r in (requests[0],requests[2])];bodies=[json.loads(p.read_bytes()) for p in (left,right)];spans=[system_spans(p) for p in (left,right)]
    rawblocks=[]
    for i,(l,r) in enumerate(zip(*spans)):
        rawblocks.append({'block':i+1,'ordinary':l,'completion':r,'rawWireByteDelta':r['rawBytes']-l['rawBytes'],'rawWireEqual':l['rawUtf8']==r['rawUtf8'],'textEqual':bodies[0]['system'][i]['text']==bodies[1]['system'][i]['text'],'firstTextDifference':c['blocks'][i]['firstDifferingLine']})
    terminal=json.loads((run/'terminal-state/database-rows.json').read_text())['agents--main--agent--openclaw-agent.sqlite']
    finalnode=next(r for r in terminal['session_nodes'] if r['session_key']==c['sessionKey']);finalentry=json.loads(finalnode['entry_json'])
    require(finalentry['lastRunId']==completionrun and finalentry['status']=='done' and finalentry['abortedLastRun'] is False,'requester completion did not finish normally')
    result={'completionTerminalProof':{'status':finalentry['status'],'lastRunId':finalentry['lastRunId'],'endedAt':finalentry['endedAt'],'abortedLastRun':finalentry['abortedLastRun']},'qualification':'QUALIFIED_STOCK_SINGLE_CHILD_YIELD_COMPLETION','zeroToolsQualification':'NEGATIVE_TOOLS_RETAINED' if c['toolCounts'][1] else 'ZERO_TOOLS_OBSERVED','storageCompatibility':{'version':c['version'],'legacyPublishedStorage':legacy,'ordinaryOriginProof':ordinaryOriginProof,'completionEnvelopeProof':completionEnvelopeProof,'newerTypedCompletionEnvelopePresent':envelope is not None},'sourceTool':prov['sourceTool'],'literalSubagentAnnounceSource':prov['sourceTool']=='subagent_announce','routeCaveat':'The prescribed spawn-one + sessions_yield sequence is a genuine stock requester completion, but this release labels its source subagent_settle. It is not settled-tool-finalization and not a mixed batch. This does not claim that a literal subagent_announce-only disableTools gate was exercised. Do not silently relabel that gate.','deliveryVerifiedBeforeCapture':False,'deliveryEvidence':child['delivery'],'sessionKey':c['sessionKey'],'requesterSessionId':parentid,'ordinaryRunId':c['ordinaryRunId'],'completionRunId':completionrun,'childSessionKey':childkey,'childSessionId':childid,'childRunId':childrun,'triggerProof':{'ordinary':ordinary,'yieldedToolResult':yielded[0],'completion':completion,'source':'unmodified published Gateway persisted events, captured before fake completion response'},'phaseOrdering':{'ordinaryRequestAt':requests[0]['receivedAt'],'yieldedAt':yielded[0]['timestamp'],'ordinaryRunTerminal':release['ordinaryWait'],'childResponseReleasedAt':release['releasedAt'],'childEndedAtMs':child['execution']['endedAt'],'completionEnvelopeAt':completion['timestamp'],'completionProviderCapturedAt':requests[2]['receivedAt']},'version':c['version'],'mode':c['mode'],'toolCounts':c['toolCounts'],'toolDefinitionsEqual':c['toolDefinitionsEqual'],'systemBlocks':rawblocks,'cacheBreakpoints':c['cacheBreakpoints'],'configAndInputsFrozenBeforeBaseline':json.loads((run/'frozen-inputs.json').read_text()),'limitations':c['limitations']+['No final channel delivery claimed; pending delivery at capture is not a verified delivery.','Tool search is enabled in the explicit selected mode; counts are observations, never a target.','Retain actual sourceTool; do not claim a literal subagent_announce-only disableTools gate was exercised merely from the word completion.']}
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('run',type=Path);a=p.parse_args()
    try:result=qualify(a.run)
    except BaseException as e:
        (a.run/'qualification.json').write_text(json.dumps({'qualification':'SETUP_INVALID','error':str(e)},indent=2)+'\n');raise
    (a.run/'qualification.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:result[k] for k in ('qualification','zeroToolsQualification','sourceTool','literalSubagentAnnounceSource','deliveryVerifiedBeforeCapture','toolCounts','toolDefinitionsEqual')},indent=2))
