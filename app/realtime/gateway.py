from __future__ import annotations

from typing import Any, Protocol


class RealtimeGateway(Protocol):
    """Абстракция доставки realtime-событий.

    WebSocket на MVP-1 не реализуется. Клиенты получают данные через REST-пагинацию
    (polling). Интерфейс позволяет позже подключить WebSocket/SSE без правок логики.
    """

    def publish(self, family_id: int, event_type: str, payload: dict[str, Any]) -> None:
        ...


class PollingRealtimeGateway:
    """Реализация по умолчанию: no-op publish (клиенты опрашивают REST)."""

    def publish(self, family_id: int, event_type: str, payload: dict[str, Any]) -> None:
        # Намеренно ничего не делаем: источник истины — БД, доставка через polling.
        return None


_gateway: RealtimeGateway = PollingRealtimeGateway()


def get_realtime_gateway() -> RealtimeGateway:
    return _gateway
