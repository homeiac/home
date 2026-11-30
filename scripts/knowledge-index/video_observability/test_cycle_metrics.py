"""Deterministic timing, denominator, scope and authority regressions."""
import hashlib,json,sqlite3,tempfile,unittest
from pathlib import Path
from .report import remaining_strata,cycle_measurement,render_timing,constraint_measurement,household_state

class CycleMetricsTests(unittest.TestCase):
    def measurement(self):
        return {'start':100,'end':300,'cycles':2,'phases':{'staging_setup':50,'compute_readback':40,'adoption':10,'end_to_end':100},'outputs':{'new':7,'reused':0,'withheld':2,'failed':1}}
    def test_queue_claims_and_exclusions_are_disjoint(self):
        with sqlite3.connect(':memory:') as db:
            db.execute('CREATE TABLE jobs(state TEXT,duration_ms INTEGER,bytes INTEGER)')
            db.executemany('INSERT INTO jobs VALUES(?,?,?)',[('blocked_source',1000,2),('running',1000,2),('pending',32000,2),('pending',1000,67108865),('blocked_source',32000,67108865),('pending',None,2),('complete',1000,2),('withheld_metadata',1000,2)])
            v=remaining_strata(db)
        self.assertEqual(v['remaining'],{'short_bounded':2,'long_or_large':3,'metadata_unknown':1})
        self.assertEqual(v['excluded'],{'duration_only':1,'bytes_only':1,'both':1})
    def test_artifact_digest_and_stage_partition(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'m.json';v=self.measurement();raw=json.dumps(v).encode();p.write_bytes(raw)
            c={'cycle_measurement':{'path':str(p),'sha256':hashlib.sha256(raw).hexdigest()}}
            self.assertEqual(cycle_measurement(c),v)
            p.write_bytes(raw+b' ')
            with self.assertRaisesRegex(ValueError,'digest'):cycle_measurement(c)
            v['phases']['end_to_end']=99;raw=json.dumps(v).encode();p.write_bytes(raw);c['cycle_measurement']['sha256']=hashlib.sha256(raw).hexdigest()
            with self.assertRaisesRegex(ValueError,'partition'):cycle_measurement(c)
    def test_terminal_and_useful_rates_have_distinct_denominators(self):
        emitted={}
        def gauge(name,help,rows):emitted[name]=rows
        render_timing({'cycle_measurement':self.measurement(),'strata':{'remaining':{'short_bounded':20,'long_or_large':3,'metadata_unknown':1},'excluded':{},'asof':400}},gauge,{})
        projections={labels['basis']:value for labels,value in emitted['conditional_seconds_remaining']}
        self.assertEqual(projections,{'active_cycles':200,'elapsed_window':400})
        rates={(labels['basis'],labels['objective']):value for labels,value in emitted['measured_outputs_per_second']}
        self.assertEqual(rates[('active_cycles','new_evidence')],.07)
        self.assertEqual(rates[('active_cycles','terminal_disposition')],.1)
        self.assertTrue(all(labels['stratum']=='short_bounded' for labels,_ in emitted['conditional_seconds_remaining']))
    def test_no_terminal_outputs_has_no_finish_projection(self):
        m=self.measurement();m['outputs']=dict.fromkeys(m['outputs'],0);emitted={}
        render_timing({'cycle_measurement':m,'strata':{'remaining':{'short_bounded':20},'excluded':{},'asof':400}},lambda name,help,rows:emitted.update({name:rows}),{})
        self.assertEqual(emitted['conditional_seconds_remaining'],[])
    def test_expired_constraint_is_not_renewed_by_reading(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);ledger=root/'ledger.json';state=root/'state.json'
            ledger.write_text(json.dumps({'charged_bytes':10,'reserved_bytes':2,'cap':20,'hard_end':100}))
            state.write_text(json.dumps({'ledger':str(ledger),'hard_end':100,'latest_dispatch':90,'review_at':80,'observed':70,'administrative_idle_seconds':0,'source_rate_limit':2}))
            value=constraint_measurement({'constraint_state':str(state)})
            self.assertEqual(value['hard_end'],100);self.assertEqual(value['source_budget'],{'charged':10,'reserved':2,'cap':20})
            ledger.write_text(json.dumps({'charged_bytes':10,'reserved_bytes':2,'cap':20,'hard_end':101}))
            with self.assertRaisesRegex(ValueError,'binding'):constraint_measurement({'constraint_state':str(state)})

    def test_source_hold_requires_closed_generation(self):
        self.assertEqual(household_state({'all_reaped':True,'hold_reason':'source_io_guard'},0),'source_io_hold')
        self.assertEqual(household_state({'hold_reason':'source_io_guard'},6),'active_library_batch')
        self.assertEqual(household_state(None,None),'library_worker_observation_unavailable')

    def test_reuse_excluded_from_terminal_rate_and_whole_is_optional(self):
        m=self.measurement();m['outputs']['reused']=99;emitted={}
        data={'cycle_measurement':m,'strata':{'remaining':{'short_bounded':20},'excluded':{},'asof':400},'whole_projection':1234}
        render_timing(data,lambda name,help,rows:emitted.update({name:rows}),{})
        rows=emitted['conditional_seconds_remaining']
        self.assertEqual({labels['basis']:value for labels,value in rows},{'active_cycles':200,'elapsed_window':400,'stratum_weighted':1234})
        self.assertEqual(rows[-1][0]['stratum'],'whole_library')
