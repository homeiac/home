import unittest
from reader_geometry import checked_links


class TestPoseBinding(unittest.TestCase):
    def setUp(self):
        self.evidence = {"bodies": [{"observation_index": 0, "joints": [1]}, {"observation_index": 1,"joints":[1]}]}
        self.faces = {"face1": [0, 0, 1, 1]}
        self.review = {"payload_sha256": str(self.evidence), "face_boxes_sha256": str(self.faces), "links": [[0, "face1"]]}

    def test_binds_only_current_evidence(self):
        self.assertEqual(checked_links(self.review, self.evidence, self.faces,str), {0:"face1"})
        self.assertEqual(checked_links(self.review, self.evidence, {},str), {})
        self.assertEqual(checked_links(self.review, {"bodies":[]}, self.faces,str), {})
        self.assertEqual(checked_links({}, self.evidence, self.faces,str), {})

    def test_ambiguous_and_missing_endpoints(self):
        for pairs in ([[0,"face1"],[1,"face1"]], [[7,"face1"]], [[0,"gone"]]):
            with self.subTest(pairs=pairs):
                self.assertEqual(checked_links(dict(self.review,links=pairs),self.evidence,self.faces,str), {})
