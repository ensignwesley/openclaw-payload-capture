"""Read-only per-session logical transcript accounting, not whole DB/media size."""
import ctypes,json,sqlite3,shutil,re
from pathlib import Path

def compact_hits(value,path=''):
 out=[]
 if isinstance(value,dict):
  for k,v in value.items():
   if 'compact' in k.lower():out.append({'path':path+'/'+k,'value':v})
   elif isinstance(v,(dict,list)):out.extend(compact_hits(v,path+'/'+k))
 elif isinstance(value,list):
  for i,v in enumerate(value):out.extend(compact_hits(v,path+'/'+str(i)))
 return out

def read_storage(state,turn,archive=None):
 state=Path(state);result={'turn':turn,'transcriptBytes':0,'eventCount':0,'sources':[],'compactionFields':[],'compactionEntries':[],'retainedBoundaries':[]}
 for path in state.rglob('*.jsonl'):
  # Only transcript under agents/main/sessions, not arbitrary logs or media.
  if 'sessions' not in path.parts:continue
  raw=path.read_bytes();events=[]
  for line in raw.splitlines():
   try:events.append(json.loads(line))
   except ValueError:pass
  result['transcriptBytes']+=len(raw);result['eventCount']+=len(events)
  result['sources'].append({'path':str(path.relative_to(state)),'format':'jsonl','bytes':len(raw),'events':len(events)})
  result['compactionEntries'] += [e for e in events if 'compaction' in str(e.get('type','')).lower()]
  if archive:
   target=archive/path.relative_to(state);target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
 for path in state.rglob('sessions.json'):
  value=json.loads(path.read_text());result['compactionFields']+=compact_hits(value,str(path.relative_to(state)))
  if archive:
   target=archive/path.relative_to(state);target.parent.mkdir(parents=True,exist_ok=True);target.write_text(json.dumps(value,indent=2))
 for path in state.rglob('*.sqlite'):
  if path.name not in ('openclaw.sqlite','openclaw-agent.sqlite'):continue
  db=sqlite3.connect('file:'+str(path)+'?mode=ro',uri=True);db.row_factory=sqlite3.Row
  tables=[r[0] for r in db.execute("select name from sqlite_master where type='table'")];source={'path':str(path.relative_to(state)),'format':'sqlite','tables':{}}
  for table in tables:
   if table not in ('transcript_events','session_nodes','session_windows','session_state_events','session_pending_inputs','session_input_completions'):continue
   columns=[r[1] for r in db.execute('pragma table_info('+table+')')];source['tables'][table]={'columns':columns}
   # Isolated HOME contains exactly one main session; retain all IDs/counts to verify that claim.
   if table=='transcript_events':
    n=db.execute('select count(*) from transcript_events').fetchone()[0]
    bytecol=next((x for x in ('event_utf8_bytes','event_json') if x in columns),None)
    total=db.execute('select coalesce(sum('+('length(CAST(event_json AS BLOB))' if bytecol=='event_json' else bytecol)+'),0) from transcript_events').fetchone()[0] if bytecol else 0
    result['transcriptBytes']+=total;result['eventCount']+=n;source['tables'][table].update(events=n,decodedUtf8Bytes=total)
    ids=[x for x in columns if x in ('session_id','session_key','agent_id')]
    for key in ids:source['tables'][table][key]=[r[0] for r in db.execute('select distinct '+key+' from transcript_events')]
    if archive:
     dest=archive/(str(path.relative_to(state)).replace('/','--')+'-events.jsonl');dest.parent.mkdir(parents=True,exist_ok=True)
     with dest.open('w') as f:
      for row in db.execute('select * from transcript_events'):
       r=dict(row);text=r.get('event_json')
       if not text and r.get('event_zstd'):
        blob=r['event_zstd'];size=r['event_utf8_bytes'];z=ctypes.CDLL('libzstd.so.1');z.ZSTD_decompress.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_void_p,ctypes.c_size_t];z.ZSTD_decompress.restype=ctypes.c_size_t
        buf=ctypes.create_string_buffer(size);actual=z.ZSTD_decompress(buf,size,blob,len(blob));assert actual==size;text=buf.raw[:actual].decode()
       if text:
        e=json.loads(text);f.write(text+'\n')
        if 'compaction' in str(e.get('type','')).lower():result['compactionEntries'].append(e)
   else:
    small=[dict(r) for r in db.execute('select * from '+table)];clean=[]
    for row in small:
     for k,v in list(row.items()):
      if isinstance(v,bytes):row[k]={'bytes':len(v)}
      elif isinstance(v,str) and v[:1] in ('{','['):
       try:row[k]=json.loads(v)
       except ValueError:pass
     clean.append(row)
    source['tables'][table]['rows']=clean;result['compactionFields']+=compact_hits(clean,table)
    if table=='session_windows':result['retainedBoundaries']+=clean
  result['sources'].append(source)
  if archive:
   target=archive/(str(path.relative_to(state)).replace('/','--')+'.snapshot');backup=sqlite3.connect(target);db.backup(backup);backup.close()
  db.close()
 return result
