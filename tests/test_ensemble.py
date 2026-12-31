import datetime as dt
from unittest.mock import MagicMock

import pandas as pd
import pytest

from meteole import AromePEForecast, ArpegePEForecast


@pytest.mark.parametrize("model", [AromePEForecast, ArpegePEForecast])
@pytest.mark.parametrize(
    "members, expected",
    [
        ([7, 0, 2], [(0, 45, 5, 12), (0, 46, 6, 13), (2, 45, 8, 15), (2, 46, 9, 16), (7, 46, 3, 11)]),
        (None, [(0, 45, 5, 12), (0, 46, 6, 13)]),
    ],
)
def test_combined_coverage_matches_members_and_levels(model, members, expected):
    client = MagicMock()
    forecast = model(client)
    run = "2025-01-01T00.00.00Z"
    horizon = dt.timedelta(hours=1)
    forecast._capabilities = pd.DataFrame({"indicator": ["wind", "temp"], "run": run, "interval": ""})
    forecast.get_coverage_description = MagicMock(
        return_value={
            "min_latitude": 40,
            "max_latitude": 50,
            "min_longitude": 0,
            "max_longitude": 5,
            "heights": [2, 10],
            "pressures": [],
            "forecast_horizons": [horizon],
        }
    )

    # Wind points arrive in reverse order, with latitude 45 missing for member 7.
    samples = {
        b"000/temp": ([45, 46], [12, 13]),
        b"000/wind": ([46, 45], [6, 5]),
        b"002/temp": ([45, 46], [15, 16]),
        b"002/wind": ([46, 45], [9, 8]),
        b"007/temp": ([45, 46], [10, 11]),
        b"007/wind": ([46], [3]),
    }

    def get(url, params):
        member = url.split(model.BASE_ENTRY_POINT)[1].split("-")[0]
        indicator = params["coverageid"].split("___")[0]
        height = {"temp": 2, "wind": 10}[indicator]
        assert f"height({height})" in params["subset"]
        return MagicMock(content=f"{member}/{indicator}".encode())

    def decode(content, temp_dir):
        member, indicator = content.decode().split("/")
        latitudes, values = samples[content]
        return pd.DataFrame(
            {
                "number": int(member),
                "latitude": latitudes,
                "longitude": 2,
                "time": run,
                "step": horizon,
                "heightAboveGround": 10 if indicator == "wind" else 2,
                indicator: values,
            }
        )

    client.get.side_effect = get
    forecast._grib_bytes_to_df = decode
    result = forecast.get_combined_coverage(
        indicator_names=["wind", "temp"], heights=[10, 2], ensemble_numbers=members, lat=(45, 46), lon=(2, 2)
    )

    rows = result[["ensemble_number", "latitude", "wind_10m", "temp_2m"]]
    assert sorted(rows.itertuples(index=False, name=None)) == expected
