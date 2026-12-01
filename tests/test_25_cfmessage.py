import os.path
import typing as T

import numpy as np
import pytest

from cfgrib import cfmessage

SAMPLE_DATA_FOLDER = os.path.join(os.path.dirname(__file__), "sample-data")
TEST_DATA = os.path.join(SAMPLE_DATA_FOLDER, "era5-levels-members.grib")


def test_from_grib_date_time() -> None:
    message = {"dataDate": 20160706, "dataTime": 1944}
    result = cfmessage.from_grib_date_time(message)

    assert result == 1467834240


@pytest.mark.parametrize("unit", ["ns", "us", "ms", "s"])
def test_to_grib_date_time(unit: str) -> None:
    message = {}  # type: T.Dict[str, T.Any]
    timestamp = np.datetime64("2001-10-11T01:01:00", "ns").astype(f"datetime64[{unit}]")

    cfmessage.to_grib_date_time(message, timestamp)

    assert message["dataDate"] == 20011011
    assert message["dataTime"] == 101


@pytest.mark.parametrize(
    ("timestamp", "date", "time"),
    [
        pytest.param(-1, 19691231, 2359, id="python-int"),
        pytest.param(np.int64(-1), 19691231, 2359, id="numpy-signed"),
        pytest.param(np.uint64(2**63), 22620411, 2347, id="numpy-unsigned"),
        pytest.param(
            np.datetime64("2500-01-02T12:30", "us"), 25000102, 1230, id="beyond-ns-range"
        ),
    ],
)
def test_to_grib_date_time_range(
    timestamp: T.Union[int, np.integer, np.datetime64], date: int, time: int
) -> None:
    message = {}  # type: T.Dict[str, T.Any]

    cfmessage.to_grib_date_time(message, timestamp)

    assert message == {"dataDate": date, "dataTime": time}


def test_from_grib_step() -> None:
    message = {"endStep:int": 1, "stepUnits:int": 1}
    step_seconds = cfmessage.from_grib_step(message)

    assert step_seconds == 1


def test_to_grib_step() -> None:
    message = {}  # type: T.Dict[str, T.Any]
    step_ns = 3600 * 1_000_000_000

    cfmessage.to_grib_step(message, step_ns, step_unit=1)

    assert message["endStep:int"] == 1
    assert message["stepUnits:int"] == 1

    with pytest.raises(ValueError):
        cfmessage.to_grib_step(message, 0, step_unit=3)


def test_build_valid_time() -> None:
    forecast_reference_time = np.array(0)
    forecast_period = np.array(0)

    dims, data = cfmessage.build_valid_time(forecast_reference_time, forecast_period)

    assert dims == ()
    assert data.shape == ()

    forecast_reference_time = np.array([0, 31536000])
    forecast_period = np.array(0)

    dims, data = cfmessage.build_valid_time(forecast_reference_time, forecast_period)

    assert dims == ("time",)
    assert data.shape == forecast_reference_time.shape + forecast_period.shape

    forecast_reference_time = np.array(0)
    forecast_period = np.array([0, 12, 24, 36])

    dims, data = cfmessage.build_valid_time(forecast_reference_time, forecast_period)

    assert dims == ("step",)
    assert data.shape == (4,)
    assert np.allclose((data - data[..., :1]) / 3600, forecast_period)

    forecast_reference_time = np.array([0, 31536000])
    forecast_period = np.array([0, 12, 24, 36])

    dims, data = cfmessage.build_valid_time(forecast_reference_time, forecast_period)

    assert dims == ("time", "step")
    assert data.shape == (2, 4)
    assert np.allclose((data - data[..., :1]) / 3600, forecast_period)
