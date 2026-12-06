"""Extra covariates: more Zensus grids (religion, rent, foreigners, household size, living space, age 67+),
GISD deprivation index, KBA electric cars, MaStR wind + storage. -> data/interim/extra_{plz,gem,krs}.parquet"""
import glob
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd

ROOT = Path(__file__).resolve().parents[1]
X, A, I = ROOT / "data/raw/aux/x", ROOT / "data/raw/aux", ROOT / "data/interim"

def grid(fname, cols):
    df = pd.read_csv(X / fname, sep=";", decimal=",", na_values=["–", "-"], low_memory=False)
    df.columns = ["gid" if c.upper().startswith("GITTER_ID") else c for c in df.columns]
    df = df.rename(columns={"x_mp_100m": "x", "y_mp_100m": "y"})[["gid", "x", "y"] + cols]
    df[cols] = df[cols].astype("float32")
    return df

rel = grid("Zensus2022_Religion_100m-Gitter.csv", ["Insgesamt_Bevoelkerung", "Roemisch_katholisch", "Evangelisch"])
alt = grid("Zensus2022_Alter_INFR_100m-Gitter.csv", ["Insgesamt_Bevoelkerung", "a67bis74", "a75undaelter", "Unter3", "a3bis5", "a6bis9", "a10bis15", "a16bis18"]).rename(columns={"Insgesamt_Bevoelkerung": "pop_alt"})
pop = grid("Zensus2022_Bevoelkerungszahl_100m-Gitter.csv", ["Einwohner"])
miete = grid("Zensus2022_Durchschn_Nettokaltmiete_100m-Gitter.csv", ["durchschnMieteQM"])
ausl = grid("Zensus2022_Anteil_Auslaender_100m-Gitter.csv", ["AnteilAuslaender"])
hh = grid("Zensus2022_Durchschn_Haushaltsgroesse_100m-Gitter.csv", ["DurchschnHHGroesse"])
wfl = grid("Zensus2022_Durchschn_Flaeche_je_Bewohner_100m-Gitter.csv", ["durchschnFlaechejeBew"])

cells = pop.drop(columns=["x", "y"])
for d in (rel, alt, miete, ausl, hh, wfl):
    cells = cells.merge(d.drop(columns=["x", "y"]), on="gid", how="outer")
xy = pd.concat([d[["gid", "x", "y"]] for d in (pop, rel, alt, miete, ausl, hh, wfl)]).drop_duplicates("gid").set_index("gid")
cells["x"] = cells.gid.map(xy.x); cells["y"] = cells.gid.map(xy.y)
del rel, alt, miete, ausl, hh, wfl
print("cells", len(cells))

plz = gpd.read_parquet(I / "geo_plz.parquet")[["plz", "geometry"]]
gem = gpd.read_parquet(I / "geo_gem.parquet")[["AGS", "geometry"]].rename(columns={"AGS": "ags"})
def assign(polys, key):
    out = []
    for s in range(0, len(cells), 600_000):
        c = cells.iloc[s:s + 600_000]
        p = gpd.GeoDataFrame({"gid": c.gid.values}, geometry=gpd.points_from_xy(c.x, c.y), crs=3035)
        out.append(gpd.sjoin(p, polys, predicate="within", how="left").drop_duplicates("gid")[["gid", key]])
    return pd.concat(out)
cells = cells.merge(assign(plz, "plz"), on="gid").merge(assign(gem, "ags"), on="gid")
cells["krs"] = cells.ags.str[:5]

w = cells.Einwohner.fillna(0)
for v in ["durchschnMieteQM", "AnteilAuslaender", "DurchschnHHGroesse", "durchschnFlaechejeBew"]:
    ok = cells[v].notna() & (w > 0)
    cells["w_" + v] = np.where(ok, cells[v] * w, np.nan); cells["n_" + v] = np.where(ok, w, np.nan)
cells["kath"] = cells.Roemisch_katholisch; cells["evang"] = cells.Evangelisch; cells["relpop"] = cells.Insgesamt_Bevoelkerung.where(cells.Roemisch_katholisch.notna() | cells.Evangelisch.notna())
cells["alt67"] = cells[["a67bis74", "a75undaelter"]].sum(axis=1, min_count=1)
cells["kids"] = cells[["Unter3", "a3bis5", "a6bis9", "a10bis15", "a16bis18"]].sum(axis=1, min_count=1)
cells["altpop"] = cells.pop_alt.where(cells.alt67.notna())
cols = [c for c in cells.columns if c.startswith(("w_", "n_"))] + ["kath", "evang", "relpop", "alt67", "kids", "altpop"]

def agg(key):
    a = cells.groupby(key)[cols].sum(min_count=1)
    r = pd.DataFrame(index=a.index)
    r["miete_qm"] = a.w_durchschnMieteQM / a.n_durchschnMieteQM
    r["auslaender"] = a.w_AnteilAuslaender / a.n_AnteilAuslaender / 100
    r["hh_groesse"] = a.w_DurchschnHHGroesse / a.n_DurchschnHHGroesse
    r["wfl_kopf"] = a.w_durchschnFlaechejeBew / a.n_durchschnFlaechejeBew
    r["katholisch"] = a.kath / a.relpop
    r["evangelisch"] = a.evang / a.relpop
    r["ab67"] = a.alt67 / a.altpop
    r["kinder"] = a.kids / a.altpop
    return r
ep, eg, ek = agg("plz"), agg("ags"), agg("krs")

# GISD (RKI), latest year
for sheet, tgt, keyfmt in (("PLZ_5", ep, lambda v: str(int(v)).zfill(5)), ("Gemeinde", eg, lambda v: str(int(v)).zfill(8)), ("Kreis", ek, lambda v: str(int(v)).zfill(5))):
    g = pd.read_excel(A / "gisd_bund.xlsx", sheet)
    g = g[g.year == g.year.max()]
    tgt["gisd"] = pd.Series(g.gisd_score.values, index=g.region_id.map(keyfmt)).groupby(level=0).mean()
    print("GISD", sheet, g.year.max(), tgt.gisd.notna().mean().round(3))

# KBA electric cars by Kreis (1.1.2026)
k = pd.read_excel(A / "fz1_2026.xlsx", "FZ1.2", header=None).iloc[9:]
k = k[k[3].astype(str).str.match(r"^\d{5} ")]
kba = pd.DataFrame({"krs": k[3].str[:5], "pkw": pd.to_numeric(k[4], errors="coerce"), "bev": pd.to_numeric(k[10], errors="coerce"), "phev": pd.to_numeric(k[9], errors="coerce")}).groupby("krs").sum()
ek = ek.join(kba, how="left")
print("KBA kreise", kba.shape, ek.pkw.notna().sum())

# MaStR wind (onshore, in operation) by Kreis
wi = pd.concat(pd.read_parquet(f, columns=["Gemeindeschluessel", "EinheitBetriebsstatus", "Bruttoleistung"]) for f in glob.glob(str(I / "mastr/wind/*.parquet")))
wi = wi[wi.EinheitBetriebsstatus == "35"]
wi["kw"] = pd.to_numeric(wi.Bruttoleistung, errors="coerce")
ek["kw_wind"] = wi.groupby(wi.Gemeindeschluessel.str[:5]).kw.sum()

# storage: capacity per unit with commissioning date and location
sp_e = pd.concat(pd.read_parquet(f, columns=["EinheitMastrNummer", "Gemeindeschluessel", "Postleitzahl", "Inbetriebnahmedatum", "EinheitBetriebsstatus", "Bruttoleistung", "SpeMastrNummer", "Technologie"])
                 for f in glob.glob(str(I / "mastr/speicher/*.parquet")))
sp_a = pd.concat(pd.read_parquet(f, columns=["MaStRNummer", "NutzbareSpeicherkapazitaet"]) for f in glob.glob(str(I / "mastr/anlagen_speicher/*.parquet")))
sp = sp_e.merge(sp_a, left_on="SpeMastrNummer", right_on="MaStRNummer", how="left")
sp["kwh"] = pd.to_numeric(sp.NutzbareSpeicherkapazitaet, errors="coerce")
sp["kw"] = pd.to_numeric(sp.Bruttoleistung, errors="coerce")
sp["ibn"] = pd.to_datetime(sp.Inbetriebnahmedatum, errors="coerce")
sp["aktiv"] = sp.EinheitBetriebsstatus.isin(["35", "37"])
sp[["Gemeindeschluessel", "Postleitzahl", "ibn", "aktiv", "kw", "kwh", "Technologie"]].to_parquet(I / "speicher_compact.parquet")
spa = sp[sp.aktiv]
ek["kwh_speicher"] = spa.groupby(spa.Gemeindeschluessel.str[:5]).kwh.sum()
print("storage units", len(sp), "active GWh", spa.kwh.sum() / 1e6)

ep.to_parquet(I / "extra_plz.parquet"); eg.to_parquet(I / "extra_gem.parquet"); ek.to_parquet(I / "extra_krs.parquet")
print(ep.describe().T[["mean", "min", "max"]])
