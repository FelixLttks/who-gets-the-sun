# Extra analyses, exec'd from 03_analysis.py before the write step (shares its namespace).
# ruff: noqa: F821

# ------------------------------------------------------------------ politics, clearer: dumbbell raw vs adjusted
prow = []
for nm in ["CDU/CSU", "AfD", "SPD", "Grüne", "Linke", "FDP"]:
    raw, adj = POLRES[nm]["series"][0]["values"], POLRES[nm]["series"][1]["values"]
    for k, lab in ((-1, "stärkste 10 % der Gemeinden"), (0, "schwächste 10 %")):
        sg = lambda v: ("+" if v > 0 else "") + pct(v)
        prow.append({"label": lab, "group": nm if k == -1 else None, "values": [raw[k], adj[k]], "valueLabel": f"roh {sg(raw[k])} → bereinigt {sg(adj[k])}",
                     "tip": [{"value": ("+" if raw[k] > 0 else "") + pct(raw[k]), "label": "roh"},
                             {"value": ("+" if adj[k] > 0 else "") + pct(adj[k]), "label": "bereinigt"}]})
c_pol2 = {"id": "politik2", "type": "ranking", "mode": "dots", "wide": True, "colors": ["var(--base)", "var(--s5)"], "names": ["roh", "bereinigt"],
          "title": c_pol["title"],
          "subtitle": "Dach-Solar pro Kopf in den Hochburgen und Diasporen jeder Partei, als Abweichung vom Bundesschnitt",
          "legend": [{"label": "roh: tatsächlicher Wert", "color": "var(--base)", "kind": "dot"},
                     {"label": "bereinigt: bei gleicher Gebäude-, Eigentums-, Sonnen-, Einkommens- und Altersstruktur", "color": "var(--s5)", "kind": "dot"}],
          "rows": prow, "xFmt": "spct", "ref": 0, "labelW": 300, "rowH": 24, "xMin": -0.6, "xMax": 2.0,
          "note": "So liest man das: Grau ist, was man direkt sieht. In den 10 % der Gemeinden mit dem höchsten Unionsanteil gibt es pro Kopf viel mehr Dach-Solar als im Schnitt. "
                  "Lila ist, was übrig bleibt, wenn man Gemeinden mit gleichen Häusern, gleicher Eigentümerquote, Sonne, Einkommen, Altersstruktur und Ost/West vergleicht. "
                  "Liegt Lila nahe 0, erklärt die Partei selbst fast nichts: Ihre Wähler wohnen nur dort, wo es viele Einfamilienhäuser gibt. "
                  "Eine Abweichung des lila Punkts deutet auf einen eigenständigen Zusammenhang hin (keine Kausalität).",
          "source": "Bundeswahlleiterin (Wahlbezirksstatistik BTW 2025), Marktstammdatenregister, Zensus 2022; eigene Berechnung"}

# ------------------------------------------------------------------ income
ki = krs[krs.einkommen.notna()].copy()
ki["stadt"] = ki.BEZ.eq("Kreisfreie Stadt")
r_all = np.corrcoef(ki.einkommen, np.log(ki.w_dach))[0, 1]
r_lk = np.corrcoef(ki[~ki.stadt].einkommen, np.log(ki[~ki.stadt].w_dach))[0, 1]
lab = set(ki.nlargest(1, "einkommen").AGS) | set(ki.nsmallest(1, "einkommen").AGS) | set(ki.nlargest(1, "w_dach").AGS) | set(ki.nsmallest(2, "w_dach").AGS)
c_inc = {"id": "einkommen", "type": "scatter", "sizeBy": True, "maxR": 16, "yLog": True,
         "title": f"Geld allein macht kein Solardach: Reiche Kreise haben nicht mehr Solar (r = {de(r_all, 2)})",
         "subtitle": "Kreise: verfügbares Einkommen je Einwohner 2024 vs. Dach-Solarleistung je Einwohner (log)",
         "legend": [{"label": "Landkreis", "color": "var(--s2)", "kind": "dot"}, {"label": "Kreisfreie Stadt", "color": "var(--s1)", "kind": "dot"}],
         "groups": [{"color": "var(--s2)"}, {"color": "var(--s1)"}],
         "points": [{"x": r(a, 0), "y": r(b, 0), "r": r(p, 0), "g": int(s_), "label": n, "show": ag in lab,
                     "extra": [{"value": de(c_ * 100, 0) + " %", "label": "Speicherquote (Dach ≤ 30 kWp)"}]}
                    for a, b, p, s_, n, ag, c_ in zip(ki.einkommen, ki.w_dach, ki["pop"], ki.stadt, ki.GEN, ki.AGS, ki.speicher_quote)],
         "xFmt": "int", "yFmt": "int", "xLabel": "Verfügbares Einkommen je Einwohner (€)", "yLabel": "Watt pro Einwohner",
         "note": f"Nur Landkreise: r = {de(r_lk, 2)}. Verfügbares Einkommen = Durchschnitt je Einwohner (VGRdL); ein Median wird auf Kreisebene nicht veröffentlicht. "
                 "Reiche Großstädte haben wenig Dachfläche pro Kopf, wohlhabende Speckgürtel wie Starnberg dagegen viel Eigentum.",
         "source": "VGRdL (R2B3, Berichtsstand 2025); Marktstammdatenregister; VG250-EW"}
if r_all > 0.15:
    c_inc["title"] = f"Mehr Einkommen, mehr Solar, aber schwach (r = {de(r_all, 2)})"

# income quintiles of Landkreise only (fair comparison) -> several metrics indexed
lk = ki[~ki.stadt].copy()
lk["q"] = pd.qcut(lk.einkommen, 5, labels=False)
qq = lk.groupby("q").agg(pop=("pop", "sum"), inc=("einkommen", "median"), kd=("kw_dach_klein", "sum"), kg=("kw_dach_gross", "sum"),
                         nb=("n_balkon", "sum"), ns=("n_speicher", "sum"), nk=("n_dach_klein", "sum"))
avg_size = act[act.seg == "dach_klein"].groupby("krs", observed=True).kw.mean()
lk["asize"] = lk.AGS.map(avg_size)
qq["asize"] = lk.groupby("q").asize.median()
qq["dach"] = (qq.kd + qq.kg) / qq["pop"]; qq["balk"] = qq.nb / qq["pop"]; qq["spq"] = qq.ns / qq.nk
norm = lambda s: (s / s.mean())
c_incq = {"id": "einkommen_q", "type": "timeseries", "xTime": False, "xFmt": "int", "xSuffix": " € Einkommen (Median)", "endLabels": True,
          "title": "In reicheren Landkreisen: größere Anlagen, mehr Speicher, aber nicht mehr Dachfläche pro Kopf",
          "subtitle": "Landkreise (ohne kreisfreie Städte) in fünf Einkommensgruppen, jede Kennzahl relativ zu ihrem Mittel (= 100 %)",
          "x": r(qq.inc.values, 0), "series": [
              {"name": "Dach-Solar pro Kopf", "color": "var(--s2)", "values": r(norm(qq.dach).values)},
              {"name": "Balkonkraftwerke pro Kopf", "color": "var(--s3)", "values": r(norm(qq.balk).values)},
              {"name": "Speicherquote", "color": "var(--s5)", "values": r(norm(qq.spq).values)},
              {"name": "Ø Anlagengröße", "color": "var(--s1)", "values": r(norm(qq["asize"]).values)}],
          "yFmt": "pct", "yMin": 0.7, "yMax": 1.3, "hlines": [{"y": 1, "label": "Mittel"}], "source": "VGRdL; Marktstammdatenregister; VG250-EW",
          "note": "Ø Anlagengröße = mittlere Leistung der Dachanlagen bis 30 kWp im Kreis (Median über Kreise)."}
d_hi, d_lo = norm(qq.dach).iloc[-1], norm(qq.dach).iloc[0]
nd = norm(qq.dach)
top_q_ = int(nd.values.argmax())
c_incq["title"] = (f"Am meisten Dach-Solar in der Einkommens-Mitte, die reichsten Landkreise liegen {pct(1 - nd.iloc[-1])} unter dem Schnitt"
                   if top_q_ not in (0, 4) and nd.iloc[-1] < 1 else f"Dach-Solar nach Einkommen: {pct(nd.iloc[0])} in der ärmsten, {pct(nd.iloc[-1])} in der reichsten Gruppe")
c_incq["note"] += " Mögliche Erklärung: In den reichsten Landkreisen (Speckgürtel um München, Frankfurt, Stuttgart) ist Bauland knapp, Häuser stehen dichter und es gibt mehr Wohnungen."

# ------------------------------------------------------------------ population distribution
pp = plz[(plz["pop"] > 0) & plz.w_dach.notna()].copy()
pp = pp.sort_values("w_dach")
cum = pp["pop"].cumsum() / pp["pop"].sum()
med_w = pp.w_dach.iloc[np.searchsorted(cum.values, 0.5)]
edges = [0, 50, 100, 200, 300, 500, 750, 1000, 1500, 2000, 3000, 5000, 1e9]
labs = ["<50", "50–100", "100–200", "200–300", "300–500", "500–750", "750–1.000", "1.000–1.500", "1.500–2.000", "2.000–3.000", "3.000–5.000", ">5.000"]
pp["b"] = pd.cut(pp.w_dach, edges, labels=labs, right=False)
pb = pp.groupby("b", observed=False)["pop"].sum() / 1e6
city_share = pp[pp.w_dach < 300]["pop"].sum() / pp["pop"].sum()
c_popdist = {"id": "bevoelkerung", "type": "bars", "x": labs, "xSuffix": " W/EW",
             "series": [{"name": "Einwohner (Mio.)", "color": "var(--s2)", "values": r(pb.values, 2)}],
             "title": f"Die Hälfte der Deutschen lebt in PLZ-Gebieten mit weniger als {de(med_w, 0)} Watt Dach-Solar pro Kopf",
             "subtitle": "Einwohner (Mio.) nach Dach-Solarleistung pro Kopf ihres PLZ-Gebiets",
             "yFmt": "d1", "tipFmt": "d2", "highlight": [labs.index(l) for l in labs[:4]],
             "note": f"Hervorgehoben: unter 300 W/EW, dort leben {pct(city_share)} der Bevölkerung, meist in Städten. Landesschnitt aller Dachanlagen: {de(1000 * (lan.kw_dach_klein.sum() + lan.kw_dach_gross.sum()) / lan.EWZ.sum(), 0)} W/EW.",
             "source": f"{SRC_M}; {SRC_Z}"}

# population Lorenz: PLZ sorted by W/EW desc
pl = pp.sort_values("w_dach", ascending=False)
kwd = (pl.kw_dach_klein + pl.kw_dach_gross)
cx = (pl["pop"].cumsum() / pl["pop"].sum()).values
cy = (kwd.cumsum() / kwd.sum()).values
idx_ = np.unique(np.linspace(0, len(cx) - 1, 250).astype(int))
p50 = cx[np.searchsorted(cy, 0.5)]
c_poplor = {"id": "bev_lorenz", "type": "timeseries", "xTime": False, "xFmt": "pct", "xSuffix": " der Bevölkerung",
            "title": f"{pct(p50)} der Bevölkerung wohnen dort, wo die Hälfte der Dach-Solarleistung steht",
            "subtitle": "PLZ-Gebiete von viel zu wenig Solar pro Kopf sortiert: kumulierter Anteil an Einwohnern und Dach-Leistung",
            "legend": [{"label": "Dach-Solarleistung", "color": "var(--s2)", "kind": "line"}, {"label": "Gleichverteilung", "color": "var(--base)", "kind": "dash"}],
            "x": r(cx[idx_], 4), "series": [{"name": "Anteil Leistung", "color": "var(--s2)", "width": 2.5, "values": r(cy[idx_])},
                                            {"name": "Gleichverteilung", "color": "var(--base)", "dash": True, "width": 1, "values": r(cx[idx_], 4)}],
            "yFmt": "pct", "yMin": 0, "yMax": 1, "annotations": [{"x": float(p50), "label": f"{pct(p50)} der Menschen →\n50 % der Leistung", "dy": 160}],
            "source": f"{SRC_M}; {SRC_Z}"}

# what correlates (raw), PLZ deciles small multiples
pz2 = plz[(plz["pop"] >= 500)].copy()
pz2["einkommen"] = pz2.plz.map(p2a).str[:5].map(krs.set_index("AGS").einkommen)
cov = {"anteil_efh": ("Anteil Ein-/Zweifamilienhäuser", "pct"), "eigentuemerquote": ("Eigentümerquote", "pct100"),
       "dichte": ("Bevölkerungsdichte", "int"), "alter": ("Durchschnittsalter", "d1"), "anteil_ab2000": ("Gebäude ab Baujahr 2000", "pct"),
       "anteil_vor1949": ("Gebäude vor 1949", "pct"), "anteil_wp_heizung": ("Wärmepumpen-Heizung", "pct"), "anteil_fernwaerme": ("Fernwärme", "pct"),
       "anteil_oel": ("Ölheizung", "pct"), "strahlung": ("Sonneneinstrahlung", "int"), "einkommen": ("Einkommen (Kreis)", "int")}
mean_w = (pz2.w_dach * pz2["pop"]).sum() / pz2["pop"].sum()
panels2, spreads = [], {}
for v, (nm, f_) in cov.items():
    d_ = pz2.dropna(subset=[v, "w_dach"])
    d_["bin"] = pd.qcut(d_[v].rank(method="first"), 10, labels=False)
    g_ = d_.groupby("bin")
    w_ = g_.apply(lambda s: np.average(s.w_dach, weights=s["pop"]), include_groups=False) / mean_w
    med_ = g_[v].median()  # typical value in the lowest and the highest group, shown at the ends of the x axis
    fm = (lambda x: pct(x)) if f_ == "pct" else (lambda x: de(x, 0) + " %") if f_ == "pct100" else (lambda x: de(x, 1 if f_ == "d1" else 0))
    if v == "dichte": fm = lambda x: de(x, 0) + "/km²"
    if v == "einkommen": fm = lambda x: de(x / 1000, 1) + " Tsd. €"
    if v == "strahlung": fm = lambda x: de(x, 0) + " kWh/m²"
    if v == "alter": fm = lambda x: de(x, 1) + " J."
    spreads[nm] = sp_ = w_.iloc[-1] / w_.iloc[0]
    eff_ = f"{de(sp_, 1 if sp_ < 3 else 0)}-mal so viel wie" if sp_ >= 1 else f"{pct(1 - sp_)} weniger als"
    panels2.append({"title": nm, "sub": f"Rechts {eff_} links", "xl": [fm(med_.iloc[0]), fm(med_.iloc[-1])],
                    "series": [{"name": "Dach-Solar pro Kopf", "color": "var(--s2)", "width": 2, "values": r(w_.values)}]})
panels2.sort(key=lambda p_: -abs(np.log(spreads[p_["title"]])))
_fw = next(p_ for p_ in panels2 if p_["title"] == "Fernwärme")["series"][0]["values"]
c_cov = {"id": "zusammenhaenge", "type": "multiples", "xTime": False, "wide": True, "x": list(range(1, 11)), "xTicks": [1, 5, 10], "yFmt": "pct", "yMin": 0, "yMax": 3.5, "ref": 1, "endValues": True,
         "title": "Was mit viel Solar einhergeht: elf Merkmale im Vergleich",
         "subtitle": "So liest man ein Kästchen: Alle PLZ-Gebiete werden nach einem Merkmal in zehn gleich große Gruppen sortiert, links die mit dem niedrigsten Wert, rechts die mit dem höchsten. Die Linie zeigt das Dach-Solar pro Kopf jeder Gruppe, gemessen am Bundesschnitt (gestrichelt = 100 %).",
         "panels": panels2, "source": f"{SRC_M}; {SRC_Z}; DWD; VGRdL",
         "note": f"Unter der Achse: typischer Wert in der niedrigsten und der höchsten Gruppe. Beispiel Fernwärme: In den PLZ-Gebieten mit kaum Fernwärme liegt {pct(_fw[0])} des Schnitts auf den Dächern, in denen mit viel Fernwärme nur {pct(_fw[-1])}, also {pct(1 - _fw[-1] / _fw[0])} weniger. Rohe Zusammenhänge, sortiert nach Stärke. Viele Merkmale hängen untereinander zusammen (Einfamilienhaus ↔ Eigentum ↔ geringe Dichte); das bereinigte Modell weiter oben trennt sie."}
up = [k for k, v in spreads.items() if v > 1]; dn = [k for k, v in spreads.items() if v < 1]
best_dn = min(spreads, key=spreads.get)
c_cov["title"] = f"Viel Solar, wo {list(spreads)[0] if spreads[list(spreads)[0]] > 1 else max(spreads, key=spreads.get)} hoch ist, wenig bei viel {best_dn}"
c_cov["title"] = f"Einfamilienhaus-Gebiete: {de(spreads['Anteil Ein-/Zweifamilienhäuser'], 0)}-mal so viel Dach-Solar pro Kopf; Fernwärme-Viertel: {pct(1 - 1 / spreads['Fernwärme'] if spreads['Fernwärme'] > 1 else 1 - spreads['Fernwärme'])} weniger"

# ------------------------------------------------------------------ adoption among single/two-family houses
ezfh_plz = (plz.anteil_efh * plz.gebaeude_wohn)
hh_small = act[(act.seg == "dach_klein") & (act.Nutzungsbereich.astype(str) == "Haushalt")]
n_hh_plz = hh_small.groupby("Postleitzahl", observed=True).size()
plz["quote_ezfh"] = plz.plz.map(n_hh_plz).fillna(0) / ezfh_plz
pq_ = plz[(ezfh_plz >= 200)]
nat_q = len(hh_small) / (krs.anteil_efh * krs.gebaeude_wohn).sum()
m_quote = {"id": "map_quote", "type": "choropleth", "geo": "plz", "wide": True, "stroke": False,
           "title": f"Rechnerisch hat jedes {de(1 / nat_q, 0)}. Ein- oder Zweifamilienhaus eine Solaranlage, in manchen Orten schon jedes zweite",
           "subtitle": "Private Dachanlagen bis 30 kWp je 100 Ein- und Zweifamilienhäuser, nach PLZ",
           "values": [[p_, r(100 * v, 1)] for p_, v in zip(pq_.plz, pq_.quote_ezfh)], "domain": [5, 60], "fmt": "int",
           "valueLabel": "Anlagen je 100 Ein-/Zweifamilienhäuser", "legendTitle": "Anlagen je 100 Ein-/Zweifamilienhäuser", "legendTicks": [10, 20, 30, 40, 50, 60],
           "extra": {p_: [[de(e), "Ein-/Zweifamilienhäuser"], [de(n_), "private Dachanlagen"]] for p_, e, n_ in zip(pq_.plz, ezfh_plz[pq_.index], pq_.plz.map(n_hh_plz).fillna(0))},
           "note": "Näherung: Anlagen des Nutzungsbereichs „Haushalt“ bis 30 kWp geteilt durch Wohngebäude mit 1–2 Wohnungen (Zensus 2022). Einige Anlagen sitzen auf Mehrfamilienhäusern, manche Häuser haben zwei Anlagen. PLZ mit weniger als 200 solcher Häuser grau.",
           "source": f"{SRC_M}; {SRC_Z}; PLZ-Gebiete © OpenStreetMap-Mitwirkende"}
top_q = pq_.nlargest(1, "quote_ezfh").iloc[0]

# S-curves: cumulative private rooftop units per 100 EZFH by Land
hh_all = df[(df.seg == "dach_klein") & (df.Nutzungsbereich.astype(str) == "Haushalt") & df.ibn.dt.year.between(2000, 2026)]
cumL = hh_all.groupby(["land", hh_all.ibn.dt.year], observed=True).size().unstack(0).fillna(0).cumsum()
ezfh_l = (lan.anteil_efh * lan.gebaeude_wohn).set_axis(lan.AGS)
curve = cumL / ezfh_l[cumL.columns] * 100
nat_curve = cumL.sum(axis=1) / ezfh_l.sum() * 100
last = curve.iloc[-1].sort_values()
hi_l = list(last.index[-2:]); lo_l = list(last.index[:2])
ser = []
for l_ in curve.columns:
    if l_ in hi_l + lo_l: continue
    ser.append({"name": LAND_NAMES[l_], "color": "var(--grid)", "width": 1.2, "values": r(curve[l_].values, 1), "noLabel": True})
for l_, c_ in zip(hi_l + lo_l, ["var(--s2)", "var(--s6)", "var(--s1)", "var(--s5)"]):
    ser.append({"name": LAND_NAMES[l_], "color": c_, "width": 2.2, "values": r(curve[l_].values, 1)})
ser.append({"name": "Deutschland", "color": "var(--ink)", "width": 2, "dash": True, "values": r(nat_curve.values, 1)})
c_scurve = {"id": "sattigung", "type": "timeseries", "xTime": False, "endLabels": True,
            "title": f"Noch lange nicht gesättigt: {LAND_NAMES[hi_l[-1]]} bei {de(last.iloc[-1], 0)} Anlagen je 100 Häuser, {LAND_NAMES[lo_l[0]]} bei {de(last.iloc[0], 0)}",
            "subtitle": "Private Dachanlagen (kumuliert) je 100 Ein- und Zweifamilienhäuser, nach Bundesland",
            "x": [int(v) for v in curve.index], "series": ser, "yFmt": "int", "yMin": 0, "source": f"{SRC_M}; {SRC_Z}",
            "note": "Grau: übrige Länder. Kumuliert nach Inbetriebnahmejahr, inkl. später stillgelegter Anlagen. Die Kurven steigen seit 2022 steiler statt abzuflachen: Eine Sättigung ist nirgends erkennbar."}

# ------------------------------------------------------------------ electricity: self-supply of households
YIELD = 0.9  # kWh/kWp per kWh/m² horizontal global irradiation (rough performance factor)
HH_KWH = 1550  # household electricity per inhabitant and year (approx. 130 TWh / 84 Mio)
kk2 = krs.copy()
kk2["kw_all"] = kk2.kw_dach_klein + kk2.kw_dach_gross + kk2.kw_balkon + kk2.kw_frei
kk2["mwh"] = kk2.kw_all * kk2.strahlung * YIELD / 1000
kk2["mwh_dach"] = (kk2.kw_dach_klein + kk2.kw_dach_gross + kk2.kw_balkon) * kk2.strahlung * YIELD / 1000
kk2["autark"] = kk2.mwh * 1000 / (kk2["pop"] * HH_KWH)
kk2["autark_dach"] = kk2.mwh_dach * 1000 / (kk2["pop"] * HH_KWH)
n_over = int((kk2.autark >= 1).sum()); n_over_d = int((kk2.autark_dach >= 1).sum())
nat_aut = kk2.mwh.sum() * 1000 / (kk2["pop"].sum() * HH_KWH)
m_aut = {"id": "map_autark", "type": "choropleth", "geo": "krs", "log": True, "domain": [0.2, 20], "fmt": "pct",
         "title": f"{n_over} von 400 Kreisen erzeugen rechnerisch mehr Solarstrom, als ihre Haushalte verbrauchen",
         "subtitle": "Geschätzte Jahreserzeugung aller Solaranlagen im Verhältnis zum Haushaltsstromverbrauch der Einwohner",
         "values": [[a, r(v)] for a, v in zip(kk2.AGS, kk2.autark)], "valueLabel": "der Haushalte rechnerisch versorgt",
         "legendTitle": "Erzeugung ÷ Haushaltsverbrauch, log.", "legendTicks": [0.2, 0.5, 1, 2, 5, 10, 20],
         "extra": {a: [[pct(d_), "nur Dächer & Balkone"], [de(m_ / 1000, 0) + " GWh", "Erzeugung pro Jahr (geschätzt)"]] for a, d_, m_ in zip(kk2.AGS, kk2.autark_dach, kk2.mwh)},
         "note": f"Bundesweit: {pct(nat_aut)}. Nur mit Dächern und Balkonen schaffen es {n_over_d} Kreise. Annahmen: Ertrag = 0,9 × Globalstrahlung (DWD 1991–2020) je kWp, Haushaltsverbrauch {de(HH_KWH)} kWh pro Kopf und Jahr. "
                 "Bilanz übers Jahr, keine zeitgleiche Deckung: Im Winter und nachts reicht Solar nirgends.",
         "source": f"{SRC_M}; DWD; {SRC_V}; eigene Schätzung"}

# seasonality of purchases: share of yearly installs by month
ss = df[df.ibn.dt.year.between(2023, 2025)]
sm = ss.groupby([ss.seg.map({"balkon": "Balkonkraftwerke", "dach_klein": "Dach bis 30 kWp", "dach_gross": "Dach über 30 kWp", "frei": "Freifläche"}).astype(str), ss.ibn.dt.month], observed=True).size().unstack(0)
sm = sm / sm.sum()
MONS = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
c_season = {"id": "saison", "type": "timeseries", "xTime": False, "xLabels": MONS, "endLabels": True,
            "title": f"Balkonkraftwerke sind ein Frühlingsprodukt: {pct(sm['Balkonkraftwerke'].loc[3:6].sum())} gehen zwischen März und Juni ans Netz",
            "subtitle": "Anteil der Inbetriebnahmen eines Jahres je Monat, Durchschnitt 2023–2025",
            "x": list(range(1, 13)), "series": [{"name": n_, "color": c_, "values": r(sm[n_].values)} for n_, c_ in
                                                 [("Balkonkraftwerke", "var(--s3)"), ("Dach bis 30 kWp", "var(--s2)"), ("Freifläche", "var(--s1)")]],
            "yFmt": "pct", "tipFmt": "pct1", "yMin": 0, "hlines": [{"y": 1 / 12, "label": "gleichmäßig (8,3 %)"}], "source": SRC_M,
            "note": "Solarparks gehen vor allem zum Jahresende ans Netz, wenn Ausschreibungsfristen und Bauzeiträume enden."}

# big cities: balcony capital
gbk = gem[gem["pop"] >= 200_000].copy()
gbk["name"] = gbk.GEN.str.replace(r",.*", "", regex=True)
gbk = gbk.sort_values("balkon_1000", ascending=False)
c_bcity = {"id": "balkon_staedte", "type": "ranking", "mode": "bars", "colors": ["var(--s3)"],
           "title": f"Balkon-Hauptstadt {gbk.iloc[0]['name']}: {de(gbk.iloc[0].balkon_1000, 1)} Steckergeräte je 1.000 Einwohner, {de(gbk.iloc[0].balkon_1000 / gbk.iloc[-1].balkon_1000, 1)}-mal so viele wie {gbk.iloc[-1]['name']}",
           "subtitle": "Registrierte Balkonkraftwerke je 1.000 Einwohner, Städte ab 200.000 Einwohnern",
           "rows": [{"label": n_, "values": [r(v, 1)]} for n_, v in zip(gbk.name, gbk.balkon_1000)], "xFmt": "d1", "rowH": 17, "labelW": 150,
           "source": f"{SRC_M}; {SRC_V}"}

# East vs West over time (per capita, rooftop incl. balcony, cumulative)
ew = df[df.seg.isin(["dach_klein", "dach_gross", "balkon"]) & df.ibn.dt.year.between(2000, 2026)].copy()
ew["ost"] = ew.land.astype(str).isin(EAST)
cw = ew.groupby([ew.ibn.dt.year, "ost"]).kw.sum().unstack().cumsum()
pop_e = lan[lan.AGS.isin(EAST)].EWZ.sum(); pop_w = lan[~lan.AGS.isin(EAST)].EWZ.sum()
ratio_ew = (cw[False] / pop_w) / (cw[True] / pop_e)
c_ew = {"id": "ostwest", "type": "timeseries", "xTime": False, "endLabels": True,
        "title": (f"Der Osten hat beim Dach-Solar pro Kopf den Westen überholt: {de(1000 * cw[True].iloc[-1] / pop_e)} gegen {de(1000 * cw[False].iloc[-1] / pop_w)} Watt"
                  if ratio_ew.iloc[-1] < 1 else f"Der Westen hat pro Kopf {de(ratio_ew.iloc[-1], 1)}-mal so viel Dach-Solar wie der Osten, 2012 war es das {de(ratio_ew.loc[2012], 1)}-Fache"),
        "subtitle": "Kumulierte Leistung auf Dächern und Balkonen in Watt je Einwohner",
        "x": [int(v) for v in cw.index], "series": [{"name": "West", "color": "var(--s2)", "values": r((1000 * cw[False] / pop_w).values, 0)},
                                                    {"name": "Ost inkl. Berlin", "color": "var(--s1)", "values": r((1000 * cw[True] / pop_e).values, 0)}],
        "yFmt": "int", "yMin": 0, "source": f"{SRC_M}; {SRC_V}",
        "note": f"2012 hatte der Westen noch {de(ratio_ew.loc[2012], 1)}-mal so viel pro Kopf; überholt {int(ratio_ew[ratio_ew < 1].index.min()) if (ratio_ew < 1).any() else '–'}. Ohne Freiflächen; bei Solarparks liegt der Osten weit vorn (siehe Bundesländer). Einwohner: Stand 31.12.2025, für alle Jahre gleich."}

for sec_ in sections:
    sec_["charts"] = [c_pol2 if c_["id"] == "politik" else c_ for c_ in sec_["charts"]]
section("Wer wie viel hat: Bevölkerung, Einkommen, Versorgung",
        "Wie sich die Solarleistung auf die Menschen verteilt, wie Einkommen und Wohnform hineinspielen und wie weit Regionen sich rechnerisch selbst versorgen.",
        [c_popdist, c_poplor, m_quote, c_scurve, c_ew, c_inc, c_incq, c_cov, m_aut, c_bcity, c_season])
sections.insert(1, sections.pop())
