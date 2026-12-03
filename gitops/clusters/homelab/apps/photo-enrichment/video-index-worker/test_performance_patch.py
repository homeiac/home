"""Incremental query equals the real SQL query, including ties and empty deltas."""
from contextlib import closing
import importlib.util
from importlib.machinery import SourceFileLoader
import json
import ast
import hashlib
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from performance_patch import HELPERS,patch

class Performance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source=Path(__file__).parent/'fixtures/temporal_index.py.txt'
        spec=importlib.util.spec_from_loader('native_temporal_index',SourceFileLoader('native_temporal_index',str(source)))
        cls.native=importlib.util.module_from_spec(spec);spec.loader.exec_module(cls.native)
        scope={'json':json,'Path':Path};exec(HELPERS,scope);cls.merge=staticmethod(scope['merge_query'])

    def make(self,path,assets):
        with sqlite3.connect(path) as db:
            db.executescript('CREATE TABLE partitions(asset TEXT PRIMARY KEY,source_version,evidence_key,manifest); CREATE TABLE observations(asset,track,time,pts,time_base,wrist_speed,sample,frame_path,frame_digest,pose,occurrence); CREATE INDEX temporal_motion ON observations(wrist_speed,asset,time);')
            for asset in assets:
                db.execute('INSERT INTO partitions VALUES(?,?,?,?)',(asset,'version','key','manifest'))
                for i,speed in enumerate((2.,2.,None)):
                    db.execute('INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?,?,?)',(asset,'track',i,i,'1/10',speed,'sample','frame','sha',int(speed is not None),str(i)))

    def test_real_sql_equivalence_ties_unknowns_and_empty_delta(self):
        for additions in (['b','z'],[]):
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);self.make(root/'base.db',['a','c']);self.make(root/'delta.db',additions);self.make(root/'all.db',['a','c']+additions)
                previous=self.native.query(root/'base.db',1.5);(root/'query.json').write_text(json.dumps(previous))
                calls=[]
                def query(path,speed):calls.append(path);return self.native.query(path,speed)
                self.assertEqual(self.merge(root,root/'delta.db',root/'all.db',query),self.native.query(root/'all.db',1.5))
                self.assertEqual(calls,[root/'delta.db'])

    def test_unexpected_query_contract_uses_full_query(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);(root/'query.json').write_text(json.dumps({'different':True}))
            calls=[]
            def query(path,speed):calls.append(path);return {'different':False}
            self.assertEqual(self.merge(root,root/'delta',root/'target',query),{'different':False})
            self.assertEqual(calls,[root/'delta',root/'target'])

    def test_patch_is_fail_closed_and_native_fences_retained(self):
        source=(Path(__file__).parent/'fixtures/acceptance_index.py.txt').read_text();changed=patch(source)
        compile(changed,'candidate','exec')
        for text in ('if head(db)!=parent','if native_event(db,event)!=row','index_fenced_access','index_return_access','unchanged(p,v[\'identity\'])'):
            self.assertIn(text,changed)
        with self.assertRaises(ValueError):patch(changed)
        with self.assertRaises(ValueError):patch('different source')

    def test_same_attempt_hash_reuse_checks_identity_and_preserves_all_file_hashes(self):
        source=patch((Path(__file__).parent/'fixtures/acceptance_index.py.txt').read_text())
        seal=next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=='seal')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);names=('temporal.sqlite3','indexed-receipt.json','query.json','projection-proof.json')
            for name in names:(root/name).write_bytes(b'original')
            def identity(p):
                s=p.stat();return (s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
            def unchanged(p,expected):
                if identity(p)!=expected:raise ValueError('changed')
            hashed=[]
            def digest(p):hashed.append(p.name);return hashlib.sha256(p.read_bytes()).hexdigest()
            pin={'identity':identity(root/names[0]),'sha256':digest(root/names[0])};hashed.clear()
            scope=dict(os=os,FILES=names,digest=digest,unchanged=unchanged,encoded=lambda v:json.dumps(v).encode(),atomic=lambda p,v:p.write_bytes(v))
            exec(compile(ast.Module(body=[seal],type_ignores=[]),'seal','exec'),scope)
            scope['seal'](root,'revision','parent','event',pins={names[0]:pin})
            self.assertNotIn(names[0],hashed)
            self.assertEqual(json.loads((root/'revision.json').read_bytes())['files'][names[0]],pin['sha256'])
            (root/names[0]).write_bytes(b'changed!')
            with self.assertRaisesRegex(ValueError,'changed'):scope['seal'](root,'revision','parent','event',pins={names[0]:pin})

if __name__=='__main__':unittest.main()
