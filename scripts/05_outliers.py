"""Outlier search -> data/interim/outliers.json (read by 03d_facts.py).

Three kinds of outliers, at municipality (Gemeinde) and district (Kreis) level:
1. "Everything points to X, but it is Y": cross-validated gradient boosting predicts each solar metric from ~30
   structural covariates; outliers are robust-z residuals. The k most similar places (nearest neighbours in
   covariate space) make the expectation tangible.
2. Loners: Local Outlier Factor in the joint space of covariates and solar metrics.
3. Small far-off groups: single-linkage clusters of 2-4 districts that are close to each other and far from all others.
Plus 4. one-year spikes: municipalities where one year accounts for an extreme share of all rooftop units.
"""
import json
from pathlib import Path
import numpy as np, pandas as pd, geopandas as gpd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.model_selection import cross_val_predict, KFold
from sklearn.neighbors import NearestNeighbors, LocalOutlierFactor
from scipy.cluster.hierarchy import linkage

ROOT = Path(__file__).resolve().parents[1]
I = ROOT / "data/interim"
EAST = {"12", "13", "14", "15", "16"}

# ---------------------------------------------------------------- units
if not (I / "solar_compact.parquet").exists():
    raise SystemExit("data/interim/solar_compact.parquet missing: run scripts/03_analysis.py once first")
d = pd.read_parquet(I / "solar_compact.parquet", columns=["kw", "ibn", "speicher", "Gemeindeschluessel", "Postleitzahl", "EinheitBetriebsstatus", "ArtDerSolaranlage"])
d = d[d.EinheitBetriebsstatus.astype(str).isin(["In Betrieb", "Vorübergehend stillgelegt"]) & (d.kw > 0)]
art = d.ArtDerSolaranlage.astype(str)
d["seg"] = np.where(art.str.contains("Steckerfertige"), "balkon", np.where(art.str.contains("Gebäude"), np.where(d.kw <= 30, "dk", "dg"), "frei"))
gem = gpd.read_parquet(I / "geo_gem.parquet").drop(columns="geometry")
p2a = pd.read_parquet(I / "plz_to_ags.parquet").set_index("plz").ags
ags = d.Gemeindeschluessel.astype(object)
ags = ags.where(ags.isin(set(gem.AGS)), d.Postleitzahl.astype(object).map(p2a))
d = pd.DataFrame({"ags": ags.values, "seg": d.seg.values, "kw": d.kw.values, "year": d.ibn.dt.year.values, "speicher": d.speicher.values})
d = d.dropna(subset=["ags"])

def targets(key):
    dk, roof = d.seg == "dk", d.seg.isin(["dk", "dg"])
    kk = d.ags.str[:5] if key == "krs" else d.ags
    t = pd.DataFrame({
        "kw_roof": d[roof].groupby(kk[roof]).kw.sum(),
        "kw_roof20": d[roof & (d.year < 2020)].groupby(kk[roof & (d.year < 2020)]).kw.sum(),
        "n_dk": d[dk].groupby(kk[dk]).size(),
        "n_dk_sp": d[dk & d.speicher].groupby(kk[dk & d.speicher]).size(),
        "n_roof": d[roof].groupby(kk[roof]).size(),
        "n_balkon": d[d.seg == "balkon"].groupby(kk[d.seg == "balkon"]).size(),
        "kw_frei": d[d.seg == "frei"].groupby(kk[d.seg == "frei"]).kw.sum(),
    }).fillna(0)
    return t

# ---------------------------------------------------------------- covariates
eg = pd.read_parquet(I / "extra_gem.parquet"); ek = pd.read_parquet(I / "extra_krs.parquet")
krs = gpd.read_parquet(I / "geo_krs.parquet").drop(columns="geometry").set_index("AGS")
G = gem.set_index("AGS").join(eg).join(targets("gem"))
G["krs"] = G.index.str[:5]
G["einkommen"] = G.krs.map(krs.einkommen)
G["bev_share"] = G.krs.map(ek.bev / ek.pkw)
K = krs.join(ek.drop(columns=[c for c in ek.columns if c in krs.columns])).join(targets("krs"))
K["bev_share"] = K.bev / K.pkw
for T in (G, K):
    T["pop"] = T.EWZ.astype("float64")
    T["ldichte"] = np.log10(T["pop"] / T.KFL)
    T["ost"] = T.index.str[:2].isin(EAST).astype(float)
    T["w_dach"] = 1000 * T.kw_roof / T["pop"]
    T["balkon_1000"] = 1000 * T.n_balkon / T["pop"]
    T["speicher_quote"] = T.n_dk_sp / T.n_dk
    T["avg_kw"] = T.kw_roof / T.n_roof
    T["wachstum"] = T.kw_roof / T.kw_roof20
    T["w_frei"] = 1000 * T.kw_frei / T["pop"]
    T["anlagen_100geb"] = 100 * T.n_dk / T.gebaeude_wohn

X_COLS = ["anteil_efh", "eigentuemerquote", "ldichte", "strahlung", "alter", "anteil_vor1949", "anteil_ab2000", "anteil_wp_heizung",
          "anteil_gas", "anteil_oel", "anteil_fernwaerme", "ost", "katholisch", "evangelisch", "miete_qm", "auslaender", "hh_groesse",
          "wfl_kopf", "ab67", "kinder", "gisd", "einkommen", "wahl_CDU", "wahl_SPD", "wahl_GRUENE", "wahl_AFD", "wahl_LINKE", "wahl_BSW", "wahl_FDP"]
X_DE = {"anteil_efh": "Einfamilienhaus-Anteil", "eigentuemerquote": "Eigentümerquote", "ldichte": "Bebauungsdichte", "strahlung": "Sonneneinstrahlung",
        "alter": "Durchschnittsalter", "anteil_vor1949": "Altbau-Anteil", "anteil_ab2000": "Neubau-Anteil", "anteil_wp_heizung": "Wärmepumpen",
        "anteil_gas": "Gasheizungen", "anteil_oel": "Ölheizungen", "anteil_fernwaerme": "Fernwärme", "ost": "Ost/West", "katholisch": "Katholikenanteil",
        "evangelisch": "Evangelische", "miete_qm": "Miete pro m²", "auslaender": "Ausländeranteil", "hh_groesse": "Haushaltsgröße",
        "wfl_kopf": "Wohnfläche pro Kopf", "ab67": "Anteil ab 67", "kinder": "Kinderanteil", "gisd": "soziale Benachteiligung", "einkommen": "Einkommen",
        "wahl_CDU": "Union-Anteil", "wahl_SPD": "SPD-Anteil", "wahl_GRUENE": "Grünen-Anteil", "wahl_AFD": "AfD-Anteil", "wahl_LINKE": "Linken-Anteil",
        "wahl_BSW": "BSW-Anteil", "wahl_FDP": "FDP-Anteil", "w_dach": "Dach-Solar pro Kopf", "balkon_1000": "Balkonkraftwerke pro Kopf",
        "speicher_quote": "Speicherquote", "avg_kw": "Anlagengröße", "wachstum": "Wachstum seit 2020", "w_frei": "Freiflächen-Solar pro Kopf",
        "anlagen_100geb": "Anlagen je Wohngebäude", "bev_share": "E-Auto-Anteil"}
Y = {"w_dach": "log", "balkon_1000": "log1p", "speicher_quote": "lin", "avg_kw": "log", "wachstum": "log"}
def tf(v, how): return np.log(v) if how == "log" else np.log1p(v) if how == "log1p" else v
def itf(v, how): return np.exp(v) if how == "log" else np.expm1(v) if how == "log1p" else v

Gm = G[(G["pop"] >= 3000) & (G.n_dk >= 100) & (G.kw_roof20 > 0)].dropna(subset=X_COLS + list(Y)).copy()
print("Gemeinden in model", len(Gm))
Xs = ((Gm[X_COLS] - Gm[X_COLS].mean()) / Gm[X_COLS].std()).values
nn = NearestNeighbors(n_neighbors=11).fit(Xs)
_, nbr = nn.kneighbors(Xs)
nbr = nbr[:, 1:]
names = Gm.GEN.values; kn = krs.GEN.to_dict()
def label(i): a = Gm.index[i]; return f"{names[i]} ({kn.get(a[:5], '')})" if names[i] != kn.get(a[:5]) else names[i]

out = {"resid": [], "loners_gem": [], "loners_krs": [], "groups": [], "spikes": [], "scatter": {}}
for y, how in Y.items():
    yt = tf(Gm[y].values, how)
    pred = cross_val_predict(HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, min_samples_leaf=30, random_state=0),
                             Xs, yt, cv=KFold(5, shuffle=True, random_state=0))
    res = yt - pred
    mad = 1.4826 * np.median(np.abs(res - np.median(res)))
    z = (res - np.median(res)) / mad
    r2 = 1 - ((yt - pred) ** 2).sum() / ((yt - yt.mean()) ** 2).sum()
    print(f"\n== {y}: CV R² {r2:.2f}")
    order = np.argsort(-np.abs(z))
    for i in order[:8]:
        nb_med = np.median(Gm[y].values[nbr[i]])
        print(f"  z={z[i]:+.1f}  {label(i):40s} actual {Gm[y].values[i]:.3g}  expected {itf(pred[i], how):.3g}  twins-median {nb_med:.3g}  twins: {', '.join(label(j) for j in nbr[i][:3])}")
    out.setdefault("z_all", {})[y] = dict(zip(Gm.index, np.round(z, 2).tolist()))
    for i in order[:6]:
        out["resid"].append({"metric": y, "metric_de": X_DE[y], "ags": Gm.index[i], "name": label(i), "z": round(float(z[i]), 2), "actual": float(Gm[y].values[i]),
                             "expected": float(itf(pred[i], how)), "twins_median": float(np.median(Gm[y].values[nbr[i]])),
                             "twins": [label(j) for j in nbr[i][:3]], "pop": float(Gm["pop"].values[i]), "r2": round(float(r2), 2)})
    if y == "w_dach":
        out["scatter"] = {"expected": itf(pred, how).round(1).tolist(), "actual": Gm[y].round(1).tolist(), "z": z.round(2).tolist(),
                          "name": [label(i) for i in range(len(Gm))], "pop": Gm["pop"].tolist(), "r2": round(float(r2), 2)}

# ---------------------------------------------------------------- 2. loners (LOF) in joint space
J_COLS = X_COLS + ["w_dach", "balkon_1000", "speicher_quote", "avg_kw", "wachstum", "w_frei", "anlagen_100geb", "bev_share"]
def joint(T):
    A = T[J_COLS].copy()
    for c in ["w_dach", "avg_kw", "wachstum"]: A[c] = np.log(A[c])
    for c in ["balkon_1000", "w_frei"]: A[c] = np.log1p(A[c])
    A = A.replace([np.inf, -np.inf], np.nan).dropna(axis=1, thresh=int(0.95 * len(A))).dropna()
    return A, (A - A.mean()) / A.std()
def loners(T, key, k, top, lab):
    A, Z = joint(T)
    lof = LocalOutlierFactor(n_neighbors=k).fit(Z.values)
    score = -lof.negative_outlier_factor_
    nnj = NearestNeighbors(n_neighbors=k + 1).fit(Z.values); dist, nb = nnj.kneighbors(Z.values)
    print(f"\n== loners {key} ({len(A)})")
    for i in np.argsort(-score)[:top]:
        dev = (Z.values[i] - Z.values[nb[i, 1:]].mean(0))
        feats = np.argsort(-np.abs(dev))[:4]
        why = [{"feat": Z.columns[f], "feat_de": X_DE.get(Z.columns[f], Z.columns[f]), "value": float(T.loc[A.index[i], Z.columns[f]]),
                "median": float(T[Z.columns[f]].median()), "pctl": float((T[Z.columns[f]] < T.loc[A.index[i], Z.columns[f]]).mean())} for f in feats]
        rec = {"ags": A.index[i], "name": lab(A.index[i]), "lof": round(float(score[i]), 2), "nearest": lab(A.index[nb[i, 1]]), "why": why}
        print(f"  LOF {score[i]:.2f} {rec['name']:35s} nearest {rec['nearest']:25s} " + "; ".join(f"{w['feat_de']}={w['value']:.3g} (P{100 * w['pctl']:.0f})" for w in why))
        out["loners_" + key].append(rec)
    return A, Z
labG = lambda a: f"{G.GEN[a]} ({kn.get(a[:5], '')})" if G.GEN[a] != kn.get(a[:5]) else G.GEN[a]
labK = lambda a: f"{krs.GEN[a]}" + (" (Stadt)" if krs.BEZ[a] == "Kreisfreie Stadt" and (krs.GEN == krs.GEN[a]).sum() > 1 else "")
loners(G[(G["pop"] >= 3000) & (G.n_dk >= 100)].assign(wachstum=lambda t: t.wachstum.replace(np.inf, np.nan)), "gem", 20, 12, labG)
AK, ZK = loners(K, "krs", 10, 10, labK)

# ---------------------------------------------------------------- 3. small far-off groups of Kreise
L = linkage(ZK.values, method="single")
n = len(ZK); members = {i: [i] for i in range(n)}
for step, (a, b, h, _) in enumerate(L):
    members[n + step] = members[int(a)] + members[int(b)]
# for each merge creating a cluster of 2-4, find height at which it later merges with anything else
parent_h = {}
for step, (a, b, h, _) in enumerate(L):
    parent_h[int(a)] = h; parent_h[int(b)] = h
cands = []
for step, (a, b, h, _) in enumerate(L):
    cid = n + step; m = members[cid]
    if 2 <= len(m) <= 4 and cid in parent_h:
        cands.append((parent_h[cid] / h, h, parent_h[cid], [ZK.index[i] for i in m]))
cands.sort(key=lambda t: -t[0])
print("\n== isolated small groups of Kreise (gap ratio, internal, to-rest)")
med_nn = np.median(NearestNeighbors(n_neighbors=2).fit(ZK.values).kneighbors(ZK.values)[0][:, 1])
for ratio, h, ph, m in cands[:10]:
    sub = ZK.loc[m]; common = (sub.mean() / 1).abs().sort_values(ascending=False).index[:5]
    print(f"  ratio {ratio:.2f} internal {h:.2f} rest {ph:.2f} (median nn {med_nn:.2f}): {[labK(a) for a in m]}  shared: " +
          "; ".join(f"{X_DE.get(c, c)} {sub[c].mean():+.1f}σ" for c in common))
    out["groups"].append({"members": [labK(a) for a in m], "ags": m, "ratio": round(float(ratio), 2), "internal": round(float(h), 2), "to_rest": round(float(ph), 2),
                          "median_nn": round(float(med_nn), 2),
                          "shared": [{"feat": c, "feat_de": X_DE.get(c, c), "z": round(float(sub[c].mean()), 2),
                                      "values": [float(K.loc[a, c]) for a in m], "median": float(K[c].median()),
                                      "pctl": [float((K[c] < K.loc[a, c]).mean()) for a in m]} for c in common]})

# ---------------------------------------------------------------- 4. one-year spikes
dk = d[(d.seg == "dk") & d.year.between(2000, 2026)]
yc = dk.groupby(["ags", "year"]).size().unstack(fill_value=0)
nat = yc.sum() / yc.values.sum()
yc = yc[yc.sum(1) >= 150]
share = yc.div(yc.sum(1), axis=0)
ratio = share / nat
best = ratio.stack().rename("ratio").reset_index()
best["n"] = [yc.at[a, y] for a, y in zip(best.ags, best.year)]
best["share"] = [share.at[a, y] for a, y in zip(best.ags, best.year)]
best["nat"] = best.year.map(nat)
best = best[best.n >= 40].sort_values("ratio", ascending=False).drop_duplicates("ags")
print("\n== one-year spikes")
for _, b in best.head(10).iterrows():
    print(f"  {labG(b.ags):35s} {int(b.year)}: {int(b.n)} of {int(yc.loc[b.ags].sum())} units ({b.share:.0%}, nat {b.nat:.1%}) ratio {b.ratio:.1f}")
    out["spikes"].append({"ags": b.ags, "name": labG(b.ags), "year": int(b.year), "n": int(b.n), "total": int(yc.loc[b.ags].sum()),
                          "share": float(b.share), "nat": float(b.nat), "ratio": float(b.ratio), "series": yc.loc[b.ags].tolist(), "years": [int(v) for v in yc.columns]})

out["names"] = {a: label(i) for i, a in enumerate(Gm.index)}
out["vals"] = {y: dict(zip(Gm.index, Gm[y].round(4).tolist())) for y in Y}
(I / "outliers.json").write_text(json.dumps(out, ensure_ascii=False, default=float))
print("\nwrote outliers.json")
