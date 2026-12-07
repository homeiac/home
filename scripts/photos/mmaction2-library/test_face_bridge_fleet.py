"""Check that a slow client never owns a fixed share of the pending queue."""
import asyncio
import unittest

from face_bridge_fleet import Fleet, Work, encode


class FaceFleetTests(unittest.IsolatedAsyncioTestCase):
    async def test_idle_client_continues_while_another_client_is_slow(self):
        loops = asyncio.get_running_loop()
        claims = []

        def native(route, packets):
            claims.append(route)
            if route == 'slow':
                import time
                time.sleep(0.05)
            return packets

        fleet = Fleet({'slow': 1, 'fast': 1}, native)
        workers = [asyncio.create_task(fleet.consume(route)) for route in fleet.slots]
        try:
            replies = [loops.create_future() for _ in range(8)]
            for value, future in enumerate(replies):
                fleet.pending.put_nowait(Work([{'value': value}], future))
            results = await asyncio.gather(*replies)
            self.assertEqual([row['frames'][0]['value'] for row in results], list(range(8)))
            self.assertEqual(fleet.completed, {'slow': 1, 'fast': 7})
            self.assertEqual(len(claims), 8)
        finally:
            for worker in workers:
                worker.cancel()
            await asyncio.gather(*workers, return_exceptions=True)

    async def test_a_failed_call_releases_the_route_without_a_second_provider_call(self):
        def fail(route, packets):
            raise TimeoutError

        fleet = Fleet({'fun-bedbug': 1}, fail)
        worker = asyncio.create_task(fleet.consume('fun-bedbug'))
        try:
            future = asyncio.get_running_loop().create_future()
            fleet.pending.put_nowait(Work([{}], future))
            self.assertEqual(await future, {'ok': False, 'error': 'face_fleet_TimeoutError'})
            self.assertEqual(fleet.errors, {'fun-bedbug': 1})
        finally:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)

    def test_json_stream_is_framed(self):
        self.assertEqual(encode({'ping': True}), b'{"ping":true}\n')
