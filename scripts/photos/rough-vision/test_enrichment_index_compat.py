"""Replay the unchanged native index writer with a referenced frame on private PG."""
from pathlib import Path
import sys
from uuid import uuid4
import unittest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'gitops/clusters/homelab/apps/photo-enrichment/video-index-worker'))
from test_pg_index import PostgresTests


class IndexCompatibility(PostgresTests):
    def test_enrichment_does_not_block_native_replay(self):
        schema = 'household_video_action_evaluation'
        self.pg.sql(f'''CREATE SCHEMA {schema};
          CREATE TABLE {schema}.model_runs(run text PRIMARY KEY,manifest jsonb);
          CREATE TABLE {schema}.model_results(run text REFERENCES {schema}.model_runs(run),model text,window_id text,result jsonb,receipt_sha256 text,PRIMARY KEY(run,model,window_id));
          CREATE TABLE {schema}.rough_visibility_results(digest text PRIMARY KEY,asset text,source_sha256 text,binding_digest text);''')
        try:
            self.pg.sql(Path(__file__).with_name('enrichment_keys.sql').read_text())
            self.pg.import_delta(self.row,self.delta,self.manifest)
            version, context = str(uuid4()), str(uuid4())
            self.pg.sql(f"INSERT INTO {schema}.video_versions VALUES('{version}','b','source','binding');")
            self.pg.sql(f"INSERT INTO {schema}.context_references VALUES('{context}','b','{version}','saved_frame','native','sample','fixture','{{}}','sample',NULL);")
            self.pg.import_delta(self.row,self.delta,self.manifest)
            self.pg.confirm('event','descriptor')
            self.pg.import_delta(self.row,self.delta,self.manifest)
            self.assertEqual(self.pg.query_asset('b')['frame_inventory']['stored'],1)
        finally:
            self.pg.sql(f'DROP SCHEMA {schema} CASCADE;')


if __name__ == '__main__':
    unittest.main(defaultTest='IndexCompatibility.test_enrichment_does_not_block_native_replay')
