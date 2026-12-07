"""User outcomes for small API pieces: people -> saved catalog -> highlights."""
import copy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock,patch
from urllib.parse import urlencode

from video_summary_service import api,people_catalog as p
import test_highlights as highlight_tests

G='11111111-1111-4111-8111-111111111111'
N='22222222-2222-4222-8222-222222222222'


def fixture():
    item,_=highlight_tests.EvidenceTests().authoritative_faces()
    item['filename']='fixture.mp4';item['summary_publication']={'status':'current','payload_sha256':'saved'}
    faces=item['immich_saved_context']['records'][1]['faces']
    faces[0].update(name='G',person_id=G)
    faces.append({**faces[0],'person_id':N,'name':'Nikhil','face_id':'second-face','box':[32,10,48,30]})
    item['people']['named_people']=[{'person_id':G,'name':'G'},{'person_id':N,'name':'Nikhil'}]
    actions=[{'person_id':G,'name':'G','value':'G: Standing.'},{'person_id':N,'name':'Nikhil','value':'Nikhil: Waving.'}]
    item['identity_resolved']={'narrative':{'actor_actions':actions,'value':'G: Standing. Nikhil: Waving.'}}
    item['consolidated_summary']['narrative']='G: Standing. Nikhil: Waving.'
    return item


class PeopleCatalogTests(unittest.TestCase):
    def inspect(self,item):
        file=MagicMock();file.is_relative_to.return_value=True;file.is_file.return_value=True;file.stat.return_value.st_size=100
        with patch.object(Path,'resolve',return_value=file):return p.inspect(item,[G,N])

    def test_current_saved_names_actions_and_real_boxes_are_returned_unchanged(self):
        item=fixture();before=copy.deepcopy(item);result=self.inspect(item)
        self.assertEqual(result['summary'],'G: Standing. Nikhil: Waving.')
        self.assertEqual([r['face_samples'] for r in result['people']],[1,1])
        self.assertEqual(result['named_actions'],item['identity_resolved']['narrative']['actor_actions'])
        self.assertEqual(item,before)

    def test_original_membership_generic_prose_stale_publication_and_bad_geometry_are_rejected(self):
        for mode in ('original_only','pending','generic','missing_action','geometry','oversize'):
            item=fixture()
            if mode=='original_only':item['immich_saved_context']['records'][1]['faces'].pop()
            if mode=='pending':item['summary_publication']['status']='pending'
            if mode=='generic':item['consolidated_summary']['narrative']='Two people stand.'
            if mode=='missing_action':item['consolidated_summary']['narrative']='G and Nikhil stand.'
            if mode=='geometry':item['immich_saved_context']['records'][1]['faces'][1]['image_size']=[1,1]
            if mode=='oversize':item['native_frames']*=301
            with self.subTest(mode=mode),self.assertRaises(p.HighlightError):self.inspect(item)

    def test_catalog_output_composes_directly_with_existing_export_without_rendering(self):
        row=self.inspect(fixture());ids=[str(i)+'1234567-89ab-4def-8000-0123456789ab' for i in range(3)]
        items=[{'asset':asset} for asset in ids]
        def inspect(item,people):return {**copy.deepcopy(row),'asset':item['asset'],'event_key':(item['asset'],'')}
        with patch.object(p,'candidates',return_value=(ids,3)),patch.object(p,'inspect',side_effect=inspect),patch('video_summary_service.highlight_api.render',side_effect=AssertionError('selection_must_not_render')):
            result=p.select([G,N],3,lambda asset:[next(x for x in items if x['asset']==asset)])
        self.assertEqual(result['status'],'page_complete')
        self.assertEqual(result['next']['params']['videos'],','.join(ids))
        from video_summary_service.highlight_api import parse_request
        self.assertEqual(parse_request(result['next']['endpoint']+'?'+urlencode(result['next']['params']))[0],ids)

    def test_random_page_order_is_preserved_with_total_budget(self):
        base=self.inspect(fixture());assets=['a','b','c','d']
        rows={a:{**copy.deepcopy(base),'asset':a,'event_key':('day1' if a in 'ab' else a,''),'saved_samples':100} for a in assets}
        rows['a']['people'][0]['face_samples']=3;rows['a']['people'][1]['face_samples']=3
        rows['d']['named_actions']=[]
        with patch.object(p,'candidates',return_value=(assets[:3],4)),patch.object(p,'inspect',side_effect=lambda item,ids:rows[item['asset']]):
            result=p.select([G,N],3,lambda a:[{'asset':a}])
        self.assertEqual([r['asset'] for r in result['results']],['a','b','c'])
        self.assertTrue(result['selection']['truncated'])

    def test_insufficient_results_are_explicit_and_do_not_fill_with_invalid_candidates(self):
        with patch.object(p,'candidates',return_value=(['a','b'],2)),patch.object(p,'inspect',side_effect=p.HighlightError('requested_person_boxes_missing')):
            result=p.select([G,N],3,lambda a:[{'asset':a}])
        self.assertEqual(result['status'],'page_complete');self.assertEqual(result['results'],[])
        self.assertIsNone(result['next']);self.assertEqual([r['reason'] for r in result['selection']['excluded']],['requested_person_boxes_missing']*2)

    def test_large_first_candidate_cannot_consume_the_other_requested_clips_budget(self):
        base=self.inspect(fixture())
        rows={a:{**copy.deepcopy(base),'asset':a,'saved_samples':size} for a,size in [('large',283),('small1',47),('small2',46)]}
        with patch.object(p,'candidates',return_value=(list(rows),4)),patch.object(p,'inspect',side_effect=lambda item,ids:rows[item['asset']]):
            result=p.select([G,N],3,lambda a:[{'asset':a}])
        self.assertEqual([row['asset'] for row in result['results']],['small1','small2'])
        self.assertEqual(result['selection']['excluded'][0]['reason'],'requested_collection_budget_share')
        self.assertEqual(result['remaining_budget']['frames'],207)
        self.assertIsNotNone(result['next_cursor'])

    def test_exact_name_resolution_reports_ambiguity_and_uses_parameter_binding(self):
        db=MagicMock();db.execute.return_value.fetchall.return_value=[(G,'G'),(N,'Nikhil'),('another','Nikhil')]
        with patch.object(p,'immich_reader') as connect:
            connect.return_value.__enter__.return_value=db
            rows=p.resolve('g,Nikhil,Missing')
        self.assertEqual([r['status'] for r in rows],['resolved','ambiguous','not_found'])
        self.assertEqual(db.execute.call_args.args[1],(['g','nikhil','missing'],))

    def test_catalog_routes_validate_inputs_and_bound_selection_concurrency(self):
        with patch.object(p,'resolve',return_value=[]) as resolve:
            status,_=api.dispatch('/v1/people?names=G%2CNikhil');self.assertEqual(status,200);resolve.assert_called_once_with('G,Nikhil')
        with patch.object(p,'select',return_value={'results':[]}) as select:
            status,_=api.dispatch('/v1/catalog?people='+G+','+N+'&limit=3');self.assertEqual(status,200);select.assert_called_once()
        for target in ('/v1/catalog?people='+G+'&limit=0','/v1/catalog?people=invalid','/v1/catalog?people='+G+'&job=all','/v1/people?names=G&extra=1'):
            self.assertEqual(api.dispatch(target)[0],400)
        p.SELECTION_SLOT.acquire()
        try:self.assertEqual(api.dispatch('/v1/catalog?people='+G)[0],409)
        finally:p.SELECTION_SLOT.release()

    def test_identity_bounds_and_no_duplicate_people(self):
        self.assertEqual(p.person_ids(G+','+N),[G,N])
        for value in ('',G+','+G,'G,Nikhil'):
            with self.assertRaises(ValueError):p.person_ids(value)

    def test_one_slow_video_does_not_discard_other_verified_results(self):
        row=self.inspect(fixture())
        with patch.object(p,'candidates',return_value=(['slow','good'],2)),patch.object(p,'inspect',return_value=row):
            def lookup(asset):
                if asset=='slow':raise p.psycopg.errors.QueryCanceled('private details')
                return [{'asset':asset}]
            result=p.select([G,N],1,lookup)
        self.assertEqual(result['status'],'page_complete')
        self.assertEqual(result['selection']['excluded'][0]['reason'],'saved_read_unavailable')

    def test_discovery_failure_is_distinct_and_releases_slot(self):
        with patch.object(p,'_candidates',side_effect=p.psycopg.errors.QueryCanceled('private details')):
            status,body=api.dispatch('/v1/catalog?people='+G)
        self.assertEqual(status,503);self.assertEqual(body['component'],'candidate_discovery')
        self.assertNotIn('private',str(body))
        self.assertTrue(p.SELECTION_SLOT.acquire(blocking=False));p.SELECTION_SLOT.release()

    def test_deadline_reports_partial_selection_instead_of_unbounded_work(self):
        with patch.object(p,'candidates',return_value=(['a'],1)),patch.object(p.time,'monotonic',side_effect=[0,61]),patch.object(p,'inspect') as inspect:
            result=p.select([G,N],3,lambda a:[{'asset':a}])
        inspect.assert_not_called();self.assertTrue(result['selection']['truncated'])
        self.assertEqual(result['selection']['candidates_checked'],0)
        self.assertEqual(result['status'],'page_partial')

    def test_historical_candidate_is_not_authority_for_current_faces(self):
        item=fixture()
        item['immich_saved_context']['records'][1]['faces'].pop()
        with patch.object(p,'candidates',return_value=([item['asset']],1)):
            result=p.select([G,N],1,lambda a:[item])
        self.assertEqual(result['results'],[])
        self.assertEqual(result['selection']['excluded'][0]['reason'],'requested_person_boxes_missing')

    def test_names_footer_does_not_qualify_a_generic_scene_summary(self):
        item=fixture()
        item['identity_resolved']['narrative']={'value':'Two people stand.','actor_actions':[]}
        item['consolidated_summary']['narrative']='Two people stand. People linked in Immich: G, Nikhil.'
        with self.assertRaisesRegex(p.HighlightError,'requested_names_missing_from_saved_summary'):
            self.inspect(item)

    def test_discovery_error_identifies_the_exact_boundary_without_private_details(self):
        for component in ('current_face_assignments','retained_frame_candidates'):
            with self.subTest(component=component):
                with self.assertRaises(p.CatalogUnavailable) as caught:
                    with p.discovery_step(component):
                        raise p.psycopg.errors.QueryCanceled('private query text')
                self.assertEqual(caught.exception.component,component)
                self.assertEqual(caught.exception.error_type,'QueryCanceled')
                self.assertNotIn('private',str(caught.exception))

    def test_count_only_never_reads_saved_videos(self):
        with patch.object(p,'candidates',return_value=([],25)) as candidates:
            lookup=MagicMock(side_effect=AssertionError('count_must_not_lookup_videos'))
            result=p.select([G,N],3,lookup,count_only=True)
        self.assertEqual(result['total_count'],25);self.assertEqual(result['status'],'counted')
        self.assertEqual(candidates.call_args.args[1],0);lookup.assert_not_called()

    def test_cursor_keeps_random_order_and_advances_only_over_inspected_page(self):
        cursor=p.page_cursor([G,N],3,'a'*32)
        with patch.object(p,'candidates',return_value=(['x','y'],25)) as candidates:
            result=p.select([G,N],2,lambda a:[],cursor)
        self.assertEqual(candidates.call_args.args,([G,N],2,3,'a'*32))
        self.assertEqual(p.read_cursor([G,N],result['next_cursor']),(5,'a'*32))
        self.assertEqual(result['selection']['candidates_checked'],2)
        self.assertEqual(result['total_count'],25)
        with self.assertRaises(ValueError):p.read_cursor([G],cursor)
        for invalid in ('invalid','e30=',p.page_cursor([G,N],-1,'a'*32)):
            with self.assertRaises(ValueError):p.read_cursor([G,N],invalid)

    def test_projection_error_is_explicit_without_discarding_other_page_results(self):
        item=fixture()
        with patch.object(p,'candidates',return_value=([item['asset']],1)),patch.object(p,'inspect',side_effect=KeyError('start')):
            result=p.select([G,N],1,lambda a:[item])
        rejected=result['selection']['excluded'][0]
        self.assertEqual(rejected['reason'],'evidence_projection_error')
        self.assertEqual(rejected['component'],'highlight_projection')
        self.assertEqual(rejected['missing_field'],'start')
        self.assertEqual(rejected['face_backfill']['status'],'unknown')
