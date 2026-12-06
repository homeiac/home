#!/usr/bin/env python3
"""Qualify private search and registry; print aggregate checks, never media."""
import argparse,json,time,urllib.error,urllib.parse,urllib.request
from datetime import datetime,timezone
from pathlib import Path
from uuid import uuid4
BASE='https://video-summary.app.home.panderosystems.com'

def main() -> None:
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases',type=Path,required=True)
    parser.add_argument('--token-file',type=Path,required=True)
    args=parser.parse_args();token=args.token_file.read_text().strip()
    cases=json.loads(args.cases.read_text());checks=[]
    def call(path: str,body: dict|None=None,authorized: bool=True) -> dict:
        headers={'Content-Type':'application/json'}
        if authorized:headers['Authorization']='Bearer '+token
        req=urllib.request.Request(BASE+path,headers=headers,data=json.dumps(body).encode() if body is not None else None)
        with urllib.request.urlopen(req,timeout=150) as response:return json.load(response)
    def check(name: str,condition: bool,**details: object) -> None:
        checks.append({'check':name,'passed':bool(condition),**details})
    def replay(saved: dict,params: dict|None=None,**extra: object) -> dict:
        return call('/v1/query',{'query_id':saved['query_id'],'revision':saved['revision'],
            'params':saved['params'] if params is None else params,**extra})
    def ids(result: dict) -> list[str]:return [row['asset'] for row in result['results']]
    try:
        check('search_configured',call('/v1/search-schema')['search_configured'])
        try:
            call('/v1/search',{'query':'all videos'},authorized=False);check('unauthorized',False)
        except urllib.error.HTTPError as error:check('unauthorized',error.code==401)
        for index,case in enumerate(cases,1):
            query='Videos whose filename equals '+json.dumps(case['filename']);start=time.monotonic()
            found=call('/v1/search',{'query':query,'limit':100})
            check('exact_filename',found['status']=='supported' and found['provider']=='immich_metadata' and case['asset'] in ids(found),case=index,seconds=round(time.monotonic()-start,3))
            check('truthful_summary_availability',all(row['saved_summary']['availability']=='not_checked' for row in found['results']),case=index)
            reused=call('/v1/search',{'query':query,'limit':100})
            check('natural_language_reuse',reused['reused'] and all(reused[key]==found[key] for key in ('query_id','revision','params')) and ids(reused)==ids(found),case=index)
            repeated=replay(found,limit=100)
            check('deterministic_replay',ids(repeated)==ids(found) and repeated['execution_model_calls']=='none',case=index)
            if index==1:
                other=cases[1];changed={name:other['filename'] for name in found['params']}
                changed_result=replay(found,changed,limit=100)
                check('changed_parameters',other['asset'] in ids(changed_result) and changed_result['query_id']==found['query_id'] and changed_result['params']==changed)
                definition=call('/v1/query-registry?'+urllib.parse.urlencode({'query_id':found['query_id'],'revision':found['revision']}))
                check('registered_exact_meaning',definition['definition']['filter']=={'originalFileName':{'eq':'$originalfilename_eq'}} and found['params']=={'originalfilename_eq':case['filename']})
        all_videos=call('/v1/search',{'query':'all videos','limit':3})
        page2=replay(all_videos,limit=3,cursor=all_videos['next_cursor'])
        check('metadata_pagination',len(ids(all_videos))==len(ids(page2))==3 and bool(all_videos['next_cursor']) and not set(ids(all_videos))&set(ids(page2)))
        unsupported=call('/v1/search',{'query':'Videos with exactly 37 saved pose observations'})
        check('unsupported_abstention',unsupported['status']=='not_possible' and unsupported['provider']=='none' and not unsupported['results'] and bool(unsupported['limitations']) and unsupported['execution_model_calls']=='none')
        partial=call('/v1/search',{'query':'Videos whose filename contains EXAMPLE and exactly 37 saved pose observations'})
        check('partial_omissions',partial['status']=='best_effort' and partial['provider']=='immich_metadata' and bool(partial['limitations']) and partial['params']=={'originalfilename_like':'EXAMPLE'})
        start=time.monotonic()
        smart=call('/v1/search',{'query':'Videos showing people walking outdoors','limit':3})
        check('visual_best_effort',smart['status']=='best_effort' and smart['provider']=='immich_smart' and smart['bounded_top_k'] and smart['next_cursor'] is None and bool(smart['limitations']) and 'embedding' in smart['execution_model_calls'] and 0<len(ids(smart))<=3,seconds=round(time.monotonic()-start,3))
        marker='REGISTRY_ACCEPTANCE_'+uuid4().hex;text='Videos whose filename equals '+marker
        first=call('/v1/query-registry',{'query':text})
        updated=call('/v1/query-registry',{'query':'Videos whose filename contains '+marker,'query_id':first['query_id'],'expected_revision':first['revision']})
        old=call('/v1/query-registry?'+urllib.parse.urlencode({'query_id':first['query_id'],'revision':first['revision']}))
        check('immutable_history_and_update',updated['revision']==first['revision']+1 and old['definition_sha256']==first['definition_sha256'])
        old_text=call('/v1/query-registry',{'query':text})
        check('text_binding_pins_revision',old_text['reused'] and old_text['revision']==first['revision'])
        try:
            call('/v1/query-registry',{'query':text,'query_id':first['query_id'],'expected_revision':first['revision']});check('stale_update_conflict',False)
        except urllib.error.HTTPError as error:check('stale_update_conflict',error.code==409)
        listing=call('/v1/query-registry?limit=100')
        check('registry_listing',any(row['query_id']==first['query_id'] and row['revision']==updated['revision'] for row in listing['results']))
    except Exception as error:
        check('api_execution',False,error_type=type(error).__name__,http_status=error.code if isinstance(error,urllib.error.HTTPError) else None)
    passed=bool(checks) and all(row['passed'] for row in checks)
    print(json.dumps({'observed_at':datetime.now(timezone.utc).isoformat(),'passed':passed,'checks':checks},indent=2))
    raise SystemExit(0 if passed else 1)

if __name__=='__main__':main()
