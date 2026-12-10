import copy
from datetime import datetime, timedelta
from importlib import metadata

from dateutil.relativedelta import relativedelta
import ee
import openet.core.interpolate
# TODO: import utils from openet.core
# import openet.core.utils as utils

from . import utils
from .image import Image


def lazy_property(fn):
    """Decorator that makes a property lazy-evaluated

    https://stevenloria.com/lazy-properties/
    """
    attr_name = '_lazy_' + fn.__name__

    @property
    def _lazy_property(self):
        if not hasattr(self, attr_name):
            setattr(self, attr_name, fn(self))
        return getattr(self, attr_name)
    return _lazy_property


class Collection:
    """"""

    def __init__(
            self,
            collections,
            start_date,
            end_date,
            geometry,
            variables=None,
            cloud_cover_max=70,
            et_reference_source=None,
            et_reference_band=None,
            et_reference_factor=None,
            et_reference_resample=None,
            et_reference_date_type=None,
            filter_args=None,
            model_args=None,
    ):
        """Earth Engine based SSEBop image collection object

        Parameters
        ----------
        collections : list, str
            GEE satellite image collection IDs.
        start_date : str
            ISO format inclusive start date (i.e. YYYY-MM-DD).
        end_date : str
            ISO format exclusive end date (i.e. YYYY-MM-DD).
            This date needs to be exclusive since it will be passed directly
            to the .filterDate() calls.
        geometry : ee.Geometry
            The geometry object will be used to filter the input collections
            using the ee.ImageCollection.filterBounds() method.
        variables : list, optional
            Output variables can also be specified in the method calls.
        cloud_cover_max : float, str
            Maximum cloud cover percentage using CLOUD_COVER_LAND property
            (the default is 70%).
        et_reference_source : str, float, optional
            Reference ET source (the default is None).  Source must
            be set here or in model args to interpolate ET, ETf, or ETr.
        et_reference_band : str, optional
            Reference ET band name (the default is None).  Band must
            be set here or in model args to interpolate ET, ETf, or ETr.
        et_reference_factor : float, None, optional
            Reference ET scaling factor.  The default is None which is
            equivalent to 1.0 (or no scaling).
        et_reference_resample : {'nearest', 'bilinear', 'bicubic', None}, optional
            Reference ET resampling.  The default is None which is equivalent
            to nearest neighbor resampling.
        filter_args : dict
            Image collection filter keyword arguments (the default is None).
            Organize filter arguments as a nested dictionary with the primary
            key being the collection ID.
        model_args : dict
            Model Image initialization keyword arguments (the default is None).
            Dictionary will be passed through to model Image init.

        """
        self.collections = collections
        self.variables = variables
        self.start_date = start_date
        self.end_date = end_date
        self.geometry = geometry
        self.cloud_cover_max = cloud_cover_max

        # CGM - Should we check that model_args and filter_args are dict?
        if model_args is not None:
            self.model_args = model_args
        else:
            self.model_args = {}

        if filter_args is not None:
            self.filter_args = filter_args
        else:
            self.filter_args = {}

        # Reference ET parameters
        self.et_reference_source = et_reference_source
        self.et_reference_band = et_reference_band
        self.et_reference_factor = et_reference_factor
        self.et_reference_resample = et_reference_resample
        self.et_reference_date_type = et_reference_date_type

        # Check reference ET parameters
        if et_reference_factor and not utils.is_number(et_reference_factor):
            raise ValueError('et_reference_factor must be a number')
        if et_reference_factor and (self.et_reference_factor < 0):
            raise ValueError('et_reference_factor must be greater than zero')
        et_reference_resample_methods = ['nearest', 'bilinear', 'bicubic']
        if (et_reference_resample and
                (et_reference_resample.lower() not in et_reference_resample_methods)):
            raise ValueError('unsupported et_reference_resample method')
        et_reference_date_type_methods = ['doy', 'daily']
        if (et_reference_date_type and
                et_reference_date_type.lower() not in et_reference_date_type_methods):
            raise ValueError('unsupported et_reference_date_type method')

        # Set/update the reference ET parameters in model_args if they were set in init()
        if self.et_reference_source:
            self.model_args['et_reference_source'] = self.et_reference_source
        if self.et_reference_band:
            self.model_args['et_reference_band'] = self.et_reference_band
        if self.et_reference_factor:
            self.model_args['et_reference_factor'] = self.et_reference_factor
        if self.et_reference_resample:
            self.model_args['et_reference_resample'] = self.et_reference_resample
        if self.et_reference_date_type:
            self.model_args['et_reference_date_type'] = self.et_reference_date_type

        # Model specific variables that can be interpolated to a daily timestep
        # CGM - Should this be specified in the interpolation method instead?
        self._interp_vars = ['ndvi', 'et_fraction']

        self.landsat_c02_l2_collections = [
            'LANDSAT/LT04/C02/T1_L2',
            'LANDSAT/LT05/C02/T1_L2',
            'LANDSAT/LE07/C02/T1_L2',
            'LANDSAT/LC08/C02/T1_L2',
            'LANDSAT/LC09/C02/T1_L2',
        ]

        # If collections is a string, place in a list
        if isinstance(self.collections, str):
            self.collections = [self.collections]

        # Check that collection IDs are supported
        for coll_id in self.collections:
            if coll_id not in self.landsat_c02_l2_collections:
                raise ValueError(f'unsupported collection: {coll_id}')

        # Check start/end date
        if not utils.valid_date(self.start_date):
            raise ValueError('start_date is not a valid')
        elif not utils.valid_date(self.end_date):
            raise ValueError('end_date is not valid')
        elif not self.start_date < self.end_date:
            raise ValueError('end_date must be after start_date')

        # Check cloud_cover_max
        try:
            self.cloud_cover_max = float(self.cloud_cover_max)
        except Exception as e:
            raise TypeError('cloud_cover_max must be a number') from e
        if (self.cloud_cover_max < 0) or (self.cloud_cover_max > 100):
            raise ValueError('cloud_cover_max must be in the range 0 to 100')

        # Filter collection list based on start/end dates
        if self.end_date <= '1982-01-01':
            self.collections = [c for c in self.collections if 'LT04' not in c]
        if self.start_date >= '1994-01-01':
            self.collections = [c for c in self.collections if 'LT04' not in c]
        if self.end_date <= '1984-01-01':
            self.collections = [c for c in self.collections if 'LT05' not in c]
        if self.start_date >= '2012-01-01':
            self.collections = [c for c in self.collections if 'LT05' not in c]
        if self.end_date <= '1999-01-01':
            self.collections = [c for c in self.collections if 'LE07' not in c]
        if self.start_date >= '2022-01-01':
            self.collections = [c for c in self.collections if 'LE07' not in c]
        if self.end_date <= '2013-01-01':
            self.collections = [c for c in self.collections if 'LC08' not in c]
        if self.end_date <= '2022-01-01':
            self.collections = [c for c in self.collections if 'LC09' not in c]

    def _build(self, variables=None, start_date=None, end_date=None):
        """Build a merged model variable image collection

        Parameters
        ----------
        variables : list
            Set a variable list that is different than the class variable list.
        start_date : str, optional
            Set a start_date that is different than the class start_date.
            This is needed when defining the scene collection to have extra
            images for interpolation.
        end_date : str, optional
            Set an exclusive end_date that is different than the class end_date.

        Returns
        -------
        ee.ImageCollection

        Raises
        ------
        ValueError if collection IDs are invalid.
        ValueError if variables is not set here and in class init.

        """
        # Override the class parameters if necessary
        # Distinguish between variables defaulting to None, and variables being
        #   set to an empty list, in which case the merged landsat collection
        #   should be returned.
        if variables is None:
            if self.variables:
                variables = self.variables
            else:
                raise ValueError('variables parameter must be set')
        elif not variables:
            pass

        if not start_date:
            start_date = self.start_date
        if not end_date:
            end_date = self.end_date

        # Build the variable image collection
        variable_coll = ee.ImageCollection([])
        for coll_id in self.collections:
            if coll_id in self.landsat_c02_l2_collections:
                input_coll = (
                    ee.ImageCollection(coll_id)
                    .filterDate(start_date, end_date)
                    .filterBounds(self.geometry)
                    .filterMetadata('CLOUD_COVER_LAND', 'less_than', self.cloud_cover_max)
                    .filterMetadata('CLOUD_COVER_LAND', 'greater_than', -0.5)
                    .filterMetadata('PROCESSING_LEVEL', 'equals', 'L2SP')
                )

                if ((self.filter_args is None) or
                        (not isinstance(self.filter_args, dict)) or
                        (coll_id not in self.filter_args.keys())):
                    pass
                elif isinstance(self.filter_args[coll_id], ee.ComputedObject):
                    input_coll = input_coll.filter(self.filter_args[coll_id])
                else:
                    raise ValueError('Unsupported filter_arg parameter')

                # Time filters are to remove bad (L5) and pre-op (L8) images
                if 'LT05' in coll_id:
                    input_coll = input_coll.filter(
                        ee.Filter.lt('system:time_start', ee.Date('2011-12-31').millis())
                    )
                elif 'LE07' in coll_id:
                    input_coll = input_coll.filter(
                        ee.Filter.lt('system:time_start', ee.Date('2022-01-01').millis())
                    )
                elif 'LC08' in coll_id:
                    input_coll = input_coll.filter(
                        ee.Filter.gt('system:time_start', ee.Date('2013-04-01').millis())
                    )
                elif 'LC09' in coll_id:
                    input_coll = input_coll.filter(
                        ee.Filter.gt('system:time_start', ee.Date('2022-01-01').millis())
                    )

                def compute_vars(image):
                    model_obj = Image.from_landsat_c2_sr(ee.Image(image), **self.model_args)
                    return model_obj.calculate(variables)

                # Skip going into image class if variables is not set so raw
                #   landsat collection can be returned for getting image_id_list
                if variables:
                    input_coll = ee.ImageCollection(input_coll.map(compute_vars))

                variable_coll = variable_coll.merge(input_coll)

            else:
                raise ValueError(f'unsupported collection: {coll_id}')

        return variable_coll

    def overpass(self, variables=None):
        """Return a collection of computed values for the overpass images

        Parameters
        ----------
        variables : list, optional
            List of variables that will be returned in the Image Collection.
            If variables is not set here it must be specified in the class
            instantiation call.

        Returns
        -------
        ee.ImageCollection

        Raises
        ------
        ValueError

        """
        # Does it make sense to use the class variable list if not set?
        if not variables:
            if self.variables:
                variables = self.variables
            else:
                raise ValueError('variables parameter must be set')

        return self._build(variables=variables)

    def interpolate(
            self,
            variables=None,
            t_interval='custom',
            interp_method='linear',
            interp_days=32,
            use_joins=True,
            mask_partial_aggregations=True,
            **kwargs,
    ):
        """

        Parameters
        ----------
        variables : list, optional
            List of variables that will be returned in the Image Collection.
            If variables is not set here it must be specified in the class
            instantiation call.
        t_interval : {'daily', 'monthly', 'custom'}, optional
            Time interval over which to interpolate and aggregate values
            The default 'custom' interval will aggregate all days within the
            start/end dates and return an image collection with a single image.
        interp_method : {'linear}, optional
            Interpolation method (the default is 'linear').
        interp_days : int, str, optional
            Number of extra days before the start date and after the end date
            to include in the interpolation calculation. (the default is 32).
        use_joins : bool, optional
            If True, use joins to link the target and source collections.
            If False, the source collection will be filtered for each target image.
            This parameter is passed through to interpolate.daily().
        mask_partial_aggregations : bool, optional
            If True, pixels with an aggregation count less than the number of
            days in the aggregation time period will be masked.  The default is True.
        kwargs : dict, optional

        Returns
        -------
        ee.ImageCollection

        Raises
        ------
        ValueError for unsupported input parameters
        ValueError for negative interp_days values
        TypeError for non-integer interp_days

        Notes
        -----
        Not all variables can be interpolated to new time steps.
        Reference ET is simply summed, whereas ET fraction is computed from
            the interpolated/aggregated values.

        """
        # Check that the input parameters are valid
        if t_interval.lower() not in ['daily', 'monthly', 'custom']:
            raise ValueError(f'unsupported t_interval: {t_interval}')
        elif interp_method.lower() not in ['linear']:
            raise ValueError(f'unsupported interp_method: {interp_method}')

        try:
            interp_days = int(interp_days)
        except (TypeError, ValueError) as e:
            raise TypeError('interp_days must be an integer') from e
        if interp_days <= 0:
            raise ValueError('interp_days must be a positive integer')

        # Does it make sense to use the class variable list if not set?
        if not variables:
            if self.variables:
                variables = self.variables
            else:
                raise ValueError('variables parameter must be set')

        # Adjust start/end dates based on t_interval
        # Increase the date range to fully include the time interval
        start_dt = datetime.strptime(self.start_date, '%Y-%m-%d')
        end_dt = datetime.strptime(self.end_date, '%Y-%m-%d')
        if t_interval.lower() == 'monthly':
            start_dt = datetime(start_dt.year, start_dt.month, 1)
            end_dt -= relativedelta(days=+1)
            end_dt = datetime(end_dt.year, end_dt.month, 1)
            end_dt += relativedelta(months=+1)
        start_date = start_dt.strftime('%Y-%m-%d')
        end_date = end_dt.strftime('%Y-%m-%d')

        # The start/end date for the interpolation include more days
        # (+/- interp_days) than are included in the reference ET collection
        interp_start_dt = start_dt - timedelta(days=interp_days)
        interp_end_dt = end_dt + timedelta(days=interp_days)
        interp_start_date = interp_start_dt.date().isoformat()
        interp_end_date = interp_end_dt.date().isoformat()

        # Update model_args if et_reference parameters were passed to interpolate
        # Intentionally using model_args (instead of self.et_reference_source, etc.) in
        #   this function since model_args is passed to Image class in _build()
        # if ('et' in variables) or ('et_reference' in variables):
        if (('et_reference_source' in kwargs.keys()) and
                (kwargs['et_reference_source'] is not None)):
            self.model_args['et_reference_source'] = kwargs['et_reference_source']
        if (('et_reference_band' in kwargs.keys()) and
                (kwargs['et_reference_band'] is not None)):
            self.model_args['et_reference_band'] = kwargs['et_reference_band']
        if (('et_reference_factor' in kwargs.keys()) and
                (kwargs['et_reference_factor'] is not None)):
            self.model_args['et_reference_factor'] = kwargs['et_reference_factor']
        if (('et_reference_resample' in kwargs.keys()) and
                (kwargs['et_reference_resample'] is not None)):
            self.model_args['et_reference_resample'] = kwargs['et_reference_resample'].lower()

        # Check that all et_reference parameters were set
        for et_reference_param in ['et_reference_source', 'et_reference_band']:
            if et_reference_param not in self.model_args.keys():
                raise ValueError(f'{et_reference_param} was not set')
            elif not self.model_args[et_reference_param]:
                raise ValueError(f'{et_reference_param} was not set')

        interp_properties = {
            'cloud_cover_max': self.cloud_cover_max,
            'collections': ', '.join(self.collections),
            'interp_days': interp_days,
            'interp_method': interp_method,
            # 'interp_resample': interp_resample,
            'model_name': metadata.metadata('openet-ssebop')['Name'],
            'model_version': metadata.metadata('openet-ssebop')['Version'],
        }
        interp_properties.update(self.model_args)

        if isinstance(self.model_args['et_reference_source'], str):
            # Assume a string source is a single image collection ID
            #   not a list of collection IDs or ee.ImageCollection
            if (('et_reference_date_type' not in self.model_args.keys()) or
                    (self.model_args['et_reference_date_type'] is None) or
                    (self.model_args['et_reference_date_type'].lower() == 'daily')):
                daily_et_ref_coll = (
                    ee.ImageCollection(self.model_args['et_reference_source'])
                    .filterDate(start_date, end_date)
                    .select([self.model_args['et_reference_band']], ['et_reference'])
                )
            elif self.model_args['et_reference_date_type'].lower() == 'doy':
                # Assume the image collection is a climatology with a "DOY" property
                def doy_image(input_img):
                    """Return the doy-based reference et with daily time properties from GRIDMET"""
                    image_date = ee.Algorithms.Date(input_img.get('system:time_start'))
                    image_doy = ee.Number(image_date.getRelative('day', 'year')).add(1).int()
                    doy_coll = (
                        ee.ImageCollection(self.model_args['et_reference_source'])
                        .filterMetadata('DOY', 'equals', image_doy)
                        .select([self.model_args['et_reference_band']], ['et_reference'])
                    )
                    # CGM - Was there a reason to use rangeContains if limiting to one DOY?
                    #     .filter(ee.Filter.rangeContains('DOY', image_doy, image_doy))\
                    return ee.Image(doy_coll.first())\
                        .set({'system:index': input_img.get('system:index'),
                              'system:time_start': input_img.get('system:time_start')})
                # Note, the collection and band that are used are not important
                #   as long as they are daily and available for the time period
                daily_et_ref_coll = (
                    ee.ImageCollection('IDAHO_EPSCOR/GRIDMET')
                    .filterDate(start_date, end_date).select(['eto'])
                    .map(doy_image)
                )
        # elif isinstance(self.model_args['et_reference_source'], computedobject.ComputedObject):
        #     # Interpret computed objects as image collections
        #     daily_et_ref_coll = (
        #         self.model_args['et_reference_source']
        #         .filterDate(self.start_date, self.end_date)
        #         .select([self.model_args['et_reference_band']])
        #     )
        else:
            raise ValueError(f'unsupported et_reference_source: '
                             f'{self.model_args["et_reference_source"]}')

        # Scale reference ET images (if necessary)
        # Support for applying an adjustment factor to the reference ET
        #   may be removed at some point
        if (('et_reference_factor' in self.model_args.keys()) and
                self.model_args['et_reference_factor'] and
                (self.model_args['et_reference_factor'] != 1) and
                (self.model_args['et_reference_factor'] > 0)):
            def et_reference_adjust(input_img):
                return (
                    input_img.multiply(self.model_args['et_reference_factor'])
                    .copyProperties(input_img)
                    .set({'system:time_start': input_img.get('system:time_start')})
                )
            daily_et_ref_coll = daily_et_ref_coll.map(et_reference_adjust)

        # Initialize variable list to only variables that can be interpolated
        # ET fraction must be interpolated to return
        interp_vars = []
        if any(v in variables for v in ('et', 'et_fraction', 'et_reference', 'daily_count')):
            interp_vars.append('et_fraction')
        if 'ndvi' in variables:
            interp_vars.append('ndvi')

        # Build initial scene image collection
        scene_coll = self._build(
            variables=interp_vars + ['time', 'mask'],
            start_date=interp_start_date,
            end_date=interp_end_date,
        )

        # For count, compute the composite/mosaic image for the mask band only
        if ('scene_count' in variables) or ('count' in variables):
            aggregate_coll = openet.core.interpolate.aggregate_to_daily(
                image_coll=scene_coll.select(['mask']), start_date=start_date, end_date=end_date,
            )

            # The following is needed because the aggregate collection can be
            #   empty if there are no scenes in the target date range but there
            #   are scenes in the interpolation date range.
            # Without this the count image will not be built but the other
            #   bands will be which causes a non-homogenous image collection.
            aggregate_coll = aggregate_coll.merge(
                ee.Image.constant(0).rename(['mask'])
                .set({'system:time_start': ee.Date(start_date).millis()})
            )

        # Interpolate to a daily time step
        # NOTE: the daily function is not computing ET (ETf x ETr)
        #   but is returning the target (ETr) band
        daily_coll = openet.core.interpolate.daily(
            target_coll=daily_et_ref_coll,
            source_coll=scene_coll.select(interp_vars + ['time']),
            interp_method=interp_method,
            interp_days=interp_days,
            use_joins=use_joins,
            compute_product=False,
            # resample_method=et_reference_resample,
        )

        # Compute ET from ET fraction and reference ET (if necessary)
        # CGM - The conditional is needed if only interpolating NDVI
        if ('et' in variables) or ('et_fraction' in variables):
            def compute_et(img):
                """This function assumes et_reference and et_fraction are present"""
                # Apply any resampling to the reference ET image before computing ET
                et_ref_img = img.select(['et_reference'])
                if (self.model_args['et_reference_resample'] and
                        (self.model_args['et_reference_resample'] in ['bilinear', 'bicubic'])):
                    et_ref_img = et_ref_img.resample(self.model_args['et_reference_resample'])

                et_img = img.select(['et_fraction']).multiply(et_ref_img)

                return img.addBands(et_img.double().rename('et'))

            daily_coll = daily_coll.map(compute_et)

        # This function is being declared here to avoid passing in all the common parameters
        #   such as: daily_coll, daily_et_ref_coll, variables, etc.
        # Long term it should probably be declared outside of this function
        #   so it can be called directly and tested separately, or read from openet-core
        def aggregate_image(agg_start_date, agg_end_date, date_format):
            """Aggregate the daily images within the target date range

            Parameters
            ----------
            agg_start_date: ee.Date, str
                Start date (inclusive).
            agg_end_date : ee.Date, str
                End date (exclusive).
            date_format : str
                Date format for system:index (uses EE JODA format).

            Returns
            -------
            ee.Image

            """
            et_img = None
            eto_img = None

            if ('et' in variables) or ('et_fraction' in variables):
                et_img = daily_coll.filterDate(agg_start_date, agg_end_date).select(['et']).sum()

            if ('et_reference' in variables) or ('et_fraction' in variables):
                # Get the reference ET image from the reference ET collection,
                #   not the interpolated collection
                eto_img = daily_et_ref_coll.filterDate(agg_start_date, agg_end_date).sum()

                if (self.model_args['et_reference_resample'] and
                        (self.model_args['et_reference_resample'] in ['bilinear', 'bicubic'])):
                    eto_img = (
                        eto_img.setDefaultProjection(daily_et_ref_coll.first().projection())
                        .resample(self.model_args['et_reference_resample'])
                    )

            # Count the number of interpolated/aggregated values
            # Mask pixels that do not have a full aggregation count for the start/end
            # Default to using "et" band so that count is a function of ET and reference ET
            #   but fall back on reference ET collection or NDVI band if needed
            if ('et' in variables) or ('et_fraction' in variables) or ('daily_count' in variables):
                aggregation_count_img = (
                    daily_coll.filterDate(agg_start_date, agg_end_date)
                    .select(['et']).reduce(ee.Reducer.count())
                )
            elif 'et_reference' in variables:
                aggregation_count_img = (
                    daily_et_ref_coll.filterDate(agg_start_date, agg_end_date)
                    .reduce(ee.Reducer.count())
                )
            elif 'ndvi' in variables:
                aggregation_count_img = (
                    daily_coll.filterDate(agg_start_date, agg_end_date)
                    .select(['ndvi']).reduce(ee.Reducer.count())
                )
            else:
                raise ValueError('no supported aggregation band for computing daily count')

            image_list = []
            if 'et' in variables:
                image_list.append(et_img.float())
            if 'et_reference' in variables:
                image_list.append(eto_img.float())
            if 'et_fraction' in variables:
                # Average et fraction over the aggregation period
                image_list.append(et_img.divide(eto_img).rename(['et_fraction']).float())
            if 'ndvi' in variables:
                # Average NDVI over the aggregation period
                ndvi_img = (
                    daily_coll.filterDate(agg_start_date, agg_end_date)
                    .select(['ndvi']).mean().float()
                )
                image_list.append(ndvi_img)
            if ('scene_count' in variables) or ('count' in variables):
                scene_count_img = (
                    aggregate_coll.filterDate(agg_start_date, agg_end_date)
                    .select(['mask']).reduce(ee.Reducer.sum()).rename('count').uint8()
                )
                image_list.append(scene_count_img)
            if 'daily_count' in variables:
                image_list.append(aggregation_count_img.rename('daily_count').uint8())

            output_img = ee.Image(image_list)

            if mask_partial_aggregations:
                aggregation_days = ee.Date(agg_end_date).difference(ee.Date(agg_start_date), 'day')
                aggregation_count_mask = aggregation_count_img.gte(aggregation_days.subtract(1))
                # aggregation_count_mask = aggregation_count_img.gte(aggregation_days)
                output_img = output_img.updateMask(aggregation_count_mask)

            return (
                output_img
                .set({
                    'system:index': ee.Date(agg_start_date).format(date_format),
                    'system:time_start': ee.Date(agg_start_date).millis(),
                })
                .set(interp_properties)
            )

        # Combine input, interpolated, and derived values
        if t_interval.lower() == 'custom':
            # Return an ImageCollection to be consistent with the other t_interval options
            return ee.ImageCollection(aggregate_image(
                agg_start_date=start_date,
                agg_end_date=end_date,
                date_format='YYYYMMdd',
            ))
        elif t_interval.lower() == 'daily':
            def aggregate_daily(daily_img):
                # TODO: Double check that this time_start is a 0 UTC time
                # It should be since it is coming from the interpolate source
                #   collection, but what if source is GRIDMET (+6 UTC)?
                agg_start_date = ee.Date(daily_img.get('system:time_start'))
                # This calls .sum() on collections with only one image
                return aggregate_image(
                    agg_start_date=agg_start_date,
                    agg_end_date=ee.Date(agg_start_date).advance(1, 'day'),
                    date_format='YYYYMMdd',
                )
            return ee.ImageCollection(daily_coll.map(aggregate_daily))
        elif t_interval.lower() == 'monthly':
            def month_gen(iter_start_dt, iter_end_dt):
                iter_dt = iter_start_dt
                # Conditional is "less than" because end date is exclusive
                while iter_dt < iter_end_dt:
                    yield iter_dt.strftime('%Y-%m-%d')
                    iter_dt += relativedelta(months=+1)
            def aggregate_monthly(agg_start_date):
                return aggregate_image(
                    agg_start_date=agg_start_date,
                    agg_end_date=ee.Date(agg_start_date).advance(1, 'month'),
                    date_format='YYYYMM',
                )
            return ee.ImageCollection(
                ee.List(list(month_gen(start_dt, end_dt))).map(aggregate_monthly)
            )
        else:
            raise ValueError(f'unsupported t_interval: {t_interval}')

    def get_image_ids(self):
        """Return image IDs of the input images

        Note, this does not return the extra images used for interpolation

        Returns
        -------
        list

        """
        # CGM - Setting variables to None bypasses the Image class, so image_id
        #   is not set and merge indices must be removed from the system:index
        return list(utils.getinfo(self._build(variables=[]).aggregate_array('system:id')))
