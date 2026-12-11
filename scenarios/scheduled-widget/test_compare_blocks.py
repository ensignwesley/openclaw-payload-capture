import json,tempfile,unittest
from pathlib import Path
from compare_blocks import compare,cache_paths
class BlockComparison(unittest.TestCase):
 def pair(self,a,b):
  with tempfile.TemporaryDirectory() as d:
   x,y=Path(d)/'a',Path(d)/'b';x.write_text(json.dumps({'system':a}));y.write_text(json.dumps({'system':b}));return compare(x,y)
 def test_equal(self):
  self.assertTrue(self.pair([{'text':'stable','cache_control':{'type':'ephemeral'}}],[{'text':'stable','cache_control':{'type':'ephemeral'}}])[0]['equal'])
 def test_line_and_index(self):
  b=self.pair([{'text':'a'},{'text':'x\ny'}],[{'text':'a'},{'text':'x\nz'}])[1]
  self.assertEqual((b['block'],b['firstDifferingLine']['line']),(2,2));self.assertFalse(b['equal'])
 def test_cache_marker_changes_not_hidden(self):
  b=self.pair([{'text':'same'}],[{'text':'same','cache_control':{'type':'ephemeral'}}])[0]
  self.assertFalse(b['equal']);self.assertIsNone(b['firstDifferingLine'])
 def test_added_block(self):self.assertFalse(self.pair([],[{'text':'new'}])[0]['equal'])
 def test_runtime_changes_are_not_normalized(self):
  self.assertFalse(self.pair([{'text':'date: Friday'}],[{'text':'date: Saturday'}])[0]['equal'])
 def test_trailing_newline_is_text_change(self):
  b=self.pair([{'text':'same\n'}],[{'text':'same'}])[0]
  self.assertFalse(b['textEqual']);self.assertEqual(b['firstDifferingLine']['line'],1)
 def test_later_message_breakpoints_are_reported(self):
  paths=cache_paths({'system':[{'text':'dynamic'}],'messages':[{'content':[{'text':'x','cache_control':{'type':'ephemeral'}}]}]})
  self.assertEqual(paths,[{'path':'$.messages[0].content[0]','value':{'type':'ephemeral'}}])
if __name__=='__main__':unittest.main()
