# Who gets the sun money: EEG payments 2025 per plant (netztransparenz.de) and where plant operators sit (MaStR Marktakteure).
# exec'd from 03_analysis.py (shares namespace); needs eeg_compact.parquet and betreiber.parquet from 06_eeg.py.
# ruff: noqa: F821
MW_SOLAR = 0.04508  # Jahresmarktwert Solar 2025, EUR/kWh (netztransparenz.de); also used in 06_eeg.py
SRC_E = "Übertragungsnetzbetreiber: EEG-Jahresabrechnung 2025, Anlagenstamm- und Bewegungsdaten (netztransparenz.de)"
# one row per plant, prepared by 06_eeg.py: kw, jahr, brutto, kwh, netto (EUR / kWh, 2025), ags, frei, betreiber (only for ground-mounted plants)
e = pd.read_parquet(I / "eeg_compact.parquet")
e["krs"] = e.ags.map(lambda a: a[:5] if isinstance(a, str) else a)  # categorical map: once per category, not per row
e["land"] = e.krs.map(lambda a: a[:2] if isinstance(a, str) else a)
print("EEG solar: brutto", e.brutto.sum() / 1e9, "netto", e.netto.sum() / 1e9, "bn EUR; TWh", e.kwh.sum() / 1e9, "; located", e.ags.notna().mean())

POP = lan["pop"].sum()
tot_net, tot_gross, tot_kwh = e.netto.sum(), e.brutto.sum(), e.kwh.sum()
eur_kopf = tot_net / POP

# ---------- tiles
old_m = e.jahr <= 2012
tiles_e = {"id": "geld_tiles", "type": "tiles", "wide": True,
           "title": f"{de(tot_net / 1e9, 1)} Milliarden Euro Solarförderung 2025, das sind {de(eur_kopf, 0)} Euro pro Einwohner",
           "subtitle": "EEG-Zahlungen an Solaranlagen im Jahr 2025, abzüglich des Börsenwerts des eingespeisten Stroms",
           "tiles": [
               {"value": de(tot_gross / 1e9, 1) + " Mrd €", "label": "an Solaranlagen ausgezahlt", "sub": f"für {de(tot_kwh / 1e9, 0)} TWh Strom"},
               {"value": de(tot_net / 1e9, 1) + " Mrd €", "label": "davon Förderung", "sub": f"über dem Marktwert von {de(MW_SOLAR * 100, 1)} ct/kWh"},
               {"value": pct(e[old_m].netto.sum() / tot_net), "label": "der Förderung an Anlagen bis Baujahr 2012", "sub": f"die {pct(e[old_m].kwh.sum() / tot_kwh)} des Stroms liefern"},
               {"value": pct(e[e.frei].netto.sum() / tot_net), "label": "an Freiflächen-Anlagen", "sub": f"{pct(e[~e.frei].netto.sum() / tot_net)} an Dächer"},
           ],
           "source": SRC_E,
           "note": "Seit Juli 2022 zahlen nicht mehr die Stromkunden über die EEG-Umlage, sondern der Bund aus dem Klima- und Transformationsfonds, also alle Steuerzahler. "
                   "Förderung = Zahlung minus Marktwert Solar 2025 (Jahresmittel des Börsenwerts von Solarstrom)."}

# ---------- vintage: cost per kWh by build year
# plants up to 2004 left the 20-year EEG tariff by the end of 2024
vy = e[e.jahr.between(2005, 2025)].groupby("jahr")[["netto", "kwh"]].sum().astype("float64")
vy.index = vy.index.astype(int)
vy["ct"] = 100 * vy.netto / vy.kwh
sh = vy.netto / vy.netto.sum()
peak = vy.ct.loc[2005:2011].idxmax()
c_vint = {"id": "geld_jahrgang", "type": "bars", "x": [int(v) for v in vy.index],
          "series": [{"name": "Förderung je kWh", "color": "var(--base)", "hl": "var(--s6)", "values": r(vy.ct.values, 1)}],
          "highlight": [i for i, y in enumerate(vy.index) if y <= 2012],
          "legend": [{"label": f"Baujahr bis 2012: {pct(sh.loc[:2012].sum())} der Förderung", "color": "var(--s6)"},
                     {"label": f"ab 2013: {pct(sh.loc[2013:].sum())}", "color": "var(--base)"}],
          "title": f"Eine Kilowattstunde aus einer Anlage von {peak} kostet {de(vy.ct.loc[peak], 0)} Cent Förderung, aus einer von 2024 nur {de(vy.ct.loc[2024], 1)}",
          "subtitle": "Förderung 2025 je eingespeister Kilowattstunde, nach Baujahr der Anlage (Cent)",
          "yFmt": "int", "tipFmt": "d1", "xTicks": [2005, 2009, 2012, 2016, 2021, 2025],
          "source": SRC_E,
          "note": "Die Vergütung wird bei Inbetriebnahme für 20 Jahre festgeschrieben. Anlagen bis Baujahr 2004 sind seit Ende 2024 aus der Förderung, die teuren Jahrgänge bis 2012 folgen bis 2032. "
                  "Neue Anlagen kosten fast nur noch den Unterschied zum Marktwert, bei vielen Parks ist er null."}

# ---------- map: support per inhabitant
ek_ = e.groupby("krs").netto.sum()
kv_e = krs.set_index("AGS")
kv_e["eur"] = ek_.reindex(kv_e.index).fillna(0) / kv_e["pop"]
kv_e["eur_frei"] = e[e.frei].groupby("krs").netto.sum().reindex(kv_e.index).fillna(0) / kv_e["pop"]
top_e = kv_e.nlargest(3, "eur").index.tolist()
cities_e = kv_e[kv_e["pop"] >= 500_000].sort_values("eur")
m_geld = {"id": "map_geld", "type": "choropleth", "geo": "krs",
          "title": f"{kv_e.loc[top_e[0], 'GEN']} bekommt {de(kv_e.loc[top_e[0], 'eur'], 0)} Euro Solarförderung pro Einwohner, {cities_e.iloc[0].GEN} nur {de(cities_e.iloc[0].eur, 0)} Euro",
          "subtitle": "EEG-Förderung 2025 für Solaranlagen am Standort, je Einwohner des Kreises",
          "values": [[a, r(v, 0)] for a, v in kv_e.eur.items()], "domain": [10, 1500], "log": True, "fmt": "int",
          "extra": {a: [[de(f, 0) + " €", "davon Freiflächen"], [de(t_ / 1e6, 1) + " Mio €", "insgesamt"]] for a, f, t_ in zip(kv_e.index, kv_e.eur_frei, kv_e.eur * kv_e["pop"])},
          "valueLabel": "Euro pro Einwohner", "legendTitle": "Euro pro Einwohner, log.", "legendTicks": [10, 30, 100, 300, 1000],
          "labels": labels_for(krs, top_e), "source": f"{SRC_E}; {SRC_V}",
          "note": f"Bundesschnitt: {de(eur_kopf, 0)} € pro Kopf. Gezählt am Standort der Anlage, nicht am Wohnort des Betreibers (siehe unten)."}

# ---------- Länder: received minus per-capita share of the bill
lan_e = lan.set_index("AGS")
lan_e["eur"] = e.groupby("land").netto.sum().reindex(lan_e.index).fillna(0) / lan_e["pop"]
lan_e["saldo"] = lan_e.eur - eur_kopf
ls_ = lan_e.sort_values("saldo", ascending=False)
c_saldo = {"id": "geld_laender", "type": "ranking", "mode": "bars", "colors": ["var(--s2)"],
           "title": f"{ls_.iloc[0].GEN} bekommt {de(ls_.iloc[0].saldo, 0)} Euro pro Kopf mehr Solarförderung, als es rechnerisch bezahlt, {ls_.iloc[-1].GEN} {de(-ls_.iloc[-1].saldo, 0)} Euro weniger",
           "subtitle": f"Solarförderung 2025 pro Einwohner im Land minus Bundesschnitt ({de(eur_kopf, 0)} €)",
           "rows": [{"label": n_, "values": [r(v, 0)], "color": "var(--div-pos)" if v > 0 else "var(--div-neg)",
                     "valueLabel": ("+" if v > 0 else "−") + de(abs(v), 0) + " €",
                     "tip": [{"value": de(a, 0) + " €", "label": "Förderung pro Kopf"}, {"value": de(v, 0) + " €", "label": "Saldo zum Schnitt"}]}
                    for n_, v, a in zip(ls_.GEN, ls_.saldo, ls_.eur)],
           "xFmt": "int", "ref": 0, "labelW": 190, "source": f"{SRC_E}; eigene Berechnung",
           "note": "Vereinfachung: Die Kosten werden gleichmäßig pro Kopf verteilt. Tatsächlich zahlt der Bund aus Steuern; Länder mit höheren Einkommen tragen dadurch etwas mehr."}

# ---------- where the operators of solar parks sit
_need = list(e.loc[e.frei, "betreiber"].dropna().astype(str).unique())  # only operators of ground-mounted plants, filtered inside pyarrow
bt = pd.read_parquet(I / "betreiber.parquet", columns=["MastrNummer", "Personenart", "Postleitzahl", "Land"], filters=[("MastrNummer", "in", _need)])
bt["krs_b"] = bt.Postleitzahl.map(p2a).str[:5]
bt["ausland"] = bt.Land.notna() & (bt.Land != "84")
e2 = e[e.frei & e.betreiber.notna()].merge(bt[["MastrNummer", "Personenart", "krs_b", "ausland"]], left_on=e[e.frei & e.betreiber.notna()].betreiber.astype(str), right_on="MastrNummer", how="left")
e2["krs"] = e2.krs.astype(str); e2["land"] = e2.land.astype(str)
e2["wo"] = np.select([e2.Personenart.eq("518") | e2.Personenart.isna(), e2.ausland, e2.krs_b == e2.krs, e2.krs_b.str[:2] == e2.land, e2.krs_b.notna()],
                     ["Privatperson", "anderes Bundesland oder Ausland", "im selben Kreis", "im selben Land", "anderes Bundesland oder Ausland"], "unbekannt")
WO = [("im selben Kreis", "var(--s3)"), ("im selben Land", "var(--s2)"), ("anderes Bundesland oder Ausland", "var(--s5)"), ("Privatperson", "var(--base)")]
wl = e2.groupby(["land", "wo"]).netto.sum().unstack().fillna(0)
wl = wl.div(wl.sum(axis=1), axis=0)
wl = wl[e2.groupby("land").netto.sum() > 20e6]
wl["out"] = wl.get("anderes Bundesland oder Ausland", 0)
wl = wl.sort_values("out", ascending=False)
nat_out = e2[e2.wo == "anderes Bundesland oder Ausland"].netto.sum() / e2.netto.sum()
nat_loc = e2[e2.wo == "im selben Kreis"].netto.sum() / e2.netto.sum()
c_wo = {"id": "geld_betreiber", "type": "ranking", "mode": "bars", "wide": True, "colors": [c_ for _, c_ in WO], "names": [n_ for n_, _ in WO],
        "title": f"{LAND_NAMES[wl.index[0]]}: {pct(wl.out.iloc[0])} des Solarpark-Geldes geht an Betreiber aus anderen Bundesländern oder dem Ausland",
        "subtitle": "Förderung 2025 für Freiflächenanlagen nach Sitz des Betreibers, Anteil je Bundesland des Solarparks",
        "legend": [{"label": n_, "color": c_} for n_, c_ in WO],
        "rows": [{"label": LAND_NAMES[a], "values": [r(row.get(n_, 0)) for n_, _ in WO],
                  "valueLabel": pct(row.out) + " raus"} for a, row in wl.iterrows()],
        "xFmt": "pct", "xMax": 1, "labelW": 190, "source": f"{SRC_E}; {SRC_M} (Marktakteure)",
        "note": f"Bundesweit bleiben {pct(nat_loc)} im selben Kreis, {pct(nat_out)} gehen über Landesgrenzen. Sitz = Adresse der Betreibergesellschaft im MaStR; "
                "oft ist das eine Projektgesellschaft am Sitz des Entwicklers oder Fonds. Bei Privatpersonen ist der Wohnort nicht öffentlich."}

# ---------- which places collect solar park money from elsewhere
fl = e2[e2.krs_b.notna() & (e2.krs_b != e2.krs) & ~e2.ausland]
inflow = fl.groupby("krs_b").netto.sum().sort_values(ascending=False).head(12)
_kk = krs.set_index("AGS")
_dup = _kk.GEN.duplicated(keep=False)
kname_e = _kk.GEN.where(~_dup, _kk.GEN + np.where(_kk.BEZ.isin(["Kreisfreie Stadt", "Stadtkreis"]), " (Stadt)", " (Landkreis)"))
c_in = {"id": "geld_zufluss", "type": "ranking", "mode": "bars", "colors": ["var(--s5)"],
        "title": f"{kname_e.get(inflow.index[0], inflow.index[0])} kassiert {de(inflow.iloc[0] / 1e6, 0)} Millionen Euro im Jahr für Solarparks, die anderswo stehen",
        "subtitle": "Förderung 2025 für Freiflächenanlagen außerhalb des Kreises, nach Sitz des Betreibers (Mio. €)",
        "rows": [{"label": kname_e.get(a, a), "values": [r(v / 1e6, 1)]} for a, v in inflow.items()],
        "xFmt": "int", "labelW": 200, "source": f"{SRC_E}; {SRC_M} (Marktakteure)",
        "note": "Das Geld fließt an Gesellschaften mit Sitz in diesem Kreis. Gewinne können weiter an Investoren an anderen Orten gehen; Gewerbesteuer wird bei Solarparks zu 90 % in der Standortgemeinde fällig."}

# ---------- what the host municipality could get (§ 6 EEG: up to 0.2 ct/kWh)
park_g = e[e.frei].groupby("ags").agg(kwh=("kwh", "sum"), netto=("netto", "sum"))
gv = gem.set_index("AGS")
park_g = park_g.join(gv[["GEN", "pop"]], how="inner")
park_g = park_g[park_g["pop"] >= 300]
park_g["komm"] = park_g.kwh * 0.002
park_g["komm_kopf"] = park_g.komm / park_g["pop"]
pg = park_g.nlargest(12, "komm_kopf")
c_komm = {"id": "geld_gemeinden", "type": "ranking", "mode": "bars", "colors": ["var(--s3)"],
          "title": f"{pg.iloc[0].GEN} könnte {de(pg.iloc[0].komm_kopf, 0)} Euro pro Einwohner im Jahr von seinen Solarparks bekommen",
          "subtitle": "Höchstmögliche Gemeindebeteiligung nach § 6 EEG (0,2 Cent je kWh aus Freiflächenanlagen), Euro je Einwohner und Jahr",
          "rows": [{"label": n_, "values": [r(v, 0)], "tip": [{"value": de(v, 0) + " €", "label": "pro Einwohner"}, {"value": de(k_ / 1e3, 0) + " Tsd €", "label": "insgesamt"},
                                                            {"value": de(nt / 1e6, 1) + " Mio €", "label": "EEG-Förderung der Parks"}]}
                   for n_, v, k_, nt in zip(pg.GEN, pg.komm_kopf, pg.komm, pg.netto)],
          "xFmt": "int", "labelW": 200, "source": f"{SRC_E}; VG250-EW; eigene Berechnung",
          "note": f"Obergrenze, keine tatsächliche Zahlung: Die Beteiligung ist freiwillig und gilt nur für neuere Anlagen. Zum Vergleich: 0,2 Cent sind etwa {pct(0.002 / (tot_gross / tot_kwh))} "
                  "dessen, was eine Kilowattstunde im Schnitt an EEG-Zahlung erhält."}

section("Wer an der Sonne verdient", "Was 2025 an Solaranlagen gezahlt wurde, wo das Geld ankommt und wem die Solarparks gehören.",
        [tiles_e, m_geld, c_saldo, c_vint, c_wo, c_in, c_komm])
