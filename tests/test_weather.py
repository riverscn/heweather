"""Offline regression tests using the integration's actual parser functions."""
import ast
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path
from types import SimpleNamespace
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1] / "custom_components/heweather"


def test_forecasts():
    now = datetime(2026, 12, 31, 23, 30, tzinfo=ZoneInfo("Asia/Shanghai"))
    ns = dict(datetime=datetime, timedelta=timedelta, isfinite=isfinite,
              dt_util=SimpleNamespace(now=lambda: now), condition_from_text=lambda s: "rainy")
    names = {"_safe_float", "_aqi", "_bearing", "parse_cn_mee_air", "parse_air_daily",
             "next_hour", "is_wet", "rain_warn_active", "parse_daily_forecast"}
    for path in ["heweather/const.py", "coordinator.py", "binary_sensor.py"]:
        for node in ast.parse((ROOT/path).read_text()).body:
            if (getattr(node, "name", "") in names or
                    isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "WET_CONDITIONS"):
                exec("from __future__ import annotations\n" + ast.unparse(node), ns)
    def day(start, aqi):
        return dict(forecastStartTime=start, indexes=[
            {"code": "other", "aqi": 1},
            {"code": "cn-mee", "aqi": aqi, "aqiDisplay": "99+"}])
    today = day("2026-12-30T16:00Z", 12)
    tomorrow = day("2026-12-31T16:00Z", 84)
    data = ns["parse_air_daily"]({"days": [today, tomorrow]}, now)
    assert data["qlty"] == 84 and data["forecast_date"] == "2027-01-01"
    assert ns["parse_air_daily"]({"days": [today]}, now) == {}
    parse_air = ns["parse_cn_mee_air"]
    assert parse_air(None)["primary"] is None
    assert parse_air({"indexes": [{"code": "cn-mee"}]})["primary"] is None
    assert parse_air({"indexes": [{"aqi": 0}]})["primary"] == "无"
    for empty in (None, "", {}, {"name": " "}):
        assert parse_air({"indexes": [{"aqi": 38, "primaryPollutant": empty}]})["primary"] == "无"
    for pollutant, expected in [({"name": "PM 2.5"}, "PM 2.5"), ({"code": "o3"}, "o3")]:
        assert parse_air({"indexes": [{"aqi": 86, "primaryPollutant": pollutant}]})["primary"] == expected
    assert ns["parse_air_daily"]({"days": [day("2026-12-31T16:00Z", 38)]}, now)["primary"] == "无"
    assert ns["_aqi"]({"aqi": 0, "aqiDisplay": "2"}) == 0
    assert ns["_aqi"]({"aqiDisplay": "99+"}) is None
    assert ns["_aqi"]({"aqiDisplay": "32"}) == 32
    assert ns["_bearing"]({"wind360": "0", "windDir": "北风"}) == 0
    assert ns["_bearing"]({"wind360": "999", "windDir": "北风"}) == "北风"
    for condition in ("clear-night", "fog", "windy-variant", "unknown", "rainy", "snowy", "hail"):
        row = {"condition": condition, "datetime": "2027-01-01T00:00+08:00"}
        stale = dict(row, condition="rainy", datetime="2026-12-31T23:00+08:00")
        assert ns["rain_warn_active"]({"hourly": [stale, row]}) == (condition in {"rainy", "snowy", "hail"})
    assert ns["is_wet"]({"condition": "cloudy", "native_precipitation": 0.2})
    assert not ns["rain_warn_active"]({"hourly": [stale]})
    daily = ns["parse_daily_forecast"]({"daily": [dict(uvIndex="3", wind360Day="135",
        windSpeedDay="12", humidity="81", precip="1.2")]})[0]
    assert (daily["uvIndex"], daily["humidity"], daily["precip"], daily["wind_bearing"]) == (3,81,1.2,135)


def test_weather_alert_classes():
    tree = ast.parse((ROOT / "binary_sensor.py").read_text())
    alerts = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and getattr(node.func, "id", "") == "HeWeatherBinaryDescription":
            fields = {item.arg: item.value for item in node.keywords}
            assert "device_class" not in fields
            alerts[fields["translation_key"].value] = fields["icon"].value
    assert alerts == {
        "heweather_disaster_warn_binary": "mdi:weather-hurricane",
        "heweather_rain_warn": "mdi:weather-rainy",
        "heweather_next_precip": "mdi:weather-pouring",
    }


if __name__ == "__main__":
    test_weather_alert_classes()
    test_forecasts()
    print("Air, weather and hourly precipitation OK")
