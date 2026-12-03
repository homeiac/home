"""Stale quorum, missing snapshots, changed voters or leader disagreement block reset."""
import copy
import unittest
from reset_vm108 import validate_quorum


class ResetQuorum(unittest.TestCase):
    def setUp(self):
        self.proof={'observed':100,'snapshot_bytes':1000,'snapshot_sha256':'a'*64,'alarms':{},'cluster_id':77,
            'members':[{'peerURLs':['https://'+ip+':2380']} for ip in ('192.168.4.212','192.168.4.193','192.168.4.192')],
            'health':[{'endpoint':'https://'+ip+':2379','health':True} for ip in ('192.168.4.193','192.168.4.192')],
            'status':[{'Endpoint':'https://'+ip+':2379','Status':{'leader':1,'raftTerm':5,'header':{'member_id':member,'cluster_id':77}}} for ip,member in [('192.168.4.193',1),('192.168.4.192',2)]]}

    def test_requires_fresh_healthy_agreed_voters_and_backup(self):
        validate_quorum(self.proof,110)
        for change in ({'observed':-100},{'observed':120},{'snapshot_bytes':0},{'snapshot_sha256':'invalid'},
                       {'members':self.proof['members'][:2]},{'health':self.proof['health'][:1]},{'alarms':{'alarms':[{'alarm':1}]}},{'cluster_id':88}):
            with self.subTest(change=change),self.assertRaises(ValueError):validate_quorum(self.proof|change,110)
        for section,key,value in [('health','health',False),('status','leader',2),('status','raftTerm',6)]:
            proof=copy.deepcopy(self.proof)
            if section=='health':proof[section][0][key]=value
            else:proof[section][0]['Status'][key]=value
            with self.subTest(section=section,key=key),self.assertRaises(ValueError):validate_quorum(proof,110)


if __name__=='__main__':unittest.main()
