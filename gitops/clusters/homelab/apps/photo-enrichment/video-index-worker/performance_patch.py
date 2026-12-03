"""Reuse verified query results and a same-attempt database digest.

The base query is already pinned by verify_revision. New query work touches only
the accepted delta; final descriptor/base identity checks and native CAS remain.
"""

HELPERS = '''
def merge_query(base, delta, target, querier):
    previous=json.loads((base/'query.json').read_bytes())
    incoming=querier(Path(delta),1.5)
    counts=('partition_count','occurrences','pose_supported','motion_unknown')
    lists=('hits','unknown_partitions')
    metadata=set(previous)-set(counts)-set(lists)
    if (set(previous)!=set(incoming) or any(previous[k]!=incoming[k] for k in metadata)
        or any(type(x.get(k)) is not int or x[k]<0 for x in (previous,incoming) for k in counts[:2])
        or any(not (type(x.get(k)) is int and x[k]>=0 or x.get(k) is None and x['occurrences']==0)
               for x in (previous,incoming) for k in counts[2:])):
        return querier(target,1.5)
    result={**previous,**{k:(previous[k] or 0)+(incoming[k] or 0) for k in counts}}
    if result['occurrences']==0:
        for key in counts[2:]:result[key]=None
    # SQLite's temporal_motion index is traversed backwards for DESC speed:
    # equal-speed rows are ordered by asset DESC, time DESC. Each input already
    # preserves occurrence ordering within an asset; new partitions are disjoint.
    result['hits']=sorted(previous['hits']+incoming['hits'],
                          key=lambda row:(row['wrist_speed'],row['asset'],row['time']),reverse=True)
    result['unknown_partitions']=sorted(previous['unknown_partitions']+incoming['unknown_partitions'],
                                        key=lambda row:(row['asset'],row['source_version']))
    return result

'''

def replace_once(source, old, new):
    if source.count(old)!=1:raise ValueError('index_performance_source_changed:'+old[:60])
    return source.replace(old,new,1)

def patch(source):
    source=replace_once(source,'def seal(directory,revision,parent,event):',
                        'def seal(directory,revision,parent,event,pins=None):')
    source=replace_once(source,"    manifest={'schema':'native-index-revision-v1','revision':revision,'parent':parent,'event':event,\n              'files':{name:digest(directory/name) for name in FILES}}",
        "    files={}\n    for name in FILES:\n        pin=(pins or {}).get(name)\n        if pin is None:files[name]=digest(directory/name)\n        else:\n            unchanged(directory/name,pin['identity']);files[name]=pin['sha256']\n    manifest={'schema':'native-index-revision-v1','revision':revision,'parent':parent,'event':event,'files':files}")
    source=replace_once(source,"        if fallback or audit:\n            phase='revision'", "        database_pin=None\n        if fallback or audit:\n            phase='revision'")
    source=replace_once(source,"            newproof={'schema':'temporal-projection-cache-v1','builder_sha256':proof['builder_sha256'],",
        "            database_pin,_=checked_file(target/'temporal.sqlite3')\n            newproof={'schema':'temporal-projection-cache-v1','builder_sha256':proof['builder_sha256'],")
    source=replace_once(source,"'database_sha256':digest(target/'temporal.sqlite3')", "'database_sha256':database_pin['sha256']")
    source=replace_once(source,"        atomic(target/'query.json',encoded(querier(target/'temporal.sqlite3',1.5)))",
        "        query_result=(querier(target/'temporal.sqlite3',1.5) if fallback or audit\n                      else merge_query(base,d['delta'],target/'temporal.sqlite3',querier))\n        atomic(target/'query.json',encoded(query_result))")
    source=replace_once(source,"        sha=seal(target,revision,parent,event)",
        "        sha=seal(target,revision,parent,event,pins={'temporal.sqlite3':database_pin} if database_pin else None)\n        if database_pin:checks[str(target/'temporal.sqlite3')]=database_pin")
    return source+HELPERS
