# Outliers section, built from data/interim/outliers.json (scripts/05_outliers.py). exec'd from 03_analysis.py after 03c_more.py.
# ruff: noqa: F821
O = json.loads((I / "outliers.json").read_text())
FACTS = []
# title may contain ==highlight== markers; bars: rows of expected vs actual, drawn as mini bars on the card
def fact(tag, lead, title, text, bars=None):
    FACTS.append({"tag": tag, "lead": lead, "title": title, "text": text} | ({"bars": bars} if bars else {}))
def short(n): return n.split(" (")[0]
def join_(xs): xs = list(xs); return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " und " + xs[-1]
def span(vals, fmt, unit=""):
    lo, hi = min(vals), max(vals)
    if fmt(lo) == fmt(hi): return f"{fmt(lo)}{unit}"
    return f"{fmt(lo)} bis {fmt(hi)}{unit}" if unit else f"{fmt(lo)}- bis {fmt(hi)}"
d1 = lambda v: de(v, 1)
def bars(df_, fmt, unit, act="actual", exp="expected", label=lambda n: short(n)):
    return {"fmt": fmt, "unit": unit, "rows": [{"label": label(n), "exp": r(e, 2), "act": r(a, 2)} for n, a, e in zip(df_["name"], df_[act], df_[exp])]}
RES = pd.DataFrame(O["resid"]); RES["ratio"] = RES.actual / RES.expected
def pick(metric, sign, zmin=3.6, n=5):
    return RES[(RES.metric == metric) & (np.sign(RES.z) == sign) & (RES.z.abs() >= zmin)].sort_values("z", key=abs, ascending=False).head(n)
def plural(df_, one, many): return one if len(df_) == 1 else many
C = {}

# lots more rooftop solar AND huge systems: the same places
both = RES[(RES.metric == "w_dach") & (RES.z >= 4)]
both = both[both["name"].isin(RES[(RES.metric == "avg_kw") & (RES.z >= 4)]["name"])]
ak = RES[RES.metric == "avg_kw"].set_index("name")
C["mehr"] = dict(tag="Mehr als gedacht", lead=join_(short(n) for n in both["name"]),
    title=f"{plural(both, 'hat', 'haben')} =={span(both.ratio, d1)}-mal so viel Dach-Solar== wie gedacht, mit Anlagen, die {span(ak.loc[both['name']].ratio, lambda v: de(v, 0))}-mal so groß sind",
    text="Durchschnittliche Anlage: " + " · ".join(f"{short(n)} {de(ak.loc[n].actual, 0)} statt {de(ak.loc[n].expected, 0)} kW" for n in both["name"]) + ".",
    bars=bars(both, "int", "W pro Kopf"))

# far less rooftop solar
lo_ = pick("w_dach", -1, n=3)
C["weniger"] = dict(tag="Weniger als gedacht", lead=join_(short(n) for n in lo_["name"]),
    title=f"{plural(lo_, 'hat', 'haben')} ==nur {span(lo_.ratio * 100, lambda v: de(v, 0), ' %')}== des Dach-Solars, das ihre Merkmale erwarten lassen",
    text=" · ".join(n for n in lo_["name"]) + ".", bars=bars(lo_, "int", "W pro Kopf"))

# balcony strongholds
bp = pick("balkon_1000", 1, zmin=4.5, n=4)
C["balkon"] = dict(tag="Balkon-Hochburgen", lead=join_(short(n) for n in bp["name"]),
    title=f"{plural(bp, 'hat', 'haben')} =={span(bp.ratio, d1)}-mal so viele Balkonkraftwerke== wie gedacht",
    text="Je 1.000 Einwohner. " + " · ".join(n for n in bp["name"]) + ".", bars=bars(bp, "d1", "je 1.000 EW"))

# growth since 2020
gw = pick("wachstum", 1, zmin=5.9, n=4)
C["tempo"] = dict(tag="Schneller als gedacht", lead=join_(short(n) for n in gw["name"]),
    title=f"{plural(gw, 'hat', 'haben')} ihr Dach-Solar seit 2020 =={'bis zu ' + de(gw.actual.max(), 0)}-fach== vervielfacht, ähnliche Orte nur {span(gw.expected, lambda v: de(v, 0))}-fach",
    text="Dach-Solarleistung heute im Verhältnis zu Ende 2019. " + " · ".join(n for n in gw["name"]) + ".", bars=bars(gw, "d1", "-fach"))

# one place off on several metrics at once
z_all = O["z_all"]; combos = []
for a in z_all["w_dach"]:
    big_ = {m: z_all[m][a] for m in z_all if a in z_all[m] and abs(z_all[m][a]) >= 3.3}
    if len(big_) >= 3 and max(big_.values()) > 0 > min(big_.values()):
        combos.append((sum(abs(v) for v in big_.values()), a, big_))
combos.sort(reverse=True)
UNIT = {"w_dach": lambda v: f"{de(v)} W Dach-Solar pro Kopf", "balkon_1000": lambda v: f"{de(v, 1)} Balkonkraftwerke je 1.000 Einwohner",
        "avg_kw": lambda v: f"{de(v, 1)} kW pro Anlage", "wachstum": lambda v: f"das {de(v, 1)}-Fache von 2019", "speicher_quote": lambda v: f"{pct(v)} mit Speicher"}
DIR = {"w_dach": ("viel mehr Dach-Solar", "viel weniger Dach-Solar"), "speicher_quote": ("viel mehr Speicher", "viel weniger Speicher"),
       "avg_kw": ("größere Anlagen", "kleinere Anlagen"), "wachstum": ("schnelleres Wachstum", "langsameres Wachstum"),
       "balkon_1000": ("mehr Balkonkraftwerke", "weniger Balkonkraftwerke")}
_, a, b_ = combos[0]; nm = O["names"][a]; vals = O["vals"]
ordered = sorted(b_.items(), key=lambda t: -abs(t[1]))
C["fehmarn"] = dict(tag="Mehrfach daneben", lead=short(nm),
    title=f"liegt bei =={len(b_)} Kennzahlen gleichzeitig== weit daneben: {DIR[ordered[0][0]][0 if ordered[0][1] > 0 else 1]}, aber {DIR[ordered[1][0]][0 if ordered[1][1] > 0 else 1]}",
    text="Verglichen mit ähnlichen Gemeinden: " + ", ".join(f"{DIR[m][0 if v > 0 else 1]} ({UNIT[m](vals[m][a])})" for m, v in ordered) + ".")

# pioneers around 2000
_sp = O["spikes"]; early = [s_ for s_ in _sp if s_["year"] <= 2003][:4]
C["pioniere"] = dict(tag="Ausreißer-Jahr", lead=join_(short(s_["name"]) for s_ in early),
    title=f"waren Solar-Pioniere: {min(s_['year'] for s_ in early)}–{max(s_['year'] for s_ in early)} bauten sie anteilig =={span([s_['ratio'] for s_ in early], lambda v: de(v, 0))}-mal so viel== wie der Rest des Landes",
    text="Neue Dachanlagen im jeweiligen Jahr, gedacht = bei bundesweit üblichem Anteil dieses Jahres. " + " · ".join(f"{s_['name']}: {s_['year']}" for s_ in early) + ".",
    bars={"fmt": "int", "unit": "Anlagen", "rows": [{"label": short(s_["name"]), "exp": r(s_["nat"] * s_["total"], 1), "act": s_["n"]} for s_ in early]})

# small groups far from the rest, only where solar is part of what they share
FRAC = ("anteil_", "katholisch", "evangelisch", "auslaender", "ab67", "kinder", "wahl_", "speicher_quote", "bev_share")
def fv(f, v):
    if f.startswith(FRAC): return pct(v, 1 if v < 0.1 else 0)
    if f == "einkommen": return de(v) + " €"
    if f == "avg_kw": return de(v, 1) + " kW"
    if f == "w_dach": return de(v) + " W"
    if f == "w_frei": return de(v, 1) + " W"
    return de(v, 1)
SOLAR = {"w_dach", "speicher_quote", "anlagen_100geb", "avg_kw", "balkon_1000", "wachstum"}
PH = {"kinder": ("viele Kinder", "wenige Kinder"), "anteil_ab2000": ("viele Neubauten", "wenige Neubauten"),
      "speicher_quote": ("oft Batteriespeicher", "selten Batteriespeicher"), "anlagen_100geb": ("Solar auf fast jedem zweiten Haus", "wenige Anlagen pro Haus"),
      "avg_kw": ("große Anlagen", "kleine Anlagen"), "w_dach": ("viel Dach-Solar", "wenig Dach-Solar"), "evangelisch": ("überwiegend evangelisch", "kaum Evangelische")}
GR = [g_ for g_ in O["groups"] if g_["to_rest"] >= 1.25 * g_["median_nn"] and SOLAR & {s["feat"] for s in g_["shared"]}][:2]
for k_, g_ in enumerate(GR):
    sh = [s for s in g_["shared"] if min(s["pctl"]) >= 0.85 or max(s["pctl"]) <= 0.15]
    _so = [s for s in sh if s["feat"] in SOLAR]; _ot = [s for s in sh if s["feat"] not in SOLAR]
    sh = (_ot[:1] + _so[:1]) if _ot and _so and _ot[0] is sh[0] else _so[:2] if len(_so) >= 2 else (_so + _ot)[:2]
    desc = " und ".join(PH.get(s["feat"], (f"viel {s['feat_de']}", f"wenig {s['feat_de']}"))[0 if min(s["pctl"]) >= 0.85 else 1] for s in sh)
    allsh = [s for s in g_["shared"] if min(s["pctl"]) >= 0.85 or max(s["pctl"]) <= 0.15][:4]
    C[f"gruppe{k_}"] = dict(tag="Abseits der Herde", lead=join_(g_["members"]), title=f"ähneln nur einander, keinem anderen Kreis: =={desc}==",
        text="; ".join(f"{s['feat_de']} " + " / ".join(fv(s["feat"], v) for v in s["values"]) for s in allsh) +
             f". Zum nächsten anderen Kreis ist es {de(g_['to_rest'] / g_['median_nn'], 1)}-mal so weit wie zwischen typischen Nachbarn.")

# the loner
l_ = {x["name"]: x for x in O["loners_krs"]}["Wolfsburg"]
top = [w for w in l_["why"] if w["pctl"] >= 0.995]
low = [w for w in l_["why"] if w["pctl"] <= 0.03]
C["wolfsburg"] = dict(tag="Einzelgänger", lead="Wolfsburg",
    title="ähnelt keinem anderen Kreis: ==" + " und ".join(f"höchster {w['feat_de'].replace('-Anteil', '')}-Anteil" for w in top) + "== Deutschlands",
    text="; ".join(f"{w['feat_de']} {fv(w['feat'], w['value'])}" for w in top + low) + f". Am nächsten kommt noch {l_['nearest']}, mit großem Abstand.")

for k_ in ["mehr", "weniger", "balkon", "tempo", "fehmarn", "pioniere", "gruppe0", "gruppe1", "wolfsburg"]:
    if k_ in C: fact(**C[k_])

for f_ in FACTS: print("FACT", f_["tag"], "|", f_["lead"], "|", f_["title"], "|", f_["text"])

# ---------- scatter: predicted vs actual
sc = O["scatter"]; zz = np.array(sc["z"])
idx = np.argsort(np.abs(zz)); thr = 4.0
pts = [{"x": sc["expected"][i], "y": sc["actual"][i], "g": 0 if abs(zz[i]) < thr else (1 if zz[i] > 0 else 2), "label": sc["name"][i] if abs(zz[i]) < 5.5 else short(sc["name"][i]),
        "show": bool(abs(zz[i]) >= 5.5), "extra": [{"value": de(zz[i], 1), "label": "Abweichung in Standardabweichungen"}]} for i in idx]
n_out = int((np.abs(zz) >= thr).sum())
lo, hi = min(min(sc["expected"]), min(sc["actual"])), max(max(sc["expected"]), max(sc["actual"]))
c_out = {"id": "ausreisser", "type": "scatter", "wide": True, "xLog": True, "yLog": True, "height": 560, "r": 3, "opacity": 0.8,
         "title": f"{n_out} von {de(len(zz))} Gemeinden passen überhaupt nicht zu ihren Merkmalen",
         "subtitle": "Dach-Solar pro Kopf: vorhergesagt aus 29 Merkmalen (Wohnform, Heizung, Alter, Konfession, Einkommen, Wahl, Sonne …) und tatsächlich. Gemeinden ab 3.000 Einwohnern",
         "legend": [{"label": "deutlich mehr als vorhergesagt", "color": "var(--s2)", "kind": "dot"}, {"label": "deutlich weniger", "color": "var(--s1)", "kind": "dot"},
                    {"label": "im Rahmen", "color": "var(--base)", "kind": "dot"}],
         "groups": [{"color": "var(--base)"}, {"color": "var(--s2)"}, {"color": "var(--s1)"}],
         "points": pts, "fit": [[lo, lo], [hi, hi]], "xFmt": "int", "yFmt": "int",
         "xLabel": "vorhergesagt (Watt pro Kopf)", "yLabel": "tatsächlich (Watt pro Kopf)",
         "note": f"Gestrichelt: tatsächlich = vorhergesagt. Farbig: mehr als {de(thr, 0)} robuste Standardabweichungen daneben. Gradient Boosting, 5-fach kreuzvalidiert "
                 f"(R² {de(sc['r2'], 2)}): Jede Gemeinde wird vorhergesagt, ohne selbst im Training zu sein.",
         "source": f"{SRC_M}; {SRC_Z}; Bundeswahlleiterin; VGRdL; RKI GISD; DWD"}

section("Ausreißer: Wo die Daten etwas anderes erwarten",
        "Gemeinden und Kreise, die nicht ins Muster passen: weit weg von ihrer Vorhersage, keinem anderen ähnlich oder in kleinen Grüppchen abseits des Rests. Ohne Erklärung, nur die Fakten.",
        [c_out, {"id": "facts", "type": "facts", "wide": True, "title": f"{len(FACTS)} Orte, die aus dem Rahmen fallen",
                 "subtitle": "„Gedacht“ heißt: was die Vorhersage aus 29 Merkmalen für diesen Ort erwartet", "legend": [{"label": "gedacht", "color": "var(--base)"}, {"label": "tatsächlich", "color": "var(--s2)"}],
                 "items": FACTS, "source": f"{SRC_M}; {SRC_Z}; VGRdL; KBA; RKI GISD; Bundeswahlleiterin; DWD",
                 "note": "Einzelgänger: Local Outlier Factor über 37 Merkmale (Faktor = wie viel dünner die Umgebung besetzt ist als bei typischen Kreisen). "
                         "Gruppen: Single-Linkage-Clustering. Das Register enthält nur gemeldete Anlagen; Einzelwerte können Meldefehler enthalten."}])
