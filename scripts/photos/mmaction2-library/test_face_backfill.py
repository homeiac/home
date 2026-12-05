"""Validate that the throughput lane still serves small or partially indexed videos."""
from face_backfill import queue_assets


def test_full_batch_order_keeps_a_short_lane_and_visits_every_source_once():
    rows = [('small',1,0,0,0),('small-2',2,0,0,0),('small-3',3,0,0,0),
            ('large-a',60,0,0,0),('large-b',60,0,0,0),('large-c',60,0,0,0),
            ('large-d',60,0,0,0),('complete',4,4,0,0)]
    chosen = list(queue_assets(rows,True))
    assert chosen[:5] == ['small','large-a','large-b','large-c','small-2']
    assert len(chosen) == len(set(chosen)) == 7
    assert set(chosen) == {row[0] for row in rows[:-1]}
    assert list(queue_assets(rows,False)) == [row[0] for row in rows[:-1]]
