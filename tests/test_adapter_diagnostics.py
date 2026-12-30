"""Tests for Daikin LAN adapter diagnostic device and sensors."""

from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from homeassistant.util import dt as dt_util

from custom_components.daikin_altherma import DOMAIN, AlthermaAPI
from custom_components.daikin_altherma.connection import DaikinWSConnection
from custom_components.daikin_altherma.sensor import (
    AdapterIpAddressSensor,
    AdapterMacAddressSensor,
    AdapterTimeSensor,
)


def _make_api(info=None, host="192.168.1.50", last_adapter_time=None):
    conn = SimpleNamespace(last_adapter_time=last_adapter_time)
    api = AlthermaAPI.__new__(AlthermaAPI)
    api._device = SimpleNamespace(ws_connection=conn)
    api.host = host
    api._info = info
    return api


async def test_connection_captures_adapter_time_from_m2m_cin():
    """DaikinWSConnection.request should record m2m:cin -> ct."""
    conn = DaikinWSConnection.__new__(DaikinWSConnection)
    fake_response = {
        "m2m:rsp": {
            "pc": {
                "m2m:cin": {
                    "ct": "20261230T144000",
                    "con": "0",
                }
            }
        }
    }
    with patch(
        "pyaltherma.comm.DaikinWSConnection.request",
        new=AsyncMock(return_value=fake_response),
    ):
        await conn.request("/mca/UnitStatus/ErrorState/la")

    assert conn.last_adapter_time == "20261230T144000"


def test_adapter_device_info_generalizes_model_and_mac():
    """adapter_device_info should read model_name and mac dynamically."""
    api = _make_api(
        info={
            "serial_number": "SN12345",
            "model_name": "BRP069A62",
            "manufacturer": "Daikin",
            "firmware": "1.2.3",
            "mac": "AA:BB:CC:DD:EE:FF",
        }
    )
    info = api.adapter_device_info
    assert info is not None
    assert info["identifiers"] == {(DOMAIN, "SN12345 Adapter")}
    assert info["connections"] == {("mac", "AA:BB:CC:DD:EE:FF")}
    assert info["name"] == "BRP069A62 Adapter"
    assert info["model"] == "BRP069A62"
    assert info["sw_version"] == "1.2.3"
    assert info["via_device"] == (DOMAIN, "SN12345")


def test_adapter_device_info_handles_missing_info():
    """adapter_device_info should return None without _info or serial_number."""
    assert _make_api(info=None).adapter_device_info is None
    assert _make_api(info={"model_name": "BRP069A61"}).adapter_device_info is None


def test_adapter_time_sensor_parses_iso_and_http_dates():
    """AdapterTimeSensor should return a timezone-aware datetime."""
    coord = SimpleNamespace(last_update_success=True)
    info = {"serial_number": "SN1", "model_name": "BRP069A61"}

    iso_api = _make_api(info=info, last_adapter_time="20261230T144000")
    iso_val = AdapterTimeSensor(coord, iso_api).native_value
    assert isinstance(iso_val, datetime)
    assert iso_val.tzinfo == dt_util.DEFAULT_TIME_ZONE
    assert (iso_val.year, iso_val.month, iso_val.day, iso_val.hour, iso_val.minute) == (
        2026,
        12,
        30,
        14,
        40,
    )

    http_api = _make_api(
        info=info, last_adapter_time="Wed, 30 Dec 2026 14:40:00 +0000"
    )
    http_val = AdapterTimeSensor(coord, http_api).native_value
    assert isinstance(http_val, datetime)
    assert http_val.tzinfo == dt_util.DEFAULT_TIME_ZONE
    assert (http_val.hour, http_val.minute) == (14, 40)


def test_adapter_time_sensor_returns_none_for_invalid_or_missing():
    """AdapterTimeSensor should return None when timestamp is missing or malformed."""
    coord = SimpleNamespace(last_update_success=True)
    info = {"serial_number": "SN1"}

    assert AdapterTimeSensor(coord, _make_api(info=info, last_adapter_time=None)).native_value is None
    assert AdapterTimeSensor(coord, _make_api(info=info, last_adapter_time="not-a-date")).native_value is None


def test_adapter_ip_and_mac_sensors():
    """IP and MAC sensors should return host and mac/mac_address."""
    coord = SimpleNamespace(last_update_success=True)
    api = _make_api(
        host="192.168.1.42",
        info={"serial_number": "SN1", "mac_address": "11:22:33:44:55:66"},
    )
    assert AdapterIpAddressSensor(coord, api).native_value == "192.168.1.42"
    assert AdapterMacAddressSensor(coord, api).native_value == "11:22:33:44:55:66"

    api_no_mac = _make_api(host="192.168.1.42", info={"serial_number": "SN1"})
    assert AdapterMacAddressSensor(coord, api_no_mac).native_value is None
