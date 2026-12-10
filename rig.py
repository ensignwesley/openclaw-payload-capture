"""Unchanged SC807 capture/canned response definitions; globals supplied by driver."""
import json, hashlib, http.server

def save(name,value):
 (RUN/name).write_bytes(value if isinstance(value,bytes) else json.dumps(value,indent=2).encode())

def sha(b):return hashlib.sha256(b).hexdigest()

def text(x):
 if isinstance(x,str):return x
 if isinstance(x,list):return '\n'.join(text(v) for v in x)
 if isinstance(x,dict):return x.get('text','')
 return ''

def events(tool=None):
 content={'type':'tool_use','id':'synthetic-create-job','name':tool,'input':{'action':'add','job':JOB}} if tool else {'type':'text','text':'OK'}
 out=[{'type':'message_start','message':{'id':'synthetic-proof','type':'message','role':'assistant','model':'repro','content':[],'stop_reason':None,'stop_sequence':None,'usage':{'input_tokens':100,'output_tokens':0}}}, {'type':'content_block_start','index':0,'content_block':({'type':'tool_use','id':content['id'],'name':tool,'input':{}} if tool else {'type':'text','text':''})}, {'type':'content_block_delta','index':0,'delta':({'type':'input_json_delta','partial_json':json.dumps(content['input'])} if tool else {'type':'text_delta','text':'OK'})}, {'type':'content_block_stop','index':0}, {'type':'message_delta','delta':{'stop_reason':'tool_use' if tool else 'end_turn','stop_sequence':None},'usage':{'output_tokens':20}}, {'type':'message_stop'}]
 return ''.join('event: '+v['type']+'\ndata: '+json.dumps(v)+'\n\n' for v in out).encode()

class Handler(http.server.BaseHTTPRequestHandler):
 def log_message(self,*a):pass
 def do_POST(self):
  global created
  raw=self.rfile.read(int(self.headers.get('Content-Length',0)));n=len(rows)+1
  save(f'{n:02d}-request.body',raw)
  try:
   assert self.path in ('/v1/messages','/messages'),self.path
   assert n<=8,'synthetic request ceiling'
   d=json.loads(raw);s=json.dumps(d.get('system'),ensure_ascii=False,separators=(',',':')).encode();t=json.dumps(d.get('tools'),ensure_ascii=False,separators=(',',':')).encode()
   names=[x['name'] for x in d.get('tools',[])]
   row={'n':n,'phase':phase,'path':self.path,'systemBytes':len(s),'systemSha256':sha(s),'toolsBytes':len(t),'toolsSha256':sha(t),'names':names,'skills':'## Skills' in text(d.get('system',[]))}
   rows.append(row);save('rows.json',rows)
   tool=None
   if phase=='create' and not created:
    tool=next(x for x in names if x in ('automations','cron'))
    created=True
   body=events(tool);save(f'{n:02d}-response.body',body)
   self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
  except Exception as ex:
   errors.append(str(ex));save('errors.json',errors);self.send_response(400);self.end_headers()
