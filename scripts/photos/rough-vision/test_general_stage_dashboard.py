"""Keep the finite test separate from production counts and show actual stage states."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from enrichment_stages import NODES,EDGES
from general_stage_dashboard import panels
from general_stage_metrics import collect
from rollout_contract import encoded
import hashlib

class DashboardTest(unittest.TestCase):
    def test_plain_stages_and_separate_metrics(self):
        rows,_=panels(detail=True)
        self.assertEqual([p['gridPos']['w'] for p in rows[1:7]],[4]*6)
        self.assertTrue(all('household_rough_' not in json.dumps(p['targets']) for p in rows[1:10]))
        self.assertIn('MMAction2',dict(NODES)['actions'])
        self.assertIn(('generic','decision'),EDGES);self.assertIn(('decision','specific'),EDGES)
        for target in rows[9]['targets']:
            self.assertIn('observed_timestamp_seconds',target['expr'])
            self.assertIn('time()-90',target['expr']);self.assertIn('time()+5',target['expr'])
    def test_current_source_and_saved_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);value={'asset':'a','source_sha256':'s','binding_digest':'b',
                'stages':[{'id':n,'state':'pending_publication' if n=='save' else 'reused'} for n,_ in NODES],
                'decisions':[],'specific_enrichment':[]}
            raw=encoded(value);(root/'host-validated.json').write_bytes(raw);sha=hashlib.sha256(raw).hexdigest()
            db=Mock();db.__enter__=Mock(return_value=db);db.__exit__=Mock(return_value=False)
            result=(value,sha,{'host_root':str(root),'projection_sha256':sha})
            def execute(sql,args=None):
                return SimpleNamespace(fetchone=lambda: ('s','b') if sql.startswith('SELECT n.') else result)
            db.execute.side_effect=execute;store=SimpleNamespace(native=lambda:(lambda:db,None))
            selection={'items':[{'run':'r','projection_sha256':sha,'trace_id':'t','published_at':1}], 'nodes':NODES,'edges':EDGES}
            with patch.object(Path,'read_bytes',side_effect=AssertionError('normal_metrics_must_not_read_files')):
                text=collect(selection,store)
            self.assertIn('state="complete"} 1',text)
            self.assertIn('backend="Mac + Piglet"',text)
            self.assertNotIn('backend="saved-results/daft"',text)
            self.assertIn('subtitle="completed"',text)
            self.assertIn('title="MMAction2 actions"',text)
            self.assertIn('title="Gather existing context"',text)
            self.assertIn('title="Choose extra detail"',text)
            nodes={line.split('id="',1)[1].split('"',1)[0]:line for line in text.splitlines() if line.startswith('household_general_thin_node{')}
            self.assertIn('subtitle="verified"',nodes['source'])
            self.assertIn('title="Verify source match"',nodes['source'])
            self.assertIn('subtitle="completed"',nodes['frames'])
            self.assertIn('subtitle="reused"',nodes['pose'])
            def stale(sql,args=None):return SimpleNamespace(fetchone=lambda: ('changed','b') if sql.startswith('SELECT n.') else result)
            db.execute.side_effect=stale
            text=collect(selection,store);self.assertIn('state="withheld"} 1',text)
            self.assertNotIn('subtitle="verified"',text)
            self.assertNotIn('subtitle="completed"',text)
            selection['items'][0]['projection_sha256']='wrong-receipt'
            with self.assertRaisesRegex(ValueError,'stage_metrics_receipt'):collect(selection,store)

if __name__=='__main__':unittest.main()
