"""Build area tables (PLZ, Gemeinde, Kreis, Land) with structural covariates.

Inputs in data/raw/aux/x (see README). Output: data/interim/areas_*.parquet + geometries.
Zensus 2022 100m grid cells are assigned to PLZ and Gemeinde by centroid.
"""
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
X = ROOT / "data/raw/aux/x"
OUT = ROOT / "data/interim"
OUT.mkdir(parents=True, exist_ok=True)
GPKG = X / "vg250-ew_ebenen_1231/DE_VG250.gpkg"

# ---------- admin geometries ----------
def admin(layer):
    g = gpd.read_file(GPKG, layer=layer)
    g = g[g.GF == 4][["AGS", "GEN", "BEZ", "EWZ", "KFL", "geometry"]]
    g = g.dissolve("AGS", aggfunc={"GEN": "first", "BEZ": "first", "EWZ": "sum", "KFL": "sum"}).reset_index()
    return g.to_crs(3035)

gem, krs, lan = admin("vg250_gem"), admin("vg250_krs"), admin("vg250_lan")
plz = gpd.read_file(X / "plz.geojson")[["postcode", "geometry"]].rename(columns={"postcode": "plz"})
plz["geometry"] = plz.geometry.make_valid().buffer(0)
plz = plz.dissolve("plz").reset_index().to_crs(3035)
plz["KFL"] = plz.area / 1e6
print("areas", len(plz), len(gem), len(krs), len(lan))

# ---------- Zensus grid ----------
def read_grid(fname, cols):
    df = pd.read_csv(X / fname, sep=";", decimal=",", na_values=["–", "-"], low_memory=False)
    df.columns = [c if not c.upper().startswith("GITTER_ID") else "gid" for c in df.columns]
    df = df.rename(columns={"x_mp_100m": "x", "y_mp_100m": "y"})
    df = df[["gid", "x", "y"] + cols]
    df[cols] = df[cols].astype("float32")
    df[["x", "y"]] = df[["x", "y"]].astype("int32")
    return df

pop = read_grid("Zensus2022_Bevoelkerungszahl_100m-Gitter.csv", ["Einwohner"])
own = read_grid("Zensus2022_Eigentuemerquote_100m-Gitter.csv", ["Eigentuemerquote"])
typ_cols = ["Insgesamt_Gebaeude", "FreiEFH", "EFH_DHH", "EFH_Reihenhaus", "Freist_ZFH", "ZFH_DHH",
            "ZFH_Reihenhaus", "MFH_3bis6Wohnungen", "MFH_7bis12Wohnungen", "MFH_13undmehrWohnungen", "AndererGebaeudetyp"]
typ = read_grid("Zensus2022_Geb_Gebaeudetyp_Groesse_100m-Gitter.csv", typ_cols)
bj_cols = ["Insgesamt_Gebaeude", "Vor1919", "a1919bis1949", "a1950bis1959", "a1960bis1969", "a1970bis1979",
           "a1980bis1989", "a1990bis1999", "a2000bis2009", "a2010bis2015", "a2016undspaeter"]
bj = read_grid("Zensus2022_Baujahr_JZ_100m-Gitter.csv", bj_cols).rename(columns={"Insgesamt_Gebaeude": "bj_total"})
age = read_grid("Zensus2022_Durchschnittsalter_100m-Gitter.csv", ["Durchschnittsalter"])
et_cols = ["Insgesamt_Energietraeger", "Gas", "Heizoel", "Holz_Holzpellets", "Biomasse_Biogas",
           "Solar_Geothermie_Waermepumpen", "Strom", "Kohle", "Fernwaerme"]
et = read_grid("Zensus2022_Gebaeude_nach_Energietraeger_der_Heizung_100m-Gitter.csv", et_cols)

cells = pd.concat([d[["gid", "x", "y"]] for d in (pop, own, typ, bj, age, et)]).drop_duplicates("gid")
for d in (pop, own, typ, bj, age, et):
    cells = cells.merge(d.drop(columns=["x", "y"]), on="gid", how="left")
del pop, own, typ, bj, age, et
print("cells", len(cells))

# irradiation (DWD 1991-2020 mean annual sum, Gauss-Krueger zone 3) sampled at cell centroids
asc = X / "grids_germany_multi_annual_radiation_global_1991_2020.asc"
lines = asc.read_text(encoding="latin-1").splitlines()
i0 = next(i for i, l in enumerate(lines) if l.startswith("NCOLS"))
hdr = {l.split()[0]: float(l.split()[1]) for l in lines[i0:i0 + 6]}
arr = np.loadtxt(lines[i0 + 6:], dtype="float32")
arr[arr == hdr["NODATA_VALUE"]] = np.nan
pts = gpd.GeoSeries(gpd.points_from_xy(cells.x, cells.y), crs=3035).to_crs(31467)
col = ((pts.x - hdr["XLLCORNER"]) // hdr["CELLSIZE"]).astype(int).to_numpy()
row = (hdr["NROWS"] - 1 - (pts.y - hdr["YLLCORNER"]) // hdr["CELLSIZE"]).astype(int).to_numpy()
ok = (col >= 0) & (col < arr.shape[1]) & (row >= 0) & (row < arr.shape[0])
cells["strahlung"] = np.nan
cells.loc[ok, "strahlung"] = arr[row[ok], col[ok]]

# assign cells to PLZ and Gemeinde (chunked point-in-polygon)
def assign(polys, key):
    res = []
    for s in range(0, len(cells), 600_000):
        c = cells.iloc[s:s + 600_000]
        p = gpd.GeoDataFrame({"gid": c.gid.values}, geometry=gpd.points_from_xy(c.x, c.y), crs=3035)
        j = gpd.sjoin(p, polys[[key, "geometry"]], predicate="within", how="left")
        res.append(j.drop_duplicates("gid")[["gid", key]])
    return pd.concat(res)

cells = cells.merge(assign(plz, "plz"), on="gid").merge(assign(gem.rename(columns={"AGS": "ags"}), "ags"), on="gid")
cells["krs"] = cells.ags.str[:5]
cells["land"] = cells.ags.str[:2]

# ---------- aggregate ----------
efh = ["FreiEFH", "EFH_DHH", "EFH_Reihenhaus", "Freist_ZFH", "ZFH_DHH", "ZFH_Reihenhaus"]
mfh = ["MFH_3bis6Wohnungen", "MFH_7bis12Wohnungen", "MFH_13undmehrWohnungen", "AndererGebaeudetyp"]
cells["efh"] = cells[efh].sum(axis=1, min_count=1)
cells["typ_known"] = cells[efh + mfh].sum(axis=1, min_count=1)
cells["bj_known"] = cells[bj_cols[1:]].sum(axis=1, min_count=1)
cells["bj_pre1949"] = cells[["Vor1919", "a1919bis1949"]].sum(axis=1, min_count=1)
cells["bj_post2000"] = cells[["a2000bis2009", "a2010bis2015", "a2016undspaeter"]].sum(axis=1, min_count=1)
cells["et_known"] = cells[et_cols[1:]].sum(axis=1, min_count=1)
w = cells.Einwohner.fillna(0)
for v in ("Eigentuemerquote", "Durchschnittsalter", "strahlung"):
    ok = cells[v].notna() & (w > 0)
    cells[f"w_{v}"] = np.where(ok, cells[v] * w, np.nan)
    cells[f"wn_{v}"] = np.where(ok, w, np.nan)
cells["gebaeude"] = cells.Insgesamt_Gebaeude
# unweighted radiation fallback for unpopulated areas
cells["strahl_raw"] = cells.strahlung

sum_cols = ["Einwohner", "gebaeude", "efh", "typ_known", "bj_known", "bj_pre1949", "bj_post2000",
            "et_known", "Solar_Geothermie_Waermepumpen", "Gas", "Heizoel", "Fernwaerme",
            "w_Eigentuemerquote", "wn_Eigentuemerquote", "w_Durchschnittsalter", "wn_Durchschnittsalter",
            "w_strahlung", "wn_strahlung"]

def agg(key):
    a = cells.groupby(key)[sum_cols].sum(min_count=1)
    r = pd.DataFrame(index=a.index)
    r["einwohner_z22"] = a.Einwohner
    r["gebaeude_wohn"] = a.gebaeude
    r["anteil_efh"] = a.efh / a.typ_known
    r["anteil_vor1949"] = a.bj_pre1949 / a.bj_known
    r["anteil_ab2000"] = a.bj_post2000 / a.bj_known
    r["anteil_wp_heizung"] = a.Solar_Geothermie_Waermepumpen / a.et_known
    r["anteil_gas"] = a.Gas / a.et_known
    r["anteil_oel"] = a.Heizoel / a.et_known
    r["anteil_fernwaerme"] = a.Fernwaerme / a.et_known
    r["eigentuemerquote"] = a.w_Eigentuemerquote / a.wn_Eigentuemerquote
    r["alter"] = a.w_Durchschnittsalter / a.wn_Durchschnittsalter
    r["strahlung"] = a.w_strahlung / a.wn_strahlung
    return r

aplz, agem, akrs, alan = agg("plz"), agg("ags"), agg("krs"), agg("land")

# ---------- election (BTW 2025 Zweitstimmen, Wahlbezirk -> Gemeinde/Kreis) ----------
wb = pd.read_csv(X / "btw25_wbz_ergebnisse.csv", sep=";", skiprows=4, dtype=str, encoding="utf-8-sig")
wb["ags"] = wb.Land + wb.Regierungsbezirk + wb.Kreis + wb.Gemeinde
zcols = [c for c in wb.columns if c.endswith("- Zweitstimmen")]
num = wb[zcols].apply(pd.to_numeric, errors="coerce").fillna(0)
num.columns = [c.replace(" - Zweitstimmen", "") for c in zcols]
num["Wahlberechtigte"] = pd.to_numeric(wb["Wahlberechtigte (A)"], errors="coerce")
num["Waehlende"] = pd.to_numeric(wb["Wählende (B)"], errors="coerce")
num["ags"], num["krs"] = wb.ags, wb.ags.str[:5]
parties = {"CDU": ["CDU", "CSU"], "SPD": ["SPD"], "GRUENE": ["GRÜNE"], "AFD": ["AfD"], "LINKE": ["Die Linke"],
           "BSW": ["BSW"], "FDP": ["FDP"]}
def votes(key):
    g = num.groupby(key).sum(numeric_only=True)
    valid = g["Gültige"] if "Gültige" in g else None
    r = pd.DataFrame(index=g.index)
    tot = g[[c for c in g.columns if c not in ("Wahlberechtigte", "Waehlende", "Ungültige", "Gültige")]].sum(axis=1)
    for k, cols in parties.items():
        r[f"wahl_{k}"] = g[[c for c in cols if c in g]].sum(axis=1) / tot
    return r
agem = agem.join(votes("ags"))
akrs = akrs.join(votes("krs"))

# ---------- income (VGRdL R2B3, verfügbares Einkommen je Einwohner, EUR) ----------
inc = pd.read_excel(ROOT / "data/raw/aux/vgrdl_r2b3.xlsx", "2.4", header=4)
k = pd.to_numeric(inc["Regional-schlüssel"], errors="coerce")
inc = inc[(k >= 1000) & (k < 17000)]
inc["Regional-schlüssel"] = k[inc.index].astype(int).astype(str).str.zfill(5)
ycol = [c for c in inc.columns if str(c).replace(".0", "").isdigit()][-1]
inc = pd.to_numeric(inc.set_index(inc["Regional-schlüssel"].astype(str))[ycol], errors="coerce")
print("income year", ycol, inc.notna().sum())
akrs["einkommen"] = inc
alan["einkommen"] = np.nan

# ---------- attach to geometries & save ----------
def finish(geo, key, a, name):
    geo = geo.merge(a, left_on=key, right_index=True, how="left")
    geo.to_parquet(OUT / f"geo_{name}.parquet")
    print(name, len(geo), geo.drop(columns="geometry").isna().mean().round(3).to_dict())

finish(plz, "plz", aplz, "plz")
finish(gem, "AGS", agem, "gem")
finish(krs, "AGS", akrs, "krs")
finish(lan, "AGS", alan, "lan")
# PLZ -> dominant Gemeinde / Kreis by population
m = cells.groupby(["plz", "ags"]).Einwohner.sum().reset_index().sort_values("Einwohner").drop_duplicates("plz", keep="last")
m[["plz", "ags"]].to_parquet(OUT / "plz_to_ags.parquet")
