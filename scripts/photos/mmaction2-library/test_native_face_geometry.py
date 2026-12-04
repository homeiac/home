"""Keep real native edge-overflow boxes exactly, with explicit usability state."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'knowledge-index'))
from cricket.face_context import normalize


class NativeGeometry(unittest.TestCase):
    def test_observed_edge_overflow_retains_native_id_and_raw_coordinates(self):
        face={'id':'3be2cf29-0454-4949-a0f4-a88753bdac17','imageWidth':960,'imageHeight':540,
            'boundingBoxX1':918,'boundingBoxY1':295,'boundingBoxX2':961,'boundingBoxY2':340}
        with self.assertRaises(ValueError):normalize([face])
        result=normalize([face],preserve_native_geometry=True)[0]
        self.assertEqual(result['face_id'],face['id'])
        self.assertEqual(result['native_box_pixels'],[918,295,961,340])
        self.assertEqual(result['geometry_status'],'out_of_bounds')
        self.assertGreater(result['face_box'][0]+result['face_box'][2],1)
        face['boundingBoxX2']=float('nan')
        with self.assertRaises(ValueError):normalize([face],preserve_native_geometry=True)


if __name__=='__main__':unittest.main()
