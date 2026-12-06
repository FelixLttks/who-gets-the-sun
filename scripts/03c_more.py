# More covariates: religion, rent, foreigners, household size, living space, age, GISD, e-cars, wind, storage.
# exec'd from 03_analysis.py after 03b_extra.py (shares namespace).
# ruff: noqa: F821
ep = pd.read_parquet(I / "extra_plz.parquet"); eg = pd.read_parquet(I / "extra_gem.parquet"); ek = pd.read_parquet(I / "extra_krs.parquet")
SRC_X = "Zensus 2022; RKI (GISD 2023); KBA (FZ1, 1.1.2026); Marktstammdatenregister"

# turnout per Gemeinde from Wahlbezirksstatistik
_wb = pd.read_csv(ROOT / "data/raw/aux/x/btw25_wbz_ergebnisse.csv", sep=";", skiprows=4, dtype=str, encoding="utf-8-sig",
                  usecols=["Land", "Regierungsbezirk", "Kreis", "Gemeinde", "Wahlberechtigte (A)", "Wählende (B)"])
_wb["ags"] = _wb.Land + _wb.Regierungsbezirk + _wb.Kreis + _wb.Gemeinde
_wb["Wahlberechtigte"] = pd.to_numeric(_wb["Wahlberechtigte (A)"], errors="coerce"); _wb["Waehlende"] = pd.to_numeric(_wb["Wählende (B)"], errors="coerce")
wb_t = _wb.groupby("ags")[["Wahlberechtigte", "Waehlende"]].sum()
turn = (wb_t.Waehlende / wb_t.Wahlberechtigte).where(lambda s: s.between(0.4, 1))

# ---------- PLZ panel with all covariates
P = plz.merge(ep, left_on="plz", right_index=True, how="left").copy()
P = P[(P["pop"] >= 1000) & (P.w_dach > 0)]
P["ags"] = P.plz.map(p2a); P["krs"] = P.ags.str[:5]
kx = krs.set_index("AGS").join(ek[["pkw", "bev", "kw_wind"]])
P["einkommen"] = P.krs.map(kx.einkommen)
P["bev_1000"] = P.krs.map(1000 * kx.bev / kx["pop"])
gx = gem.set_index("AGS")
for v in ["wahl_AFD", "wahl_GRUENE", "wahl_CDU", "wahl_SPD", "wahl_LINKE", "wahl_BSW"]:
    P[v] = P.ags.map(gx[v])
P["wahlbeteiligung"] = P.ags.map(turn)
P["ldichte"] = np.log10(P.dichte)
P["y"] = np.log(P.w_dach)
P["ost"] = P.ags.str[:2].isin(EAST).astype(float)
VARS = {"katholisch": "Katholikenanteil", "evangelisch": "Anteil Evangelische", "miete_qm": "Nettokaltmiete pro m²", "hh_groesse": "Haushaltsgröße", "wfl_kopf": "Wohnfläche pro Kopf", "ab67": "Anteil ab 67 Jahren", "kinder": "Anteil unter 18 Jahren",
        "gisd": "Soziale Benachteiligung (GISD)", "alter": "Durchschnittsalter", "anteil_wp_heizung": "Wärmepumpen-Heizung", "anteil_oel": "Ölheizung",
        "anteil_fernwaerme": "Fernwärme", "anteil_gas": "Gasheizung", "anteil_ab2000": "Neubauten ab 2000", "anteil_vor1949": "Altbau vor 1949",
        "strahlung": "Sonneneinstrahlung", "einkommen": "Einkommen (Kreis)", "bev_1000": "E-Autos pro Kopf (Kreis)",
        "wahlbeteiligung": "Wahlbeteiligung", "wahl_AFD": "AfD", "wahl_GRUENE": "Grüne", "wahl_CDU": "CDU/CSU", "wahl_SPD": "SPD", "wahl_LINKE": "Linke", "wahl_BSW": "BSW"}
CTRL = ["anteil_efh", "eigentuemerquote", "ldichte", "strahlung"]
from scipy.stats import rankdata
def resid(y_, Xc):
    Xc = np.column_stack([np.ones(len(Xc)), Xc]); b, *_ = np.linalg.lstsq(Xc, y_, rcond=None); return y_ - Xc @ b
rows_b = []
for v, nm in VARS.items():
    ctrl = [c for c in CTRL if c != v]
    d_ = P.dropna(subset=[v, "y"] + ctrl)
    ry, rv = rankdata(d_.y), rankdata(d_[v])
    rho = np.corrcoef(ry, rv)[0, 1]
    Xc = np.column_stack([rankdata(d_[c]) for c in ctrl])
    prho = np.corrcoef(resid(ry, Xc), resid(rv, Xc))[0, 1]
    rows_b.append((nm, rho, prho, len(d_)))
rows_b.sort(key=lambda t: -t[1])
c_baro = {"id": "barometer", "type": "ranking", "mode": "dots", "wide": True, "colors": ["var(--base)", "var(--s5)"], "names": ["roh", "bereinigt"],
          "title": "PLACEHOLDER", "subtitle": "Rangkorrelation (Spearman) jedes Merkmals mit der Dach-Solarleistung pro Kopf, über 7.000 PLZ-Gebiete. Bereinigt: bei gleichem Einfamilienhaus-Anteil, gleicher Eigentümerquote, Bebauungsdichte und Sonneneinstrahlung",
          "legend": [{"label": "roh", "color": "var(--base)", "kind": "dot"}, {"label": "bereinigt um Wohnform, Dichte und Sonne", "color": "var(--s5)", "kind": "dot"}],
          "rows": [{"label": nm, "values": [r(a, 2), r(b, 2)], "valueLabel": f"{de(a, 2)} → {de(b, 2)}",
                    "tip": [{"value": de(a, 2), "label": "roh"}, {"value": de(b, 2), "label": "bereinigt"}, {"value": de(n_), "label": "PLZ-Gebiete"}]} for nm, a, b, n_ in rows_b],
          "xFmt": "d1", "xMin": -0.8, "xMax": 0.8, "ref": 0, "labelW": 230, "rowH": 22,
          "note": "−1 = perfekt gegenläufig, 0 = kein Zusammenhang, +1 = perfekt gleichläufig. Viele Merkmale wirken roh stark, weil sie nur anzeigen, ob ein Gebiet städtisch oder ländlich ist. "
                  "Der lila Punkt zeigt, was übrig bleibt, wenn man das herausrechnet. Kreis-Merkmale (Einkommen, E-Autos) gelten für alle PLZ eines Kreises.",
          "source": f"{SRC_M}; {SRC_Z}; RKI GISD; KBA; VGRdL; Bundeswahlleiterin; DWD"}
adj_sorted = sorted(rows_b, key=lambda t: -t[2])
_top = [t[0] for t in adj_sorted if t[0] != "Sonneneinstrahlung"][:3]
c_baro["title"] = ("Rechnet man die Wohnform heraus, schrumpfen fast alle Zusammenhänge. Übrig bleiben Sonne, Familien mit Kindern und Unionswähler"
                   if set(_top) == {"CDU/CSU", "Haushaltsgröße", "Anteil unter 18 Jahren"} else
                   f"Rechnet man die Wohnform heraus, schrumpfen fast alle Zusammenhänge. Übrig bleiben Sonne, {_top[0]}, {_top[1]} und {_top[2]}")

# ---------- deciles raw vs adjusted for selected variables (Gemeinde residuals from structural model)
G = gm.merge(eg, left_on="AGS", right_index=True, how="left")
G["wahlbeteiligung"] = G.AGS.map(turn)
mod_s = smf.wls("y ~ anteil_efh + eigentuemerquote + ldichte + ost + strahlung", data=G, weights=np.sqrt(G["pop"])).fit()
G["res_s"] = mod_s.resid
sel = {"katholisch": "Katholikenanteil", "miete_qm": "Kaltmiete pro m²", "gisd": "Soziale Benachteiligung",
       "hh_groesse": "Haushaltsgröße", "ab67": "Anteil ab 67", "wahlbeteiligung": "Wahlbeteiligung", "wfl_kopf": "Wohnfläche pro Kopf"}
pans = []
for v, nm in sel.items():
    d_ = G.dropna(subset=[v])
    d_ = d_.assign(bin=pd.qcut(d_[v].rank(method="first"), 10, labels=False))
    g_ = d_.groupby("bin")
    raw_ = g_.apply(lambda s: np.average(s.w_dach, weights=s["pop"]), include_groups=False) / np.average(d_.w_dach, weights=d_["pop"]) - 1
    adj_ = np.exp(g_.apply(lambda s: np.average(s.res_s, weights=s["pop"]), include_groups=False)) - 1
    med_ = g_[v].median()  # typical value in the lowest and the highest group, shown at the ends of the x axis
    f_ = (lambda x: pct(x)) if v in ("katholisch", "auslaender", "ab67", "wahlbeteiligung") else (lambda x: de(x, 1))
    if v == "gisd": f_ = lambda x: "Index " + de(x, 2)
    if v == "miete_qm": f_ = lambda x: de(x, 1) + " €/m²"
    if v == "hh_groesse": f_ = lambda x: de(x, 1) + " Pers."
    if v == "wfl_kopf": f_ = lambda x: de(x, 0) + " m²"
    sg_ = lambda x: ("+" if x > 0 else "") + pct(x)
    pans.append({"title": nm, "sub": f"Höchste Gruppe: roh {sg_(raw_.iloc[-1])}, bereinigt {sg_(adj_.iloc[-1])}", "xl": [f_(med_.iloc[0]), f_(med_.iloc[-1])],
                 "series": [{"name": "roh", "color": "var(--base)", "width": 2, "values": r(raw_.values)}, {"name": "bereinigt", "color": "var(--s5)", "width": 2.2, "values": r(adj_.values)}]})
kat = next(p_ for p_ in pans if p_["title"] == "Katholikenanteil")
kat_raw, kat_adj = (pct(abs(v_)) + (" mehr" if v_ > 0 else " weniger") for v_ in (kat["series"][0]["values"][-1], kat["series"][1]["values"][-1]))
c_dec = {"id": "gesellschaft", "type": "multiples", "xTime": False, "wide": True, "x": list(range(1, 11)), "xTicks": [1, 5, 10], "yFmt": "spct", "yMin": -0.8, "yMax": 2.0, "ref": 0, "endValues": "right",
         "title": f"Katholische Gemeinden haben {('+' if kat['series'][0]['values'][-1] > 0 else '') + pct(kat['series'][0]['values'][-1])} Dach-Solar, bereinigt {('+' if kat['series'][1]['values'][-1] > 0 else '') + pct(kat['series'][1]['values'][-1])}",
         "subtitle": "So liest man ein Kästchen: Die Gemeinden werden nach einem Merkmal in zehn gleich große Gruppen sortiert, links der niedrigste Wert, rechts der höchste. Die Linien zeigen, wie weit das Dach-Solar pro Kopf jeder Gruppe über oder unter dem Schnitt liegt (gestrichelt = Schnitt).",
         "legend": [{"label": "roh: tatsächlicher Wert", "color": "var(--base)", "kind": "line"}, {"label": "bereinigt: verglichen mit Gemeinden gleicher Wohnform, Dichte, Sonne und Ost/West", "color": "var(--s5)", "kind": "line"}],
         "panels": pans, "source": f"{SRC_Z}; RKI GISD 2023; Bundeswahlleiterin; {SRC_M}",
         "note": f"Beispiel Katholikenanteil: Im katholischsten Zehntel der Gemeinden (typisch {kat['xl'][1]} katholisch) steht {kat_raw} Dach-Solar pro Kopf als im Schnitt. Diese Orte sind aber meist ländlich, sonnig und voller Einfamilienhäuser. Vergleicht man sie mit Gemeinden, die darin gleich sind, bleiben {kat_adj}. Nur dieser Rest könnte mit der Konfession selbst zu tun haben. Unter der Achse: typischer Wert in der niedrigsten und der höchsten Gruppe. GISD = German Index of Socioeconomic Deprivation des RKI (Bildung, Beschäftigung, Einkommen; hoch = benachteiligt). Wahlbeteiligung aus Urnen- und Briefwahlbezirken der Gemeinde (Näherung)."}

# ---------- E-cars vs PV (Kreis)
kx2 = kx.dropna(subset=["bev"]).copy()
kx2["bev_1000"] = 1000 * kx2.bev / kx2["pop"]; kx2["bev_share"] = kx2.bev / kx2.pkw
r_ev = np.corrcoef(np.log(kx2.w_dach), np.log(kx2.bev_share))[0, 1]
labs_ev = set(kx2.nlargest(3, "bev_share").index) | set(kx2.nlargest(2, "w_dach").index) | set(kx2.nsmallest(2, "bev_share").index)
c_ev = {"id": "eauto", "type": "scatter", "sizeBy": True, "maxR": 16, "xLog": True,
        "title": f"Solar und E-Auto: kaum Zusammenhang auf Kreisebene (r = {de(r_ev, 2)})" if abs(r_ev) < 0.3 else f"Wo Solar ist, fahren mehr E-Autos (r = {de(r_ev, 2)})",
        "subtitle": "Kreise: Dach-Solarleistung pro Kopf vs. Anteil batterieelektrischer Autos am Pkw-Bestand (1.1.2026)",
        "legend": [{"label": "Landkreis", "color": "var(--s2)", "kind": "dot"}, {"label": "Kreisfreie Stadt", "color": "var(--s1)", "kind": "dot"}],
        "groups": [{"color": "var(--s2)"}, {"color": "var(--s1)"}],
        "points": [{"x": r(a, 0), "y": r(b, 4), "r": r(p_, 0), "g": int(bz == "Kreisfreie Stadt"), "label": n_, "show": ag in labs_ev,
                    "extra": [{"value": de(c_, 1), "label": "E-Autos je 1.000 EW"}]}
                   for ag, a, b, p_, bz, n_, c_ in zip(kx2.index, kx2.w_dach, kx2.bev_share, kx2["pop"], kx2.BEZ, kx2.GEN, kx2.bev_1000)],
        "xFmt": "int", "yFmt": "pct1", "xLabel": "Watt Dach-Solar pro Einwohner (log)", "yLabel": "Anteil E-Autos am Pkw-Bestand",
        "note": "Firmen- und Dienstwagen werden am Sitz des Halters gezählt: Standorte von Autoherstellern und Leasingfirmen (z. B. Wolfsburg, Ingolstadt, München) wirken dadurch elektrischer als ihre Einwohner.",
        "source": "Kraftfahrt-Bundesamt (FZ1, 1.1.2026); Marktstammdatenregister; VG250-EW"}

# ---------- Wind vs Solar (Kreis)
kx3 = kx.copy(); kx3["w_wind"] = 1000 * kx3.kw_wind.fillna(0) / kx3["pop"]
kx3 = kx3[kx3.w_wind >= 1]
r_ws = np.corrcoef(np.log(kx3.w_wind + 1), np.log(kx3.w_total))[0, 1]
both = kx3[(kx3.w_wind > kx3.w_wind.median() * 3) & (kx3.w_total > kx3.w_total.median() * 2)]
labs_w = set(kx3.nlargest(2, "w_wind").index) | set(kx3.nlargest(2, "w_total").index) | set(kx3.nsmallest(1, "w_total").index)
mw = kx3.w_wind.median(); ms_ = kx3.w_total.median()
c_wind = {"id": "wind", "type": "scatter", "sizeBy": True, "maxR": 14, "xLog": True, "yLog": True,
          "title": f"Wind- und Solar-Kreise sind oft dieselben: dünn besiedelt, viel Fläche (r = {de(r_ws, 2)})" if r_ws > 0.3 else f"Wind oder Sonne: Kreise setzen auf das eine oder das andere (r = {de(r_ws, 2)})",
          "subtitle": "Kreise: installierte Windleistung (an Land) vs. Solarleistung, jeweils in Watt pro Einwohner (log)",
          "groups": [{"color": "var(--s1)"}, {"color": "var(--s2)"}],
          "legend": [{"label": "Osten", "color": "var(--s1)", "kind": "dot"}, {"label": "Westen", "color": "var(--s2)", "kind": "dot"}],
          "points": [{"x": r(a, 1), "y": r(b, 0), "r": r(p_, 0), "g": int(ag[:2] not in EAST), "label": n_, "show": ag in labs_w}
                     for ag, a, b, p_, n_ in zip(kx3.index, kx3.w_wind, kx3.w_total, kx3["pop"], kx3.GEN)],
          "xFmt": "int", "yFmt": "int", "xLabel": "Watt Wind pro Einwohner", "yLabel": "Watt Solar pro Einwohner",
          "note": f"Median: {de(mw)} W Wind und {de(ms_)} W Solar pro Kopf. Solar inkl. Freiflächen. Nur Kreise mit mindestens einer Windanlage.",
          "source": "Marktstammdatenregister (Wind- und Solareinheiten in Betrieb); VG250-EW"}

# ---------- storage build-out
spc = pd.read_parquet(I / "speicher_compact.parquet")
spc = spc[spc.kwh.notna() & (spc.kwh > 0) & (spc.kwh <= np.maximum(spc.kw.fillna(0) * 12, 60)) & spc.ibn.dt.year.between(2013, 2026)]
spc = spc[(spc.kwh < 1000) | (spc.kwh <= spc.kw * 4)]
spc["cls"] = np.where(spc.kwh <= 30, "Heimspeicher (≤ 30 kWh)", np.where(spc.kwh < 1000, "Gewerbe (30 kWh–1 MWh)", "Großbatterie (≥ 1 MWh)"))
sy = spc.groupby([spc.ibn.dt.year, "cls"]).kwh.sum().unstack().fillna(0) / 1e6
SCL = [("Heimspeicher (≤ 30 kWh)", "var(--s3)"), ("Gewerbe (30 kWh–1 MWh)", "var(--s2)"), ("Großbatterie (≥ 1 MWh)", "var(--s5)")]
med_home = spc[spc.kwh <= 30].groupby(spc.ibn.dt.year).kwh.median()
tot_gwh = spc[spc.ibn < STAND].kwh.sum() / 1e6
c_store = {"id": "speicher_zubau", "type": "bars", "x": [int(v) for v in sy.index],
           "series": [{"name": n_, "color": c_, "values": r(sy.get(n_, pd.Series(0, sy.index)).values, 2)} for n_, c_ in SCL],
           "legend": [{"label": n_, "color": c_} for n_, c_ in SCL],
           "title": f"{de(tot_gwh, 0)} GWh Batteriespeicher, der typische Heimspeicher wuchs von {de(med_home.loc[2015], 1)} auf {de(med_home.loc[2026], 1)} kWh",
           "subtitle": "Neu installierte nutzbare Speicherkapazität pro Jahr in Gigawattstunden, nach Größe",
           "yFmt": "d1", "tipFmt": "d2", "source": SRC_M,
           "note": "Offensichtliche Fehleingaben ausgeschlossen (über 12 kWh je kW Leistung; Großbatterien über 4 Stunden Speicherdauer). Enthält stillgelegte Speicher. 2026 bis 6. Dezember."}
gb_share = sy.get("Großbatterie (≥ 1 MWh)", pd.Series(0, sy.index))
if gb_share.loc[2026] > sy.loc[2026, "Heimspeicher (≤ 30 kWh)"]:
    c_store["title"] = f"Großbatterien überholen 2026 die Heimspeicher: {de(gb_share.loc[2026], 1)} gegen {de(sy.loc[2026, 'Heimspeicher (≤ 30 kWh)'], 1)} GWh neu"

# ---------- religion map side-by-side with solar (Kreis)
kx4 = krs.set_index("AGS").join(ek[["katholisch"]])
m_kath = {"id": "map_kath", "type": "choropleth", "geo": "krs", "domain": [0, 0.8], "fmt": "pct",
          "title": "Zum Vergleich: Wo die Katholiken leben", "subtitle": "Anteil römisch-katholischer Einwohner nach Kreis (Zensus 2022)",
          "values": [[a, r(v)] for a, v in kx4.katholisch.items()], "valueLabel": "katholisch", "legendTitle": "Anteil katholisch",
          "ramp": ["#f3eefc", "#b9a6f0", "#6a4ce2", "#2c1a7a"], "rampDark": ["#24203a", "#4b3a9a", "#8a74ee", "#d9d0ff"], "source": SRC_Z,
          "note": "Die Karte ähnelt der Solarkarte im Süden und Westen (Bayern, Baden-Württemberg, Münsterland, Emsland). Ob Konfession selbst eine Rolle spielt, zeigt die bereinigte Linie oben."}

section("Überraschende Zusammenhänge", "Neun weitere Datenquellen: Religion, Mieten, Herkunft, Haushalte, soziale Lage, Wahlbeteiligung, E-Autos, Wind und Batteriespeicher.",
        [c_baro, c_dec, c_ev, c_wind, m_kath, c_store])
sections.insert(5, sections.pop())
