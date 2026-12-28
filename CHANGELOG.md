# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]
### Features
* `DPClim.fetch_data` now polls the API until the ordered file is ready, instead of waiting a fixed delay. New `timeout` parameter (default 300 s). See #21
* A failed order ("production en échec", e.g. the station was inactive over the period) now raises a `MissingDataError` right away instead of being retried.
* Added an "Observations" page to the documentation.
### Bugs
* DPClim checks observation periods before placing an order and includes station or departement identifiers in request errors. See #87.
* `get_stations(..., open_only=False)` no longer adds the neighbouring stations to the cache of the departement at each call.
* `get_stations` now sorts the stations by distance when `lat` or `lon` is 0.
* Removed a debug `print` from `get_station_info`.
* Importing the observation classes no longer checks for `cfgrib`.

## [0.2.8] - October, 2026
### Features
* Make logs more explicit when hitting too many request and wait exactly the required time before retrying the API. See #77

## [0.2.7] - October, 2026
### Features
* Added support for AROME-IFS model. See #73
* Added support for Python 3.14 / remove 3.9, 3.10. See #75
### Bugs
* Changed the subset parameter longitude from "lon" to "long" to fix an error raised when using get_coverage. See #72

## [0.2.6] - February, 2026
### Features
* Added the ability to retrieve observations from a single station at a time.
* Updated tests and documentation to reflect these additions
See #21

## [0.2.5] - January, 2026
### Bugs
Depending on the indicators, the geographic boundary envelope of the indicators may have a height component or other components.
The current code does not take this into account.
See PR #62

## [0.2.4] - December, 2025
### Features
* Added a way to call the get_coverage method of WeatherForecast with floats for lat, lon (instead of tuples only)
  to get forecast at a specific location (nearest grid point).
* Added a check on the lat, lon parameters of get_coverage so that the closest gridpoint is used
* Added min and max available coordinates to get_coverage_description output
* Updated tests and documentation to reflect these changes

## [0.2.3] - November, 2025

### Bugs

* `INDICATORS` and `INSTANT_INDICATORS` attributes of WeatherForecast object where not always in sync with
  the actual capabilities. Changed these attributes to properties that compute these lists dynamically
  from the `capabilities` attribute. Changed their name to lowercase (`indicators`, `instant_indicators`), since they are not constants anymore.
  (`DeprecationWarning` about use of `INDICATORS` and `INSTANT_INDICATORS`)
  See issue #54.

## [0.2.2] - November, 2025

### Features

* Support for Météo-France ensemble model `PE-ARPEGE` and `PE-AROME` (#38)

## [0.2.1] - August, 2025

### Features

* Support for Python3.12 and Python 3.13

## [0.2.0] - January, 2025

### Features

* Support for Météo-France models `AROME PI` and `PIAF` (#27)
* Add an optional temporary directory: `temp_dir` (#28)
