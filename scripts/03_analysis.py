"""All analyses -> site/data.js (chart specs with data-driven headlines)."""
import json, glob
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
import statsmodels.formula.api as smf

ROOT = Path(__file__).resolve().parents[1]
I, S = ROOT / "data/interim", ROOT / "site"
STAND = pd.Timestamp("2026-12-06")
SRC_M = "Marktstammdatenregister (Bundesnetzagentur), Stand 06.12.2026"
SRC_Z = "Zensus 2022 (Statistische Ämter des Bundes und der Länder)"
SRC_V = "VG250-EW (© GeoBasis-DE / BKG 2025)"

def mem(tag):
    """Print current and peak memory (Linux), to keep the pipeline inside 8 GB."""
    import resource
    cur = int(open("/proc/self/statm").read().split()[1]) * 4096 / 1e9
    print(f"[mem] {tag}: {cur:.1f} GB now, {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6:.1f} GB peak", flush=True)

def de(x, d=0):
    s = f"{x:,.{d}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")
def pct(x, d=0): return de(100 * x, d).replace("-", "−") + " %"
def rng(lo, hi):
    """Range of two shares as '70–82 %'; a single value if both round to the same."""
    a, b = pct(lo), pct(hi)
    return b if a == b else a.replace(" %", "") + "–" + b
def r(v, d=3):
    if hasattr(v, "__len__") and not isinstance(v, str): return [r(x, d) for x in list(v)]
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) or pd.isna(v) else round(float(v), d)

# ------------------------------------------------------------------ load
kat = pd.read_parquet(I / "katalogwerte.parquet")
LUT = dict(zip(kat.Id, kat.Wert))
cols = ["EinheitMastrNummer", "AnlagenbetreiberMastrNummer", "Bundesland", "Gemeindeschluessel", "Postleitzahl", "Gemeinde",
        "Registrierungsdatum", "Inbetriebnahmedatum", "EinheitBetriebsstatus", "DatumEndgueltigeStilllegung",
        "Bruttoleistung", "ZugeordneteWirkleistungWechselrichter", "Einspeisungsart", "AnzahlModule", "ArtDerSolaranlage",
        "Leistungsbegrenzung", "Hauptausrichtung", "Nebenausrichtung", "HauptausrichtungNeigungswinkel", "Nutzungsbereich",
        "SpeicherAmGleichenOrt", "NameDesSolarparks", "NameStromerzeugungseinheit", "UeberwiegendeNutzungsartDerFlaecheVorErrichtung",
        "Laengengrad", "Breitengrad", "GroesseDerInAnspruchGenommenenFlaecheInHektar"]
CACHE = I / "solar_compact.parquet"
CATS = ["Bundesland", "EinheitBetriebsstatus", "Einspeisungsart", "ArtDerSolaranlage", "Leistungsbegrenzung", "Hauptausrichtung",
        "Nebenausrichtung", "HauptausrichtungNeigungswinkel", "Nutzungsbereich", "UeberwiegendeNutzungsartDerFlaecheVorErrichtung"]
def compact(d):
    for c in CATS:
        d[c] = d[c].map(LUT).astype("category")
    num = lambda c: pd.to_numeric(d[c], errors="coerce").astype("float64")
    d["kw"] = num("Bruttoleistung"); d["wr_kw"] = num("ZugeordneteWirkleistungWechselrichter"); d["module"] = num("AnzahlModule")
    d["ibn"] = pd.to_datetime(d.Inbetriebnahmedatum, errors="coerce")
    d["reg"] = pd.to_datetime(d.Registrierungsdatum, errors="coerce")
    d["speicher"] = d.SpeicherAmGleichenOrt == "1"
    frei = ~d.ArtDerSolaranlage.astype(str).str.contains("Gebäude|Steckerfertige")
    d["name"] = d.NameDesSolarparks.fillna(d.NameStromerzeugungseinheit).where(frei).astype(object)
    d = d.drop(columns=["Bruttoleistung", "ZugeordneteWirkleistungWechselrichter", "AnzahlModule", "Inbetriebnahmedatum", "Registrierungsdatum",
                        "SpeicherAmGleichenOrt", "NameDesSolarparks", "NameStromerzeugungseinheit", "Laengengrad", "Breitengrad", "Gemeinde",
                        "DatumEndgueltigeStilllegung", "GroesseDerInAnspruchGenommenenFlaecheInHektar", "EinheitMastrNummer"])
    for c in ["Gemeindeschluessel", "Postleitzahl", "AnlagenbetreiberMastrNummer", "name"]:
        d[c] = d[c].astype("category")
    return d
if CACHE.exists():
    df = pd.read_parquet(CACHE, use_threads=False)  # multithreaded read segfaulted sporadically here
else:
    parts = [compact(pd.read_parquet(f).reindex(columns=cols)) for f in sorted(glob.glob(str(I / "mastr/solar/*.parquet")))]
    from pandas.api.types import union_categoricals
    catcols = ["Gemeindeschluessel", "Postleitzahl", "AnlagenbetreiberMastrNummer", "name"] + CATS
    merged = {c: union_categoricals([p_[c] for p_ in parts]) for c in catcols}
    for p_ in parts: p_.drop(columns=catcols, inplace=True)
    df = pd.concat(parts, ignore_index=True); del parts
    for c in catcols: df[c] = merged[c]
    del merged
    df.to_parquet(CACHE)
print(df.memory_usage(deep=True).sum() / 1e9, "GB"); mem("loaded")
def catmask(s, f):
    """Evaluate f once per category instead of once per row (6.7 M rows; per-row strings cost gigabytes)."""
    return np.array([bool(f(c)) for c in s.cat.categories] + [False])[s.cat.codes.to_numpy()]
seg = np.where(catmask(df.ArtDerSolaranlage, lambda c: "Steckerfertige" in c), 2,
      np.where(catmask(df.ArtDerSolaranlage, lambda c: "Gebäude" in c), np.where(df.kw <= 30, 0, 1), 3)).astype("int8")
df["seg"] = pd.Categorical.from_codes(seg, ["dach_klein", "dach_gross", "balkon", "frei"])  # from codes: no 6.7 M strings
df["aktiv"] = df.EinheitBetriebsstatus.isin(["In Betrieb", "Vorübergehend stillgelegt"])
df = df[df.kw.notna() & (df.kw > 0)]
print("units", len(df), df.aktiv.sum(), df.seg.value_counts().to_dict())

SEG = {"dach_klein": ("Dach bis 30 kWp", "--s2"), "dach_gross": ("Dach über 30 kWp", "--s6"),
       "balkon": ("Balkonkraftwerke", "--s3"), "frei": ("Freifläche & Sonstige", "--s1")}
# colors resolved client-side from CSS vars: we pass var names, viz uses them directly as CSS color strings
C = {k: f"var({v[1]})" for k, v in SEG.items()}

# ------------------------------------------------------------------ areas
gem = gpd.read_parquet(I / "geo_gem.parquet").drop(columns="geometry")
krs = gpd.read_parquet(I / "geo_krs.parquet").drop(columns="geometry")
lan = gpd.read_parquet(I / "geo_lan.parquet").drop(columns="geometry")
plz = gpd.read_parquet(I / "geo_plz.parquet").drop(columns="geometry")
p2a = pd.read_parquet(I / "plz_to_ags.parquet").set_index("plz").ags
gem_ok = set(gem.AGS)
ags = df.Gemeindeschluessel.astype(object)
bad = ~ags.isin(gem_ok)
ags = ags.where(~bad, df.Postleitzahl.map(p2a).astype(object))
df["ags"] = ags.astype("category")
df["krs"] = df.ags.map(lambda a: a[:5] if isinstance(a, str) else a)  # categorical map: runs once per category
df["land"] = df.krs.map(lambda a: a[:2] if isinstance(a, str) else a)
print("ags unmatched", df.ags.isna().mean(), "remapped", bad.mean())
del ags, bad, seg

act = df[df.aktiv]; mem("areas")
def agg_area(key):
    g = act.groupby([key, "seg"], observed=True).kw.agg(["sum", "size"]).unstack("seg").fillna(0)
    out = pd.DataFrame({f"kw_{s}": g["sum"].get(s, 0) for s in SEG} | {f"n_{s}": g["size"].get(s, 0) for s in SEG})
    out["n_speicher"] = act[act.seg == "dach_klein"].groupby(key).speicher.sum()
    return out.fillna(0)

A = {k: agg_area(k) for k in ["ags", "krs", "land", "Postleitzahl"]}
gem = gem.merge(A["ags"], left_on="AGS", right_index=True, how="left")
krs = krs.merge(A["krs"], left_on="AGS", right_index=True, how="left")
lan = lan.merge(A["land"], left_on="AGS", right_index=True, how="left")
plz = plz.merge(A["Postleitzahl"], left_on="plz", right_index=True, how="left")
for t, pop in ((gem, "EWZ"), (krs, "EWZ"), (lan, "EWZ"), (plz, "einwohner_z22")):
    for c in [c for c in t.columns if c.startswith(("kw_", "n_"))]:
        t[c] = t[c].fillna(0)
    t["pop"] = t[pop].astype("float64")  # int32 overflows in products like pop * kWh
    t["w_dach"] = 1000 * (t.kw_dach_klein + t.kw_dach_gross) / t["pop"]
    t["w_dachbalkon"] = 1000 * (t.kw_dach_klein + t.kw_dach_gross + t.kw_balkon) / t["pop"]
    t["w_total"] = 1000 * (t.kw_dach_klein + t.kw_dach_gross + t.kw_balkon + t.kw_frei) / t["pop"]
    t["balkon_1000"] = 1000 * t.n_balkon / t["pop"]
    t["dichte"] = t["pop"] / t.KFL
    t["anl_100geb"] = 100 * t.n_dach_klein / t.gebaeude_wohn
    t["speicher_quote"] = t.n_speicher / t.n_dach_klein
EAST = {"12", "13", "14", "15", "16"}
LK = dict(zip([f"{i:02d}" for i in range(1, 17)], "SH HH NI HB NW HE RP BW BY SL BE BB MV SN ST TH".split()))
LAND_NAMES = dict(zip(lan.AGS, lan.GEN))

sections = []
def section(title, intro, charts): sections.append({"title": title, "intro": intro, "charts": charts})

# ------------------------------------------------------------------ overview tiles
tot_gw = act.kw.sum() / 1e6
n_act = len(act)
share_balkon_n = (act.seg == "balkon").mean()
share_frei_kw = act[act.seg == "frei"].kw.sum() / act.kw.sum()
last12 = df[(df.ibn > STAND - pd.DateOffset(months=12)) & (df.ibn <= STAND)]
new_small = df[(df.seg == "dach_klein") & (df.ibn.dt.year == 2026)]
tiles = {"id": "tiles", "type": "tiles", "wide": True, "title": f"{de(n_act / 1e6, 2)} Millionen Solaranlagen mit zusammen {de(tot_gw, 0)} Gigawatt",
         "subtitle": "Bestand in Betrieb laut Marktstammdatenregister, Stand 6. Dezember 2026",
         "tiles": [
             {"value": de(tot_gw, 0) + " GW", "label": "installierte Leistung", "sub": f"{de(1000 * tot_gw * 1e6 / lan.EWZ.sum(), 0)} Watt pro Einwohner"},
             {"value": de(n_act / 1e6, 2) + " Mio", "label": "Anlagen in Betrieb", "sub": f"{de(last12.shape[0] / 1e3, 0)} Tsd. in den letzten 12 Monaten"},
             {"value": pct(share_balkon_n), "label": "davon Balkonkraftwerke", "sub": f"aber nur {pct(act[act.seg == 'balkon'].kw.sum() / act.kw.sum(), 1)} der Leistung"},
             {"value": pct(share_frei_kw), "label": "der Leistung auf Freiflächen", "sub": f"in nur {de((act.seg == 'frei').sum() / 1e3, 0)} Tsd. Anlagen"},
             {"value": rng(new_small.speicher.fillna(False).astype(bool).mean(), new_small.speicher.mean()), "label": "neuer Hausdach-Anlagen 2026 mit Speicher", "sub": "Dach bis 30 kWp; Spanne wegen fehlender Angaben"},
         ], "source": SRC_M}

# ------------------------------------------------------------------ maps
def top_names(t, col, n, cond):
    return t[cond].nlargest(n, col)
plz_ok = plz[plz["pop"] >= 300]
plz_vals = [[p, r(v, 1)] for p, v in zip(plz_ok.plz, plz_ok.w_dach)]
plz_extra = {p: [[de(n), "Dachanlagen"], [de(b, 1), "Balkonkraftwerke je 1000 EW"], [de(e), "Einwohner (Zensus 2022)"]]
             for p, n, b, e in zip(plz_ok.plz, plz_ok.n_dach_klein + plz_ok.n_dach_gross, plz_ok.balkon_1000, plz_ok["pop"])}
q = plz_ok.w_dach.quantile([0.1, 0.9])
gem_big = gem[gem["pop"] >= 200_000]
rich_plz = plz_ok.nlargest(1, "w_dach").iloc[0]
m_plz = {"id": "map_plz", "type": "choropleth", "geo": "plz", "wide": True,
         "title": "PLACEHOLDER_PLZ",
         "subtitle": f"Leistung von Solaranlagen auf Gebäuden je Einwohner, nach Postleitzahl · 90 % der PLZ-Gebiete liegen zwischen {de(q.iloc[0])} und {de(q.iloc[1])} Watt",
         "values": plz_vals, "extra": plz_extra, "domain": [100, 5000], "log": True, "fmt": "int", "valueLabel": "Watt pro Einwohner",
         "legendTitle": "Watt (Dachanlagen) pro Einwohner, log. Skala", "legendTicks": [100, 300, 1000, 2000, 5000], "stroke": False,
         "note": "Gebäude- und Dachanlagen inkl. großer Gewerbedächer, ohne Balkonkraftwerke und Freiflächen. PLZ-Gebiete mit weniger als 300 Einwohnern grau. Einwohner je PLZ aus dem 100-m-Raster des Zensus 2022.",
         "source": f"{SRC_M}; {SRC_Z}; PLZ-Gebiete © OpenStreetMap-Mitwirkende (ODbL)"}

def labels_for(t, ids):
    tr = json.load(open(I / "map_transform.json"))
    g = gpd.read_parquet(I / "geo_krs.parquet").set_index("AGS").loc[ids]
    pts = g.geometry.representative_point()
    return [[round((p.x - tr["minx"]) * tr["k"], 1), round((tr["maxy"] - p.y) * tr["k"], 1), n] for p, n in zip(pts, g.GEN)]

kv = krs.set_index("AGS")
top_k = kv.nlargest(3, "w_total").index.tolist()
m_krs = {"id": "map_krs", "type": "choropleth", "geo": "krs",
         "title": f"{kv.loc[top_k[0], 'GEN']}: {de(kv.loc[top_k[0], 'w_total'] / 1000, 1)} Kilowatt Solar pro Einwohner",
         "subtitle": "Gesamte Solarleistung inkl. Freiflächen je Einwohner, nach Kreis",
         "values": [[a, r(v, 0)] for a, v in zip(krs.AGS, krs.w_total)], "domain": [100, 20000], "log": True, "fmt": "int",
         "extra": {a: [[de(f / 1000, 0) + " MW", "davon Freifläche"], [de(t_ / 1000, 0) + " MW", "insgesamt"]] for a, f, t_ in zip(krs.AGS, krs.kw_frei, krs.kw_frei + krs.kw_dach_klein + krs.kw_dach_gross + krs.kw_balkon)},
         "valueLabel": "Watt pro Einwohner", "legendTitle": "Watt pro Einwohner, log.", "legendTicks": [100, 300, 1000, 3000, 10000],
         "labels": labels_for(krs, top_k), "note": "Große Solarparks dominieren dünn besiedelte Kreise.", "source": f"{SRC_M}; {SRC_V}"}
top_b = kv.nlargest(3, "balkon_1000").index.tolist()
m_balkon = {"id": "map_balkon", "type": "choropleth", "geo": "krs",
            "title": "Balkonkraftwerke sind kein Großstadt-Phänomen",
            "subtitle": "Registrierte Steckersolargeräte je 1.000 Einwohner, nach Kreis",
            "values": [[a, r(v, 1)] for a, v in zip(krs.AGS, krs.balkon_1000)], "domain": [kv.balkon_1000.quantile(0.02), kv.balkon_1000.quantile(0.98)], "fmt": "d1",
            "valueLabel": "Balkonkraftwerke je 1.000 EW", "legendTitle": "je 1.000 Einwohner", "labels": labels_for(krs, top_b),
            "note": "Nur registrierte Geräte. Schätzungen gehen von einer erheblichen Zahl nicht gemeldeter Balkonkraftwerke aus.", "source": f"{SRC_M}; {SRC_V}"}
city_b = gem_big.assign(b=gem_big.balkon_1000).sort_values("b")
m_balkon["title"] = (f"Balkonkraftwerke: {kv.loc[top_b[0], 'GEN']} vorn, Großstädte hinten" if kv.loc[top_b[0], "BEZ"] != "Kreisfreie Stadt" else m_balkon["title"])

# Bundesländer stacked
lan_s = lan.sort_values("w_total")
rows = [{"label": n, "values": [r(1000 * row[f"kw_{s}"] / row["pop"], 0) for s in SEG]} for n, (_, row) in zip(lan_s.GEN, lan_s.iterrows())]
rows = rows[::-1]
lan_top, lan_bot = lan_s.iloc[-1], lan_s.iloc[0]
c_lan = {"id": "laender", "type": "ranking", "mode": "bars", "colors": [C[s] for s in SEG], "names": [v[0] for v in SEG.values()],
         "title": f"{lan_top.GEN} hat {de(lan_top.w_total / lan_bot.w_total, 0)}-mal so viel Solar pro Kopf wie {lan_bot.GEN}",
         "subtitle": "Installierte Leistung je Einwohner in Watt, nach Art der Anlage", "xFmt": "int",
         "legend": [{"label": v[0], "color": C[k]} for k, v in SEG.items()], "rows": rows, "labelW": 170, "source": f"{SRC_M}; {SRC_V}"}

# big cities dumbbell 2020 vs now
cut = pd.Timestamp("2021-01-01")
c20 = act[(act.ibn < cut) & act.seg.isin(["dach_klein", "dach_gross", "balkon"])].groupby("ags").kw.sum()
gb = gem_big.copy()
gb["w20"] = 1000 * gb.AGS.map(c20).fillna(0) / gb["pop"]
gb = gb.sort_values("w_dachbalkon", ascending=False)
gb["name"] = gb.GEN.str.replace(r",.*", "", regex=True).str.replace(" am Main", "").str.replace(" (Westf.)", "", regex=False)
best, worst = gb.iloc[0], gb.iloc[-1]
c_cities = {"id": "staedte", "type": "ranking", "mode": "dots", "colors": ["var(--base)", "var(--s2)"], "names": ["Ende 2020", "heute"],
            "title": f"{best['name']} hat pro Kopf {de(best.w_dachbalkon / worst.w_dachbalkon, 0)}-mal so viel Dach-Solar wie {worst['name']}",
            "subtitle": "Städte ab 200.000 Einwohnern: Watt auf Dächern und Balkonen je Einwohner",
            "legend": [{"label": "Ende 2020", "color": "var(--base)", "kind": "dot"}, {"label": "Dezember 2026", "color": "var(--s2)", "kind": "dot"}],
            "rows": [{"label": n, "values": [r(a, 0), r(b, 0)]} for n, a, b in zip(gb.name, gb.w20, gb.w_dachbalkon)], "xFmt": "int",
            "rowH": 17, "labelW": 150, "source": f"{SRC_M}; {SRC_V}",
            "note": "Ende 2020 = heute noch aktive Anlagen mit Inbetriebnahme bis 31.12.2020 (spätere Stilllegungen nicht berücksichtigt)."}

# top / flop Gemeinden
g5 = gem[gem["pop"] >= 5000].copy()
g5["name"] = g5.GEN + " (" + g5.AGS.str[:2].map(LK).fillna("") + ")"
top = g5.nlargest(12, "w_dach"); flop = g5.nsmallest(12, "w_dach")
c_gem = {"id": "gemeinden", "type": "ranking", "mode": "bars", "colors": ["var(--s2)"],
         "title": f"Spitzenreiter {top.iloc[0].GEN}: {de(top.iloc[0].w_dach / 1000, 1)} kW Dach-Solar pro Kopf",
         "subtitle": "Gemeinden ab 5.000 Einwohnern mit der höchsten und niedrigsten Dach-Solarleistung je Einwohner (Watt)",
         "rows": [{"label": n, "values": [r(v, 0)], "group": "Top" if i == 0 else None} for i, (n, v) in enumerate(zip(top.name, top.w_dach))] +
                 [{"label": n, "values": [r(v, 0)], "color": "var(--s1)", "group": "Schluss" if i == 0 else None} for i, (n, v) in enumerate(zip(flop.name[::-1], flop.w_dach[::-1]))],
         "xFmt": "int", "rowH": 19, "labelW": 230, "source": f"{SRC_M}; {SRC_V}", "note": "Dach = Gebäudesolaranlagen aller Größen, ohne Balkonkraftwerke und Freiflächen."}

section("Wo die Sonne geerntet wird", "Solarleistung je Einwohner nach Postleitzahl, Kreis, Gemeinde und Bundesland.", [tiles, m_plz, m_krs, m_balkon, c_lan, c_cities, c_gem])

# ------------------------------------------------------------------ time
mon = df.loc[(df.ibn >= "2000-01-01") & (df.ibn < "2026-12-01"), ["ibn", "seg", "kw"]]  # column subsets keep the copies small
mon["m"] = mon.ibn.dt.to_period("M").dt.to_timestamp()
mt = mon.groupby(["m", "seg"], observed=True).kw.sum().unstack("seg").fillna(0) / 1000
mn = mon.groupby(["m", "seg"], observed=True).size().unstack("seg").fillna(0)
X = [d.strftime("%Y-%m-%d") for d in mt.index]
peak = mt.sum(axis=1).idxmax()
y_by = mon.groupby(mon.ibn.dt.year).kw.sum() / 1e6
del mon
ann = [{"x": "2004-01-01", "label": "EEG-Novelle 2004"}, {"x": "2010-06-01", "label": "Rally vor den\nKürzungen", "dy": 30, "anchor": "end"},
       {"x": "2012-04-01", "label": "EEG-Kürzungen\n2012", "dy": 80}, {"x": "2022-02-24", "label": "Ukraine-Krieg,\nEnergiekrise", "dy": 60, "anchor": "end"},
       {"x": "2023-01-01", "label": "0 % MwSt.\nauf kleine Anlagen", "dy": 130}, {"x": "2026-09-01", "x2": "2026-12-01", "label": "unvollständig", "dy": 0}]
c_zubau = {"id": "zubau", "type": "timeseries", "xTime": True, "wide": True, "height": 420,
           "title": f"Rekordjahr {int(y_by.idxmax())}: {de(y_by.max(), 1)} Gigawatt, {de(y_by.max() / y_by.loc[2000:2015].max(), 1)}-mal so viel wie im Boomjahr {int(y_by.loc[2000:2015].idxmax())}",
           "subtitle": "Monatlicher Zubau an Solarleistung in Megawatt, nach Datum der Inbetriebnahme",
           "legend": [{"label": v[0], "color": C[k]} for k, v in SEG.items()],
           "x": X, "series": [{"name": SEG[s][0], "color": C[s], "stack": True, "values": r(mt.get(s, pd.Series(0, mt.index)).values, 1)} for s in SEG],
           "yFmt": v_ if (v_ := None) else "int", "totalLabel": "MW insgesamt", "annotations": ann,
           "note": "Registrierungen laufen nach, die letzten Monate sind daher noch unvollständig. Stillgelegte Anlagen sind enthalten (Zubau zum jeweiligen Zeitpunkt).",
           "source": SRC_M}
yt = df[(df.ibn.dt.year >= 2000) & (df.ibn.dt.year <= 2026)].groupby([df.ibn.dt.year, "seg"], observed=True).size().unstack("seg").fillna(0)
c_count = {"id": "anzahl", "type": "timeseries", "xTime": False, "xFmt": lambda v: v, "xUnit": "year",
           "title": "Seit 2024 sind die meisten neuen Anlagen Balkonkraftwerke",
           "subtitle": "Neu in Betrieb genommene Anlagen pro Jahr (Anzahl)",
           "legend": [{"label": v[0], "color": C[k]} for k, v in SEG.items()],
           "x": [int(v) for v in yt.index], "series": [{"name": SEG[s][0], "color": C[s], "stack": True, "values": r(yt.get(s, 0).values, 0)} for s in SEG],
           "yFmt": "si", "tipFmt": "int", "totalLabel": "insgesamt", "source": SRC_M, "note": "2026 bis 6. Dezember."}
c_count.pop("xFmt")
yr_b = yt.get("balkon", pd.Series(dtype=float))
if len(yr_b) and yr_b.loc[2025] < yt.loc[2025].sum() / 2:
    c_count["title"] = f"{de(yt.loc[2025].sum() / 1e3, 0)} Tausend neue Anlagen 2025, {pct(yr_b.loc[2025] / yt.loc[2025].sum())} davon Balkonkraftwerke"

# calendar of daily commissioning (index vs. year's daily mean)
cal = df.loc[(df.ibn >= "2009-01-01") & (df.ibn < "2026-12-01") & (df.seg != "frei"), "ibn"]
dd = cal.groupby(cal.dt.normalize()).size(); del cal
dd = dd.reindex(pd.date_range("2009-01-01", "2026-11-30"), fill_value=0)
years = list(range(2009, 2027))
mat = []
for y in years:
    s = dd[dd.index.year == y]
    base = s.mean()
    row = [None] * 366
    for d, v in s.items():
        row[pd.Timestamp(2020, d.month, d.day).dayofyear - 1] = r(v / base, 2) if base else None
    mat.append(row)
slots = pd.date_range("2020-01-01", "2020-12-31")
MON = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
slot_lab = [f"{d.day}. {MON[d.month - 1]}" for d in slots]
MONL = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
mm = np.array([[np.nan if v is None else v for v in row] for row in mat[:-1]])
avg = np.nanmean(mm, axis=0)
top_i = int(np.nanargmax(avg))
qe = [pd.Timestamp(f"2020-{md}").dayofyear - 1 for md in ("03-31", "06-30", "09-30", "12-31")]
month_starts = [pd.Timestamp(f"2020-{m:02d}-01").dayofyear - 1 for m in range(1, 13)]
c_cal = {"id": "kalender", "type": "heatmap", "wide": True,
         "title": f"Stichtag {slots[top_i].day}. {MONL[slots[top_i].month - 1]}: An diesem Tag gehen im Schnitt {de(avg[top_i], 1)}-mal so viele Anlagen ans Netz wie sonst",
         "subtitle": "Inbetriebnahmen pro Tag im Verhältnis zum Tagesdurchschnitt des jeweiligen Jahres (ohne Freiflächen)",
         "xLabels": slot_lab, "yLabels": [str(y) for y in years], "values": mat, "cellH": 16, "fmt": "d1",
         "valueLabel": "× Tagesdurchschnitt", "domain": [0, 3], "xTickIdx": month_starts,
         "xTickLabels": ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"],
         "note": f"Quartals- und Halbjahresenden stechen heraus ({', '.join(slot_lab[i] + ': ' + de(avg[i], 1) + '×' for i in qe[:3])}): Bis 2022 sank die Einspeisevergütung meist zum Monats- bzw. Quartalswechsel, wer vorher ans Netz ging, sicherte sich den höheren Satz. Dazu kommen Jahresziele von Installateuren und gerundete Datumsangaben. Silvester ist dagegen ruhig ({de(avg[365], 1)}×).",
         "source": SRC_M}
# registration delay
rg = df.loc[(df.ibn >= "2019-02-01") & (df.ibn < "2026-09-01") & df.reg.notna(), ["ibn", "reg", "seg"]]
rg["delay"] = (rg.reg - rg.ibn).dt.days
rg["m"] = rg.ibn.dt.to_period("Q").dt.to_timestamp()
dl = rg.groupby(["m", rg.seg.isin(["balkon"])]).delay.apply(lambda s: (s <= 31).mean()).unstack()
c_delay = {"id": "verzug", "type": "timeseries", "xTime": True, "xUnit": "month",
           "title": f"Nur {pct(rg[rg.seg != 'balkon'].delay.le(31).mean())} der Anlagen werden fristgerecht gemeldet",
           "subtitle": "Anteil der Anlagen, die binnen eines Monats nach Inbetriebnahme registriert wurden, nach Quartal",
           "legend": [{"label": "Dach & Freifläche", "color": "var(--s2)", "kind": "line"}, {"label": "Balkonkraftwerke", "color": "var(--s3)", "kind": "line"}],
           "x": [d.strftime("%Y-%m-%d") for d in dl.index],
           "series": [{"name": "Dach & Freifläche", "color": "var(--s2)", "values": r(dl[False].values)}, {"name": "Balkonkraftwerke", "color": "var(--s3)", "values": r(dl.get(True, pd.Series(np.nan, dl.index)).where(rg.groupby(['m', rg.seg.isin(['balkon'])]).size().unstack().get(True, 0) > 200).values)}],
           "yFmt": "pct", "yMin": 0, "yMax": 1, "source": SRC_M,
           "note": "Gesetzliche Frist: ein Monat nach Inbetriebnahme. Balkonkraftwerke nur für Quartale mit mindestens 200 Meldungen."}
del rg
mem("sec2")
section("Wann gebaut wurde", "Drei Wellen: der Boom bis 2012, die Flaute danach und der Rekordzubau seit der Energiekrise.", [c_zubau, c_count, c_cal, c_delay])

# ------------------------------------------------------------------ what gets built
roof = df.loc[df.seg.isin(["dach_klein", "dach_gross"]) & (df.ibn.dt.year >= 2010) & (df.ibn < "2026-12-01"), ["ibn", "kw"]]
roof["y"] = roof.ibn.dt.year
bins = np.arange(1, 40.01, 0.25)
def hist(sub):
    h, _ = np.histogram(sub.kw, bins=bins); return h / len(sub[(sub.kw >= 1) & (sub.kw < 40)])
h1 = hist(roof[(roof.y >= 2012) & (roof.y <= 2020)]); h2 = hist(roof[(roof.y >= 2021)])
xs = (bins[:-1] + 0.125).round(3)
b1 = roof[(roof.y >= 2012) & (roof.y <= 2020)]
just_below = ((b1.kw > 9.5) & (b1.kw <= 10)).sum() / ((b1.kw > 10) & (b1.kw <= 10.5)).sum()
del roof, b1
c_bunch = {"id": "bunching", "type": "timeseries", "xTime": False, "xSuffix": " kWp", "wide": True,
           "title": f"Die 10-kWp-Mauer: Bis 2020 gab es {de(just_below, 0)}-mal mehr Anlagen knapp unter 10 kWp als knapp darüber",
           "subtitle": "Verteilung der Anlagengröße bei Dachanlagen, Anteil je 0,25-kWp-Klasse",
           "legend": [{"label": "Inbetriebnahme 2012–2020", "color": "var(--s1)", "kind": "line"}, {"label": "2021–2026", "color": "var(--s2)", "kind": "line"}],
           "x": xs.tolist(), "series": [{"name": "2012–2020", "color": "var(--s1)", "values": r(h1, 4)}, {"name": "2021–2026", "color": "var(--s2)", "values": r(h2, 4)}],
           "yFmt": "pct1", "annotations": [{"x": 10, "label": "10 kWp: bis 2020 Grenze\nfür EEG-Umlage auf Eigenverbrauch"}, {"x": 30, "label": "30 kWp: neue Grenze ab 2021", "anchor": "end"}],
           "note": "Über 10 kWp (ab 2021: 30 kWp) wurde auf selbst verbrauchten Solarstrom anteilig EEG-Umlage fällig; bei großen Anlagen gelten zudem strengere technische Pflichten.",
           "source": SRC_M}

# watt per module
wm = df.loc[df.seg.isin(["dach_klein", "dach_gross", "frei"]) & (df.module > 0) & (df.ibn.dt.year.between(2000, 2026)), ["ibn", "kw", "module"]]
wm["wpm"] = 1000 * wm.kw / wm.module
wm = wm[wm.wpm.between(40, 800)]
g = wm.groupby(wm.ibn.dt.year).wpm.quantile([0.25, 0.5, 0.75]).unstack()
del wm
c_wpm = {"id": "modulleistung", "type": "timeseries", "xTime": False,
         "title": f"Ein Solarmodul leistet heute {de(g.loc[2026, 0.5] / g.loc[2010, 0.5], 1)}-mal so viel wie 2010",
         "subtitle": "Leistung je Modul in Watt (Median und mittlere 50 % der Anlagen), nach Inbetriebnahmejahr",
         "x": [int(v) for v in g.index], "series": [{"name": "Median", "color": "var(--s2)", "width": 2.5, "values": r(g[0.5].values, 0), "band": [r(g[0.25].values, 0), r(g[0.75].values, 0)]}],
         "yFmt": "int", "yMin": 0, "source": SRC_M, "note": "Berechnet aus Anlagenleistung geteilt durch gemeldete Modulanzahl."}

# median size per year by sector
hh = df.loc[df.seg.isin(["dach_klein", "dach_gross"]) & df.ibn.dt.year.between(2005, 2026), ["ibn", "kw", "Nutzungsbereich"]]
sec_map = {"Haushalt": "Haushalte", "Landwirtschaft": "Landwirtschaft", "Gewerbe, Handel und Dienstleistungen": "Gewerbe"}
hh = hh[hh.Nutzungsbereich.isin(sec_map)]
med = hh.groupby([hh.ibn.dt.year, hh.Nutzungsbereich.astype(object)]).kw.median().unstack()
del hh
c_size = {"id": "groesse", "type": "timeseries", "xTime": False, "endLabels": True,
          "title": "Das typische Hausdach-Kraftwerk ist doppelt so groß wie 2010",
          "subtitle": "Median der Anlagenleistung neuer Dachanlagen in kWp, nach Nutzungsbereich",
          "x": [int(v) for v in med.index], "series": [{"name": sec_map[c], "color": col, "values": r(med[c].values, 1)} for c, col in zip(sec_map, ["var(--s2)", "var(--s3)", "var(--s1)"])],
          "yFmt": "d1", "yMin": 0, "source": SRC_M}
h10, h26 = med.loc[2010, "Haushalt"], med.loc[2026, "Haushalt"]
c_size["title"] = f"Das typische Hausdach-Kraftwerk wuchs von {de(h10, 1)} auf {de(h26, 1)} kWp"

# roof trend shares
small = df.loc[(df.seg == "dach_klein") & df.ibn.dt.year.between(2010, 2026), ["ibn", "speicher", "land", "Hauptausrichtung", "Nebenausrichtung",
                                                                         "HauptausrichtungNeigungswinkel", "Einspeisungsart", "Leistungsbegrenzung"]]
small["y"] = small.ibn.dt.year
na_ = small.Nebenausrichtung.notna()
small["ow"] = small.Hauptausrichtung.isin(["Ost-West"]) | (small.Hauptausrichtung.isin(["Ost", "West"]) & na_)
small["flach"] = catmask(small.HauptausrichtungNeigungswinkel, lambda c: c.startswith("5 - 20"))
small["voll"] = small.Einspeisungsart == "Volleinspeisung"
small["b70"] = catmask(small.Leistungsbegrenzung, lambda c: "70" in c)
# the storage field is empty for many recent units (2024: 28 %). Upper value: share among units with an answer.
# Lower value: empty counted as "no storage". The charts show the range between both.
small["sp0"] = small.speicher.fillna(False).astype(bool)
tr = small.groupby("y")[["speicher", "sp0", "voll", "b70", "ow"]].mean()
c_trends = {"id": "trends", "type": "timeseries", "xTime": False, "wide": False, "endLabels": True,
            "title": f"2010 speisten {pct(tr.voll.loc[2010])} voll ein, 2026 haben {rng(tr.sp0.loc[2026], tr.speicher.loc[2026])} einen Speicher",
            "subtitle": "Anteil neuer Dachanlagen bis 30 kWp mit dem jeweiligen Merkmal, nach Inbetriebnahmejahr",
            "x": [int(v) for v in tr.index], "series": [
                {"name": "mit Speicher", "color": "var(--s3)", "values": r(tr.speicher.values), "band": [r(tr.sp0.values), r(tr.speicher.values)], "rangeTip": True},
                {"name": "auf 70 % gedrosselt", "color": "var(--s4)", "values": r(tr.b70.values)},
                {"name": "Volleinspeisung", "color": "var(--s1)", "values": r(tr.voll.values)},
                {"name": "Ost-West-Dach", "color": "var(--s2)", "values": r(tr.ow.values)}],
            "yFmt": "pct", "yMin": 0, "source": SRC_M,
            "note": f"Fläche beim Speicher: Bei vielen neuen Anlagen fehlt die Angabe (2024: {pct(small[small.y == 2024].speicher.isna().mean())}). Obere Kante: Anteil unter den Anlagen mit Angabe; untere Kante: fehlende Angaben als „ohne Speicher“ gezählt. 70-%-Regel: Pflicht für kleine Anlagen ohne Steuerbox 2012–2022. Ost-West = Hauptausrichtung Ost oder West mit zweiter Ausrichtung, oder ausdrücklich Ost-West."}

# storage by Land, small multiples
sl = small.groupby(["land", "y"]).speicher.mean().unstack(0)
sl0 = small.groupby(["land", "y"]).sp0.mean().unstack(0)
nat = small.groupby("y").speicher.mean()
nat0 = small.groupby("y").sp0.mean()
order = sl.loc[2025].sort_values(ascending=False).index
c_sp = {"id": "speicher_laender", "type": "multiples", "xTime": False, "wide": True, "x": [int(v) for v in sl.index], "xTicks": [2012, 2019, 2026], "yMax": 1, "yFmt": "pct",
        "title": f"Speicher-Land Bayern? Die Quote liegt fast überall bei {pct(nat.loc[2025] - 0.05, 0).split(' ')[0]}–{pct(nat.loc[2025] + 0.05)}",
        "subtitle": "Anteil neuer Dachanlagen bis 30 kWp mit Batteriespeicher am selben Ort",
        "legend": [{"label": "Bundesland", "color": "var(--s3)", "kind": "line"}, {"label": "Deutschland", "color": "var(--ink2)", "kind": "dash"}],
        "panels": [{"title": LAND_NAMES.get(l, l), "sub": f"2025: {rng(sl0.loc[2025, l], sl.loc[2025, l])}", "series": [{"name": "Deutschland", "color": "var(--ink2)", "dash": True, "width": 1, "values": r(nat.values)}, {"name": LAND_NAMES.get(l, l), "color": "var(--s3)", "values": r(sl[l].values), "band": [r(sl0[l].values), r(sl[l].values)], "rangeTip": True}]} for l in order],
        "source": SRC_M}
spread = sl.loc[2025]
c_sp["title"] = f"Der Speicher ist Standard: {rng(nat0.loc[2025], nat.loc[2025])} der neuen Hausdach-Anlagen 2025 haben einen Speicher"
c_sp["legend"] = [{"label": "Bundesland", "color": "var(--s3)", "kind": "line"}, {"label": "Spanne wegen fehlender Angaben", "color": "var(--s3)", "kind": "band"}, {"label": "Deutschland", "color": "var(--ink2)", "kind": "dash"}]
c_sp["note"] = (f"Bei {pct(small[small.y == 2025].speicher.isna().mean())} der neuen Anlagen 2025 (2024: {pct(small[small.y == 2024].speicher.isna().mean())}) ist das Feld „Speicher am selben Ort“ leer. "
                f"Linie: Anteil unter den Anlagen mit Angabe. Untere Kante der Fläche: fehlende Angaben als „ohne Speicher“ gezählt. Der wahre Wert liegt dazwischen. "
                f"Die Länder liegen 2025 zwischen {pct(spread.min())} und {pct(spread.max())} (Linie).")

# balcony: inverter class over time
bk = df.loc[(df.seg == "balkon") & (df.ibn >= "2019-01-01") & (df.ibn < "2026-12-01"), ["ibn", "wr_kw", "kw"]]
bk["m"] = bk.ibn.dt.to_period("M").dt.to_timestamp()
wr = bk.wr_kw.fillna(bk.kw)
bk["cls"] = np.where(wr <= 0.6, "≤ 600 W", np.where(wr <= 0.8, "601–800 W", "über 800 W"))
bm = bk.groupby(["m", "cls"]).size().unstack().fillna(0)
del bk, wr
for c_ in ["≤ 600 W", "601–800 W", "über 800 W"]:
    if c_ not in bm: bm[c_] = 0
share800 = bm.loc["2025-06-01":"2026-08-01", "601–800 W"].sum() / bm.loc["2025-06-01":"2026-08-01"].sum().sum()
c_balkon = {"id": "balkon_zeit", "type": "timeseries", "xTime": True, "xUnit": "month",
            "title": "Nach dem Solarpaket sprang der Balkon-Standard von 600 auf 800 Watt",
            "subtitle": "Neu in Betrieb genommene Balkonkraftwerke pro Monat, nach Wechselrichterleistung",
            "legend": [{"label": k, "color": c} for k, c in zip(["≤ 600 W", "601–800 W", "über 800 W"], ["var(--s1)", "var(--s3)", "var(--s4)"])],
            "x": [d.strftime("%Y-%m-%d") for d in bm.index],
            "series": [{"name": k, "color": c, "stack": True, "values": r(bm[k].values, 0)} for k, c in zip(["≤ 600 W", "601–800 W", "über 800 W"], ["var(--s1)", "var(--s3)", "var(--s4)"])],
            "yFmt": "si", "tipFmt": "int", "totalLabel": "insgesamt",
            "annotations": [{"x": "2024-05-16", "label": "Solarpaket I:\n800 W erlaubt,\nvereinfachte Anmeldung", "anchor": "end"}, {"x": "2026-09-01", "x2": "2026-12-01", "label": ""}],
            "source": SRC_M, "note": f"Seit Mitte 2025 haben {pct(share800)} der neuen Geräte einen 601–800-W-Wechselrichter."}
peak_b = bm.sum(axis=1).idxmax()

mem("sec3")
section("Was gebaut wird", "Förderschwellen, technischer Fortschritt und neue Regeln prägen, wie eine Anlage aussieht.", [c_bunch, c_wpm, c_size, c_trends, c_balkon, c_sp])

# ------------------------------------------------------------------ why: structure
kk = krs.copy()
kk["ost"] = kk.AGS.str[:2].isin(EAST)
kk["stadt"] = kk.BEZ.eq("Kreisfreie Stadt")
lab_idx = set(kk.nlargest(2, "w_dach").AGS) | set(kk.nlargest(3, "pop").AGS) | set(kk.nlargest(1, "anteil_efh").AGS)
pts = [{"x": r(a, 3), "y": r(b, 0), "r": r(p, 0), "g": int(o), "label": n, "show": ag in lab_idx}
       for a, b, p, o, n, ag in zip(kk.anteil_efh, kk.w_dach, kk["pop"], kk.ost, kk.GEN, kk.AGS)]
cc = np.corrcoef(kk.anteil_efh, np.log(kk.w_dach))[0, 1]
fitc = np.polyfit(kk.anteil_efh, np.log(kk.w_dach), 1)
fx = np.linspace(kk.anteil_efh.min(), kk.anteil_efh.max(), 20)
c_sc = {"id": "efh_scatter", "type": "scatter", "wide": False, "sizeBy": True, "maxR": 18, "yLog": True,
        "title": "Wo Einfamilienhäuser stehen, liegt Solar auf dem Dach",
        "subtitle": f"Kreise: Dach-Solarleistung je Einwohner vs. Anteil Ein- und Zweifamilienhäuser an Wohngebäuden (r = {de(cc, 2)}, log)",
        "legend": [{"label": "West", "color": "var(--s2)", "kind": "dot"}, {"label": "Ost inkl. Berlin", "color": "var(--s1)", "kind": "dot"}],
        "groups": [{"color": "var(--s2)"}, {"color": "var(--s1)"}], "points": pts, "xFmt": "pct", "yFmt": "int",
        "xLabel": "Anteil Ein-/Zweifamilienhäuser", "yLabel": "Watt pro Einwohner", "fit": [[r(a, 3), r(float(np.exp(np.polyval(fitc, a))), 0)] for a in fx],
        "source": f"{SRC_M}; {SRC_Z}", "note": "Kreisgröße = Einwohnerzahl. Gestrichelt: exponentieller Trend."}
ow_gap = kk[~kk.ost].w_dach.median() / kk[kk.ost].w_dach.median()

# Gemeinde-level model
gm = gem[(gem["pop"] >= 500) & (gem.w_dach > 0)].copy()
gm["krs"] = gm.AGS.str[:5]
gm["einkommen"] = gm.krs.map(krs.set_index("AGS").einkommen) / 1000
gm["ldichte"] = np.log10(gm.dichte)
gm["y"] = np.log(gm.w_dach)
gm["ost"] = gm.AGS.str[:2].isin(EAST).astype(int)
gm["wahl_UNION"] = gm.wahl_CDU
vars_ = {"anteil_efh": "Anteil Ein-/Zweifamilienhäuser", "eigentuemerquote": "Eigentümerquote", "strahlung": "Sonneneinstrahlung",
         "ldichte": "Bevölkerungsdichte (log)", "alter": "Durchschnittsalter", "anteil_ab2000": "Anteil Neubauten (ab 2000)",
         "anteil_wp_heizung": "Anteil Wärmepumpen-Heizung", "einkommen": "Verfügbares Einkommen (Kreis)", "ost": "Ostdeutschland",
         "wahl_AFD": "Zweitstimmen AfD", "wahl_GRUENE": "Zweitstimmen Grüne"}
gm = gm.dropna(subset=list(vars_) + ["y"])
Z = gm.copy()
for v in vars_:
    if v != "ost": Z[v] = (gm[v] - gm[v].mean()) / gm[v].std()
fml = "y ~ " + " + ".join(vars_)
mod = smf.wls(fml, data=Z, weights=np.sqrt(gm["pop"])).fit(cov_type="cluster", cov_kwds={"groups": gm.krs})
coef = mod.params.drop("Intercept")
eff = (np.exp(coef) - 1).sort_values()
ci = mod.conf_int().drop("Intercept")
rows = [{"label": vars_[k] + (" (ja/nein)" if k == "ost" else ""), "values": [r(v, 3)], "color": "var(--s2)" if v > 0 else "var(--s1)",
         "valueLabel": ("+" if v > 0 else "") + pct(v), "tip": [{"value": ("+" if v > 0 else "") + pct(v), "label": "Effekt"}, {"value": f"{pct(np.exp(ci.loc[k, 0]) - 1)} bis {pct(np.exp(ci.loc[k, 1]) - 1)}", "label": "95-%-Intervall"}]}
        for k, v in eff[::-1].items()]
c_coef = {"id": "modell", "type": "ranking", "mode": "bars", "colors": ["var(--s2)"],
          "title": "Hausbesitz und Einfamilienhäuser erklären am meisten, Sonne kaum",
          "subtitle": f"Effekt auf die Dach-Solarleistung pro Kopf, wenn ein Merkmal um eine Standardabweichung steigt, bei sonst gleichen Bedingungen (Gemeinden, R² = {de(mod.rsquared, 2)})",
          "rows": rows, "xFmt": "pct", "labelW": 250, "rowH": 24, "ref": 0, "source": f"{SRC_M}; {SRC_Z}; DWD (Globalstrahlung 1991–2020); VGRdL (Einkommen 2024); Bundeswahlleiterin (BTW 2025); {SRC_V}",
          "note": f"Lineares Modell auf log(Watt pro Einwohner) für {de(len(gm))} Gemeinden ab 500 Einwohnern, gewichtet nach Einwohnerzahl, Standardfehler nach Kreis geclustert. „Ostdeutschland“: Effekt des Ost-Status selbst. Korrelation, keine Kausalität."}
top_var = eff.abs().idxmax()
c_coef["title"] = f"Dichte Bebauung bremst ({pct(eff['ldichte'])}), Sonne ({'+' + pct(eff['strahlung'])}) und Einfamilienhäuser ({'+' + pct(eff['anteil_efh'])}) treiben"
c_coef["note"] += " Eigentümerquote und Einfamilienhausanteil hängen stark zusammen; das Modell schreibt den gemeinsamen Effekt überwiegend dem Gebäudetyp zu."

# residuals by Kreis (actual vs predicted, kW-weighted)
gm["pred"] = np.exp(mod.fittedvalues) * np.exp(mod.resid.var() / 2)
gm["kw_act"] = gm.w_dach * gm["pop"]; gm["kw_pred"] = gm.pred * gm["pop"]
res_k = gm.groupby("krs")[["kw_act", "kw_pred"]].sum()
res_k = (res_k.kw_act / res_k.kw_pred - 1).clip(-0.8, 2)
kname = krs.set_index("AGS").GEN
m_res = {"id": "residuen", "type": "choropleth", "geo": "krs", "diverging": True, "domain": [-0.6, 0.6], "mid": 0, "fmt": "pct",
         "title": f"Wo mehr Solar sein könnte: {kname[res_k.idxmin()]} liegt {pct(-res_k.min())} unter dem Erwartbaren",
         "subtitle": "Tatsächliche Dach-Solarleistung im Vergleich zum Modell-Erwartungswert (Gebäudestruktur, Eigentum, Sonne, Einkommen, Alter, Politik)",
         "values": [[a, r(v)] for a, v in res_k.items()], "valueLabel": "über/unter Erwartung",
         "legendTitle": "← weniger als erwartet · mehr als erwartet →", "legendTicks": [-0.6, -0.3, 0, 0.3, 0.6],
         "labels": labels_for(krs, [res_k.idxmax(), res_k.idxmin()]), "source": "Eigene Berechnung, Daten wie oben", "note": "Blau = Potenzial bleibt liegen, Rot = Kreis übertrifft seine Voraussetzungen."}
rk = res_k.sort_values()
c_res_rank = {"id": "residuen_rank", "type": "ranking", "mode": "bars", "colors": ["var(--s2)"],
              "title": f"{kname[rk.index[-1]]} übertrifft seine Voraussetzungen um {pct(rk.iloc[-1])}",
              "subtitle": "Kreise mit der größten Abweichung vom Modell-Erwartungswert",
              "rows": [{"label": kname[a], "values": [r(v)], "color": "var(--div-pos)", "group": "Über Erwartung" if i == 0 else None} for i, (a, v) in enumerate(rk[::-1].head(10).items())] +
                      [{"label": kname[a], "values": [r(v)], "color": "var(--div-neg)", "group": "Unter Erwartung" if i == 0 else None} for i, (a, v) in enumerate(rk.head(10)[::-1].items())],
              "xFmt": "pct", "ref": 0, "labelW": 220, "rowH": 19, "source": "Eigene Berechnung"}

# politics: binned raw vs adjusted
mod_np = smf.wls("y ~ " + " + ".join(k for k in vars_ if not k.startswith("wahl")), data=Z, weights=np.sqrt(gm["pop"])).fit()
gm["res_np"] = mod_np.resid
panels = []
pmap = {"wahl_AFD": "AfD", "wahl_GRUENE": "Grüne", "wahl_UNION": "CDU/CSU", "wahl_SPD": "SPD", "wahl_LINKE": "Linke", "wahl_FDP": "FDP"}
gm["wahl_UNION"] = gm.wahl_CDU
xq = list(range(1, 11))
for v, nm in pmap.items():
    gm["bin"] = pd.qcut(gm[v].rank(method="first"), 10, labels=False) + 1
    gg = gm.groupby("bin")
    raw = gg.apply(lambda s: np.average(s.w_dach, weights=s["pop"]), include_groups=False) / np.average(gm.w_dach, weights=gm["pop"]) - 1
    adj = np.exp(gg.apply(lambda s: np.average(s.res_np, weights=s["pop"]), include_groups=False)) - 1
    lo, hi = gm.groupby("bin")[v].min().iloc[0], gm.groupby("bin")[v].max().iloc[-1]
    panels.append({"title": nm, "sub": f"Zehntel von {pct(lo)} bis {pct(hi)}", "series": [
        {"name": "roh", "color": "var(--base)", "width": 2, "values": r(raw.values)}, {"name": "bereinigt", "color": "var(--s5)", "width": 2.2, "values": r(adj.values)}]})
POLRES = {pn["title"]: pn for pn in panels}
c_pol = {"id": "politik", "type": "multiples", "xTime": False, "wide": True, "x": xq, "xTicks": [1, 5, 10], "yFmt": "spct", "yMin": -0.6, "yMax": 1.9,
         "title": "PLACEHOLDER_POL",
         "subtitle": "Dach-Solar pro Kopf nach Wahlergebnis der Gemeinde (Zehntel, BTW 2025): Abweichung vom Durchschnitt, roh und bereinigt um Gebäudestruktur, Eigentum, Sonne, Einkommen, Alter, Ost/West",
         "legend": [{"label": "roh", "color": "var(--base)", "kind": "line"}, {"label": "bereinigt", "color": "var(--s5)", "kind": "line"}],
         "panels": panels, "source": "Bundeswahlleiterin (Wahlbezirksstatistik BTW 2025), eigene Berechnung",
         "note": "x-Achse: Gemeinden in zehn gleich große Gruppen nach Zweitstimmenanteil sortiert (1 = niedrigster Anteil). Urnen- und Briefwahlbezirke auf Gemeindeebene summiert; Briefwahl teils gemeindeübergreifend ausgezählt."}

# density gradient: roof vs balcony vs total
gd = gem[gem["pop"] >= 200].copy()
gd["bin"] = pd.qcut(np.log10(gd.dichte), 12, labels=False)
gq = gd.groupby("bin").agg(pop=("pop", "sum"), d=("dichte", "median"), dach=("kw_dach_klein", "sum"), dg=("kw_dach_gross", "sum"), b=("n_balkon", "sum"), f=("kw_frei", "sum"))
gq["dach_pc"] = 1000 * (gq.dach + gq.dg) / gq["pop"]; gq["b_pc"] = 1000 * gq.b / gq["pop"]
idx = lambda s, w: s / (s * w).sum() * w.sum()  # relative to the population-weighted mean of the same groups
c_dens = {"id": "dichte", "type": "timeseries", "xTime": False, "xFmt": "int", "xSuffix": " EW/km² (Median)", "endLabels": True,
          "title": "Balkonkraftwerke verteilen sich gleichmäßiger als Dachanlagen",
          "subtitle": "Pro Kopf, relativ zum Bundesdurchschnitt (= 100 %), nach Bevölkerungsdichte der Gemeinde (12 Gruppen)",
          "x": r(gq.d.values, 0), "series": [{"name": "Dach-Solar", "color": "var(--s2)", "values": r(idx(gq.dach_pc, gq["pop"]).values)}, {"name": "Balkonkraftwerke", "color": "var(--s3)", "values": r(idx(gq.b_pc, gq["pop"]).values)}],
          "yFmt": "pct", "yMin": 0, "hlines": [{"y": 1, "label": "Durchschnitt"}], "source": f"{SRC_M}; {SRC_V}",
          "note": "x-Achse: Median-Dichte der jeweiligen Gemeindegruppe, von dünn besiedelt (links) bis Großstadt (rechts)."}
c_dens["xLog"] = True
rat_d = gq.dach_pc.iloc[0] / gq.dach_pc.iloc[-1]; rat_b = gq.b_pc.iloc[0] / gq.b_pc.iloc[-1]
m_plz["title"] = f"Auf dem Dorf liegt pro Kopf {de(rat_d, 0)}-mal so viel Solar auf den Dächern wie in der Großstadt"
c_dens["title"] = f"Dorf gegen Großstadt: {de(rat_d, 0)}-mal mehr Dach-Solar, aber nur {de(rat_b, 1)}-mal mehr Balkonkraftwerke"

# owners vs renters at PLZ level
pz = plz[(plz["pop"] >= 1000) & plz.eigentuemerquote.notna()].copy()
pz["bin"] = pd.qcut(pz.eigentuemerquote, 10, labels=False)
pq = pz.groupby("bin").agg(pop=("pop", "sum"), eqq=("eigentuemerquote", "median"), d=("kw_dach_klein", "sum"), dg=("kw_dach_gross", "sum"), b=("n_balkon", "sum"))
pq["dpc"] = (pq.d + pq.dg) / pq["pop"]; pq["bpc"] = pq.b / pq["pop"]
c_own = {"id": "eigentum", "type": "timeseries", "xTime": False, "xFmt": "int", "xSuffix": " % Eigentümerquote (Median)", "endLabels": True,
         "title": "Mieter-Viertel: wenig Dach, aber überdurchschnittlich viel Balkon",
         "subtitle": "Pro Kopf relativ zum Durchschnitt, PLZ-Gebiete in zehn Gruppen nach Eigentümerquote (Zensus 2022)",
         "x": r((pq.eqq).values, 0), "series": [{"name": "Dach-Solar", "color": "var(--s2)", "values": r(idx(pq.dpc, pq["pop"]).values)}, {"name": "Balkonkraftwerke", "color": "var(--s3)", "values": r(idx(pq.bpc, pq["pop"]).values)}],
         "yFmt": "pct", "yMin": 0, "hlines": [{"y": 1, "label": "Durchschnitt"}], "source": f"{SRC_M}; {SRC_Z}"}
pq_rel_b = idx(pq.bpc, pq["pop"]); pq_rel_d = idx(pq.dpc, pq["pop"])
print("eigentum groups: pop share", (pq["pop"] / pq["pop"].sum()).round(3).tolist(), "dach rel", pq_rel_d.round(2).tolist())
c_own["title"] = f"Wohneigentum entscheidet: {de(pq_rel_d.iloc[-1] / pq_rel_d.iloc[0], 0)}-mal mehr Dach-Solar in Eigentümer- als in Mietervierteln"
c_own["subtitle"] += f" · Balkonkraftwerke: Faktor {de(pq_rel_b.iloc[-1] / pq_rel_b.iloc[0], 1)}"

u = POLRES["CDU/CSU"]["series"]
c_pol["title"] = f"Union-Hochburgen haben {de(1 + u[0]['values'][-1], 1)}-mal so viel Dach-Solar wie der Schnitt, bereinigt bleiben {'+' + pct(u[1]['values'][-1])}"
mem("sec4")
section("Warum es dort mehr gibt", "Gebäudestruktur, Eigentum, Sonne und Politik: was die regionalen Unterschiede erklärt.", [c_sc, c_coef, m_res, c_res_rank, c_pol, c_dens, c_own])

# ------------------------------------------------------------------ concentration & big parks & old plants
op = act.groupby("AnlagenbetreiberMastrNummer").kw.sum().sort_values(ascending=False)
cs = op.cumsum() / op.sum()
n = len(op)
pts_x = np.unique(np.concatenate([np.geomspace(1, n, 300).astype(int), [n]]))
top1 = cs.iloc[int(n * 0.01) - 1]; top01 = cs.iloc[int(n * 0.001) - 1]
c_lor = {"id": "konzentration", "type": "timeseries", "xTime": False, "xFmt": "pctx", "xSuffix": " der Betreiber (größte zuerst)",
         "title": f"Das größte 1 % der Betreiber besitzt {pct(top1)} der Solarleistung",
         "subtitle": f"Kumulierter Anteil an der installierten Leistung nach Betreibern, {de(n / 1e6, 1)} Mio. Betreiber",
         "x": r(pts_x / n, 9), "xTicks": [1e-4, 1e-3, 1e-2, 1e-1, 1], "series": [{"name": "Anteil Leistung", "color": "var(--s5)", "width": 2.5, "values": r(cs.iloc[pts_x - 1].values)},
                                            {"name": "Gleichverteilung", "color": "var(--base)", "dash": True, "width": 1, "values": r(pts_x / n, 9)}],
         "yFmt": "pct", "yMin": 0, "yMax": 1, "legend": [{"label": "tatsächliche Verteilung", "color": "var(--s5)", "kind": "line"}, {"label": "wenn alle gleich viel hätten", "color": "var(--base)", "kind": "dash"}], "annotations": [{"x": 0.01, "label": f"Top 1 %: {pct(top1)}", "dy": 150}, {"x": 0.001, "label": f"Top 0,1 %: {pct(top01)}", "dy": 200}],
         "source": SRC_M, "note": "Betreiber = Marktakteur-Nummer im MaStR. Wer mehrere Anlagen betreibt, wird zusammengefasst."}
c_lor["xLog"] = True

parks = act[act.seg == "frei"].copy()
parks["name"] = parks.name.astype(object).fillna("–")
parks["key"] = parks.name.str.lower().str.replace(r"\s*(bauabschnitt|ba|teil|abschnitt|te|tf|pva|feld)\s*\d+.*$", "", regex=True).str.strip()
pk = parks.groupby(["key", "ags"]).agg(kw=("kw", "sum"), name=("name", "first"), n=("kw", "size"), y=("ibn", "max")).sort_values("kw", ascending=False).head(15)
pk["gem"] = pk.index.get_level_values("ags").map(gem.set_index("AGS").GEN)
c_parks = {"id": "parks", "type": "ranking", "mode": "bars", "colors": ["var(--s1)"],
           "title": f"Der größte Solarpark: {de(pk.iloc[0].kw / 1000, 0)} MW in {pk.iloc[0].gem}",
           "subtitle": "Größte Solarparks nach Leistung in Megawatt (Einheiten mit gleichem Namen in einer Gemeinde zusammengefasst)",
           "rows": [{"label": f"{(nm[:34] + '…') if len(nm) > 35 else nm} · {g_}".replace(" GmbH ＆ Co. KG", "").replace(" GmbH & Co. KG", ""), "values": [r(k / 1000, 0)]} for nm, g_, k in zip(pk.name, pk.gem, pk.kw)],
           "xFmt": "int", "labelW": 380, "rowH": 20, "source": SRC_M, "note": "Gruppierung über den Anlagennamen; gleichnamige Bauabschnitte werden zusammengezählt."}

vor = act[act.seg == "frei"].groupby(act.UeberwiegendeNutzungsartDerFlaecheVorErrichtung.astype(str)).kw.sum().sort_values(ascending=False)
vor = vor[vor.index != "nan"]
tot_vor = vor.sum()
vor_top = vor.head(9)
c_vor = {"id": "flaechen", "type": "ranking", "mode": "bars", "colors": ["var(--s1)"],
         "title": f"{pct(vor.iloc[0] / tot_vor)} der Solarpark-Leistung steht auf früherem Ackerland, nur {pct(vor[[i for i in vor.index if 'Tagebau' in i or 'Halde' in i or 'Bergbau' in i or 'Konversion' in i]].sum() / tot_vor)} auf Tagebau-, Bergbau- und Konversionsflächen",
         "subtitle": "Freiflächen-Solarleistung nach überwiegender Nutzung der Fläche vor dem Bau (Anteil an Leistung mit Angabe)",
         "rows": [{"label": k[:44], "values": [r(v / tot_vor)]} for k, v in vor_top.items()], "xFmt": "pct", "labelW": 300, "source": SRC_M,
         "note": f"Angabe liegt für {pct(vor.sum() / act[act.seg == 'frei'].kw.sum())} der Freiflächenleistung vor."}

old = df[df.ibn.dt.year.between(1995, 2012) & (df.seg != "balkon")]
od = old.groupby(old.ibn.dt.year).apply(lambda s: (s.EinheitBetriebsstatus.astype(str) == "Endgültig stillgelegt").mean(), include_groups=False)
c_old = {"id": "altanlagen", "type": "bars", "x": [int(v) for v in od.index], "series": [{"name": "stillgelegt", "color": "var(--base)", "hl": "var(--s6)", "values": r(od.values)}],
         "title": f"Die Pioniere laufen weiter: Von den Anlagen aus 1995–2005 sind {pct(1 - od.loc[1995:2005].mean())} noch am Netz",
         "subtitle": "Anteil der Anlagen eines Inbetriebnahme-Jahrgangs, die inzwischen endgültig stillgelegt sind",
         "yFmt": "pct", "highlight": [list(od.index).index(y) for y in od.index if y <= 2006], "xTicks": [1995, 2000, 2004, 2006, 2008, 2010, 2012],
         "source": SRC_M, "note": "Anlagen bis Baujahr 2006 sind nach 20 Jahren aus der EEG-Vergütung gefallen (hervorgehoben). Die meisten laufen weiter."}


mem("sec5")
section("Wem es gehört und wie lange es hält", "Konzentration, Großprojekte und die erste Generation aus der EEG-Förderung.", [c_lor, c_parks, c_vor, c_old])

# free unit-level subsets before the next sections (keeps peak memory low)
import gc
del small, old, last12, new_small, parks; gc.collect()
mem("before 03b"); exec(open(Path(__file__).with_name("03b_extra.py")).read())
for _n in ("df", "act", "hh_small", "hh_all", "ss"):  # nothing after 03b needs unit-level rows (some names come from 03b)
    globals().pop(_n, None)
gc.collect()
exec(open(Path(__file__).with_name("03c_more.py")).read())
if (I / "eeg_compact.parquet").exists() and (I / "betreiber.parquet").exists():  # written by 06_eeg.py
    mem("before 03e"); exec(open(Path(__file__).with_name("03e_money.py")).read()); mem("after 03e")
else:
    print("eeg_compact.parquet or betreiber.parquet missing: run scripts/06_eeg.py to add the EEG money section")
if (I / "outliers.json").exists():  # written by 05_outliers.py, which needs the cache this script creates
    exec(open(Path(__file__).with_name("03d_facts.py")).read())
else:
    print("outliers.json missing: run scripts/05_outliers.py, then this script again")

# ------------------------------------------------------------------ write
lede = (f"{de(n_act / 1e6, 2)} Millionen Solaranlagen mit {de(tot_gw, 0)} Gigawatt: wo sie stehen, wann sie gebaut wurden, wie sie aussehen "
        f"und was erklärt, warum manche Regionen weit vorn liegen. Alle Daten offen, Stand 6. Dezember 2026.")
footer = ("Quellen: Marktstammdatenregister der Bundesnetzagentur (Gesamtdatenexport 06.12.2026, dl-de/by-2-0); Zensus 2022, 100-m-Gitter "
          "(Statistische Ämter des Bundes und der Länder, dl-de/by-2-0); VG250-EW (© GeoBasis-DE / BKG); PLZ-Gebiete © OpenStreetMap-Mitwirkende (ODbL); "
          "DWD Climate Data Center (Globalstrahlung 1991–2020); VGRdL (verfügbares Einkommen 2024); Die Bundeswahlleiterin (Wahlbezirksstatistik BTW 2025); RKI (German Index of Socioeconomic Deprivation, CC BY 4.0); Kraftfahrt-Bundesamt (Fahrzeugbestand FZ1, 1.1.2026); Übertragungsnetzbetreiber via netztransparenz.de (EEG-Jahresabrechnung 2025, Anlagenstamm- und Bewegungsdaten). "
          "Hinweis: Das Register enthält nur gemeldete Anlagen; Standorte kleiner Anlagen sind nur auf Gemeinde-/PLZ-Ebene öffentlich.")
D = {"lede": lede, "footer": footer, "sections": sections}

def clean(o):
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items() if not callable(v)}
    if isinstance(o, list): return [clean(v) for v in o]
    if isinstance(o, (np.integer,)): return int(o)
    if isinstance(o, (np.floating,)): return None if not np.isfinite(o) else float(o)
    if isinstance(o, float) and not np.isfinite(o): return None
    return o
(S / "data.js").write_text("window.DATA=" + json.dumps(clean(D), ensure_ascii=False, separators=(",", ":")) + ";")
print("data.js", round((S / "data.js").stat().st_size / 1e6, 2), "MB")
for s in sections:
    for c in s["charts"]: print("-", c["id"], "|", c["title"])
