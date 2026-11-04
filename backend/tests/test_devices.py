"""Список и удаление устройств: клиент Remnawave, SubscriptionService и API приложения."""

import json
from unittest.mock import AsyncMock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.core.exceptions import DeviceNotFound
from app.integrations.remnawave.client import RemnawaveClient
from app.integrations.remnawave.schemas import RemnawaveDevice
from app.main import app
from app.models import User
from app.services.subscription import SubscriptionService

USER = User(id=7, email="alex@example.com", is_active=True, remnawave_id=42)


def make_client(seen: list[httpx.Request], body: dict) -> RemnawaveClient:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"response": body})

    http = httpx.AsyncClient(
        base_url="https://panel.invalid", transport=httpx.MockTransport(handler)
    )
    return RemnawaveClient(http)


def service_with(devices: list[RemnawaveDevice]) -> tuple[SubscriptionService, AsyncMock]:
    remnawave = AsyncMock()
    remnawave.get_devices.return_value = devices
    service = SubscriptionService.__new__(SubscriptionService)
    service.remnawave = remnawave
    return service, remnawave


# --- клиент ---


async def test_get_devices_parses_panel_response():
    seen: list[httpx.Request] = []
    client = make_client(
        seen,
        {
            "total": 2,
            "devices": [
                {
                    "hwid": "aaa",
                    "platform": "windows",
                    "osVersion": "11",
                    "deviceModel": "PC",
                    "createdAt": "2026-10-01T10:00:00.000Z",
                },
                {"hwid": "bbb"},
            ],
        },
    )

    devices = await client.get_devices(42)

    assert seen[0].method == "GET" and seen[0].url.path == "/api/hwid/devices/42"
    assert [d.hwid for d in devices] == ["aaa", "bbb"]
    assert devices[0].device_model == "PC" and devices[0].os_version == "11"
    assert devices[1].platform is None and devices[1].created_at is None


async def test_get_devices_empty():
    assert await make_client([], {"total": 0, "devices": []}).get_devices(42) == []
    assert await make_client([], {"total": 0}).get_devices(42) == []


async def test_delete_device_sends_user_and_hwid():
    seen: list[httpx.Request] = []

    await make_client(seen, {"total": 0, "devices": []}).delete_device(42, "aaa")

    assert seen[0].method == "POST" and seen[0].url.path == "/api/hwid/devices/delete"
    assert json.loads(seen[0].content) == {"userId": 42, "hwid": "aaa"}


# --- сервис ---


async def test_service_delete_own_device():
    service, remnawave = service_with([RemnawaveDevice(hwid="aaa")])

    await service.delete_device(USER, "aaa")

    remnawave.delete_device.assert_awaited_once_with(42, "aaa")


async def test_service_refuses_foreign_hwid():
    service, remnawave = service_with([RemnawaveDevice(hwid="aaa")])

    with pytest.raises(DeviceNotFound):
        await service.delete_device(USER, "someone-elses")

    remnawave.delete_device.assert_not_awaited()


async def test_service_without_subscription():
    service, remnawave = service_with([])
    user = User(id=8, email="b@example.com", is_active=True, remnawave_id=None)

    assert await service.list_devices(user) == []
    with pytest.raises(DeviceNotFound):
        await service.delete_device(user, "aaa")

    remnawave.get_devices.assert_not_awaited()


# --- API ---


@pytest.fixture
def client():
    app.dependency_overrides[deps.get_current_user] = lambda: USER
    yield TestClient(app)
    app.dependency_overrides.clear()


def override_service() -> AsyncMock:
    mock = AsyncMock()
    app.dependency_overrides[deps.get_subscription_service] = lambda: mock
    return mock


def test_list_devices_response(client):
    service = override_service()
    service.list_devices.return_value = [
        RemnawaveDevice(
            hwid="aaa",
            platform="windows",
            os_version="11",
            device_model="PC",
            created_at="2026-10-01T10:00:00Z",
        ),
        RemnawaveDevice(hwid="bbb"),
    ]

    resp = client.get("/api/v1/me/devices")

    assert resp.status_code == 200
    body = resp.json()
    assert body[0] == {
        "id": "aaa",
        "model": "PC",
        "os": "windows 11",
        "created_at": "2026-10-01T10:00:00Z",
    }
    assert body[1] == {"id": "bbb", "model": None, "os": None, "created_at": None}
    service.list_devices.assert_awaited_once_with(USER)


def test_delete_device_204(client):
    service = override_service()

    resp = client.delete("/api/v1/me/devices/aaa")

    assert resp.status_code == 204
    service.delete_device.assert_awaited_once_with(USER, "aaa")


def test_delete_foreign_device_404(client):
    service = override_service()
    service.delete_device.side_effect = DeviceNotFound()

    resp = client.delete("/api/v1/me/devices/zzz")

    assert resp.status_code == 404
    assert resp.json() == {"detail": "Device not found"}


def test_devices_require_login():
    resp = TestClient(app).get("/api/v1/me/devices")

    assert resp.status_code == 401
    assert TestClient(app).delete("/api/v1/me/devices/aaa").status_code == 401


def test_reset_route_not_shadowed_by_delete_path(client):
    service = override_service()

    resp = client.post("/api/v1/me/devices/reset")

    assert resp.status_code == 204
    service.reset_devices.assert_awaited_once_with(USER)
