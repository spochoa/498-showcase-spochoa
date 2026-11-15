from __future__ import annotations

import asyncio
import json
from collections import deque
from dataclasses import dataclass, field
from typing import Awaitable, Callable


@dataclass(frozen=True)
class TurnEvent:
    event_id: int
    kind: str
    data: dict


@dataclass
class TurnEventState:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    events: deque[TurnEvent] = field(default_factory=lambda: deque(maxlen=1000))
    subscribers: set[asyncio.Queue[TurnEvent | None]] = field(default_factory=set)
    next_event_id: int = 1
    finished: bool = False


class EventSubscription:
    def __init__(self, state: TurnEventState, replay: list[TurnEvent], queue):
        self.state = state
        self.replay = replay
        self.queue = queue


class EventHub:
    def __init__(self, subscriber_queue_size: int = 100):
        self._subscriber_queue_size = subscriber_queue_size
        self._states: dict[tuple[str, str], TurnEventState] = {}

    def _state(self, agent_id: str, turn_id: str) -> TurnEventState:
        return self._states.setdefault((agent_id, turn_id), TurnEventState())

    async def publish(self, agent_id: str, turn_id: str, kind: str, data: dict) -> TurnEvent:
        state = self._state(agent_id, turn_id)
        async with state.lock:
            event = TurnEvent(state.next_event_id, kind, data)
            state.next_event_id += 1
            state.events.append(event)
            if kind == 'final':
                state.finished = True
            for subscriber in tuple(state.subscribers):
                try:
                    subscriber.put_nowait(event)
                except asyncio.QueueFull:
                    state.subscribers.discard(subscriber)
                    while not subscriber.empty():
                        subscriber.get_nowait()
                    subscriber.put_nowait(None)
            if state.finished and not state.subscribers:
                self._states.pop((agent_id, turn_id), None)
            return event

    async def attach(
        self,
        agent_id: str,
        turn_id: str,
        cursor: str | None,
        snapshot_factory: Callable[[], Awaitable[dict]],
    ) -> EventSubscription:
        state = self._state(agent_id, turn_id)
        try:
            after = int(cursor) if cursor is not None else None
        except (TypeError, ValueError):
            after = None

        async with state.lock:
            head = state.next_event_id - 1
            first = state.events[0].event_id if state.events else state.next_event_id
            stale = (
                after is None
                or after < 0
                or after > head
                or (bool(state.events) and after < first - 1)
            )
            if stale:
                snapshot = await snapshot_factory()
                snapshot["cursor"] = head
                replay = [TurnEvent(head, "snapshot", snapshot)]
            else:
                replay = [event for event in state.events if event.event_id > after]
            queue: asyncio.Queue[TurnEvent | None] = asyncio.Queue(
                maxsize=self._subscriber_queue_size
            )
            state.subscribers.add(queue)
            return EventSubscription(state, replay, queue)

    async def detach(self, agent_id: str, turn_id: str, subscription: EventSubscription, *, finished=False) -> None:
        state = subscription.state
        async with state.lock:
            state.subscribers.discard(subscription.queue)
            state.finished |= finished
            if state.finished and not state.subscribers and self._states.get((agent_id, turn_id)) is state:
                del self._states[(agent_id, turn_id)]


def encode_sse(event: TurnEvent) -> str:
    data = json.dumps(event.data, ensure_ascii=False, separators=(",", ":"))
    return f"id: {event.event_id}\nevent: {event.kind}\ndata: {data}\n\n"
