"""A cancelled cursor can retain its transaction snapshot after its wait changes."""
import contextlib
import io
import json
import unittest
from unittest.mock import patch
import cancel_stalled_index_reader as c

IDENTITY=json.dumps(dict(backend='backend-start',query='query-start',transaction='transaction-start',digest='query-digest'))


class CancellationTests(unittest.TestCase):
    def run_operator(self,replies,extra=None):
        output=io.StringIO()
        argv=['operator','--pid','123','--execute',*(extra or [])]
        with patch('sys.argv',argv),patch.object(c,'database',side_effect=replies) as db,patch.object(c.time,'sleep'),contextlib.redirect_stdout(output):
            c.main()
        return json.loads(output.getvalue()),db.call_args_list

    def test_snapshot_surviving_query_cancel_requires_same_read_only_disconnect(self):
        result,calls=self.run_operator([IDENTITY,'t',*(['1']*10),'t','0'],['--disconnect-if-needed'])
        self.assertTrue(result['snapshot_released'])
        self.assertTrue(result['disconnected_same_read_only_session'])
        checks=[call.args[-1] for call in calls if 'SELECT count(*)' in call.args[-1]]
        self.assertTrue(all('backend_xmin IS NOT NULL' in sql and 'xact_start::text=' in sql for sql in checks))
        self.assertTrue(all('wait_event' not in sql and "state='active'" not in sql for sql in checks))
        disconnect=next(call.args[-1] for call in calls if 'pg_terminate_backend' in call.args[-1])
        self.assertIn('backend_xid IS NULL',disconnect)
        self.assertIn('md5(query)=',disconnect)
        self.assertIn('backend_start::text=',disconnect)

    def test_released_snapshot_never_disconnects_session(self):
        result,calls=self.run_operator([IDENTITY,'t','0'],['--disconnect-if-needed'])
        self.assertTrue(result['snapshot_released'])
        self.assertFalse(any('pg_terminate_backend' in call.args[-1] for call in calls))

    def test_changed_read_is_not_signalled_again(self):
        with patch('sys.argv',['operator','--pid','123','--execute','--disconnect-if-needed']),patch.object(c,'database',side_effect=[IDENTITY,'']) as db:
            with self.assertRaisesRegex(ValueError,'read_changed_before_cancel'):c.main()
        self.assertEqual(db.call_count,2)


if __name__=='__main__':unittest.main()
