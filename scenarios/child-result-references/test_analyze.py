import json,unittest
from pathlib import Path
from analyze import occurrences,qualified_batch,delivery_ready
class Regression(unittest.TestCase):
 def test_counts(self):
  b='AB12 synthetic result';raw=json.dumps({'messages':[{'role':'user','content':b},{'role':'user','content':'Child results awaiting delivery\n'+b}]}).encode();r=occurrences(raw,'AB12',b);self.assertEqual((r['rawAsciiCount'],r['decodedJsonStringOccurrences'],r['fullBodyDecodedCount']),(2,2,2));self.assertTrue(r['occurrences'][1]['nearbyAwaitingDelivery']);self.assertEqual(r['occurrences'][0]['path'],'$["messages"][0]["content"]')
 def test_one_copy_negative_and_reference(self):
  r=occurrences(json.dumps({'messages':[{'role':'user','content':'AB12 result'},{'role':'assistant','content':'Reference child run 123.'}]}).encode(),'AB12','AB12 result');self.assertEqual(r['fullBodyDecodedCount'],1)
 def test_raw_not_decoded(self):
  r=occurrences(b'{"content":"A\\u004212 result"}','AB12','AB12 result');self.assertEqual(r['rawAsciiCount'],0);self.assertEqual(r['decodedJsonStringOccurrences'],1)
 def test_marker_input_prevention(self):
  s=json.loads((Path(__file__).parent/'scenario.json').read_text());inputs=json.dumps([s['ordinaryMessage'],s['nextMessage'],s['spawn']]);self.assertTrue(all(m not in inputs for m in s['markers']));self.assertTrue(all(m not in 'Both results recorded.' for m in s['markers']))
 def batch(self):
  cs=[{'runId':x,'childSessionKey':'child-'+x,'execution':{'status':'terminal','outcome':{'status':'ok'}},'completion':{'resultText':'result '+x},'requesterSettleWake':{'batchRunIds':['a','b']}} for x in ('a','b')]
  m={'content':'result a\nresult b','idempotencyKey':'announce:requester-settle:test','provenance':{'kind':'inter_session','sourceTool':'subagent_settle','sourceChannel':'internal','sourceSessionKey':'child-a'},'__openclaw':{'subagentCompletions':[{'runId':x,'sessionKey':'child-'+x} for x in ('a','b')]}}
  return cs,[('parent',1,{'message':m})]
 def test_two_batch(self):
  cs,es=self.batch();self.assertEqual(len(qualified_batch(cs,es,False)['childRunIds']),2)
 def test_not_forged_one_partial_or_nonterminal(self):
  cs,es=self.batch();cs[0]['execution']['status']='running'
  with self.assertRaises(RuntimeError):qualified_batch(cs,es,False)
  cs,es=self.batch();es[0][2]['message']['__openclaw']['subagentCompletions'].pop()
  with self.assertRaises(RuntimeError):qualified_batch(cs,es,False)
  cs,es=self.batch();es[0][2]['message']['provenance']['sourceTool']='invented'
  with self.assertRaises(RuntimeError):qualified_batch(cs,es,False)
 def test_delivery_timing(self):
  cs,_=self.batch();e={'status':'done','abortedLastRun':False,'lastRunId':'announce:requester-settle:actual'}
  for c in cs:c['delivery']={'status':'delivered'}
  self.assertTrue(delivery_ready(cs,e));cs[0]['delivery']['status']='pending';self.assertFalse(delivery_ready(cs,e));cs[0]['delivery']['status']='delivered';e['status']='running';self.assertFalse(delivery_ready(cs,e))
if __name__=='__main__':unittest.main()
