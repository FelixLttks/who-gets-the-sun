"""EEG payments 2025 per solar plant + MaStR operators -> data/interim/eeg_solar.parquet, betreiber.parquet.

Inputs (see 00_download.sh): data/raw/eeg/{s,b}_{50hz,amp,ten,tbw}.zip from netztransparenz.de
(EEG-Jahresabrechnung 2025: Anlagenstammdaten and Bewegungsdaten), data/raw/mastr/mastr.zip (Marktakteure_*.xml),
data/interim/mastr/solar (from 01_parse_mastr.py).
"""
import re, zipfile, io
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
R, I = ROOT / "data/raw/eeg", ROOT / "data/interim"
TSO = ["50hz", "amp", "ten", "tbw"]

def norm(c):
    return re.sub(r"[^a-z]", "", re.sub(r"\(.*?\)", "", c.lower()))

def csvs(zname, skip=()):
    with zipfile.ZipFile(R / zname) as z:
        for n in z.namelist():
            if n.lower().endswith(".csv") and not any(s in n for s in skip):
                # files mix UTF-8 and cp1252; only codes and numbers are used, so undecodable bytes in street names are harmless
                with z.open(n) as raw:
                    yield n, io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace")

def read(f, want):
    head = f.readline().rstrip("\n").split(";")
    m = {c: norm(c) for c in head}
    use = [i for i, c in enumerate(head) if m[c] in want]
    for ch in pd.read_csv(f, sep=";", dtype=str, header=None, usecols=use, chunksize=300_000):
        yield ch.rename(columns={i: m[head[i]] for i in use})

# Stage 1 (slow, ~12 min) is cached: the payment files are 1.5 GB of CSV.
STAGE1, STAGE2 = I / "eeg_stage1.parquet", I / "eeg_solar.parquet"
if STAGE2.exists():
    pass
elif STAGE1.exists():
    e = pd.read_parquet(STAGE1)
else:
    # ------------------------------------------------------------ master data (solar only)
    S_WANT = {"eegmastrnr", "eeganlagenschluessel", "plz", "gemeindeschluessel", "installierteleistung", "energietraeger", "inbetriebnahme"}
    st = []
    for t in TSO:
        for n, f in csvs(f"s_{t}.zip"):
            for ch in read(f, S_WANT):
                ch = ch[ch.energietraeger.str.strip() == "9"]
                st.append(ch.assign(tso=t))
    st = pd.concat(st, ignore_index=True).drop(columns="energietraeger")
    st["kw"] = pd.to_numeric(st.installierteleistung.str.replace(".", "", regex=False).str.replace(",", ".", regex=False), errors="coerce")
    st["ibn"] = pd.to_datetime(st.inbetriebnahme, format="%d.%m.%Y", errors="coerce")
    st = st.drop(columns=["installierteleistung", "inbetriebnahme"]).drop_duplicates("eeganlagenschluessel", keep="last")
    print("solar master rows", len(st), "kW", st.kw.sum() / 1e6, "GW")

    # ------------------------------------------------------------ payments, aggregated per plant x form
    B_WANT = {"eegmastrnr", "eeganlagenschluessel", "veraeusserungsform", "verguetungskategorie", "strommenge", "eegzahlung"}
    keys = set(st.eeganlagenschluessel)
    agg = []
    for t in TSO:
        for n, f in csvs(f"b_{t}.zip"):
            for ch in read(f, B_WANT):
                ch = ch[ch.eeganlagenschluessel.isin(keys)]
                if ch.empty: continue
                for c in ["strommenge", "eegzahlung"]:
                    ch[c] = pd.to_numeric(ch[c].str.replace(".", "", regex=False).str.replace(",", ".", regex=False), errors="coerce").fillna(0)
                ch["form"] = pd.to_numeric(ch.veraeusserungsform, errors="coerce").fillna(5).astype(int)
                ch["aus"] = ch.verguetungskategorie.str.contains("aMW", na=False)  # Wertersatz for plants past 20 years
                agg.append(ch.groupby(["eeganlagenschluessel", "form", "aus"]).agg(m=("strommenge", "sum"), z=("eegzahlung", "sum")).reset_index())
            print(t, n, flush=True)
    b = pd.concat(agg).groupby(["eeganlagenschluessel", "form", "aus"]).sum().reset_index()
    b["col"] = np.where(b.aus, "aus", "f" + b.form.astype(str))
    w = b.pivot_table(index="eeganlagenschluessel", columns="col", values=["m", "z"], aggfunc="sum", fill_value=0)
    w.columns = [f"{a}_{c}" for a, c in w.columns]
    e = st.set_index("eeganlagenschluessel").join(w, how="inner").reset_index()
    print("plants with payments", len(e), "EUR", w.filter(like="z_").sum().round(-6).to_dict())
    for c in ["plz", "gemeindeschluessel", "tso", "eegmastrnr"]:
        e[c] = e[c].astype("category")
    e.to_parquet(STAGE1, index=False)
    del st, keys, agg, b, w

# ------------------------------------------------------------ join to MaStR units (Gemeinde, operator, type)
import pyarrow as pa, pyarrow.dataset as ds, pyarrow.compute as pc, pyarrow.parquet as pq, gc
if not STAGE2.exists():
    # read the 6.7 M MaStR units file by file, keep only units with an EEG number, dictionary-encode strings (memory)
    parts = []
    for frag in ds.dataset(I / "mastr/solar").get_fragments():
        t_ = frag.to_table(columns=["EegMaStRNummer", "Gemeindeschluessel", "AnlagenbetreiberMastrNummer", "ArtDerSolaranlage", "Bruttoleistung"])
        t_ = t_.filter(pc.is_valid(t_["EegMaStRNummer"]))
        d_ = t_.to_pandas()
        d_["kwu"] = pd.to_numeric(d_.pop("Bruttoleistung"), errors="coerce").astype("float32")
        parts.append(d_.astype({c: "category" for c in ["Gemeindeschluessel", "AnlagenbetreiberMastrNummer", "ArtDerSolaranlage"]}))
    u = pd.concat(parts, ignore_index=True); del parts; gc.collect()
    for c in ["Gemeindeschluessel", "AnlagenbetreiberMastrNummer", "ArtDerSolaranlage"]:
        u[c] = u[c].astype(object).astype("category")
    u = u.sort_values("kwu", ascending=False).drop_duplicates("EegMaStRNummer").set_index("EegMaStRNummer")
    u = u.rename(columns={"Gemeindeschluessel": "ags_m", "AnlagenbetreiberMastrNummer": "betreiber", "ArtDerSolaranlage": "art", "kwu": "kw_m"})
    e = e.merge(u, left_on=e.eegmastrnr.astype(object), right_index=True, how="left").drop(columns="key_0", errors="ignore"); del u; gc.collect()
    print("matched to MaStR", e.ags_m.notna().mean(), "of plants;", (e.ags_m.notna() * e.filter(like="z_").sum(axis=1)).sum() / e.filter(like="z_").sum(axis=1).sum(), "of EUR")
    for c in ["ags_m", "betreiber", "art"]:
        e[c] = e[c].astype("category")
    e.to_parquet(I / "eeg_solar.parquet", index=False)

# ------------------------------------------------------------ operators (Marktakteure)
TAGS = {"MastrNummer", "Personenart", "Postleitzahl", "Ort", "Land", "Rechtsform", "Firmenname", "Marktfunktion"}
def parse_akteure(name):
    rows = []
    with zipfile.ZipFile(ROOT / "data/raw/mastr/mastr.zip") as z, z.open(name) as f:
        depth, root = 0, None
        for ev, el in ET.iterparse(f, events=("start", "end")):
            if ev == "start":
                depth += 1
                if root is None: root = el
                continue
            depth -= 1
            if depth == 1:
                rows.append({c.tag: c.text for c in el if c.tag in TAGS}); root.clear()
    return pd.DataFrame(rows)

# ------------------------------------------------------------ compact table for 03e_money.py (one row per plant, only what the charts need)
MW_SOLAR = 0.04508  # Jahresmarktwert Solar 2025, EUR/kWh (netztransparenz.de)
def build_compact():
    gem_ok = set(pd.read_parquet(I / "geo_gem.parquet", columns=["AGS"]).AGS)
    p2a = pd.read_parquet(I / "plz_to_ags.parquet").set_index("plz").ags
    kat = pd.read_parquet(I / "katalogwerte.parquet"); lut = dict(zip(kat.Id, kat.Wert))
    pf = pq.ParquetFile(STAGE2)
    cols = [c for c in pf.schema_arrow.names if c[:2] in ("z_", "m_")] + ["plz", "gemeindeschluessel", "ags_m", "betreiber", "art", "kw", "ibn"]
    parts = []
    for bt in pf.iter_batches(batch_size=500_000, columns=cols):  # batches keep the peak low
        # batch dictionaries are not unique; decode to plain strings first
        d = pd.DataFrame({n: (c.dictionary_decode() if pa.types.is_dictionary(c.type) else c).to_pandas() for n, c in zip(bt.schema.names, bt.columns)})
        g = lambda c: d[c] if c in d else 0.0
        out = pd.DataFrame({"kw": d.kw.astype("float32"), "jahr": d.ibn.dt.year.astype("Int16")})
        out["brutto"] = d.filter(like="z_").sum(axis=1).astype("float32")  # everything paid under the EEG in 2025
        out["kwh"] = (g("m_f1") + g("m_f2") + g("m_f4")).astype("float32")  # fed-in energy: tariff, market premium, fallback tariff
        # support = what the market value does not cover: premiums, plus tariff payments minus the market value of the energy the TSOs sell.
        # Sonstiges (avoided grid fees, Wertersatz for plants past 20 years) is not support and left out.
        out["netto"] = (g("z_f2") + g("z_f3") + (g("z_f1") - g("m_f1") * MW_SOLAR) + (g("z_f4") - g("m_f4") * MW_SOLAR)).clip(lower=0).astype("float32")
        ags = d.ags_m.astype(object)
        ags = ags.where(ags.isin(gem_ok), d.gemeindeschluessel.astype(object))
        out["ags"] = ags.where(ags.isin(gem_ok), d.plz.astype(object).map(p2a))
        art = d.art.astype(object).map(lut)
        out["frei"] = (art.notna() & ~art.fillna("").str.contains("Gebäude|Steckerfertige")) | (art.isna() & (d.kw > 750))
        out["betreiber"] = d.betreiber.astype(object).where(out.frei)  # operator only needed for ground-mounted plants
        parts.append(out)
    e = pd.concat(parts, ignore_index=True)
    e["ags"] = e.ags.astype("category"); e["betreiber"] = e.betreiber.astype("category")
    e.to_parquet(I / "eeg_compact.parquet", index=False)
    print("compact", len(e), "rows; netto", round(e.netto.sum() / 1e9, 2), "bn EUR")

if __name__ == "__main__":
    from multiprocessing import Pool
    with zipfile.ZipFile(ROOT / "data/raw/mastr/mastr.zip") as z:
        names = [n for n in z.namelist() if re.fullmatch(r"Marktakteure(_\d+)?\.xml", n)]
    if not (I / "betreiber.parquet").exists():
        need = set(pq.read_table(STAGE2, columns=["betreiber"]).column(0).to_pandas().dropna().astype(str))
        out = []
        with Pool(2) as pool:  # each worker holds one XML file; 4 ran out of memory
            for d in pool.imap_unordered(parse_akteure, names):
                out.append(d[d.MastrNummer.isin(need)])
        a = pd.concat(out, ignore_index=True).astype("string")
        print("operators", len(a), "of", len(need))
        a.to_parquet(I / "betreiber.parquet", index=False)
    build_compact()
