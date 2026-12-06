# Who gets the sun?

Where Germany's 6.6 million solar installations are, when they were built, what they look like and why some regions are far ahead of others.

The project joins every PV unit in the federal **Marktstammdatenregister** with census, election, income, weather, vehicle and EEG payment data at postcode (PLZ), municipality (Gemeinde) and district (Kreis) level. It renders the results as a single static page with about 54 charts and maps. The site itself is in German.

**Live site:** https://felixlttks.github.io/who-gets-the-sun/ (German)

## Some findings

- 6.57 million active units with 134 GW. Half of all Germans live in postcodes with less than 813 W of rooftop solar per person.
- Every fourth detached or semi-detached house has a PV system.
- Building type explains most of the regional differences. A regression on 7,000+ postcodes reaches R² 0.71, driven mainly by density, irradiation and share of single-family homes.
- Party strongholds, heating fuel, rent and income look strongly related at first sight. Almost all of it disappears once housing type is controlled for. What remains: sunshine, families with children and CDU/CSU voters.
- The East overtook the West in rooftop and balcony solar per person in 2019.
- Some places do not fit their profile at all: municipalities with 3.5–3.9× the rooftop solar their 29 structural features predict, or a handful of districts that only resemble each other.
- 87 % of new rooftop systems come with a battery. In 2026, grid-scale batteries almost matched home batteries in newly added GWh.

## Repository layout

```
scripts/
  00_download.sh       download and unpack all raw inputs into data/raw/
  01_parse_mastr.py    stream-parse the MaStR XML export (UTF-16, ~70 files) to parquet
  02_aux.py            areas (PLZ, Gemeinde, Kreis, Land) + Census 2022 100 m grid, DWD irradiation, election, income
  02b_aux_extra.py     more covariates: religion, rent, household size, GISD, e-cars (KBA), wind, storage
  04_geo.py            simplified SVG map paths -> site/geo_*.js
  03_analysis.py       all analyses and chart specs -> site/data.js
  03b_extra.py         population / income / supply section (executed by 03_analysis.py)
  03c_more.py          "surprising correlations" section (executed by 03_analysis.py)
  03d_facts.py         outlier section with fact cards (executed by 03_analysis.py)
  03e_money.py         "who earns from the sun" section: EEG payments and operators (executed by 03_analysis.py)
  05_outliers.py       outlier search: cross-validated residuals, Local Outlier Factor, isolated clusters, one-year spikes
  06_eeg.py            EEG payments 2025 per solar plant joined to MaStR units and operators
site/
  index.html           page shell and styles (light and dark)
  viz.js               small D3 chart kit (time series, bars, rankings, scatter, choropleth, heatmap, small multiples)
  data.js, geo_*.js    generated data, committed so the site works without running the pipeline
```

## Rebuild

Requires Python 3.13, about 10 GB of disk space and 8 GB of RAM. The scripts are written to be memory-lean.

```bash
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
bash scripts/00_download.sh                       # ~3 GB download; pass a newer MaStR export URL as argument
.venv/bin/python scripts/01_parse_mastr.py data/raw/mastr/mastr.zip data/interim/mastr 5   # ~4 min
.venv/bin/python scripts/02_aux.py
.venv/bin/python scripts/02b_aux_extra.py
.venv/bin/python scripts/04_geo.py
.venv/bin/python scripts/06_eeg.py                 # ~15 min, 1.5 GB of payment CSVs; caches stage 1
.venv/bin/python -W ignore scripts/03_analysis.py   # first run also writes the unit cache
.venv/bin/python -W ignore scripts/05_outliers.py   # needs that cache
.venv/bin/python -W ignore scripts/03_analysis.py   # again, now including the outlier section
```

After switching to a newer MaStR export, delete `data/interim/solar_compact.parquet`, because it caches the parsed units.

To view locally, open `site/index.html` in a browser. D3 is loaded from jsDelivr.

## Deploy

`.github/workflows/pages.yml` publishes `site/` on every push to `main` that touches it. To enable it, set *Settings → Pages → Source* to **GitHub Actions**. Pages on private repositories requires a paid GitHub plan; on the free plan, make the repository public first.

## Data sources and licenses

| Data | Source | License |
|---|---|---|
| PV, battery and wind units | Marktstammdatenregister, Bundesnetzagentur | dl-de/by-2-0 |
| Census 2022, 100 m grid | Statistische Ämter des Bundes und der Länder | dl-de/by-2-0 |
| Administrative areas and population | VG250-EW © GeoBasis-DE / BKG | dl-de/by-2-0 |
| Postcode areas | © OpenStreetMap contributors via [yetzt/postleitzahlen](https://github.com/yetzt/postleitzahlen) | ODbL |
| Global radiation 1991–2020 | DWD Climate Data Center | CC BY 4.0 |
| Federal election 2025 by polling district | Die Bundeswahlleiterin | dl-de/by-2-0 |
| Disposable income by district | VGR der Länder | dl-de/by-2-0 |
| Socioeconomic deprivation (GISD) | Robert Koch-Institut | CC BY 4.0 |
| Registered cars by district | Kraftfahrt-Bundesamt (FZ1) | free use with attribution |
| EEG payments 2025 per plant | Transmission system operators via netztransparenz.de (§ 51 EnFG publication) | published under statutory transparency duty, attribution |

## Caveats

- The register only contains units that were reported. Locations of small units are public only at postcode or municipality level.
- Income and e-car figures exist only at district level.
- All relationships shown are correlations, not causal effects.

Code: MIT (see `LICENSE`).
