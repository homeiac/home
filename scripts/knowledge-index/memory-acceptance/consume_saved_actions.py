"""Consume existing evidence for pending group jobs. Never opens a model lane."""
import argparse
from collections import Counter
from contextlib import closing
import json
import os
from pathlib import Path
import time

from action_evidence import plan_for_asset
from group_activity_worker import process
from group_queue import connect


def consume_one(root, queue, asset, version):
    """Fence against existing dispatchers; only publish a complete saved-evidence decision."""
    plan = plan_for_asset(root, asset)
    if not plan or plan["input_hash"] != version:
        return "stale"
    if plan["missing"] or plan["withheld"] or not all(plan["claims"].values()):
        return "open_slots"
    with queue:
        queue.execute("BEGIN IMMEDIATE")
        if not queue.execute(
            "SELECT 1 FROM jobs WHERE asset=? AND version=? AND status='pending'",(asset,version)
        ).fetchone():
            return "claimed_elsewhere"
        dest=root/"reader-group-activity"/(asset+".json")
        if dest.is_file():
            return "prior_result"
        started=time.monotonic()
        state=process(root,asset,"saved-evidence",None,reuse_only=True)
        if state != "saved":
            return state
        record=json.loads(dest.read_bytes())
        if (record["input_hash"]!=version or record["backend"]!="saved-evidence"
                or record["unresolved"] or record["withheld"] or record["timing"]["model_request_seconds"]
                or set(record["saved_claims"])!=set(plan["claims"]) or not all(record["saved_claims"].values())):
            raise RuntimeError("Saved worker output did not pass readback")
        outcome={"backend":"saved-evidence","route_profile":record["route_profile"],
                 "dependency_marker":record["dependency_marker"],"evidence_hash":record["evidence_hash"],
                 "unresolved_slots":0,"explicitly_withheld":0,"faces":len(record["people"]),
                 "actions":sum(len(x) for x in record["saved_claims"].values()),"unclear_faces":0,
                 "model_calls":0,"seconds":round(time.monotonic()-started,4),"timing":record["timing"]}
        queue.execute("UPDATE jobs SET status='reused',outcome=?,updated=? WHERE asset=? AND version=?",
                      (json.dumps(outcome),time.time(),asset,version))
    return "saved_and_read_back"


def run(root, limit, seconds):
    """Use a bounded scan of initially pending work; issue no claims for open slots."""
    start=time.monotonic();counts=Counter();examples=[];last=None
    with closing(connect(root)) as queue:
        pending=queue.execute("SELECT asset,version FROM jobs WHERE status='pending' ORDER BY priority DESC,asset").fetchall()
        for asset,version in pending:
            if time.monotonic()-start>=seconds or counts["saved_and_read_back"]>=limit:
                break
            last=asset
            state=consume_one(root,queue,asset,version);counts[state]+=1
            if state=="saved_and_read_back" and len(examples)<5:examples.append(asset)
    return dict(initial_pending=len(pending),counts=dict(counts),elapsed_s=time.monotonic()-start,
                example_assets=examples,last_examined=last)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--limit",type=int,required=True)
    parser.add_argument("--seconds",type=float,required=True)
    args=parser.parse_args()
    if args.limit<=0 or not 0<args.seconds<86400:parser.error("Provide positive bounded limits")
    os.umask(0o077)
    print(json.dumps(run(args.root,args.limit,args.seconds),sort_keys=True))
