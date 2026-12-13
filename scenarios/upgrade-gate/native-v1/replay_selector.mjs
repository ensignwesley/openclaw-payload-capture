// Execute the unchanged shipped model-context projector against every actual
// durable pre-prompt prefix. No product mutation, no provider, no normalization.
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const [cli, capture] = process.argv.slice(2);
const capability = JSON.parse(fs.readFileSync(path.join(capture,'source-capability.json'),'utf8'));
if (!capability.qualified) throw new Error('unqualified actual source capability');
const profile=capability.profile, dist=path.join(path.dirname(cli),'dist');
for(const [file,expected] of Object.entries(profile.sources)) {
  const actual=createHash('sha256').update(fs.readFileSync(path.join(dist,file))).digest('hex');
  if(actual!==expected)throw new Error('shipped source changed '+file);
}
const module=await import(pathToFileURL(path.join(dist,profile.selectorModule)));
const project=module[profile.selectorExport];
if(typeof project!=='function')throw new Error('reviewed public shipped projector export absent');
const files=fs.readdirSync(path.join(capture,'final-durable')).filter(f=>f.endsWith('-events.jsonl'));
if(files.length!==1)throw new Error('expected exactly one durable session event archive');
const events=fs.readFileSync(path.join(capture,'final-durable',files[0]),'utf8').trim().split('\n').map(l=>JSON.parse(l));
if(events[0].type!=='session')throw new Error('missing durable session header');
const results=[];
for(let turn=1;turn<=20;turn++){
  const marker=`ROW3_${turn>18?'PLAIN':'IMAGE'}_${String(turn).padStart(2,'0')}`;
  const positions=events.flatMap((e,i)=>e.type==='message'&&e.message.role==='user'&&e.message.content===marker?[i]:[]);
  if(positions.length!==1)throw new Error('missing or ambiguous durable user marker '+marker);
  const entries=events.slice(1,positions[0]+1);
  const limits={maxBytes:profile.initialMaxBytes,maxEvents:profile.maxEvents};
  const output=project({header:events[0],entries,readModelEntrySizes:requests=>new Map(requests.map(r=>[r.entry,Buffer.byteLength(JSON.stringify(r.entry))])),readModelEntries:requests=>new Map(requests.map(r=>[r.entry,structuredClone(r.entry)]))},limits);
  const firstUser=output.events.find(e=>e.type==='message'&&e.message.role==='user');
  const request=turn<=18?2*turn-1:36+turn-18;
  const raw=JSON.parse(fs.readFileSync(path.join(capture,`${String(request).padStart(2,'0')}-request.body`)));
  const firstMarker=JSON.stringify(raw.messages[0]).match(/ROW3_(?:IMAGE|PLAIN)_\d+/)?.[0];
  results.push({turn,request,limits,selectorFirstSource:firstUser?.message.content,wireFirstSource:firstMarker,matched:firstUser?.message.content===firstMarker,selectedEvents:output.events.length,inputEvents:entries.length});
}
const proof={schema:'native-shipped-selector-replay-v1',version:capability.version,profile:profile.id,module:profile.selectorModule,moduleSha256:profile.sources[profile.selectorModule],checks:results,allMatched:results.length===20&&results.every(r=>r.matched),scope:'Unchanged shipped projector on immutable durable pre-prompt prefixes; no runtime instrumentation or product patch.'};
fs.writeFileSync(path.join(capture,'selector-replay.json'),JSON.stringify(proof,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({version:capability.version,checks:results.length,allMatched:proof.allMatched}));
if(!proof.allMatched)process.exitCode=1;
