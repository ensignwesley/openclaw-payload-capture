import copy,json,os,unittest
from pathlib import Path
from unittest.mock import patch
import qualify
ROOT=Path(__file__).resolve().parents[2]
RUN=Path(os.environ.get('RESTRICTED_SETTLE_TEST_RUN',str(ROOT/'runs/restricted-settle-tools'))).resolve()
class QualificationTests(unittest.TestCase):
    def run_mutation(self,mutator):
        at=json.loads((RUN/'at-announce-capture/database-rows.json').read_text());mutator(at);original=Path.read_text
        def read(p,*a,**kw):
            if p==RUN/'at-announce-capture/database-rows.json':return json.dumps(at)
            return original(p,*a,**kw)
        with patch.object(Path,'read_text',read):return qualify.qualify(RUN)
    def test_real_capture_qualifies_with_route_caveat(self):
        q=qualify.qualify(RUN);self.assertGreater(q['toolCounts'][0],0);self.assertEqual(q['toolCounts'][0],q['toolCounts'][1]);self.assertEqual(q['sourceTool'],'subagent_settle');self.assertFalse(q['literalSubagentAnnounceSource']);self.assertFalse(q['deliveryVerifiedBeforeCapture'])
    def test_wire_spans_are_original_not_reserialized(self):
        raw=(RUN/'01-request.body').read_bytes()
        for b in qualify.system_spans(RUN/'01-request.body'):self.assertEqual(raw[b['byteStart']:b['byteEnd']],b['rawUtf8'].encode())
    def mutate_child(self,at,fn):
        row=at['state--openclaw.sqlite']['subagent_runs'][0];j=json.loads(row['payload_json']);fn(j);row['payload_json']=json.dumps(j)
    def test_delivered_is_not_precapture_pending(self):
        with self.assertRaisesRegex(RuntimeError,'delivery not pending'):self.run_mutation(lambda at:self.mutate_child(at,lambda j:j['delivery'].update(status='delivered')))
    def test_verified_timestamp_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'verification already'):self.run_mutation(lambda at:self.mutate_child(at,lambda j:j['delivery'].update(verifiedAt=1)))
    def test_mixed_batch_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'single-child batch'):self.run_mutation(lambda at:self.mutate_child(at,lambda j:j['requesterSettleWake']['batchRunIds'].append('other')))
    def test_second_child_rejected(self):
        def mutation(at):at['state--openclaw.sqlite']['subagent_runs'].append(copy.deepcopy(at['state--openclaw.sqlite']['subagent_runs'][0]))
        with self.assertRaisesRegex(RuntimeError,'exactly one'):self.run_mutation(mutation)
    def test_wrong_child_status_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'terminal OK'):self.run_mutation(lambda at:self.mutate_child(at,lambda j:j['execution'].update(status='running')))
    def test_wrong_result_rejected(self):
        with self.assertRaisesRegex(RuntimeError,'result mismatch'):self.run_mutation(lambda at:self.mutate_child(at,lambda j:j['completion'].update(resultText='wrong')))
if __name__=='__main__':unittest.main()
