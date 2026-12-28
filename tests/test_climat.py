import unittest
import unittest.mock
from unittest.mock import MagicMock
from datetime import datetime, timedelta, timezone

from meteole.clients import MeteoFranceClient
from meteole.errors import GenericMeteofranceApiError, MissingDataError
from meteole.climat import (
    WeatherObservation,
    _format_departement,
    _distance_from_coords,
    sort_stations_by_distance,
)


class ConcreteObservation(WeatherObservation):
    MODEL_NAME = "TestModel"
    BASE_ENTRY_POINT = "https://api.example.com/test"
    MODEL_TYPE = "Observation"
    DEFAULT_FREQUENCY = "hourly"
    CLIENT_CLASS = MeteoFranceClient

    def _validate_parameters(self):
        pass


def make_obs(frequency="hourly"):
    client = MagicMock()
    obs = ConcreteObservation(client=client, frequency=frequency)
    return obs, client


class TestFormatDepartement(unittest.TestCase):
    def test_string_one_char_gets_padded(self):
        self.assertEqual(_format_departement("1"), "01")
        self.assertEqual(_format_departement("9"), "09")

    def test_overseas_departements(self):
        self.assertEqual(_format_departement("971"), "971")


class TestDistanceFromCoords(unittest.TestCase):
    def test_paris_to_lyon_approx(self):
        dist = _distance_from_coords(48.8566, 2.3522, 45.7640, 4.8357)
        self.assertGreater(dist, 380)
        self.assertLess(dist, 420)


class TestSortStationsByDistance(unittest.TestCase):
    def test_closest_first(self):
        ref_lat, ref_lon = 48.8566, 2.3522  # Paris
        stations = [
            {"name": "Lyon", "lat": 45.764, "lon": 4.835},
            {"name": "Versailles", "lat": 48.804, "lon": 2.130},
            {"name": "Marseille", "lat": 43.296, "lon": 5.381},
        ]
        sorted_s = sort_stations_by_distance(ref_lat, ref_lon, stations)
        self.assertEqual(sorted_s[0]["name"], "Versailles")


class TestFormatDatetime(unittest.TestCase):
    def test_hourly_strips_minutes(self):
        obs, _ = make_obs("hourly")
        dt = datetime(2024, 6, 15, 14, 37, 22)
        self.assertEqual(obs._format_datetime(dt), "2024-06-15T14:00:00Z")


class TestFetchStations(unittest.TestCase):
    def test_calls_correct_url_hourly(self):
        obs, client = make_obs("hourly")
        client.get.return_value.json.return_value = []
        obs._fetch_stations("75")
        url_called = client.get.call_args[0][0]
        self.assertIn("horaire", url_called)
        self.assertIn("liste-stations", url_called)


class TestFetchStationInfo(unittest.TestCase):
    def test_returns_dict(self):
        obs, client = make_obs()
        client.get.return_value.json.return_value = [{"id": 75056001, "name": "Station Test", "lat": 48.0, "lon": 2.0}]
        result = obs._fetch_station_info("75056001")
        self.assertIsInstance(result, dict)


class TestGetStationInfoCache(unittest.TestCase):
    def test_caches_result(self):
        obs, client = make_obs()
        client.get.return_value.json.return_value = [{"id": 75056001, "name": "T"}]
        obs.get_station_info("75056001")
        obs.get_station_info("75056001")
        self.assertEqual(client.get.call_count, 1)


class TestGetStations(unittest.TestCase):
    def test_sorted_by_distance_when_lat_lon_given(self):
        obs, _ = make_obs()
        obs._stations["75"] = [
            {"id": "far", "lat": 50.0, "lon": 5.0, "posteOuvert": True},
            {"id": "near", "lat": 48.86, "lon": 2.35, "posteOuvert": True},
        ]
        result = obs.get_stations("75", lat=48.8566, lon=2.3522, add_neighbours=False)
        self.assertEqual(result[0]["id"], "near")


class TestGetStationsCache(unittest.TestCase):
    def test_neighbours_do_not_pollute_cache(self):
        obs, _ = make_obs()
        obs._stations["2A"] = [{"id": "a", "lat": 41.9, "lon": 8.7, "posteOuvert": True}]
        obs._stations["2B"] = [{"id": "b", "lat": 42.7, "lon": 9.4, "posteOuvert": True}]

        first = obs.get_stations("2A", add_neighbours=True, open_only=False)
        second = obs.get_stations("2A", add_neighbours=True, open_only=False)

        self.assertEqual([s["id"] for s in first], ["a", "b"])
        self.assertEqual([s["id"] for s in second], ["a", "b"])
        self.assertEqual([s["id"] for s in obs._stations["2A"]], ["a"])

    def test_sorted_when_longitude_is_zero(self):
        obs, _ = make_obs()
        obs._stations["33"] = [
            {"id": "far", "lat": 44.0, "lon": -1.2, "posteOuvert": True},
            {"id": "near", "lat": 44.8, "lon": 0.01, "posteOuvert": True},
        ]
        result = obs.get_stations("33", lat=44.8, lon=0.0, add_neighbours=False)
        self.assertEqual(result[0]["id"], "near")


class TestFetchStationInfoPadding(unittest.TestCase):
    def test_station_id_is_zero_padded(self):
        obs, client = make_obs()
        client.get.return_value.json.return_value = [{"id": 1014002}]
        self.assertEqual(obs._fetch_station_info("01014002")["id"], "01014002")


class TestOrderData(unittest.TestCase):
    def test_calls_order_endpoint_with_params(self):
        obs, client = make_obs("daily")
        client.get.return_value.json.return_value = {"elaboreProduitAvecDemandeResponse": {"return": "123"}}

        order_id = obs._order_data("01014002", "2024-01-01T00:00:00Z", "2024-01-05T00:00:00Z")

        self.assertEqual(order_id, "123")
        url, kwargs = client.get.call_args[0][0], client.get.call_args[1]
        self.assertTrue(url.endswith("/commande-station/quotidienne"))
        self.assertEqual(
            kwargs["params"],
            {
                "id-station": "01014002",
                "date-deb-periode": "2024-01-01T00:00:00Z",
                "date-fin-periode": "2024-01-05T00:00:00Z",
            },
        )


def _response(status_code, text=""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    return resp


ORDER_RESPONSE = {"elaboreProduitAvecDemandeResponse": {"return": "123"}}
CSV = "POSTE;DATE;RR\n01014002;20240101;1,5\n01014002;20240102;0,0\n"


class TestFetchData(unittest.TestCase):
    def setUp(self):
        patcher = unittest.mock.patch("meteole.climat.time.sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def test_polls_until_file_is_ready(self):
        obs, client = make_obs("daily")
        order = MagicMock()
        order.json.return_value = ORDER_RESPONSE
        client.get.side_effect = [order, _response(204), _response(204), _response(201, CSV)]

        df = obs.fetch_data("01014002", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", wait_for_file=1)

        self.assertEqual(len(df), 2)
        self.assertEqual(df["RR"].tolist(), [1.5, 0.0])
        self.assertEqual(client.get.call_count, 4)
        self.assertEqual(client.get.call_args[1]["params"], {"id-cmde": "123"})

    def test_timeout_keeps_order_id(self):
        obs, client = make_obs("daily")
        order = MagicMock()
        order.json.return_value = ORDER_RESPONSE
        client.get.side_effect = [order] + [_response(204)] * 10

        with unittest.mock.patch("meteole.climat.time.monotonic", side_effect=[0, 1, 2, 100]):
            with self.assertRaises(TimeoutError):
                obs.fetch_data("01014002", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z", timeout=10)
        self.assertEqual(obs._order_id, "123")

    def test_formats_datetimes(self):
        obs, client = make_obs("hourly")
        order = MagicMock()
        order.json.return_value = ORDER_RESPONSE
        client.get.side_effect = [order, _response(201, CSV)]

        obs.fetch_data("01014002", datetime(2024, 1, 1, 10, 42), datetime(2024, 1, 1, 12, 5))

        params = client.get.call_args_list[0][1]["params"]
        self.assertEqual(params["date-deb-periode"], "2024-01-01T10:00:00Z")
        self.assertEqual(params["date-fin-periode"], "2024-01-01T12:00:00Z")


class TestOrderValidation(unittest.TestCase):
    def test_future_end_is_rejected_before_ordering(self):
        obs, client = make_obs()
        now = datetime.now(timezone.utc)
        with self.assertRaisesRegex(ValueError, "future"):
            obs.fetch_data("01014002", now, now + timedelta(days=1))
        client.get.assert_not_called()

    def test_period_longer_than_a_calendar_year_is_rejected(self):
        obs, client = make_obs()
        with self.assertRaisesRegex(ValueError, "one year"):
            obs.fetch_data("01014002", "2023-01-01T00:00:00Z", "2024-01-01T01:00:00Z")
        client.get.assert_not_called()

    def test_leap_year_and_utc_conversion(self):
        obs, client = make_obs()
        client.get.return_value.json.return_value = ORDER_RESPONSE
        start = datetime(2024, 1, 1, 1, tzinfo=timezone(timedelta(hours=1)))
        with unittest.mock.patch.object(obs, "_wait_for_file", return_value=CSV):
            obs.fetch_data("01014002", start, "2025-01-01T00:00:00Z")
        self.assertEqual(client.get.call_args.kwargs["params"]["date-deb-periode"], "2024-01-01T00:00:00Z")

    def test_invalid_six_minute_start(self):
        obs, client = make_obs("6m")
        with self.assertRaisesRegex(ValueError, "multiple of 6"):
            obs.fetch_data("01014002", "2024-01-01T11:05:00Z", "2024-01-01T12:00:00Z")
        client.get.assert_not_called()


class TestStationErrors(unittest.TestCase):
    def setUp(self):
        client = MeteoFranceClient(api_key="dummy")
        client._session = MagicMock()
        self.get = client._session.get
        self.obs = ConcreteObservation(client=client)

    def test_missing_departement(self):
        self.get.return_value = _response(404, "Not Found")
        with self.assertRaisesRegex(MissingDataError, "departement 75"):
            self.obs.get_stations("75")

    def test_unknown_station(self):
        self.get.return_value = _response(400, "Bad Request")
        with self.assertRaisesRegex(GenericMeteofranceApiError, "station 99999999"):
            self.obs.get_station_info("99999999")
        with self.assertRaisesRegex(GenericMeteofranceApiError, "station 99999999"):
            self.obs.fetch_data("99999999", "2024-01-01T00:00:00Z", "2024-01-02T00:00:00Z")

    def test_access_denied_is_not_a_station_error(self):
        self.get.return_value = _response(403, "Forbidden")
        with self.assertRaisesRegex(GenericMeteofranceApiError, "^Forbidden$"):
            self.obs.get_station_info("99999999")
