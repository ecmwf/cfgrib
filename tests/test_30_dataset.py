import os.path
import pathlib
import typing as T

import numpy as np
import pytest

from cfgrib import cfmessage, dataset, messages

SAMPLE_DATA_FOLDER = os.path.join(os.path.dirname(__file__), "sample-data")
TEST_DATA = os.path.join(SAMPLE_DATA_FOLDER, "era5-levels-members.grib")
TEST_DATA_UKMO = os.path.join(SAMPLE_DATA_FOLDER, "forecast_monthly_ukmo.grib")
TEST_DATA_SCALAR_TIME = os.path.join(SAMPLE_DATA_FOLDER, "era5-single-level-scalar-time.grib")
TEST_DATA_ALTERNATE_ROWS = os.path.join(SAMPLE_DATA_FOLDER, "alternate-scanning.grib")
TEST_DATA_MISSING_VALS = os.path.join(SAMPLE_DATA_FOLDER, "fields_with_missing_values.grib")
TEST_DATA_MULTI_PARAMS = os.path.join(SAMPLE_DATA_FOLDER, "multi_param_on_multi_dims.grib")


def test_enforce_unique_attributes() -> None:
    assert dataset.enforce_unique_attributes({"key": [1]}, ["key"])
    assert not dataset.enforce_unique_attributes({"key": ["undef"]}, ["key"])

    with pytest.raises(dataset.DatasetBuildError):
        assert dataset.enforce_unique_attributes({"key": [1, 2]}, ["key"])


def test_Variable() -> None:
    res = dataset.Variable(dimensions=("lat",), data=np.array([0.0]), attributes={})

    assert res == res
    assert res != 1


@pytest.mark.parametrize(
    "item,shape,expected",
    [
        (([1, 5],), (10,), ([1, 5],)),
        ((np.array([1]),), (10,), ([1],)),
        ((slice(0, 3, 2),), (10,), ([0, 2],)),
        ((1,), (10,), ([1],)),
    ],
)
def test_expand_item(item: T.Any, shape: T.Any, expected: T.Any) -> None:
    assert dataset.expand_item(item, shape) == expected


def test_expand_item_error() -> None:
    with pytest.raises(TypeError):
        dataset.expand_item((None,), (1,))


def test_dict_merge() -> None:
    master = {"one": 1}
    dataset.dict_merge(master, {"two": 2})
    assert master == {"one": 1, "two": 2}
    dataset.dict_merge(master, {"two": 2})
    assert master == {"one": 1, "two": 2}

    with pytest.raises(dataset.DatasetBuildError):
        dataset.dict_merge(master, {"two": 3})


def test_encode_cf_first() -> None:
    assert dataset.encode_cf_first({})


def test_build_data_var_components_no_encode() -> None:
    index_keys = sorted(dataset.INDEX_KEYS + ["time", "step"])
    stream = messages.FileStream(path=TEST_DATA)
    index = messages.FileIndex.from_fieldset(stream, index_keys).subindex(paramId=130)
    dims, data_var, coord_vars = dataset.build_variable_components(index=index)
    assert dims == {"number": 10, "dataDate": 2, "dataTime": 2, "level": 2, "values": 7320}
    assert data_var.data.shape == (10, 2, 2, 2, 7320)

    # equivalent to not np.isnan without importing numpy
    assert data_var.data[:, :, :, :, :].mean() > 0.0


def test_build_data_var_components_encode_cf_geography() -> None:
    stream = messages.FileStream(path=TEST_DATA)
    index_keys = sorted(dataset.INDEX_KEYS + ["time", "step"])
    index = messages.FieldsetIndex.from_fieldset(
        stream, index_keys, cfmessage.COMPUTED_KEYS
    ).subindex(paramId=130)
    dims, data_var, coord_vars = dataset.build_variable_components(
        index=index, encode_cf="geography"
    )
    assert dims == {
        "number": 10,
        "dataDate": 2,
        "dataTime": 2,
        "level": 2,
        "latitude": 61,
        "longitude": 120,
    }
    assert data_var.data.shape == (10, 2, 2, 2, 61, 120)

    # equivalent to not np.isnan without importing numpy
    assert data_var.data[:, :, :, :, :, :].mean() > 0.0


def test_build_dataset_components_time_dims() -> None:
    index_keys = sorted(dataset.INDEX_KEYS + ["time", "step"])
    stream = messages.FileStream(TEST_DATA_UKMO, "warn")
    index = dataset.open_fileindex(stream, messages.DEFAULT_INDEXPATH, index_keys)
    dims = dataset.build_dataset_components(index, read_keys=[])[0]
    assert dims == {
        "latitude": 6,
        "longitude": 11,
        "number": 28,
        "step": 20,
        "time": 8,
    }
    time_dims = ["indexing_time", "verifying_time"]
    index_keys = sorted(dataset.INDEX_KEYS + time_dims)
    stream = messages.FileStream(TEST_DATA_UKMO, "warn")
    index = dataset.open_fileindex(stream, messages.DEFAULT_INDEXPATH, index_keys)
    dims, *_ = dataset.build_dataset_components(index, read_keys=[], time_dims=time_dims)
    assert dims == {
        "number": 28,
        "indexing_time": 2,
        "verifying_time": 4,
        "latitude": 6,
        "longitude": 11,
    }

    time_dims = ["indexing_time", "step"]
    index_keys = sorted(dataset.INDEX_KEYS + time_dims)
    stream = messages.FileStream(TEST_DATA_UKMO, "warn")
    index = dataset.open_fileindex(stream, messages.DEFAULT_INDEXPATH, index_keys)
    dims, *_ = dataset.build_dataset_components(index, read_keys=[], time_dims=time_dims)
    assert dims == {"number": 28, "indexing_time": 2, "step": 20, "latitude": 6, "longitude": 11}


def test_build_dataset_components_ignore_keys() -> None:
    stream = messages.FileStream(TEST_DATA_UKMO, "warn")
    index = dataset.open_fileindex(stream, messages.DEFAULT_INDEXPATH, dataset.INDEX_KEYS)
    assert "subCentre" in index.index_keys
    index = dataset.open_fileindex(
        stream, messages.DEFAULT_INDEXPATH, dataset.INDEX_KEYS, ignore_keys=["subCentre"]
    )
    assert "subCentre" not in index.index_keys


def test_Dataset() -> None:
    res = dataset.open_file(TEST_DATA)
    assert "Conventions" in res.attributes
    assert "institution" in res.attributes
    assert "history" in res.attributes
    assert res.attributes["GRIB_edition"] == 1
    assert tuple(res.dimensions.keys()) == (
        "number",
        "time",
        "isobaricInhPa",
        "latitude",
        "longitude",
    )
    assert len(res.variables) == 9

    res1 = dataset.open_file(pathlib.Path(TEST_DATA))

    assert res1 == res


def test_Dataset_no_encode() -> None:
    res = dataset.open_file(TEST_DATA, encode_cf=())
    assert "Conventions" in res.attributes
    assert "institution" in res.attributes
    assert "history" in res.attributes
    assert res.attributes["GRIB_edition"] == 1
    assert tuple(res.dimensions.keys()) == ("number", "dataDate", "dataTime", "level", "values")
    assert len(res.variables) == 9


def test_Dataset_encode_cf_time() -> None:
    res = dataset.open_file(TEST_DATA, encode_cf=("time",))
    assert "history" in res.attributes
    assert res.attributes["GRIB_edition"] == 1
    assert tuple(res.dimensions.keys()) == ("number", "time", "level", "values")
    assert len(res.variables) == 9

    # equivalent to not np.isnan without importing numpy
    assert res.variables["t"].data[:, :, :, :].mean() > 0.0


def test_Dataset_encode_ignore_keys() -> None:
    res = dataset.open_file(TEST_DATA)
    assert res.attributes["GRIB_edition"] == 1

    res = dataset.open_file(TEST_DATA, ignore_keys=["edition"])
    assert "GRIB_edition" not in res.attributes


def test_Dataset_encode_cf_geography() -> None:
    res = dataset.open_file(TEST_DATA, encode_cf=("geography",))
    assert "history" in res.attributes
    assert res.attributes["GRIB_edition"] == 1
    assert tuple(res.dimensions.keys()) == (
        "number",
        "dataDate",
        "dataTime",
        "level",
        "latitude",
        "longitude",
    )
    assert len(res.variables) == 9

    # equivalent to not np.isnan without importing numpy
    assert res.variables["t"].data[:, :, :, :, :, :].mean() > 0.0


def test_Dataset_encode_cf_vertical() -> None:
    res = dataset.open_file(TEST_DATA, encode_cf=("vertical",))
    assert "history" in res.attributes
    assert res.attributes["GRIB_edition"] == 1
    expected_dimensions = ("number", "dataDate", "dataTime", "isobaricInhPa", "values")
    assert tuple(res.dimensions.keys()) == expected_dimensions
    assert len(res.variables) == 9

    # equivalent to not np.isnan without importing numpy
    assert res.variables["t"].data[:, :, :, :, :].mean() > 0.0


def test_Dataset_reguler_gg_surface() -> None:
    path = os.path.join(SAMPLE_DATA_FOLDER, "regular_gg_sfc.grib")
    res = dataset.open_file(path)

    assert res.dimensions == {"latitude": 96, "longitude": 192}
    assert np.allclose(res.variables["latitude"].data[:2], [88.57216851, 86.72253095])


def test_Dataset_extra_coords() -> None:
    res = dataset.open_file(TEST_DATA, extra_coords={"experimentVersionNumber": "time"})
    assert "experimentVersionNumber" in res.variables
    assert res.variables["experimentVersionNumber"].dimensions == ("time",)


def test_Dataset_scalar_extra_coords() -> None:
    res = dataset.open_file(
        TEST_DATA_SCALAR_TIME, extra_coords={"experimentVersionNumber": "time"}
    )
    assert "experimentVersionNumber" in res.variables
    assert res.variables["experimentVersionNumber"].dimensions == ()


def test_Dataset_extra_coords_error() -> None:
    with pytest.raises(ValueError):
        dataset.open_file(TEST_DATA, extra_coords={"validityDate": "number"})


def test_OnDiskArray() -> None:
    res = dataset.open_file(TEST_DATA).variables["t"]

    assert isinstance(res.data, dataset.OnDiskArray)
    assert np.allclose(
        res.data[2:4:2, [0, 3], 0, 0, 0], res.data.build_array()[2:4:2, [0, 3], 0, 0, 0]
    )


def test_open_fieldset_dict() -> None:
    fieldset = {
        -10: {
            "gridType": "regular_ll",
            "Nx": 2,
            "Ny": 3,
            "distinctLatitudes": [-10.0, 0.0, 10.0],
            "distinctLongitudes": [0.0, 10.0],
            "paramId": 167,
            "shortName": "2t",
            "values": [[1, 2], [3, 4], [5, 6]],
        }
    }

    res = dataset.open_fieldset(fieldset)

    assert res.dimensions == {"latitude": 3, "longitude": 2}
    assert set(res.variables) == {"latitude", "longitude", "2t"}
    assert np.array_equal(res.variables["2t"].data[()], np.array(fieldset[-10]["values"]))


def test_open_fieldset_list() -> None:
    fieldset = [
        {
            "gridType": "regular_ll",
            "Nx": 2,
            "Ny": 3,
            "distinctLatitudes": [-10.0, 0.0, 10.0],
            "distinctLongitudes": [0.0, 10.0],
            "paramId": 167,
            "shortName": "2t",
            "values": [[1, 2], [3, 4], [5, 6]],
        }
    ]

    res = dataset.open_fieldset(fieldset)

    assert res.dimensions == {"latitude": 3, "longitude": 2}
    assert set(res.variables) == {"latitude", "longitude", "2t"}
    assert np.array_equal(res.variables["2t"].data[()], np.array(fieldset[0]["values"]))


def test_open_fieldset_computed_keys() -> None:
    fieldset = [
        {
            "gridType": "regular_ll",
            "Nx": 2,
            "Ny": 3,
            "distinctLatitudes": [-10.0, 0.0, 10.0],
            "distinctLongitudes": [0.0, 10.0],
            "paramId": 167,
            "shortName": "2t",
            "values": [[1, 2], [3, 4], [5, 6]],
            "dataDate": 20200101,
            "dataTime": 1200,
        }
    ]

    res = dataset.open_fieldset(fieldset)

    assert res.dimensions == {"latitude": 3, "longitude": 2}
    assert set(res.variables) == {"latitude", "longitude", "time", "2t"}
    assert np.array_equal(res.variables["2t"].data[()], np.array(fieldset[0]["values"]))


def test_open_fieldset_ignore_keys() -> None:
    fieldset = {
        -10: {
            "gridType": "regular_ll",
            "Nx": 2,
            "Ny": 3,
            "distinctLatitudes": [-10.0, 0.0, 10.0],
            "distinctLongitudes": [0.0, 10.0],
            "paramId": 167,
            "shortName": "2t",
            "subCentre": "test",
            "values": [[1, 2], [3, 4], [5, 6]],
        }
    }

    res = dataset.open_fieldset(fieldset)
    assert "GRIB_subCentre" in res.attributes

    res = dataset.open_fieldset(fieldset, ignore_keys="subCentre")
    assert "GRIB_subCentre" not in res.attributes


def test_open_file() -> None:
    res = dataset.open_file(TEST_DATA)

    assert "t" in res.variables
    assert "z" in res.variables


def test_open_file_filter_by_keys() -> None:
    res = dataset.open_file(TEST_DATA, filter_by_keys={"shortName": "t"})

    assert "t" in res.variables
    assert "z" not in res.variables

    res = dataset.open_file(TEST_DATA_MULTI_PARAMS)

    assert "t" in res.variables
    assert "z" in res.variables
    assert "u" in res.variables

    res = dataset.open_file(TEST_DATA_MULTI_PARAMS, filter_by_keys={"shortName": ["t", "z"]})

    assert "t" in res.variables
    assert "z" in res.variables
    assert "u" not in res.variables


def test_alternating_rows() -> None:
    res = dataset.open_file(TEST_DATA_ALTERNATE_ROWS)
    # the vals at the east end should be larger than those at the west
    east_ref = [301.78, 303.78, 305.03]
    west_ref = [292.03, 291.78, 291.78]
    assert np.all(np.isclose(res.variables["t2m"].data[84, 288:291], east_ref, 0.0001))
    assert np.all(np.isclose(res.variables["t2m"].data[85, 0:3], west_ref, 0.0001))


def test_missing_field_values() -> None:
    res = dataset.open_file(TEST_DATA_MISSING_VALS)
    t2 = res.variables["t2m"]
    assert np.isclose(np.nanmean(t2.data[0, :, :]), 268.375)
    assert np.isclose(np.nanmean(t2.data[1, :, :]), 270.716)


def test_default_values_dtype() -> None:
    res = dataset.open_file(TEST_DATA_MISSING_VALS)
    assert res.variables["t2m"].data.dtype == np.dtype("float32")
    assert res.variables["latitude"].data.dtype == np.dtype("float64")
    assert res.variables["longitude"].data.dtype == np.dtype("float64")


def test_float64_values_dtype() -> None:
    res = dataset.open_file(TEST_DATA_MISSING_VALS, values_dtype=np.dtype("float64"))
    assert res.variables["t2m"].data.dtype == np.dtype("float64")
    assert res.variables["latitude"].data.dtype == np.dtype("float64")
    assert res.variables["longitude"].data.dtype == np.dtype("float64")


@pytest.mark.parametrize("dtype", [np.dtype("float32"), np.dtype("float64")])
@pytest.mark.parametrize(
    "item",
    [
        (slice(None), slice(None), slice(None), 18, 19),
        (slice(3), 0, slice(None), slice(8, 24, 3), slice(None, None, -2)),
        (slice(2), slice(1), 0, -1, slice(1, 7)),
        (slice(1), 0, 0, slice(4, 4), slice(None)),
        (0, 0, 0, 0, 0),
    ],
)
def test_selected_fields_do_not_keep_full_grids(item: T.Any, dtype: np.dtype) -> None:
    data = dataset.open_file(TEST_DATA, indexpath="", values_dtype=dtype).variables["t"].data
    assert isinstance(data, dataset.OnDiskArray)
    actual = data[item]
    expected = data.build_array()[item]
    np.testing.assert_array_equal(actual, expected)
    assert actual.dtype == expected.dtype == dtype
    owner = actual
    while isinstance(owner.base, np.ndarray):
        owner = owner.base
    assert owner.nbytes == actual.nbytes


@pytest.mark.parametrize(
    "path,name,item",
    [
        (TEST_DATA_ALTERNATE_ROWS, "t2m", (slice(83, 87), slice(2, 290, 7))),
        (TEST_DATA_MISSING_VALS, "t2m", (slice(None), slice(None, None, 2), 1)),
    ],
)
def test_selection_preserves_scanning_and_missing_values(
    path: str, name: str, item: T.Any
) -> None:
    data = dataset.open_file(path, indexpath="").variables[name].data
    assert isinstance(data, dataset.OnDiskArray)
    np.testing.assert_array_equal(data[item], data.build_array()[item])


def test_one_dimensional_geography() -> None:
    path = os.path.join(SAMPLE_DATA_FOLDER, "reduced_gg.grib")
    data = dataset.open_file(path, indexpath="").variables["u10"].data
    assert isinstance(data, dataset.OnDiskArray)
    actual = data[(slice(11, 31, 3),)]
    np.testing.assert_array_equal(actual, data.build_array()[11:31:3])
    assert actual.flags.owndata


@pytest.mark.parametrize("dtype", [np.dtype("float32"), np.dtype("float64")])
@pytest.mark.parametrize(
    "values",
    [
        7,
        [1, 2],
        [[1, 2], [3, 4], [5, 6]],
        [np.finfo(np.float32).max, "287.5"] * 3,
        [np.float16(271.25), "nan"],
        [True, "0"] * 3,
    ],
)
def test_fieldset_subset(values: T.Any, dtype: np.dtype) -> None:
    field = {
        "gridType": "regular_ll",
        "Nx": 2,
        "Ny": 3,
        "distinctLatitudes": [-10.0, 0.0, 10.0],
        "distinctLongitudes": [0.0, 10.0],
        "paramId": 167,
        "shortName": "2t",
        "values": values,
    }
    ds = dataset.open_fieldset({-10: field}, values_dtype=dtype, cache_geo_coords=False)
    data = ds.variables["2t"].data
    assert isinstance(data, dataset.OnDiskArray)
    expected = data.build_array()
    assert expected.shape == (3, 2)
    np.testing.assert_array_equal(data[1:, 0], expected[1:, 0])
    np.testing.assert_array_equal(data[0, 0], expected[0, 0])
    assert data[1:, 0].dtype == dtype


def test_selection_converts_the_whole_field() -> None:
    data = (
        dataset.open_file(TEST_DATA_MISSING_VALS, indexpath="", values_dtype=np.dtype("float16"))
        .variables["t2m"]
        .data
    )
    # The value here is finite, but a missing-value marker elsewhere overflows float16.
    with np.errstate(over="raise"), pytest.raises(FloatingPointError):
        data[0, 83, 51]


def test_separated_geographic_indices_keep_numpy_axis_order() -> None:
    fields = [{"values": np.arange(60) + offset} for offset in (0, 60)]
    data = dataset.OnDiskArray(
        index=messages.FieldsetIndex.from_fieldset(fields, []),
        shape=(2, 3, 4, 5),
        field_id_index={(0,): [0], (1,): [1]},
        missing_value=-999.0,
        geo_ndim=3,
    )
    key = (slice(None), [0, 2, 1], slice(None), [3, 4, 1])
    np.testing.assert_array_equal(data[key], data.build_array()[key])
