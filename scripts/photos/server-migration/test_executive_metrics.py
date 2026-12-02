"""Canonical counts, original acceptance windows and no claims-as-workers."""
import json,sqlite3,tempfile,unittest
from pathlib import Path
from executive_metrics import queue_snapshot,render,dispatch_snapshot
class Metrics(unittest.TestCase):
 def test_native_queue_and_index_counts_original_window(self):
  with tempfile.TemporaryDirectory() as folder:
   path=Path(folder)/'q.sqlite3'
   with sqlite3.connect(path) as db:
    db.executescript('CREATE TABLE jobs(asset,state,source_version,evidence_manifest);CREATE TABLE temporal_index_outbox(state);CREATE TABLE temporal_chunk_attempts(state,request);CREATE TABLE temporal_execution(asset,source_version,stage,profile,output_reference,output_sha256,execution_backend,accepted_at);CREATE TABLE temporal_stages(asset,source_version,stage,profile,reference,digest);')
    db.executemany('INSERT INTO jobs VALUES(?,?,?,?)',[('a','complete','v','file'),('b','running','v',None),('c','withheld_metadata','v',None)]);db.execute("INSERT INTO temporal_index_outbox VALUES('pending')")
    db.execute('INSERT INTO temporal_chunk_attempts VALUES(?,?)',('active',json.dumps({'chunk_claim':{'backend':'cpu'}})))
    db.execute("INSERT INTO temporal_execution VALUES('a','v','joints','p','file','hash','cpu',900)");db.execute("INSERT INTO temporal_stages VALUES('a','v','joints','p','file','hash')")
   snap=queue_snapshot(path,1000);self.assertEqual(snap['jobs']['running'],1);self.assertEqual(snap['index'],{'pending':1});self.assertEqual(snap['rates'],{'cpu':1});self.assertEqual(snap['claims'],{'cpu':1})
   self.assertEqual(queue_snapshot(path,2000)['rates'],{})
   text=render(snap,1000);self.assertIn('household_video_index_entries{state="indexed"} 0',text);self.assertNotIn('active_workers',text)
 def test_failed_read_does_not_publish_zero_backlogs(self):
  text=render(None,1000);self.assertIn('queue_available 0',text);self.assertNotIn('household_video_jobs',text);self.assertNotIn('observed_timestamp',text)
 def test_dispatch_counts_are_not_process_counts_and_stale_rejected(self):
  cfg={'backends':{'cpu':{},'disabled':{}},'disabled_backends':['disabled']};j={'parents':[{'children':[{'backend':'cpu','state':'issued','hold':True},{'backend':'cpu','state':'issued','accepted':True},{'backend':'cpu','state':'no_interval'}]}]}
  rows=dispatch_snapshot(cfg,j,{'observed':100},110);self.assertEqual(rows['cpu']['held'],1);self.assertEqual(rows['cpu']['outstanding'],0);self.assertEqual(rows['disabled']['state'],3)
  for now in (99,191):
   with self.assertRaises(ValueError):dispatch_snapshot(cfg,j,{'observed':100},now)
if __name__=='__main__':unittest.main()
