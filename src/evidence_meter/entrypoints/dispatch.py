"""The in-process event dispatcher (F1 ADR 0002): entry points publish, contexts stay apart."""

from collections import defaultdict
from collections.abc import Callable
from typing import Any


class Dispatcher:
    """Deliver an event to the handlers subscribed to its exact type, in subscription order."""

    def __init__(self) -> None:
        self._handlers: dict[type, list[Callable[[Any], None]]] = defaultdict(list)

    def subscribe[E](self, event_type: type[E], handler: Callable[[E], None]) -> None:
        self._handlers[event_type].append(handler)

    def publish(self, event: object) -> None:
        for handler in self._handlers[type(event)]:
            handler(event)
