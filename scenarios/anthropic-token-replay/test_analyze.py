import json,unittest
from analyze import measure,consecutive,classify
class Tests(unittest.TestCase):
 def test_exact_not_reserialized(self):
  raw=b'{"messages" : [ { "role":"user", "content":"ROW3_IMAGE_01" } ],"other":1}'
  x=measure(raw);self.assertEqual(x['firstMessageBytes'],len(b'{ "role":"user", "content":"ROW3_IMAGE_01" }'));self.assertEqual(x['messageCount'],1)
 def test_marker_and_hash_are_independent(self):
  a=measure(b'{"messages":[{"role":"user","content":"ROW3_IMAGE_01"}]}');b=measure(b'{"messages":[{ "role":"user","content":"ROW3_IMAGE_01"}]}')
  x=consecutive(a,b,'a','b');self.assertTrue(x['firstMessageChanged']);self.assertFalse(x['oldestSourceTurnChanged'])
 def test_drop(self):
  a=measure(b'{"messages":[{"content":"ROW3_IMAGE_01"},{"content":"ROW3_IMAGE_02"}]}');b=measure(b'{"messages":[{"content":"ROW3_IMAGE_02"}]}');x=consecutive(a,b,'a','b');self.assertEqual(x['messageCountDelta'],-1);self.assertEqual(x['lostSourceTurns'],['ROW3_IMAGE_01'])
 def test_threshold_not_wire(self):
  rows=[{'images':[{}]*(i+1),'firstMessageSha256':'a','messageCount':i,'requestBytes':20000000} for i in range(17)];receipts=[{'wait':{'status':'ok'}}]*17
  self.assertEqual(classify(rows,receipts,[{'turn':15,'transcriptBytes':100}],{'qualifiedAbsent':True}),'THRESHOLD_UNEXERCISED')
  self.assertEqual(classify(rows,receipts,[{'turn':15,'transcriptBytes':11000000}],{'qualifiedAbsent':False}),'COMPACTION_OBSERVED_OR_UNRESOLVED')
  self.assertEqual(classify(rows,receipts,[{'turn':15,'transcriptBytes':11000000}],{'qualifiedAbsent':True}),'NO_LOSS_AT_OBSERVED_VOLUME/READER_BOUND_UNVERIFIED')
 def test_empty_rejected(self):
  with self.assertRaises(AssertionError):measure(b'{"messages":[]}')
 def test_image_bytes(self):
  x=measure(b'{"messages":[{"content":[{"type":"image","source":{"type":"base64","media_type":"image/png","data":"YWJj"}}]}]}');self.assertEqual(x['decodedImageBytes'],3)

class CompactionEvidenceTests(unittest.TestCase):
 def test_capability_is_not_event(self):
  from qualify import compact_event
  self.assertFalse(compact_event({'type':'hello','hello':{'features':{'methods':['sessions.compact']}}}))
  self.assertTrue(compact_event({'type':'event','event':{'event':'agent','payload':{'stream':'compaction','data':{'phase':'start'}}}}))
  self.assertTrue(compact_event({'type':'event','event':{'event':'agent','payload':{'stream':'compaction','data':{'phase':'error'}}}}))
 def test_timing_is_not_actual_compaction(self):
  from qualify import compact_log
  self.assertFalse(compact_log('slow chat send detail.reply.preflight_compaction=6ms duration=500ms'))
  self.assertTrue(compact_log('auto compaction started'))
  self.assertTrue(compact_log('auto-compaction failed detail.reply.preflight_compaction=6ms'))

class RawDiffTests(unittest.TestCase):
 def test_diff_round_trip(self):
  from analyze import exact_diff
  for a,b in [(b'abc',b'abcd'),(b'abc',b'axc'),(b'',b'abc'),(b'abc',b''),(b'same',b'same')]:
   x=exact_diff(a,b,'a','b');d=x['deleteFromLeft'];i=x['insertFromRight'];self.assertEqual(a[:d['offset']]+b[i['offset']:i['offset']+i['bytes']]+a[d['offset']+d['bytes']:],b)

class LogChecksTests(unittest.TestCase):
 def test_preflight_below_threshold_not_compaction(self):
  from qualify import compact_log
  self.assertFalse(compact_log('preflightCompaction check: sessionKey=x tokenCount=30000 contextWindow=200000 threshold=180000 responsesServerCompactionThreshold=undefined'))
  self.assertTrue(compact_log('preflightCompaction check: sessionKey=x tokenCount=185000 contextWindow=200000 threshold=180000'))
  self.assertFalse(compact_log('tool-search: cataloged 44 tools behind compact prompt surface'))
  self.assertTrue(compact_log('compaction started tokenCount=185000'))
 def test_sqlite_utf8_bytes_not_character_count(self):
  import tempfile,sqlite3
  from pathlib import Path
  from storage import read_storage
  with tempfile.TemporaryDirectory() as d:
   db=sqlite3.connect(Path(d)/'openclaw-agent.sqlite');db.execute('create table transcript_events(event_json text,session_id text)');text='{"type":"message","message":{"content":"é ☃"}}';db.execute('insert into transcript_events values (?,?)',(text,'synthetic'));db.commit();db.close()
   self.assertEqual(read_storage(d,1)['transcriptBytes'],len(text.encode()))


class ReaderBoundTests(unittest.TestCase):
 def sample(self):
  rows=[{'images':[{}]*(i+1),'firstMessageSha256':'same','messageCount':i+1} for i in range(17)]
  return rows,[{'wait':{'status':'ok'}} for _ in range(17)]
 def test_12mib_below_verified_16mib_not_full_negative(self):
  from analyze import threshold_status
  rows,receipts=self.sample();storage=[{'turn':15,'transcriptBytes':12*1024**2,'eventCount':50}];bound={'verified':True,'maxBytes':16*1024**2,'maxEvents':10000}
  status=threshold_status(storage,bound);self.assertTrue(status['nominalDecimal10MBCrossedBeforePlaintext']);self.assertTrue(status['nominalBinary10MiBCrossedBeforePlaintext']);self.assertFalse(status['actualReaderBoundExercisedBeforePlaintext'])
  self.assertEqual(classify(rows,receipts,storage,{'qualifiedAbsent':True},bound),'READER_BOUND_UNEXERCISED')
 def test_unknown_bound_never_full_negative(self):
  rows,receipts=self.sample();storage=[{'turn':15,'transcriptBytes':20*1024**2,'eventCount':50}]
  self.assertEqual(classify(rows,receipts,storage,{'qualifiedAbsent':True},{'verified':False}),'NO_LOSS_AT_OBSERVED_VOLUME/READER_BOUND_UNVERIFIED')
 def test_verified_actual_byte_or_event_bound_exercised(self):
  rows,receipts=self.sample();bound={'verified':True,'maxBytes':16*1024**2,'maxEvents':10000}
  for bytecount,eventcount in [(17*1024**2,50),(100,10001)]:
   self.assertEqual(classify(rows,receipts,[{'turn':15,'transcriptBytes':bytecount,'eventCount':eventcount}],{'qualifiedAbsent':True},bound),'NEGATIVE_NO_PREFIX_DRIFT')
 def test_unknown_bound_drift_stays_explicit(self):
  rows,receipts=self.sample();rows[-1]['firstMessageSha256']='changed'
  self.assertEqual(classify(rows,receipts,[{'turn':15,'transcriptBytes':12*1024**2}],{'qualifiedAbsent':True}),'PREFIX_DRIFT_AT_OBSERVED_VOLUME/READER_BOUND_UNVERIFIED')
 def test_unexercised_warning_exit_zero_is_not_pass(self):
  from qualify import analysis_warning
  self.assertIn('NOT a qualified',analysis_warning({'verdict':'THRESHOLD_UNEXERCISED'}));self.assertIn('Exit 0',analysis_warning({'verdict':'READER_BOUND_UNEXERCISED'}))

if __name__=='__main__':unittest.main()
