"""Bound live event retention without losing terminal reconnect behavior."""
import unittest

from backend.events import EventHub


async def snapshot():
    return {'messages': []}


class EventRetentionTests(unittest.IsolatedAsyncioTestCase):
    async def test_finished_unobserved_turns_do_not_accumulate(self):
        hub = EventHub()
        for index in range(2000):
            await hub.publish('a',str(index),'activity',{'text':'working'})
            await hub.publish('a',str(index),'final',{'status':'completed'})
        self.assertEqual(len(hub._states),0)

    async def test_active_and_subscribed_turns_are_retained_until_detach(self):
        hub = EventHub()
        first = await hub.attach('a','turn',None,snapshot)
        second = await hub.attach('a','turn',None,snapshot)
        await hub.publish('a','turn','final',{'status':'completed'})
        self.assertEqual((await first.queue.get()).kind,'final')
        await hub.detach('a','turn',first)
        self.assertIn(('a','turn'),hub._states)
        await hub.detach('a','turn',second)
        self.assertEqual(len(hub._states),0)
        await hub.publish('a','active','activity',{'text':'working'})
        active = await hub.attach('a','active','0',snapshot)
        self.assertEqual(active.replay[0].kind,'activity')
        await hub.detach('a','active',active)
        self.assertIn(('a','active'),hub._states)

    async def test_evicted_cursor_restores_snapshot_and_can_be_released(self):
        hub = EventHub()
        await hub.publish('a','turn','final',{'status':'completed'})
        sub = await hub.attach('a','turn','999',snapshot)
        self.assertEqual(sub.replay[0].kind,'snapshot')
        await hub.detach('a','turn',sub,finished=True)
        self.assertEqual(len(hub._states),0)
