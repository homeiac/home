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
