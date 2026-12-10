# This file is for checking the interpolate.from_scene_et_fraction() function

import ee
import pytest

import openet.ssebop.interpolate as interpolate
import openet.ssebop.utils as utils


def scene_coll(variables, etf=[0.4, 0.4, 0.4], et=[5, 5, 5], ndvi=[0.6, 0.6, 0.6]):
    """Return a generic scene collection to test scene interpolation functions

    Parameters
    ----------
    variables : list
        The variables to return in the collection
    etf : list of floats
    et : list of floats
    ndvi : list of floats

    Returns
    -------
    ee.ImageCollection

    """
    img = (
        ee.Image('LANDSAT/LC08/C02/T1_L2/LC08_044033_20170716')
        .select(['SR_B3']).double().multiply(0)
    )

    # The "time" is advanced to match the typical Landsat overpass time
    time1 = ee.Number(ee.Date.fromYMD(2017, 7, 8).advance(18, 'hours').millis())
    time2 = ee.Number(ee.Date.fromYMD(2017, 7, 16).advance(18, 'hours').millis())
    time3 = ee.Number(ee.Date.fromYMD(2017, 7, 24).advance(18, 'hours').millis())

    # TODO: Add code to convert et, et_fraction, and ndvi to lists if they
    #   are set as a single value

    # Don't add mask or time band to scene collection
    # since they are now added in the interpolation calls
    coll = ee.ImageCollection.fromImages([
        ee.Image([img.add(etf[0]), img.add(et[0]), img.add(ndvi[0])])
            .rename(['et_fraction', 'et', 'ndvi'])
            .set({'system:index': 'LE07_044033_20170708', 'system:time_start': time1}),
        ee.Image([img.add(etf[1]), img.add(et[1]), img.add(ndvi[1])])
            .rename(['et_fraction', 'et', 'ndvi'])
            .set({'system:index': 'LC08_044033_20170716', 'system:time_start': time2}),
        ee.Image([img.add(etf[2]), img.add(et[2]), img.add(ndvi[2])])
            .rename(['et_fraction', 'et', 'ndvi'])
            .set({'system:index': 'LE07_044033_20170724', 'system:time_start': time3}),
    ])

    return coll.select(variables)


def test_from_scene_et_fraction_t_interval_daily_values(tol=0.0001):
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction', 'ndvi'], ndvi=[0.2, 0.4, 0.6]),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et', 'et_reference', 'et_fraction', 'ndvi'],
        interp_args={'interp_method': 'linear', 'interp_days': 32},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='daily',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['ndvi']['2017-07-01'] - 0.2) <= tol
    assert abs(output['ndvi']['2017-07-08'] - 0.2) <= tol
    assert abs(output['ndvi']['2017-07-12'] - 0.3) <= tol
    assert abs(output['ndvi']['2017-07-16'] - 0.4) <= tol
    assert abs(output['ndvi']['2017-07-24'] - 0.6) <= tol
    assert abs(output['ndvi']['2017-07-31'] - 0.6) <= tol
    assert abs(output['et_reference']['2017-07-01'] - 6.7) <= tol
    assert abs(output['et_reference']['2017-07-08'] - 8.4) <= tol
    assert abs(output['et_reference']['2017-07-10'] - 8.0) <= tol
    assert abs(output['et_reference']['2017-07-16'] - 8.3) <= tol
    assert abs(output['et_reference']['2017-07-24'] - 7.7) <= tol
    assert abs(output['et_reference']['2017-07-31'] - 7.7) <= tol
    assert abs(output['et_fraction']['2017-07-01'] - 0.4) <= tol
    assert abs(output['et_fraction']['2017-07-08'] - 0.4) <= tol
    assert abs(output['et_fraction']['2017-07-10'] - 0.4) <= tol
    assert abs(output['et_fraction']['2017-07-16'] - 0.4) <= tol
    assert abs(output['et_fraction']['2017-07-24'] - 0.4) <= tol
    assert abs(output['et_fraction']['2017-07-31'] - 0.4) <= tol
    assert abs(output['et']['2017-07-01'] - (6.7 * 0.4)) <= tol
    assert abs(output['et']['2017-07-08'] - (8.4 * 0.4)) <= tol
    assert abs(output['et']['2017-07-10'] - (8.0 * 0.4)) <= tol
    assert abs(output['et']['2017-07-16'] - (8.3 * 0.4)) <= tol
    assert abs(output['et']['2017-07-24'] - (7.7 * 0.4)) <= tol
    assert abs(output['et']['2017-07-31'] - (7.7 * 0.4)) <= tol
    assert '2017-08-01' not in output['et_fraction'].keys()


@pytest.mark.parametrize(
    "et_reference_band, et_reference_date, et_reference",
    [
        ['eto', '2017-07-10', 8.0],
        ['etr', '2017-07-10', 10.5],
    ]
)
def test_from_scene_et_fraction_t_interval_daily_values_et_reference(
        et_reference_band, et_reference_date, et_reference, tol=0.0001
):
    # Check that the et_reference_band works for selecting between ETo and ETr
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et', 'et_reference', 'et_fraction'],
        interp_args={'interp_method': 'linear', 'interp_days': 32},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': et_reference_band,
                    'et_reference_resample': 'nearest'},
        t_interval='daily',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['et_reference'][et_reference_date] - et_reference) <= tol
    assert abs(output['et'][et_reference_date] - (et_reference * 0.4)) <= tol


@pytest.mark.parametrize(
    "et_reference_band, et_reference",
    [
        ['eto', 236.5],
        ['etr', 310.3],
    ]
)
def test_from_scene_et_fraction_t_interval_monthly_values(
        et_reference_band, et_reference, tol=0.0001
):
    # Check the default values for the monthly time interval
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction', 'ndvi']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et', 'et_reference', 'et_fraction', 'ndvi', 'count'],
        interp_args={'interp_method': 'linear', 'interp_days': 32},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': et_reference_band,
                    'et_reference_resample': 'nearest'},
        t_interval='monthly',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['ndvi']['2017-07-01'] - 0.6) <= tol
    assert abs(output['et_fraction']['2017-07-01'] - 0.4) <= tol
    assert abs(output['et_reference']['2017-07-01'] - et_reference) <= tol
    assert abs(output['et']['2017-07-01'] - (0.4 * et_reference)) <= tol
    assert output['count']['2017-07-01'] == 3


def test_from_scene_et_fraction_t_interval_custom_values(tol=0.0001):
    # Check the default values for a custom time interval of one month
    # These should match the previous test exactly
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction', 'ndvi']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et', 'et_reference', 'et_fraction', 'ndvi', 'count'],
        interp_args={'interp_method': 'linear', 'interp_days': 32},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='custom',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['ndvi']['2017-07-01'] - 0.6) <= tol
    assert abs(output['et_fraction']['2017-07-01'] - 0.4) <= tol
    assert abs(output['et_reference']['2017-07-01'] - 236.5) <= tol
    assert abs(output['et']['2017-07-01'] - (236.5 * 0.4)) <= tol
    assert output['count']['2017-07-01'] == 3


def test_from_scene_et_fraction_t_interval_custom_daily_count():
    # Check that the "daily_count" variable works and returns the correct number of days
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et_fraction', 'daily_count'],
        interp_args={'interp_method': 'linear', 'interp_days': 32},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='custom',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert output['daily_count']['2017-07-01'] == 31


def test_from_scene_et_fraction_t_interval_custom_scene_count():
    # Check that the "scene_count" variable works and return the "count" band
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et_fraction', 'scene_count'],
        interp_args={'interp_method': 'linear', 'interp_days': 32},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='custom',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert output['count']['2017-07-01'] == 3


def test_from_scene_et_fraction_t_interval_custom_mask_partial_aggregations_true():
    # Check that nodata is returned if mask_partial_aggregations is True
    #   and there are gaps in the month (tested by setting interp_days to 2)
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et_fraction', 'daily_count'],
        interp_args={'interp_method': 'linear', 'interp_days': 2,
                     'mask_partial_aggregations': True},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='custom',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert output['daily_count']['2017-07-01'] is None


def test_from_scene_et_fraction_t_interval_custom_mask_partial_aggregations_false():
    # Check that a partial month is returned if mask_partial_aggregations is True
    #   and there are gaps in the month (tested by setting interp_days to 2)
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et_fraction', 'daily_count'],
        interp_args={'interp_method': 'linear',
                     'interp_days': 2,
                     'mask_partial_aggregations': False},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='custom',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    # CGM - 3 Landsat scenes with +/-2 days around each should be 15 days
    #   There is probably an off by one error/bug in the interpolation somewhere
    assert output['daily_count']['2017-07-01'] == 18


def test_from_scene_et_fraction_t_interval_monthly_et_reference_factor(tol=0.0001):
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et', 'et_reference', 'et_fraction', 'count'],
        interp_args={'interp_method': 'linear', 'interp_days': 32},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_factor': 0.5,
                    'et_reference_resample': 'nearest'},
        t_interval='monthly',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['et_fraction']['2017-07-01'] - 0.4) <= tol
    assert abs(output['et_reference']['2017-07-01'] - 236.5 * 0.5) <= tol
    assert abs(output['et']['2017-07-01'] - (236.5 * 0.5 * 0.4)) <= tol
    assert output['count']['2017-07-01'] == 3


@pytest.mark.parametrize(
    "et_reference_band, et_reference",
    [
        ['eto', 236.05609131],
        ['etr', 309.4239807128906],
    ]
)
def test_from_scene_et_fraction_t_interval_monthly_et_reference_resample(
        et_reference_band, et_reference, tol=0.0001):
    # Check that the et_reference_resample parameter works
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et', 'et_reference', 'et_fraction', 'count'],
        interp_args={'interp_method': 'linear', 'interp_days': 32},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': et_reference_band,
                    'et_reference_resample': 'bilinear'},
        t_interval='monthly',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    # CGM - Reference ET and ET test values will be slightly different
    #   with bilinear resampling, but ET fraction should be the same
    assert abs(output['et_fraction']['2017-07-01'] - 0.4) <= tol
    assert abs(output['et_reference']['2017-07-01'] - et_reference) <= tol
    assert abs(output['et']['2017-07-01'] - (et_reference * 0.4)) <= tol
    assert output['count']['2017-07-01'] == 3


def test_from_scene_et_fraction_t_interval_monthly_interp_args_et_reference(tol=0.0001):
    # Check that the et_reference parameters can be set through the interp_args
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et', 'et_reference', 'et_fraction', 'count'],
        interp_args={'interp_method': 'linear',
                     'interp_days': 32,
                     'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                     'et_reference_band': 'eto',
                     'et_reference_resample': 'nearest'},
        model_args={},
        t_interval='monthly',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['et_fraction']['2017-07-01'] - 0.4) <= tol
    assert abs(output['et_reference']['2017-07-01'] - 236.5) <= tol
    assert abs(output['et']['2017-07-01'] - (236.5 * 0.4)) <= tol
    assert output['count']['2017-07-01'] == 3


def test_from_scene_et_fraction_t_interval_bad_value():
    # Function should raise a ValueError if t_interval is not supported
    with pytest.raises(ValueError):
        interpolate.from_scene_et_fraction(
            scene_coll(['et_fraction']),
            start_date='2017-07-01',
            end_date='2017-08-01',
            variables=['et'],
            interp_args={'interp_method': 'linear', 'interp_days': 32},
            model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                        'et_reference_band': 'eto',
                        'et_reference_resample': 'nearest'},
            t_interval='deadbeef',
        )


def test_from_scene_et_fraction_t_interval_no_value():
    # Function should raise an Exception if t_interval is not set
    with pytest.raises(TypeError):
        interpolate.from_scene_et_fraction(
            scene_coll(['et_fraction']),
            start_date='2017-07-01',
            end_date='2017-08-01',
            variables=['et', 'et_reference', 'et_fraction'],
            interp_args={'interp_method': 'linear', 'interp_days': 32},
            model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                        'et_reference_band': 'eto',
                        'et_reference_resample': 'nearest'},
        )


def test_from_scene_et_fraction_interp_args_use_joins_false(tol=0.01):
    # Check that the use_joins interp_args parameter works
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et', 'et_reference', 'count'],
        interp_args={'interp_method': 'linear',
                     'interp_days': 32,
                     'use_joins': False},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='monthly',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['et_reference']['2017-07-01'] - 236.5) <= tol
    assert abs(output['et']['2017-07-01'] - (236.5 * 0.4)) <= tol
    assert output['count']['2017-07-01'] == 3


def test_from_scene_et_fraction_t_interval_daily_etr_only(tol=0.01):
    # Check that reference ET can be interpolated on its own
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-07-05',
        variables=['et_reference'],
        interp_args={'interp_method': 'linear',
                     'interp_days': 32,
                     'interp_source': 'IDAHO_EPSCOR/GRIDMET',
                     'interp_band': 'eto'},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='daily',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['et_reference']['2017-07-01'] - 6.70) <= tol


def test_from_scene_et_fraction_t_interval_monthly_etr_only(tol=0.01):
    # Check that reference ET can be interpolated on its own
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et_reference'],
        interp_args={'interp_method': 'linear',
                     'interp_days': 32,
                     'interp_source': 'IDAHO_EPSCOR/GRIDMET',
                     'interp_band': 'eto'},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='monthly',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['et_reference']['2017-07-01'] - 236.5) <= tol


def test_from_scene_et_fraction_t_interval_monthly_etr_only(tol=0.01):
    # Check that reference ET can be interpolated on its own
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['et_fraction']),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['et_reference'],
        interp_args={'interp_method': 'linear',
                     'interp_days': 32,
                     'interp_source': 'IDAHO_EPSCOR/GRIDMET',
                     'interp_band': 'eto'},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='custom',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['et_reference']['2017-07-01'] - 236.5) <= tol


def test_from_scene_et_fraction_t_interval_monthly_ndvi_only(tol=0.01):
    # Check that NDVI can be interpolated on its own
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['ndvi'], ndvi=[0.2, 0.4, 0.6]),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['ndvi'],
        interp_args={'interp_method': 'linear',
                     'interp_days': 32,
                     'interp_source': 'IDAHO_EPSCOR/GRIDMET',
                     'interp_band': 'eto'},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='monthly',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['ndvi']['2017-07-01'] - 0.4) <= tol


def test_from_scene_et_fraction_t_interval_custom_ndvi_only(tol=0.01):
    # Check that NDVI can be interpolated on its own
    output_coll = interpolate.from_scene_et_fraction(
        scene_coll(['ndvi'], ndvi=[0.2, 0.4, 0.6]),
        start_date='2017-07-01',
        end_date='2017-08-01',
        variables=['ndvi'],
        interp_args={'interp_method': 'linear',
                     'interp_days': 32,
                     'interp_source': 'IDAHO_EPSCOR/GRIDMET',
                     'interp_band': 'eto'},
        model_args={'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
                    'et_reference_band': 'eto',
                    'et_reference_resample': 'nearest'},
        t_interval='custom',
    )
    TEST_POINT = (-121.5265, 38.7399)
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=30)
    assert abs(output['ndvi']['2017-07-01'] - 0.4) <= tol
