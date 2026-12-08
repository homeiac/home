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


def test_tail_uses_spare_slots_without_taking_slots_from_other_sources():
    from face_backfill import batch_lanes

    pending = {'long': 2400, 'held': 1900, 'short': 8}
    assert batch_lanes(pending, {}, 8, {'held'}) == {'long': 6, 'held': 1, 'short': 1}
    assert batch_lanes(pending, {'long': 6}, 8, set()) == {'held': 1, 'short': 1}
    assert batch_lanes(pending, {}, 3, set()) == {'long': 1, 'held': 1, 'short': 1}
    assert batch_lanes(pending, {}, 8, set()) == {'long': 4, 'held': 3, 'short': 1}


def test_batches_skip_completed_and_cooling_ranges_without_stalling_the_video(tmp_path):
    import os
    from face_backfill import select_batches

    (tmp_path/'12.json').write_text('{"state":"pending"}')
    os.utime(tmp_path/'12.json', (600, 600))
    samples = [{'id': str(i)} for i in range(52)]
    remaining = {str(i): (None, i < 12) for i in range(52)}
    selected, _ = select_batches(samples, remaining, tmp_path, 1000, 2)
    assert selected == [(24, list(range(24,36))), (36, list(range(36,48)))]
    waiting = {str(i): (None, i != 14) for i in range(52)}
    assert select_batches(samples, waiting, tmp_path, 1000, 2) == ([], 1500)
    assert select_batches(samples, waiting, tmp_path, 1500, 2) == ([(12, [14])], None)


def test_dispatches_while_observer_blocks_and_survives_its_failure(tmp_path,monkeypatch):
    from threading import Event,Thread
    import face_backfill

    stopping = Event()
    launched = Event()
    observed_failure = Event()
    (tmp_path/'held').mkdir()
    job = {'asset':'source-a','source_version':'v1','state':'complete'}
    monkeypatch.setattr(face_backfill,'native_snapshot',lambda:([job],{}))

    def broken_report(*_):
        assert launched.wait(3), 'dispatcher waited on reporter'
        raise TimeoutError('injected observer timeout')

    def attempt(*_):
        launched.set()
        return True

    completed_report = face_backfill.completed_report

    def record_report(report,rows):
        output = completed_report(report,rows)
        observed_failure.set()
        stopping.set()
        return output

    monkeypatch.setattr(face_backfill,'observe',broken_report)
    monkeypatch.setattr(face_backfill,'attempt',attempt)
    monkeypatch.setattr(face_backfill,'completed_report',record_report)
    dispatcher = Thread(target=face_backfill.dispatch,args=(tmp_path,1,True,stopping),daemon=True)
    dispatcher.start()
    dispatcher.join(5)
    if dispatcher.is_alive():
        stopping.set()
        dispatcher.join(2)
    assert launched.is_set()
    assert observed_failure.is_set()
    assert not dispatcher.is_alive()
    assert list((tmp_path/'held').iterdir()) == []


def test_observer_pages_membership_and_only_reads_receipts_for_retained_frames(monkeypatch):
    import face_backfill

    calls = []

    class Database:
        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def transaction(self):
            return self

        def execute(self, query, params=()):
            calls.append((query, params))
            self.rows = []
            if query == face_backfill.OBSERVER_PARTITIONS:
                self.rows = [('a',), ('b',), ('c',)]
            elif query == face_backfill.OBSERVER_INVENTORY:
                self.rows = [(asset, ['sample']) for asset in params[0] if asset != 'b']
            elif query == face_backfill.OBSERVER_LINKS:
                self.rows = [(asset, 'sample') for asset in params[0]]
            return self

        def fetchall(self):
            return self.rows

        def fetchone(self):
            return (True,)

    monkeypatch.setattr(face_backfill, 'database', Database)
    monkeypatch.setattr(face_backfill, 'OBSERVER_PAGE', 2)
    assert face_backfill.read_observation() == (
        [('a', ['sample']), ('c', ['sample'])], [('a', 'sample'), ('c', 'sample')]
    )
    assert calls[4:] == [
        (face_backfill.OBSERVER_INVENTORY, (['a', 'b'],)),
        (face_backfill.OBSERVER_LINKS, (['a'],)),
        (face_backfill.OBSERVER_INVENTORY, (['c'],)),
        (face_backfill.OBSERVER_LINKS, (['c'],)),
    ]


def test_observer_splits_only_a_timed_out_page():
    from contextlib import nullcontext
    from face_backfill import observer_page

    class QueryCanceled(Exception):
        sqlstate = '57014'

    class Database:
        def transaction(self):
            return nullcontext()

        def execute(self, _, params):
            [assets] = params
            if len(assets)>1:
                raise QueryCanceled()
            self.rows = [(asset,) for asset in assets]
            return self

        def fetchall(self):
            return self.rows

    assert observer_page(Database(),'query',['a','b','c']) == [('a',),('b',),('c',)]
