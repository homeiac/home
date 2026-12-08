"""Exercise saved GPS reads, scope/prompt propagation and missing-data behavior."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from general_location_context import load,place_cache_key,coordinates,read_asset_location
from general_scale_contract import scoped_input,prepare_result
from general_scale_views import render
from test_general_scale_contract import packet,unknown

ASSET='11111111-1111-4111-8111-111111111111'
SPEC={'asset':ASSET,'source_version':json.dumps(['/external/gphotos/clip.mp4',123,456])}

class Cursor:
    def __init__(self,rows):self.rows=rows
    def fetchall(self):return self.rows
    def fetchone(self):return self.rows[0] if self.rows else None

class ReadDB:
    def __init__(self,present=(True,True,True),media=None,enriched=None,cache=None):
        self.present=present;self.media=media or [];self.enriched=enriched or [];self.cache=cache;self.calls=[]
    def execute(self,sql,params=()):
        if not sql.lstrip().startswith('SELECT'):raise AssertionError('write attempted')
        self.calls.append((sql,params))
        if 'to_regclass' in sql:return Cursor([self.present])
        if 'FROM enriched_media' in sql:return Cursor(self.media)
        if 'FROM photo_context' in sql:
            assert "status='done'" in sql
            return Cursor(self.enriched)
        if 'FROM photo_place_cache' in sql:return Cursor([self.cache] if self.cache else [])
        raise AssertionError(sql)

def metadata(asset):
    return {'asset':asset,'latitude':12.6093,'longitude':80.1896,'place':{'city':'Example town'},'status':'read'}

class LocationTests(unittest.TestCase):
    def test_recorded_location_saved_summary_cache_and_aliases(self):
        db=ReadDB(enriched=[('alias.mp4','revision',{'latitude':12.6093,'longitude':80.1896},
            'Saved possible pavilion',{'candidates':[{'title':'Nearby pavilion'}]},'saved-model','timestamp')],
            cache=({'candidates':[{'title':'Another nearby place'}]},'cached-time'))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'snapshot.sqlite3'
            with sqlite3.connect(path) as saved:
                saved.execute('CREATE TABLE context(path TEXT,size INTEGER,metadata TEXT)')
                saved.execute('INSERT INTO context VALUES(?,?,?)',('alias.mp4',456,json.dumps({'place':{'city':'Old place'}})))
                saved.execute('INSERT INTO context VALUES(?,?,?)',('alias.mp4',999,'{}'))
            value=load(db,SPEC,['alias.mp4'],metadata_reader=metadata,snapshot=path)
        self.assertEqual(len(value['saved_immich']),1)
        self.assertEqual(value['saved_locations'][0]['binding'],'verified_immich_asset_id')
        self.assertEqual([r['source'] for r in value['saved_gps_enrichment']],['photo_context','photo_place_cache'])
        self.assertEqual(value['new_location_provider_calls'],0)
        for sql,params in db.calls:
            if 'path=ANY' in sql:
                self.assertEqual(params[0],456);self.assertIn('alias.mp4',params[1]);self.assertIn('clip.mp4',params[1])

    def test_missing_tables_and_failed_metadata_are_explicit(self):
        value=load(ReadDB(present=(False,False,False)),SPEC,[],
            metadata_reader=lambda a:{'asset':a,'status':'read_error'},snapshot=Path('/nonexistent/test-snapshot'))
        self.assertEqual(value['availability']['recorded_location'],'read_error')
        self.assertEqual(value['saved_gps_enrichment'],[])
        self.assertEqual(value['availability']['gps_enrichment'],'no_matching_saved_enrichment')

    def test_people_only_context_is_not_gps_enrichment(self):
        db=ReadDB(enriched=[('clip.mp4','revision',{'people':['someone']},'people-only',{},'model','time')])
        value=load(db,SPEC,[],metadata_reader=lambda a:{'asset':a,'status':'read'},snapshot=Path('/nonexistent/test-snapshot'))
        self.assertEqual(value['saved_gps_enrichment'],[])
        self.assertEqual(value['availability']['recorded_location'],'no_recorded_location')

    def test_invalid_gps_and_other_asset_are_rejected(self):
        for point in [(0,0),(91,10),(12,181),(float('nan'),1),(True,1),('12',13)]:
            self.assertIsNone(coordinates(*point))
        with self.assertRaisesRegex(ValueError,'location_asset_mismatch'):
            load(ReadDB(),SPEC,[],metadata_reader=lambda a:{'asset':'other'},snapshot=Path('/nonexistent/test-snapshot'))

    def test_cache_key_matches_existing_provider(self):
        path=Path(__file__).resolve().parents[2]/'knowledge-index/photo_enrichment/places.py'
        spec=importlib.util.spec_from_file_location('existing_places',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        for lat,lon in [(12.6093,80.1896),(-12.3445,1.2345)]:
            self.assertEqual(place_cache_key(lat,lon),module.cache_key(lat,lon))

    def test_metadata_failure_does_not_export_diagnostics_or_credentials(self):
        with patch('general_location_context.subprocess.run',side_effect=OSError('private diagnostic')):
            self.assertEqual(read_asset_location(ASSET),{'asset':ASSET,'status':'read_error'})

    def test_location_survives_both_scope_prompts_and_publication(self):
        parent=packet()
        parent['context']=load(ReadDB(cache=({'candidates':[{'title':'Nearby pavilion'}]},'time')),
            SPEC,[],metadata_reader=metadata,snapshot=Path('/nonexistent/test-snapshot'))
        children=[{**{k:parent[k] for k in ('asset','source_version','source_sha256','binding_digest')},
                   'scope':f'clip-{i}','status':'failed','reason':'fixture'} for i in range(2)]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for i,panel in enumerate(parent['panels']):
                path=root/f'frame-{i:08d}.jpg';Image.new('RGB',(8,8),'white').save(path)
                panel['sample'].update(sha256=hashlib.sha256(path.read_bytes()).hexdigest(),geometry={'output':[8,8]},time=i*4)
            original=copy.deepcopy(parent)
            for scope in ('video','clip-0','clip-1'):
                view=scoped_input(parent,scope,children if scope=='video' else None)
                render(view,root,root/scope)
                prompt=(root/scope/'prompt.txt').read_text()
                self.assertIn('Example town',prompt);self.assertIn('Nearby pavilion',prompt)
                self.assertIn('not verified visible subjects',prompt)
                self.assertEqual(view['context'],parent['context'])
            self.assertEqual(parent,original)
        child=scoped_input(parent,'clip-0')
        policy={'version':1,'mode':'finite_saved_result_reuse','new_model_calls':0,'specialists':[]}
        prepared=prepare_result('op',child,unknown('clip-0'),policy,{})
        self.assertEqual(prepared['results'][0]['value']['shared']['context'],parent['context'])

    def test_release_includes_location_loader(self):
        from install_general_scale import FILES
        self.assertIn('general_location_context.py',FILES)

if __name__=='__main__':unittest.main()
