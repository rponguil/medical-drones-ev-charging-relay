# Raw data
This directory holds the inputs the notebooks read. It mixes two kinds of data, treated differently.

## Collected by the authors (versioned in this repository)
The OpenStreetMap extracts under `charging_stations/` and `osm/` are the outputs of our own Overpass queries for the study cities. They are small, they are what the notebooks actually consume, and they are committed here so that a clone reproduces the published numbers exactly rather than whatever OpenStreetMap returns today. OpenStreetMap data is © OpenStreetMap contributors, available under the Open Database License (ODbL).

## Population grids (third-party, versioned extracts)
`population/geostat2021_v3_<city>.csv` are extracts of the Eurostat Census 2021 population grid, version 3 (1 km, EPSG:3035), © European Union, re-used under the Eurostat copyright policy (source acknowledged; modifications: only the cells of a rectangle around each city and five columns are kept). `scripts/fetch_geostat_extracts.py` rebuilds them from the Eurostat archive and checks their SHA-256. `population/<city>_ghs_pop_2020_3ss.tif` are crops of GHS-POP R2023A, epoch 2020, 3 arcsec (Schiavina, Freire, MacManus 2023, European Commission JRC, doi:10.2905/2FF68A52-5B5B-4A22-8F40-C41DA8332CFE), CC BY 4.0; tiles and SHA-256 in `population/population_source.json`.
