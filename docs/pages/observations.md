Meteole gives access to the observations of the Météo-France network through the
[Données Climatologiques (DPClim) API](https://portail-api.meteofrance.fr/web/fr/api/DonneesPubliquesClimatologie).

Subscribe to this API on the [Météo-France API portal](https://portail-api.meteofrance.fr/) before using it
(see [How to](how_to.md) to get your credentials).

## Initialize the client

```python
from meteole import DPClim

# frequency: "6m", "hourly", "daily", "decade" or "monthly"
client = DPClim(application_id=APPLICATION_ID, frequency="daily")
```

## Find a station

Observations are fetched station by station. `get_stations` lists the stations of a departement and, by default,
of the neighbouring departements. When `lat` and `lon` are given, the stations are sorted by distance to that point.

```python
stations = client.get_stations("33", lat=44.84, lon=-0.58)  # Bordeaux
closest = stations[0]
print(closest)  # dict with the station "id", its coordinates, etc.

# Detailed information on a station (parameters measured, observation history, etc.)
info = client.get_station_info(closest["id"])
```

| Parameter        | Default | Description                                                    |
|------------------|---------|----------------------------------------------------------------|
| `departement`    |         | Departement number, as an `int` or a `str` (`1`, `"01"`, `"2A"`) |
| `lat`, `lon`     | `None`  | Sort the stations by distance to this point                    |
| `add_neighbours` | `True`  | Add the stations of the neighbouring departements              |
| `open_only`      | `True`  | Only return the stations that are currently open               |

## Fetch observations

```python
from datetime import datetime

df = client.fetch_data(closest["id"], datetime(2024, 1, 1), datetime(2024, 1, 31))
```

The result is a `pandas.DataFrame` with one row per observation. The available columns depend on the station and on
the frequency.

`start` and `end` can be given as `datetime` objects (they are truncated to the precision of the frequency) or as
strings of the form `AAAA-MM-JJThh:mm:00Z`.

### How it works

The DPClim API is asynchronous: `fetch_data` first places an order, then polls the API until the file is produced.

- `wait_for_file` (default 5 s) is the delay between two attempts to retrieve the file.
- `timeout` (default 300 s) is the maximum waiting time. Past this delay, a `TimeoutError` is raised; the order ID is
  kept in `client._order_id`.

### Limits and errors

- The requested period must not exceed one year, and must not end in the future.
- For 6-minute data, the minutes must be a multiple of 6.
- If the station did not record any data over part of the requested period, the API cannot produce the file and a
  `MissingDataError` is raised.
