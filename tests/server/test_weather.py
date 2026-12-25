"""Tests for get_weather: which place a name means, the saved city, and the forecast.

The five place lookups in ``TestTheFiveReportedPlaces`` are the answers the
review reported as wrong, recorded from the live service on 2026-12-24.
"""

from __future__ import annotations

import json
from typing import Any

import httpx

from ultron.server import ultron_brain as b

# --- what Nominatim answered for each name, trimmed to the fields we read ---


def _place(
    name: str,
    state: str,
    country: str,
    country_code: str,
    lat: float,
    lon: float,
    addresstype: str = "city",
) -> dict[str, Any]:
    return {
        "name": name,
        "lat": str(lat),
        "lon": str(lon),
        "addresstype": addresstype,
        "address": {"state": state, "country": country, "country_code": country_code},
        "display_name": f"{name}, {state}, {country}",
    }


TORONTO = _place("Toronto", "Ontario", "Canada", "ca", 43.653, -79.384)
TORONTO_OH = _place("Toronto", "Ohio", "United States", "us", 40.465, -80.601, "town")
WASHINGTON_DC = _place(
    "Washington", "District of Columbia", "United States", "us", 38.895, -77.036
)
WASHINGTON_UT = _place(
    "Washington", "Utah", "United States", "us", 37.13, -113.508, "town"
)
GOA_IN = _place("Goa", "Goa", "India", "in", 15.3, 74.085, "state")
GOA_PH = _place("Goa", "Bicol Region", "Philippines", "ph", 13.699, 123.489, "town")
BALI_ID = _place("Bali", "Bali", "Indonesia", "id", -8.227, 115.192, "state")
BALI_CM = _place("Bali", "North-West Region", "Cameroon", "cm", 5.887, 10.0, "town")
KERALA_IN = _place("Kerala", "Kerala", "India", "in", 10.353, 76.512, "state")
KERALA_KZ = _place("Kerala", "West Kazakhstan", "Kazakhstan", "kz", 51.0, 51.0, "town")

FORECAST = {
    "current": {
        "time": "2026-12-24T01:00",
        "temperature_2m": 11.0,
        "apparent_temperature": 10.6,
        "relative_humidity_2m": 85,
        "weather_code": 3,
        "wind_speed_10m": 0.8,
    },
    "daily": {
        "temperature_2m_max": [12.5, 0.8],
        "temperature_2m_min": [-0.4, -2.3],
        "precipitation_probability_max": [65, 10],
        "weather_code": [53, 3],
    },
}


class _Resp:
    def __init__(self, payload: Any, status: int = 200, text: str = "") -> None:
        self._payload = payload
        self.status_code = status
        self.text = text or json.dumps(payload)

    def json(self) -> Any:
        return self._payload


def _fake_httpx(
    places: list[dict[str, Any]],
    forecast: dict[str, Any] | None = None,
    status: int = 200,
    seen: list[str] | None = None,
) -> Any:
    """Stand-in for httpx.get: geocoding answers `places`, forecast fixed data."""

    def get(
        url: str,
        params: Any = None,
        timeout: Any = None,
        headers: Any = None,
        **kw: Any,
    ):
        if seen is not None:
            seen.append(url)
        if "nominatim.openstreetmap.org" in url:
            return _Resp(list(places), status=status)
        if "api.open-meteo.com" in url:
            return _Resp(forecast if forecast is not None else FORECAST)
        return _Resp({})

    return get


def _no_wait(monkeypatch: Any) -> None:
    """Skip the one-request-a-second spacing without changing what is tested."""
    monkeypatch.setattr(b, "_NOMINATIM_MIN_INTERVAL_S", 0.0)


class TestTheFiveReportedPlaces:
    """The table from the review, both what was wrong and what is right now."""

    def test_washington_is_the_capital_not_utah(self) -> None:
        place = b._pick_place([WASHINGTON_DC, WASHINGTON_UT])
        assert place is not None
        assert place["label"] == "Washington, District of Columbia, United States"

    def test_goa_is_the_indian_state_not_the_philippine_town(self) -> None:
        place = b._pick_place([GOA_IN])
        assert place is not None
        assert place["label"] == "Goa, India"

    def test_bali_is_the_indonesian_island_not_cameroon(self) -> None:
        place = b._pick_place([BALI_ID, BALI_CM])
        assert place is not None
        assert place["label"] == "Bali, Indonesia"

    def test_kerala_is_the_indian_state_not_kazakhstan(self) -> None:
        place = b._pick_place([KERALA_IN, KERALA_KZ])
        assert place is not None
        assert place["label"] == "Kerala, India"

    def test_toronto_is_ontario_not_ohio(self) -> None:
        place = b._pick_place([TORONTO, TORONTO_OH])
        assert place is not None
        assert place["label"] == "Toronto, Ontario, Canada"

    def test_a_qualified_name_is_passed_through_not_second_guessed(
        self, monkeypatch
    ) -> None:
        """'Toronto, Ohio' must stay Ohio, which is why ranking was removed."""
        ohio = _place("Toronto", "Ohio", "United States", "us", 40.465, -80.601, "town")
        seen: list[Any] = []

        def get(url, params=None, timeout=None, headers=None, **kw):
            seen.append((url, params))
            return _Resp([ohio])

        _no_wait(monkeypatch)
        monkeypatch.setattr(b.httpx, "get", get)
        place = b._geocode("Toronto, Ohio")
        assert place is not None
        assert place["label"] == "Toronto, Ohio, United States"
        assert seen[0][1]["q"] == "Toronto, Ohio"


class TestPickPlace:
    def test_an_empty_answer_is_no_place(self) -> None:
        assert b._pick_place([]) is None
        assert b._pick_place(None) is None

    def test_a_row_without_coordinates_is_skipped_not_guessed(self) -> None:
        assert b._pick_place([{"name": "Nowhere", "address": {}}]) is None

    def test_rows_that_are_not_objects_are_skipped(self) -> None:
        assert b._pick_place(["x", 3, None, TORONTO]) is not None

    def test_label_does_not_repeat_the_region(self) -> None:
        assert b._place_label("Bali", "Bali", "Indonesia") == "Bali, Indonesia"

    def test_label_drops_missing_parts(self) -> None:
        assert b._place_label("Goa", "", "India") == "Goa, India"
        assert b._place_label("Goa", "", "") == "Goa"

    def test_a_state_keeps_its_own_name_and_country(self) -> None:
        place = b._pick_place([GOA_IN])
        assert place is not None
        assert place["latitude"] == 15.3
        assert place["longitude"] == 74.085
        assert place["country"] == "India"


class TestGetWeather:
    def test_toronto_returns_celsius_from_open_meteo(self, monkeypatch) -> None:
        _no_wait(monkeypatch)
        monkeypatch.delenv("ULTRON_HOME_CITY", raising=False)
        monkeypatch.setattr(b.httpx, "get", _fake_httpx([TORONTO, TORONTO_OH]))
        out = b.get_weather("Toronto")
        assert out["place"] == "Toronto, Ontario, Canada"
        assert out["units"] == "celsius"
        assert out["local_zone"] is False
        assert out["observed_at"] == "2026-12-24T01:00"
        assert out["now"]["temp_c"] == 11.0
        assert out["now"]["feels_like_c"] == 10.6
        assert out["today"]["max_c"] == 12.5
        assert out["tomorrow"]["min_c"] == -2.3

    def test_the_forecast_uses_the_coordinates_of_the_picked_place(
        self, monkeypatch
    ) -> None:
        _no_wait(monkeypatch)
        asked: list[dict[str, Any]] = []

        def get(url, params=None, timeout=None, headers=None, **kw):
            if "nominatim" in url:
                return _Resp([WASHINGTON_DC, WASHINGTON_UT])
            asked.append(dict(params or {}))
            return _Resp(FORECAST)

        monkeypatch.setattr(b.httpx, "get", get)
        out = b.get_weather("Washington")
        assert out["place"] == "Washington, District of Columbia, United States"
        assert asked[0]["latitude"] == 38.895
        assert asked[0]["longitude"] == -77.036

    def test_not_found(self, monkeypatch) -> None:
        _no_wait(monkeypatch)
        monkeypatch.setattr(b.httpx, "get", _fake_httpx([]))
        out = b.get_weather("Nowherevillexyz")
        assert "error" in out
        assert "Nowherevillexyz" in out["error"]

    def test_a_geocoder_error_is_reported_not_raised(self, monkeypatch) -> None:
        _no_wait(monkeypatch)

        def get(url, params=None, timeout=None, headers=None, **kw):
            raise httpx.ConnectError("down")

        monkeypatch.setattr(b.httpx, "get", get)
        out = b.get_weather("Toronto")
        assert "error" in out

    def test_a_geocoder_that_refuses_is_not_a_crash(self, monkeypatch) -> None:
        _no_wait(monkeypatch)
        monkeypatch.setattr(b.httpx, "get", _fake_httpx([], status=429))
        out = b.get_weather("Toronto")
        assert "error" in out

    def test_empty_location_uses_home_city_env(self, monkeypatch) -> None:
        _no_wait(monkeypatch)
        monkeypatch.setenv("ULTRON_HOME_CITY", "Toronto")
        monkeypatch.setattr(b.httpx, "get", _fake_httpx([TORONTO]))
        out = b.get_weather("")
        assert out["place"] == "Toronto, Ontario, Canada"
        assert out["local_zone"] is True
        assert out["now"]["temp_c"] == 11.0

    def test_without_a_saved_city_it_asks_which_city(self, monkeypatch) -> None:
        monkeypatch.delenv("ULTRON_HOME_CITY", raising=False)
        seen: list[str] = []
        monkeypatch.setattr(b.httpx, "get", _fake_httpx([TORONTO], seen=seen))
        out = b.get_weather("")
        assert "error" in out
        assert "Which city" in out["error"]
        assert "ULTRON_HOME_CITY" in out["error"]
        assert seen == [], "a missing city must not be guessed from anywhere"

    def test_no_ip_geolocation_or_timezone_guess_is_made(self, monkeypatch) -> None:
        """The removed guesses: four IP services, one over plain http, the OS zone."""
        monkeypatch.delenv("ULTRON_HOME_CITY", raising=False)
        seen: list[str] = []
        monkeypatch.setattr(b.httpx, "get", _fake_httpx([TORONTO], seen=seen))
        b.get_weather("")
        joined = " ".join(seen)
        for gone in ("ipwho.is", "ip-api.com", "ipinfo.io", "ipapi.co", "ip-api"):
            assert gone not in joined

    def test_forecast_error_is_reported_not_raised(self, monkeypatch) -> None:
        _no_wait(monkeypatch)

        def get(url, params=None, timeout=None, headers=None, **kw):
            if "nominatim" in url:
                return _Resp([TORONTO])
            raise httpx.ConnectError("down")

        monkeypatch.setattr(b.httpx, "get", get)
        out = b.get_weather("Toronto")
        assert "error" in out

    def test_one_lookup_per_question(self, monkeypatch) -> None:
        """The old code asked four place services; today it asks one, once."""
        _no_wait(monkeypatch)
        seen: list[str] = []
        monkeypatch.setattr(b.httpx, "get", _fake_httpx([TORONTO], seen=seen))
        b.get_weather("Toronto")
        geocoding = [u for u in seen if "nominatim" in u]
        assert len(geocoding) == 1


class TestRemovedAccuWeather:
    def test_no_accuweather_code_is_left(self) -> None:
        assert not hasattr(b, "_accuweather_weather")
        assert not hasattr(b, "_parse_accuweather_weather")
        assert not hasattr(b, "_ACCUWEATHER_URLS")

    def test_the_source_field_is_gone_so_nobody_reads_a_stale_one(
        self, monkeypatch
    ) -> None:
        monkeypatch.delenv("ULTRON_HOME_CITY", raising=False)
        out = b.get_weather("")
        assert "source" not in out
        assert "Which city" in out["error"]


class TestToolSchema:
    def test_location_is_optional_in_the_tool_schema(self) -> None:
        tool = next(t for t in b.TOOLS if t["function"]["name"] == "get_weather")
        params = tool["function"]["parameters"]
        assert params.get("required", []) == []

    def test_the_schema_does_not_promise_geolocation(self) -> None:
        tool = next(t for t in b.TOOLS if t["function"]["name"] == "get_weather")
        text = json.dumps(tool)
        assert "IP geolocation" not in text
        assert "time zone" not in text
        assert "ULTRON_HOME_CITY" in text
