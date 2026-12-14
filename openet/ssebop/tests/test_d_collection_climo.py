import ee
import pytest

import openet.ssebop as model
import openet.ssebop.utils as utils
# TODO: import utils from openet.core
# import openet.core.utils as utils

C02_COLLECTIONS = ['LANDSAT/LC08/C02/T1_L2', 'LANDSAT/LE07/C02/T1_L2']
C02_SCENE_ID_LIST = ['LC08_044033_20170716', 'LE07_044033_20170708']
START_DATE = '2017-07-01'
END_DATE = '2017-08-01'
SCENE_GEOM = (-121.91, 38.99, -121.89, 39.01)
SCENE_POINT = (-121.9, 39)
VARIABLES = {'et', 'et_fraction', 'et_reference'}
TEST_POINT = (-121.5265, 38.7399)


def default_coll_args():
    return {
        'collections': C02_COLLECTIONS,
        'geometry': ee.Geometry.Point(SCENE_POINT),
        'start_date': START_DATE,
        'end_date': END_DATE,
        'variables': list(VARIABLES),
        'cloud_cover_max': 70,
        'et_reference_source': 'IDAHO_EPSCOR/GRIDMET',
        'et_reference_band': 'eto',
        'et_reference_resample': 'nearest',
        'et_reference_date_type': None,
        # 'et_reference_date_type': 'daily',
        'model_args': {
            'tcorr_source': 0.99,
            'cloudmask_args': {'cloud_score_flag': False, 'filter_flag': False},
        },
        'filter_args': {},
    }


def default_coll_obj(**kwargs):
    args = default_coll_args().copy()
    args.update(kwargs)
    return model.Collection(**args)


def test_Collection_interpolate_daily_et_reference_date_type_doy(tol=0.01):
    """Test interpolating a daily collection using a reference ET climatology"""
    output_coll = default_coll_obj(
        collections=['LANDSAT/LC08/C02/T1_L2'],
        geometry=ee.Geometry.Point(TEST_POINT),
        # CGM - Testing the full month returns a memory error
        start_date='2017-07-01',
        end_date='2017-07-05',
        variables=['et', 'et_reference'],
        et_reference_source='projects/usgs-ssebop/pet/gridmet_median_v1',
        et_reference_band='etr',
        et_reference_resample='nearest',
        et_reference_date_type='doy',
    ).interpolate(t_interval='daily')
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=10)
    assert abs(output['et_reference']['2017-07-01'] - 8.75) <= tol
    assert abs(output['et']['2017-07-01'] - 6.04) <= tol


def test_Collection_interpolate_monthly_et_reference_date_type_doy(tol=0.01):
    """Test interpolating a monthly collection using a reference ET climatology"""
    output_coll = default_coll_obj(
        collections=['LANDSAT/LC08/C02/T1_L2'],
        geometry=ee.Geometry.Point(TEST_POINT),
        start_date=START_DATE,
        end_date=END_DATE,
        variables=['et', 'et_reference'],
        et_reference_source='projects/usgs-ssebop/pet/gridmet_median_v1',
        et_reference_band='etr',
        et_reference_resample='nearest',
        et_reference_date_type='doy',
    ).interpolate(t_interval='monthly')
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=10)
    assert abs(output['et_reference'][START_DATE] - 291.56) <= tol
    assert abs(output['et'][START_DATE] - 264.50) <= tol


def test_Collection_interpolate_custom_et_reference_date_type_doy(tol=0.01):
    """Test interpolating a monthly collection using a reference ET climatology"""
    output_coll = default_coll_obj(
        collections=['LANDSAT/LC08/C02/T1_L2'],
        geometry=ee.Geometry.Point(TEST_POINT),
        start_date='2017-07-01',
        end_date='2017-07-05',
        variables=['et', 'et_reference'],
        et_reference_source='projects/usgs-ssebop/pet/gridmet_median_v1',
        et_reference_band='etr',
        et_reference_resample='nearest',
        et_reference_date_type='doy',
    ).interpolate(t_interval='custom')
    output = utils.point_coll_value(output_coll, TEST_POINT, scale=10)
    assert abs(output['et_reference'][START_DATE] - 35.92) <= tol
    assert abs(output['et'][START_DATE] - 25.84) <= tol
