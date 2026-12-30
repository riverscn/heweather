"""Exercise the actual coordinator methods without credentials or HA installed."""
import ast
from math import isfinite
import asyncio
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "heweather"


class DummyCoordinator:
    def __init__(self, hass, logger, *, name, update_interval):
        self.update_interval = update_interval


def load():
    ns = dict(isfinite=isfinite, DummyCoordinator=DummyCoordinator, timedelta=timedelta, _LOGGER=None,
              DOMAIN="heweather", CONF_LONGITUDE="lon", CONF_LATITUDE="lat")
    constants = ast.parse((PKG / "heweather/const.py").read_text())
    for node in constants.body:
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
            ns[node.targets[0].id] = node.value.value
    source = ast.parse((PKG / "coordinator.py").read_text())
    body = [source.body[0]] if isinstance(source.body[0], ast.Expr) else []
    for node in source.body:
        if isinstance(node, ast.ImportFrom) and node.module == "__future__":
            body.append(node)
        if isinstance(node, ast.FunctionDef) and node.name in ("_safe_float", "parse_minutely"):
            body.append(node)
        if isinstance(node, ast.ClassDef) and node.name in (
                "WeatherUpdateCoordinator", "MinutelyUpdateCoordinator"):
            node.bases = [ast.Name(id="DummyCoordinator", ctx=ast.Load())]
            body.append(node)
    exec(compile(ast.fix_missing_locations(ast.Module(body=body, type_ignores=[])),
                 str(PKG / "coordinator.py"), "exec"), ns)
    return ns


def test_polling():
    ns = load()
    api = AsyncMock()
    api.minutely_5m.return_value = {"minutely": [{"precip": "0.1"}]}
    entry = SimpleNamespace(options={}, data={ns["CONF_LONGITUDE"]: "0", ns["CONF_LATITUDE"]: "0"})
    weather = ns["WeatherUpdateCoordinator"](None, entry, api)
    assert weather.update_interval == timedelta(minutes=30)
    rain = ns["MinutelyUpdateCoordinator"](None, entry, api)
    assert rain.update_interval is None
    assert asyncio.run(rain._async_update_data()) == {"available": False}
    api.minutely_5m.assert_not_awaited()
    entry.options = {"enable_minutely": True, "weather_minutes": 15}
    weather = ns["WeatherUpdateCoordinator"](None, entry, api)
    assert weather.update_interval == timedelta(minutes=15)
    rain = ns["MinutelyUpdateCoordinator"](None, entry, api)
    assert rain.update_interval == timedelta(minutes=10)
    assert asyncio.run(rain._async_update_data())["has_precip"]
    api.minutely_5m.assert_awaited_once()


if __name__ == "__main__":
    test_polling()
    print("Polling options OK")
