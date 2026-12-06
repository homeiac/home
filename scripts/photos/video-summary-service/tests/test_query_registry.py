"""Counterexamples for native scopes, reusable bindings, abstention and API separation."""
import copy,json,threading,unittest
from http.client import HTTPConnection
from http.server import HTTPServer
from unittest.mock import patch
from video_summary_service import api,query_registry as q,native_search as n


def fixture():
    return {'status':'supported','provider':'immich_metadata',
     'filter_json':json.dumps({'originalFileName':{'like':'holiday'}}),'semantic_query':'',
     'limitations':[],'explanation':'Recorded filename'}


class RegistryTest(unittest.TestCase):
    def test_parameters_are_structural_and_wildcards_literal(self):
        definition,params=q.validate_definition(fixture())
        self.assertEqual(params,{'originalfilename_like':'holiday'});self.assertNotIn('value',definition['parameters'][0])
        attack='%_"},"type":{"eq":"IMAGE"}'
        body=n.request_body(definition,{'originalfilename_like':attack},25)
        self.assertEqual(body['filter']['type'],{'eq':'VIDEO'})
        self.assertEqual(body['filter']['originalFileName']['like'],'\\%\\_"},"type":{"eq":"IMAGE"}')
        self.assertEqual(body['filter']['trashedAt'],{'eq':None})
        for params in ({}, {'originalfilename_like':True}, {'originalfilename_like':5}, {'originalfilename_like':'x','extra':1}):
            with self.assertRaises(q.InvalidQuery):q.validate_params(definition,params)

    def test_invalid_filters_cannot_escape_native_search(self):
        for filters in ({'type':{'eq':'$name'}},{'originalPath':{'eq':'$name'}},
            {'filename':{'eq':'$name'}},{'isFavorite':{'ne':True}}, {'id':{'in':['11111111-1111-4111-8111-111111111111']}},
            {'or':[{}]},{'or':[{'or':[]}]},{'originalFileName':{'execute':'$name'}},
            {'takenAt':{'gte':'$name'}},{'personIds':{'any':'$name'}}):
            value=fixture();value['filter_json']=json.dumps(filters)
            with self.subTest(filters=filters),self.assertRaises(ValueError):q.validate_definition(value)

    def test_disjunction_and_typed_values(self):
        value=fixture();value['filter_json']=json.dumps({'or':[{'originalFileName':{'eq':'holiday'}},{'isFavorite':{'eq':True}}]})
        definition,params=q.validate_definition(value)
        body=n.request_body(definition,params,10,'native-cursor')
        self.assertIs(body['filter']['or'][1]['isFavorite']['eq'],True)
        self.assertEqual(body['cursor'],'native-cursor')

    def test_semantic_claims_always_best_effort_and_no_fake_pagination(self):
        value=fixture();value.update(provider='immich_smart',filter_json='{}',semantic_query='holiday')
        definition,params=q.validate_definition(value)
        self.assertEqual(definition['status'],'best_effort');self.assertTrue(definition['limitations'])
        self.assertEqual(n.request_body(definition,params,10)['query'],'holiday')
        with self.assertRaises(ValueError):n.request_body(definition,params,10,'cursor')

    def test_partial_match_all_rejected(self):
        value=fixture();value.update(status='best_effort',filter_json='{}',limitations=['Unknown condition'])
        with self.assertRaises(ValueError):q.validate_definition(value)

    def test_not_possible_never_executes_media_query(self):
        definition,params=q.validate_definition({'status':'not_possible','provider':'none','filter_json':'{}',
            'semantic_query':'','limitations':['No retained evidence'],'explanation':'Cannot infer that fact'})
        with patch.object(q,'connection') as connect,patch.object(n,'search') as search:
            result=q.execute({'query_id':'synthetic','revision':1,'definition':definition},params)
        connect.assert_not_called();search.assert_not_called()
        self.assertEqual(result['status'],'not_possible');self.assertEqual(result['results'],[])

    def test_wire_formats_and_nullable_metadata(self):
        for field, op, value in [('id','eq','111111111111411181111111111111'),
                                  ('takenAt','gt','2026-01-01 00:00:00+00:00'),
                                  ('takenAt','gt','2026-01-01T00:00:00+00:99')]:
            query=fixture();query['filter_json']=json.dumps({field:{op:value}})
            with self.assertRaises(ValueError):q.validate_definition(query)
        query=fixture();query['filter_json']=json.dumps({'city':{'eq':None}})
        definition,params=q.validate_definition(query)
        self.assertIsNone(n.request_body(definition,params,10)['filter']['city']['eq'])

    def test_omissions_cannot_claim_supported(self):
        query=fixture();query['limitations']=['The spoken phrase cannot be checked.']
        definition,_=q.validate_definition(query)
        self.assertEqual(definition['status'],'best_effort')

    def test_replay_distinguishes_original_explanation(self):
        query=fixture();query['explanation']='Filename includes holiday'
        definition,params=q.validate_definition(query)
        with patch.object(n,'search',return_value={'results':[]}):
            result=q.execute({'query_id':'synthetic','revision':1,'definition':definition},{'originalfilename_like':'wedding'})
        self.assertNotIn('holiday',result['explanation'])
        self.assertEqual(result['original_compilation_explanation'],'Filename includes holiday')

    def test_missing_native_credential_cannot_compile_or_write(self):
        with HTTPServer(('127.0.0.1',0),api.Handler) as server:
            server.bearer='synthetic-token-for-transport-only'
            with patch.object(api,'search_configured',return_value=False),patch.object(q,'register') as register:
                thread=threading.Thread(target=server.handle_request);thread.start()
                request=HTTPConnection(*server.server_address,timeout=2)
                request.request('POST','/v1/search',json.dumps({'query':'all videos'}),
                    {'Content-Type':'application/json','Authorization':'Bearer '+server.bearer})
                response=request.getresponse();self.assertEqual(response.status,503)
                self.assertEqual(json.loads(response.read()),{'error':'search_not_configured'})
                request.close();thread.join(3);register.assert_not_called()

    def test_registry_execution_does_not_invoke_compiler(self):
        definition,params=q.validate_definition(fixture())
        saved={'query_id':'synthetic','revision':1,'definition':definition}
        with HTTPServer(('127.0.0.1',0),api.Handler) as server:
            server.bearer='synthetic-token-for-transport-only'
            with patch.object(api,'search_configured',return_value=True),patch.object(q,'get_definition',return_value=saved),patch.object(q,'execute',return_value={'results':[]}) as execute,patch.object(q,'compile_query') as compiler:
                thread=threading.Thread(target=server.handle_request);thread.start()
                request=HTTPConnection(*server.server_address,timeout=2)
                request.request('POST','/v1/query',json.dumps({'query_id':'synthetic','params':params}),
                    {'Content-Type':'application/json','Authorization':'Bearer '+server.bearer})
                response=request.getresponse();self.assertEqual(response.status,200);response.read()
                request.close();thread.join(3)
                execute.assert_called_once();compiler.assert_not_called()

    def test_upstream_timeout_returns_structured_unavailability(self):
        with HTTPServer(('127.0.0.1',0),api.Handler) as server:
            server.bearer='synthetic-token-for-transport-only'
            with patch.object(api,'search_configured',return_value=True),patch.object(q,'register',side_effect=TimeoutError):
                thread=threading.Thread(target=server.handle_request);thread.start()
                request=HTTPConnection(*server.server_address,timeout=2)
                request.request('POST','/v1/search',json.dumps({'query':'all videos'}),
                    {'Content-Type':'application/json','Authorization':'Bearer '+server.bearer})
                response=request.getresponse();self.assertEqual(response.status,503)
                self.assertEqual(json.loads(response.read()),{'error':'search_unavailable'})
                request.close();thread.join(3)
