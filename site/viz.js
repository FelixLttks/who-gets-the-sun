/* Minimal chart kit (D3 v7). Every chart = spec object from data.js -> figure.
   Spec common fields: id, type, title, subtitle, legend?, note, source, height? */
(function () {
  const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
  const fmtDE = d3.formatLocale({ decimal: ",", thousands: ".", grouping: [3], currency: ["", " €"] });
  const F = {
    int: fmtDE.format(",.0f"), d1: fmtDE.format(",.1f"), d2: fmtDE.format(",.2f"),
    pct: fmtDE.format(".0%"), pct1: fmtDE.format(".1%"), pctx: fmtDE.format(".2~%"), spct: v => (v > 0 ? "+" : "") + fmtDE.format(".0%")(v), si: v => fmtDE.format(",.3~s")(v).replace("G", " Mrd").replace("M", " Mio").replace("k", " Tsd"),
  };
  const fmt = (v, f) => v == null || Number.isNaN(v) ? "–" : (typeof f === "function" ? f(v) : (F[f] || F.d1)(v)) ;
  const MONTHS = d3.timeFormatLocale({
    dateTime: "%A, %e. %B %Y, %X", date: "%d.%m.%Y", time: "%H:%M:%S", periods: ["AM", "PM"],
    days: ["Sonntag", "Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag"],
    shortDays: ["So", "Mo", "Di", "Mi", "Do", "Fr", "Sa"],
    months: ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"],
    shortMonths: ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]
  });
  const tfMonth = MONTHS.format("%b %Y"), tfDay = MONTHS.format("%e. %b %Y"), tfYear = MONTHS.format("%Y");

  // ---------- tooltip ----------
  const tip = d3.select("body").append("div").attr("class", "tip").style("opacity", 0);
  function showTip(ev, head, rows) {
    tip.selectAll("*").remove();
    if (head) tip.append("div").attr("class", "tip-h").text(head);
    for (const r of rows) {
      const row = tip.append("div").attr("class", "tip-r");
      if (r.color) row.append("span").attr("class", "tip-k").style("background", r.color);
      row.append("b").text(r.value);
      row.append("span").attr("class", "tip-l").text(r.label || "");
    }
    const pad = 14, w = tip.node().offsetWidth, h = tip.node().offsetHeight;
    let x = ev.clientX + pad, y = ev.clientY + pad;
    if (x + w > innerWidth - 8) x = ev.clientX - w - pad;
    if (y + h > innerHeight - 8) y = ev.clientY - h - pad;
    tip.style("left", x + "px").style("top", y + "px").style("opacity", 1);
  }
  // touch: a tap shows the tooltip (pointerdown); the pointerleave that follows a tap must not hide it again
  const hideTip = ev => { if (ev && ev.pointerType === "touch") return; tip.style("opacity", 0); };
  addEventListener("scroll", () => tip.style("opacity", 0), { passive: true });
  document.addEventListener("pointerdown", ev => { if (!ev.target.closest("svg")) tip.style("opacity", 0); });
  // tooltip value of series s at index i; series with rangeTip show "low–high" from their band
  const tipVal = (s, i, f) => s.rangeTip && s.band && s.band[0][i] != null ? fmt(s.band[0][i], f).replace(/\s*%$/, "") + "–" + fmt(s.band[1][i], f) : fmt(s.values[i], f);
  // remove axis labels that overlap the previous visible one (narrow screens)
  function thinLabels(sel) {
    let right = -Infinity;
    sel.each(function () { const b = this.getBBox(); if (b.x < right + 6) d3.select(this).remove(); else right = b.x + b.width; });
  }
  // shorten an SVG text node with an ellipsis until it fits into maxW pixels
  function fitText(node, maxW) {
    let t = node.textContent;
    if (maxW <= 0 || node.getComputedTextLength() <= maxW) return;
    while (t.length > 1 && node.getComputedTextLength() > maxW) { t = t.slice(0, -1); node.textContent = t.trimEnd() + "…"; }
  }

  // ---------- figure frame ----------
  function frame(spec, root) {
    const fig = d3.select(root).append("figure").attr("class", "fig" + (spec.wide ? " wide" : "")).attr("id", spec.id);
    fig.append("h2").text(spec.title);
    if (spec.subtitle) fig.append("p").attr("class", "sub").text(spec.subtitle);
    if (spec.legend && spec.legend.length) {
      const lg = fig.append("div").attr("class", "legend");
      for (const l of spec.legend) {
        const it = lg.append("span").attr("class", "lg-i");
        if (l.kind === "line" || l.kind === "dash")
          it.append("svg").attr("width", 26).attr("height", 10).append("line").attr("x1", 1).attr("x2", 25).attr("y1", 5).attr("y2", 5)
            .attr("stroke", l.color).attr("stroke-width", 2.5).attr("stroke-dasharray", l.kind === "dash" ? "5 3" : null);
        else if (l.kind === "band") it.append("span").attr("class", "lg-sw").style("background", l.color).style("opacity", 0.35);
        else if (l.kind === "dot") it.append("span").attr("class", "lg-dot").style("background", l.color);
        else it.append("span").attr("class", "lg-sw").style("background", l.color);
        it.append("span").text(l.label);
      }
    }
    const body = fig.append("div").attr("class", "body");
    const foot = fig.append("figcaption");
    if (spec.note) foot.append("div").text(spec.note);
    if (spec.source) foot.append("div").attr("class", "src").text("Daten: " + spec.source);
    if (spec.table) {
      const det = foot.append("details");
      det.append("summary").text("Tabelle anzeigen");
      const t = det.append("table");
      t.append("thead").append("tr").selectAll("th").data(spec.table.cols).join("th").text(d => d);
      t.append("tbody").selectAll("tr").data(spec.table.rows).join("tr").selectAll("td").data(d => d).join("td").text(d => d);
    }
    return body;
  }
  function svgIn(body, h) {
    const W = body.node().clientWidth || 900;
    return { svg: body.append("svg").attr("viewBox", `0 0 ${W} ${h}`).attr("width", "100%").attr("height", h), W };
  }
  function yGrid(g, y, W, m, f) {
    const ax = g.append("g").attr("class", "grid");
    const ticks = y.ticks(5);
    ax.selectAll("line").data(ticks).join("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y).attr("y2", y);
    ax.selectAll("text").data(ticks).join("text").attr("x", m.l - 8).attr("y", d => y(d) + 4).attr("text-anchor", "end").text(d => fmt(d, f));
  }
  function annotate(g, spec, x, y, m, H, W) {
    for (const a of spec.annotations || []) {
      const xx = x(a.x instanceof Date ? a.x : (spec.xTime ? new Date(a.x) : a.x));
      if (a.x2 != null) {
        const xx2 = x(spec.xTime ? new Date(a.x2) : a.x2);
        g.append("rect").attr("class", "shade").attr("x", xx).attr("width", xx2 - xx).attr("y", m.t).attr("height", H - m.t - m.b);
      } else g.append("line").attr("class", "anno-l").attr("x1", xx).attr("x2", xx).attr("y1", m.t + (a.dy || 0)).attr("y2", H - m.b);
      const anchor = a.anchor || (xx > W * 0.75 ? "end" : "start");
      const t = g.append("text").attr("class", "anno").attr("x", xx + (anchor === "end" ? -5 : 5)).attr("y", m.t + 12 + (a.dy || 0)).attr("text-anchor", anchor);
      String(a.label).split("\n").forEach((s, i) => t.append("tspan").attr("x", xx + (anchor === "end" ? -5 : 5)).attr("dy", i ? 14 : 0).text(s));
      // on narrow charts annotations collide: keep the marker line, drop a label that overlaps an earlier one or the edge
      const bb = t.node().getBBox(), boxes = g.node().__anno || (g.node().__anno = []);
      if (a.label && (bb.x < 0 || bb.x + bb.width > W || boxes.some(o => bb.x < o.x + o.width + 3 && o.x < bb.x + bb.width + 3 && bb.y < o.y + o.height && o.y < bb.y + bb.height))) t.remove();
      else boxes.push(bb);
    }
    for (const h of spec.hlines || []) {
      g.append("line").attr("class", "anno-h").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(h.y)).attr("y2", y(h.y));
      g.append("text").attr("class", "anno").attr("x", m.l + 6).attr("y", y(h.y) - 5).text(h.label);
    }
  }

  // ---------- time series: stacked area and/or lines ----------
  function timeseries(spec, body) {
    const W0 = body.node().clientWidth || 900;
    const H = spec.height || (W0 < 560 ? 300 : 380), m = { t: 14, r: spec.endLabels ? Math.min(120, Math.round(W0 * 0.26)) : 16, b: 30, l: W0 < 560 ? 48 : 62 };
    const { svg, W } = svgIn(body, H);
    const X = spec.x.map(d => spec.xTime ? new Date(d) : d);
    const x = (spec.xTime ? d3.scaleUtc() : spec.xLog ? d3.scaleLog() : d3.scaleLinear()).domain(d3.extent(X)).range([m.l, W - m.r]);
    const stacks = (spec.series || []).filter(s => s.stack);
    const lines = (spec.series || []).filter(s => !s.stack);
    let cum = X.map(() => 0);
    const stacked = stacks.map(s => { const lo = cum.slice(); cum = cum.map((c, i) => c + (s.values[i] || 0)); return { s, lo, hi: cum.slice() }; });
    const maxY = spec.yMax || d3.max([d3.max(cum), ...lines.map(s => d3.max(s.values))]) * 1.05;
    const minY = spec.yMin != null ? spec.yMin : Math.min(0, d3.min(lines.map(s => d3.min(s.values))) || 0);
    const y = d3.scaleLinear().domain([minY, maxY]).nice().range([H - m.b, m.t]);
    const g = svg.append("g");
    for (const a of (spec.annotations || []).filter(a => a.x2 != null)) annotate(g, { ...spec, annotations: [a] }, x, y, m, H, W);
    yGrid(g, y, W, m, spec.yFmt);
    const area = d3.area().x((d, i) => x(X[i])).y0(d => y(d[0])).y1(d => y(d[1])).curve(d3.curveMonotoneX);
    for (const st of stacked)
      g.append("path").attr("d", area(st.lo.map((l, i) => [l, st.hi[i]]))).attr("fill", st.s.color).attr("stroke", css("--surface")).attr("stroke-width", 0.6);
    const line = d3.line().defined(v => v != null).x((d, i) => x(X[i])).y(d => y(d)).curve(d3.curveMonotoneX);
    for (const s of lines) {
      g.append("path").attr("d", line(s.values)).attr("fill", "none").attr("stroke", s.color).attr("stroke-width", s.width || 2)
        .attr("stroke-dasharray", s.dash ? "5 4" : null);
      if (s.band) g.append("path").attr("d", d3.area().defined((d, i) => s.band[0][i] != null).x((d, i) => x(X[i])).y0((d, i) => y(s.band[0][i])).y1((d, i) => y(s.band[1][i])).curve(d3.curveMonotoneX)(X)).attr("fill", s.color).attr("opacity", 0.15);
    }
    if (spec.endLabels) {
      const lab = lines.filter(s => !s.noLabel).map(s => { const i = s.values.length - 1 - [...s.values].reverse().findIndex(v => v != null); return { s, y: y(s.values[i]) }; });
      lab.sort((a, b) => a.y - b.y); for (let i = 1; i < lab.length; i++) if (lab[i].y - lab[i - 1].y < 14) lab[i].y = lab[i - 1].y + 14;
      for (const l of lab) fitText(g.append("text").attr("class", "endlab").attr("x", W - m.r + 6).attr("y", l.y + 4).text(l.s.name).node(), m.r - 8);
    }
    // x axis
    const xa = g.append("g").attr("class", "xaxis").attr("transform", `translate(0,${H - m.b})`);
    xa.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("class", "base");
    const xt = spec.xTicks || (spec.xTime ? x.ticks(Math.min(12, W / 80)) : spec.xLog ? x.ticks(6).filter(t => [1, 2, 5].includes(+t.toExponential().charAt(0))) : x.ticks(Math.min(12, W / 70)));
    xa.selectAll("text").data(spec.xLabels ? X : xt).join("text").attr("x", x).attr("y", 18).attr("text-anchor", "middle").text((d, i) => spec.xLabels ? spec.xLabels[i] : spec.xTime ? tfYear(d) : (spec.xFmt ? fmt(d, spec.xFmt) : d));
    thinLabels(xa.selectAll("text"));
    annotate(g, { ...spec, annotations: (spec.annotations || []).filter(a => a.x2 == null) }, x, y, m, H, W);
    // crosshair
    const ch = g.append("line").attr("class", "cross").attr("y1", m.t).attr("y2", H - m.b).style("opacity", 0);
    svg.append("rect").attr("x", m.l).attr("y", m.t).attr("width", W - m.l - m.r).attr("height", H - m.t - m.b).attr("fill", "transparent")
      .on("pointermove pointerdown", ev => {
        const [px] = d3.pointer(ev); const xv = x.invert(px);
        const i = d3.bisectCenter(X.map(Number), +xv); ch.attr("x1", x(X[i])).attr("x2", x(X[i])).style("opacity", 1);
        const rows = [...stacks].reverse().concat(lines).map(s => ({ color: s.color, value: tipVal(s, i, spec.tipFmt || spec.yFmt), label: s.name }));
        if (spec.totalLabel) rows.unshift({ value: fmt(cum[i], spec.tipFmt || spec.yFmt), label: spec.totalLabel });
        showTip(ev, spec.xTime ? (spec.xUnit === "day" ? tfDay(X[i]) : spec.xUnit === "year" ? tfYear(X[i]) : tfMonth(X[i])) : (spec.xLabels ? spec.xLabels[i] : spec.xFmt ? fmt(X[i], spec.xFmt) : X[i]) + (spec.xSuffix || ""), rows);
      }).on("pointerleave", ev => { ch.style("opacity", 0); hideTip(ev); });
  }

  // ---------- vertical bars (histogram) ----------
  function bars(spec, body) {
    const H = spec.height || 340, m = { t: 14, r: 16, b: 34, l: 62 };
    const { svg, W } = svgIn(body, H);
    const n = spec.x.length;
    const x = d3.scaleBand().domain(d3.range(n)).range([m.l, W - m.r]).paddingInner(n > 60 ? 0.08 : 0.2);
    const series = spec.series;
    let cum = spec.x.map(() => 0);
    const y = d3.scaleLinear().domain([0, spec.yMax || d3.max(spec.x.map((_, i) => d3.sum(series, s => s.values[i]))) * 1.05]).nice().range([H - m.b, m.t]);
    const g = svg.append("g");
    yGrid(g, y, W, m, spec.yFmt);
    for (const s of series) {
      const lo = cum.slice(); cum = cum.map((c, i) => c + (s.values[i] || 0));
      g.append("g").selectAll("rect").data(s.values).join("rect")
        .attr("x", (d, i) => x(i)).attr("width", x.bandwidth()).attr("y", (d, i) => y(lo[i] + (d || 0))).attr("height", (d, i) => Math.max(0, y(lo[i]) - y(lo[i] + (d || 0))))
        .attr("fill", (d, i) => (spec.highlight && spec.highlight.includes(i)) ? (s.hl || css("--accent2")) : s.color).attr("rx", n > 60 ? 0 : 2);
    }
    const xa = g.append("g").attr("transform", `translate(0,${H - m.b})`).attr("class", "xaxis");
    xa.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("class", "base");
    const every = Math.ceil(n / Math.max(4, W / 60));
    xa.selectAll("text").data(spec.x.map((d, i) => [d, i]).filter(([d, i]) => spec.xTicks ? spec.xTicks.includes(d) : i % every === 0)).join("text")
      .attr("x", ([d, i]) => x(i) + x.bandwidth() / 2).attr("y", 18).attr("text-anchor", "middle").text(([d]) => spec.xFmt ? fmt(d, spec.xFmt) : d);
    thinLabels(xa.selectAll("text"));
    for (const a of spec.annotations || []) {
      const i = spec.x.indexOf(a.x); if (i < 0) continue;
      const xx = x(i) + x.bandwidth() / 2, yy = y(d3.sum(series, s => s.values[i] || 0));
      g.append("line").attr("class", "anno-l").attr("x1", xx).attr("x2", xx).attr("y1", yy - 4).attr("y2", yy - 22 - (a.dy || 0));
      g.append("text").attr("class", "anno").attr("x", xx + (a.anchor === "end" ? -4 : 4)).attr("y", yy - 26 - (a.dy || 0)).attr("text-anchor", a.anchor || "middle").text(a.label);
    }
    svg.append("g").selectAll("rect").data(spec.x).join("rect").attr("x", (d, i) => x(i) - x.step() * x.paddingInner() / 2).attr("width", x.step())
      .attr("y", m.t).attr("height", H - m.t - m.b).attr("fill", "transparent")
      .on("pointermove pointerdown", (ev, d) => { const i = spec.x.indexOf(d); showTip(ev, (spec.xFmt ? fmt(d, spec.xFmt) : d) + (spec.xSuffix || ""), series.map(s => ({ color: s.color, value: fmt(s.values[i], spec.tipFmt || spec.yFmt), label: s.name }))); })
      .on("pointerleave", hideTip);
  }

  // ---------- horizontal ranking: bars or dots (dumbbell) ----------
  function ranking(spec, body) {
    const W0 = body.node().clientWidth || 900;
    // narrow screens: the label column would eat the chart, so labels move onto their own line above each bar,
    // value labels go to the right end of that line, and group headings get a line of their own
    const narrow = W0 < 560 && (spec.labelW || 190) > W0 * 0.3;
    const rowH = spec.rowH || 22, m = narrow ? { t: 22, r: 6, b: 8, l: 6 } : { t: 22, r: 70, b: 8, l: spec.labelW || 190 };
    const lineH = narrow ? 14 : 0, grpH = narrow ? 22 : 0;
    const ys = []; let acc = m.t;
    spec.rows.forEach(r => { if (r.group && narrow) acc += grpH; ys.push(acc + lineH + rowH / 2); acc += rowH + lineH; });
    const H = acc + m.b;
    const { svg, W } = svgIn(body, H);
    const vals = spec.rows.flatMap(r => r.values.filter(v => v != null)).concat(spec.mode === "dots" ? [] : spec.rows.map(r => d3.sum(r.values)));
    const x = d3.scaleLinear().domain([spec.xMin != null ? spec.xMin : Math.min(0, d3.min(vals)), spec.xMax || d3.max(vals) * 1.02]).nice().range([m.l, W - m.r]);
    const g = svg.append("g");
    const ticks = x.ticks(W < 700 ? 4 : 6);
    g.append("g").attr("class", "grid").selectAll("line").data(ticks).join("line").attr("x1", x).attr("x2", x).attr("y1", m.t - 6).attr("y2", H - m.b);
    g.append("g").attr("class", "grid").selectAll("text").data(ticks).join("text").attr("x", x).attr("y", m.t - 10)
      .attr("text-anchor", (d, i) => narrow && i === 0 && x(d) < 20 ? "start" : narrow && x(d) > W - 20 ? "end" : "middle").text(d => fmt(d, spec.xFmt));
    if (spec.ref != null) g.append("line").attr("class", "anno-h").attr("x1", x(spec.ref)).attr("x2", x(spec.ref)).attr("y1", m.t - 6).attr("y2", H - m.b);
    spec.rows.forEach((r, i) => {
      const yy = ys[i];
      const row = g.append("g").attr("class", "row");
      const tot = spec.mode === "dots" ? d3.max(r.values.filter(v => v != null)) : d3.sum(r.values);
      const vtxt = r.valueLabel || fmt(spec.mode === "dots" ? r.values[r.values.length - 1] : tot, spec.xFmt);
      if (narrow) {
        if (r.group) g.append("text").attr("class", "grp").attr("x", 0).attr("y", yy - rowH / 2 - lineH - 8).text(r.group);
        const ly = yy - rowH * 0.34 - 4;
        const vl = row.append("text").attr("class", "vlab").attr("x", W - m.r).attr("y", ly).attr("text-anchor", "end").text(vtxt);
        const lab = row.append("text").attr("class", "rlab" + (r.bold ? " b" : "")).attr("x", m.l).attr("y", ly).text(r.label);
        fitText(lab.node(), W - m.r - m.l - vl.node().getComputedTextLength() - 10);
      } else {
        if (r.group) g.append("text").attr("class", "grp").attr("x", 0).attr("y", yy + 4).text(r.group);
        row.append("text").attr("class", "rlab" + (r.bold ? " b" : "")).attr("x", m.l - 8).attr("y", yy + 4).attr("text-anchor", "end").text(r.label);
      }
      if (spec.mode === "dots") {
        const vs = r.values.filter(v => v != null);
        if (vs.length > 1) row.append("line").attr("class", "dumb").attr("x1", x(d3.min(vs))).attr("x2", x(d3.max(vs))).attr("y1", yy).attr("y2", yy);
        r.values.forEach((v, k) => v != null && row.append("circle").attr("cx", x(v)).attr("cy", yy).attr("r", 5.5).attr("fill", spec.colors[k]).attr("stroke", css("--surface")).attr("stroke-width", 2));
        if (!narrow) row.append("text").attr("class", "vlab").attr("x", x(d3.max(vs)) + 10).attr("y", yy + 4).text(vtxt);
      } else {
        let lo = 0;
        r.values.forEach((v, k) => { const x0 = x(Math.min(lo, lo + v)), x1 = x(Math.max(lo, lo + v)); row.append("rect").attr("x", x0 + (k ? 1 : 0)).attr("width", Math.max(0, x1 - x0 - (k ? 1 : 0))).attr("y", yy - rowH * 0.34).attr("height", rowH * 0.68).attr("rx", 2).attr("fill", r.color || spec.colors[k]); lo += v; });
        if (!narrow) row.append("text").attr("class", "vlab").attr("x", x(Math.max(0, tot)) + 6).attr("y", yy + 4).text(vtxt);
      }
      row.append("rect").attr("x", 0).attr("width", W).attr("y", yy - rowH / 2 - lineH).attr("height", rowH + lineH).attr("fill", "transparent")
        .on("pointermove pointerdown", ev => showTip(ev, r.label, (r.tip || r.values.map((v, k) => ({ color: spec.colors[k], value: fmt(v, spec.xFmt), label: (spec.names || [])[k] }))))).on("pointerleave", hideTip);
    });
  }

  // ---------- scatter ----------
  function scatter(spec, body) {
    const H = spec.height || 440, m = { t: 14, r: 20, b: 44, l: 62 };
    const { svg, W } = svgIn(body, H);
    const P = spec.points; // {x,y,r?,g?,label?,show?}
    const x = (spec.xLog ? d3.scaleLog() : d3.scaleLinear()).domain(spec.xDomain || d3.extent(P, d => d.x)).nice().range([m.l, W - m.r]);
    const y = (spec.yLog ? d3.scaleLog() : d3.scaleLinear()).domain(spec.yDomain || d3.extent(P, d => d.y)).nice().range([H - m.b, m.t]);
    const rS = spec.sizeBy ? d3.scaleSqrt().domain([0, d3.max(P, d => d.r)]).range([0, spec.maxR || 16]) : () => spec.r || 4;
    const g = svg.append("g");
    const nice125 = t => [1, 2, 5].includes(+t.toExponential().charAt(0));
    const thin = t => t.length > 9 ? t.filter(v => +v.toExponential().charAt(0) === 1) : t;
    const yt = spec.yLog ? thin(y.ticks(6).filter(nice125)) : y.ticks(5), xt = spec.xLog ? thin(x.ticks(6).filter(nice125)) : x.ticks(6);
    g.append("g").attr("class", "grid").selectAll("line").data(yt).join("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y).attr("y2", y);
    g.append("g").attr("class", "grid").selectAll("text").data(yt).join("text").attr("x", m.l - 8).attr("y", d => y(d) + 4).attr("text-anchor", "end").text(d => fmt(d, spec.yFmt));
    g.append("g").attr("class", "grid").selectAll("line").data(xt).join("line").attr("y1", m.t).attr("y2", H - m.b).attr("x1", x).attr("x2", x);
    thinLabels(g.append("g").attr("class", "xaxis").selectAll("text").data(xt).join("text").attr("x", x).attr("y", H - m.b + 18).attr("text-anchor", "middle").text(d => fmt(d, spec.xFmt)));
    g.append("text").attr("class", "axt").attr("x", W - m.r).attr("y", H - 6).attr("text-anchor", "end").text(spec.xLabel + " →");
    g.append("text").attr("class", "axt").attr("x", m.l - 54).attr("y", m.t - 2 + 0).attr("transform", `rotate(-90 ${m.l - 48} ${m.t})`).attr("text-anchor", "end").text("← " + spec.yLabel);
    if (spec.fit) g.append("path").attr("class", "fit").attr("d", d3.line()(spec.fit.map(([a, b]) => [x(a), y(b)])));
    const col = d => (spec.groups ? spec.groups[d.g].color : css("--s1"));
    const order = [...P].sort((a, b) => (b.r || 0) - (a.r || 0));
    g.append("g").selectAll("circle").data(order).join("circle").attr("cx", d => x(d.x)).attr("cy", d => y(d.y)).attr("r", d => Math.max(2.5, rS(d.r)))
      .attr("fill", col).attr("fill-opacity", spec.opacity || 0.7).attr("stroke", css("--surface")).attr("stroke-width", 1);
    const lab = P.filter(d => d.show);
    g.append("g").selectAll("text").data(lab).join("text").attr("class", "plab").attr("x", d => x(d.x) + (d.dx != null ? d.dx : 6)).attr("y", d => y(d.y) + (d.dy != null ? d.dy : -6))
      .attr("text-anchor", d => d.anchor || "start").text(d => d.label)
      .each(function (d) { const b = this.getBBox(); if (b.x + b.width > W - 2) d3.select(this).attr("text-anchor", "end").attr("x", x(d.x) - 6); else if (b.x < 2) d3.select(this).attr("text-anchor", "start").attr("x", x(d.x) + 6); });
    const del = d3.Delaunay.from(P, d => x(d.x), d => y(d.y));
    const hl = g.append("circle").attr("r", 7).attr("fill", "none").attr("stroke", css("--ink")).attr("stroke-width", 1.5).style("opacity", 0);
    svg.append("rect").attr("x", m.l).attr("y", m.t).attr("width", W - m.l - m.r).attr("height", H - m.t - m.b).attr("fill", "transparent")
      .on("pointermove pointerdown", ev => {
        const [px, py] = d3.pointer(ev); const i = del.find(px, py); const d = P[i];
        if (Math.hypot(x(d.x) - px, y(d.y) - py) > 30) { hl.style("opacity", 0); return hideTip(); }
        hl.attr("cx", x(d.x)).attr("cy", y(d.y)).attr("r", Math.max(2.5, rS(d.r)) + 3).style("opacity", 1);
        showTip(ev, d.label, [{ value: fmt(d.y, spec.yFmt), label: spec.yLabel }, { value: fmt(d.x, spec.xFmt), label: spec.xLabel }].concat(d.extra || []));
      }).on("pointerleave", ev => { hl.style("opacity", 0); hideTip(ev); });
  }

  // ---------- choropleth from precomputed SVG paths ----------
  function choropleth(spec, body) {
    const geo = window.GEO[spec.geo]; // {w,h,ids:[],paths:[],names:[], outline}
    if (!geo) { body.append("p").attr("class", "loading").text("Karte lädt …"); return; }
    const wrap = body.append("div").attr("class", "mapwrap");
    const vals = new Map(spec.values.map(d => [d[0], d[1]]));
    const ext = spec.domain;
    let color;
    if (spec.diverging) color = d3.scaleDiverging(t => d3.interpolateRgbBasis([css("--div-neg"), css("--div-mid"), css("--div-pos")])(t)).domain([ext[0], spec.mid || 0, ext[1]]).clamp(true);
    else color = (spec.log ? d3.scaleSequentialLog : d3.scaleSequential)(t => d3.interpolateRgbBasis(((css("--surface") || "").toLowerCase() === "#191919" && spec.rampDark) || spec.ramp || [css("--seq0"), css("--seq1"), css("--seq2"), css("--seq3")])(t)).domain(ext).clamp(true);
    const sc = Math.min(1, 1);
    const svg = wrap.append("svg").attr("viewBox", `0 0 ${geo.w} ${geo.h}`).attr("class", "map");
    const g = svg.append("g");
    g.selectAll("path").data(geo.ids).join("path").attr("d", (d, i) => geo.paths[i])
      .attr("fill", d => { const v = vals.get(d); return v == null ? css("--nodata") : color(Math.max(ext[0], Math.min(ext[1], v))); })
      .attr("stroke", spec.stroke === false ? "none" : css("--surface")).attr("stroke-width", spec.strokeW || 0.3)
      .on("pointermove pointerdown", function (ev, d) {
        d3.select(this).raise().attr("stroke", css("--ink")).attr("stroke-width", 1.2);
        const i = geo.ids.indexOf(d);
        const ex = (spec.extra && spec.extra[d]) || [];
        showTip(ev, geo.names[i], [{ value: fmt(vals.get(d), spec.fmt), label: spec.valueLabel }].concat(ex.map(e => ({ value: e[0], label: e[1] }))));
      })
      .on("pointerleave", function (ev) { d3.select(this).attr("stroke", spec.stroke === false ? "none" : css("--surface")).attr("stroke-width", spec.strokeW || 0.3); hideTip(ev); });
    if (geo.outline) svg.append("path").attr("d", geo.outline).attr("fill", "none").attr("stroke", css("--ink2")).attr("stroke-width", 0.6).attr("pointer-events", "none");
    for (const l of spec.labels || []) {
      svg.append("text").attr("class", "maplab-h").attr("x", l[0]).attr("y", l[1]).text(l[2]);
      svg.append("text").attr("class", "maplab").attr("x", l[0]).attr("y", l[1]).text(l[2]);
    }
    // legend gradient
    const lw = 260, lg = body.insert("div", ":first-child").attr("class", "maplegend");
    const ls = lg.append("svg").attr("width", lw + 20).attr("height", 34);
    const gid = "grad-" + spec.id;
    const grad = ls.append("defs").append("linearGradient").attr("id", gid);
    d3.range(0, 1.01, 0.1).forEach(t => {
      const v = spec.diverging ? (t < 0.5 ? ext[0] + ((spec.mid || 0) - ext[0]) * t * 2 : (spec.mid || 0) + (ext[1] - (spec.mid || 0)) * (t - 0.5) * 2)
        : spec.log ? Math.exp(Math.log(ext[0]) + (Math.log(ext[1]) - Math.log(ext[0])) * t) : ext[0] + (ext[1] - ext[0]) * t;
      grad.append("stop").attr("offset", t).attr("stop-color", color(v));
    });
    ls.append("rect").attr("x", 10).attr("y", 4).attr("width", lw).attr("height", 10).attr("fill", `url(#${gid})`).attr("rx", 2);
    const lx = (spec.diverging ? d3.scaleLinear().domain([ext[0], spec.mid || 0, ext[1]]).range([10, 10 + lw / 2, 10 + lw]) : (spec.log ? d3.scaleLog() : d3.scaleLinear()).domain(ext).range([10, 10 + lw]));
    const lt = spec.legendTicks || (spec.log ? lx.ticks(4) : lx.ticks(4));
    ls.selectAll("text").data(lt).join("text").attr("x", lx).attr("y", 30).attr("text-anchor", "middle").attr("class", "lgt").text(d => fmt(d, spec.fmt));
    if (spec.legendTitle) lg.append("span").attr("class", "lgtitle").text(spec.legendTitle);
  }

  // ---------- heatmap (matrix / calendar) ----------
  function heatmap(spec, body) {
    const cw = spec.cellW, ch = spec.cellH || 14, m = { t: 22, r: 10, b: 6, l: spec.labelW || 44 };
    const nx = spec.xLabels.length, ny = spec.yLabels.length;
    const { svg, W } = svgIn(body, m.t + m.b + ch * ny);
    const w = cw || (W - m.l - m.r) / nx;
    const vals = spec.values.flat().filter(v => v != null);
    const color = d3.scaleSequential(t => d3.interpolateRgbBasis(((css("--surface") || "").toLowerCase() === "#191919" && spec.rampDark) || spec.ramp || [css("--seq0"), css("--seq1"), css("--seq2"), css("--seq3")])(t))
      .domain(spec.domain || [0, d3.quantile(vals.sort(d3.ascending), 0.995)]).clamp(true);
    const g = svg.append("g");
    spec.values.forEach((row, j) => row.forEach((v, i) => {
      g.append("rect").attr("x", m.l + i * w).attr("y", m.t + j * ch).attr("width", Math.max(0.5, w - (w > 4 ? 1 : 0))).attr("height", ch - 1)
        .attr("fill", v == null ? "transparent" : color(v))
        .on("pointermove pointerdown", ev => v != null && showTip(ev, (spec.tipHead ? spec.tipHead(i, j) : `${spec.yLabels[j]} · ${spec.xLabels[i]}`), [{ value: fmt(v, spec.fmt), label: spec.valueLabel }]))
        .on("pointerleave", hideTip);
    }));
    g.selectAll(".yl").data(spec.yLabels).join("text").attr("class", "hl").attr("x", m.l - 6).attr("y", (d, j) => m.t + j * ch + ch * 0.75).attr("text-anchor", "end").text(d => d);
    const ev = spec.xEvery || 1;
    g.selectAll(".xl").data(spec.xLabels.map((d, i) => [d, i]).filter(([d, i]) => spec.xTickIdx ? spec.xTickIdx.includes(i) : i % ev === 0)).join("text").attr("class", "hl")
      .attr("x", ([d, i]) => m.l + i * w + (spec.xTickIdx ? 0 : w / 2)).attr("y", m.t - 8).attr("text-anchor", spec.xTickIdx ? "start" : "middle").text(([d, i]) => spec.xTickLabels ? spec.xTickLabels[spec.xTickIdx.indexOf(i)] : d);
  }

  // ---------- small multiples of time series ----------
  function multiples(spec, body) {
    const grid = body.append("div").attr("class", "mult");
    const all = spec.panels.flatMap(p => p.series.flatMap(s => s.values)).filter(v => v != null);
    const yMax = spec.yMax || d3.max(all), yMin = spec.yMin != null ? spec.yMin : 0;
    for (const p of spec.panels) {
      const cell = grid.append("div").attr("class", "mcell");
      cell.append("div").attr("class", "mtitle").text(p.title);
      if (p.sub) cell.append("div").attr("class", "msub").text(p.sub);
      const W = 220, H = 120, m = { t: 6, r: 6, b: 18, l: 30 };
      const svg = cell.append("svg").attr("viewBox", `0 0 ${W} ${H}`).attr("width", "100%");
      const X = spec.x.map(d => spec.xTime ? new Date(d) : d);
      const x = (spec.xTime ? d3.scaleUtc() : d3.scaleLinear()).domain(d3.extent(X)).range([m.l, W - m.r]);
      const y = d3.scaleLinear().domain([yMin, yMax]).nice().range([H - m.b, m.t]).clamp(true);
      const yt = y.ticks(3);
      if (yMin < 0) svg.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(0)).attr("y2", y(0)).attr("stroke", css("--ink2")).attr("stroke-width", 1);
      svg.append("g").attr("class", "grid").selectAll("line").data(yt).join("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y).attr("y2", y);
      svg.append("g").attr("class", "grid small").selectAll("text").data(yt).join("text").attr("x", m.l - 4).attr("y", d => y(d) + 3).attr("text-anchor", "end").text(d => fmt(d, spec.yFmt));
      if (spec.ref != null) svg.append("line").attr("x1", m.l).attr("x2", W - m.r).attr("y1", y(spec.ref)).attr("y2", y(spec.ref)).attr("stroke", css("--ink2")).attr("stroke-width", 1).attr("stroke-dasharray", "3 3");
      if (p.xl) {
        // panel-specific axis: value of the lowest group on the left, highest on the right
        const xa = svg.append("g").attr("class", "xaxis small");
        xa.append("text").attr("x", m.l).attr("y", H - 4).attr("text-anchor", "start").text(p.xl[0]);
        xa.append("text").attr("x", W - m.r).attr("y", H - 4).attr("text-anchor", "end").text(p.xl[1]);
        xa.append("text").attr("x", (m.l + W - m.r) / 2).attr("y", H - 4).attr("text-anchor", "middle").text(p.xl[2] || "→");
      } else {
        const xt = spec.xTicks || x.ticks(3);
        svg.append("g").attr("class", "xaxis small").selectAll("text").data(xt).join("text").attr("x", d => x(spec.xTime ? new Date(d) : d)).attr("y", H - 4).attr("text-anchor", "middle").text(d => spec.xTime ? tfYear(new Date(d)) : d);
      }
      for (const s of p.series) {
        if (s.band) svg.append("path").attr("d", d3.area().defined((d, i) => s.band[0][i] != null).x((d, i) => x(X[i])).y0((d, i) => y(s.band[0][i])).y1((d, i) => y(s.band[1][i]))(X)).attr("fill", s.color).attr("opacity", 0.22);
        if (s.area) svg.append("path").attr("d", d3.area().defined(v => v != null).x((d, i) => x(X[i])).y0(y(0)).y1(d => y(d))(s.values)).attr("fill", s.color).attr("opacity", 0.85);
        else svg.append("path").attr("d", d3.line().defined(v => v != null).x((d, i) => x(X[i])).y(d => y(d))(s.values)).attr("fill", "none").attr("stroke", s.color).attr("stroke-width", s.width || 1.6).attr("stroke-dasharray", s.dash ? "3 2" : null);
      }
      const ch = svg.append("line").attr("class", "cross").attr("y1", m.t).attr("y2", H - m.b).style("opacity", 0);
      svg.append("rect").attr("x", m.l).attr("y", 0).attr("width", W - m.l - m.r).attr("height", H).attr("fill", "transparent")
        .on("pointermove pointerdown", ev => { const [px] = d3.pointer(ev); const i = d3.bisectCenter(X.map(Number), +x.invert(px)); ch.attr("x1", x(X[i])).attr("x2", x(X[i])).style("opacity", 1);
          showTip(ev, p.title + " · " + (spec.xTime ? tfYear(X[i]) : X[i]), p.series.map(s => ({ color: s.color, value: tipVal(s, i, spec.tipFmt || spec.yFmt), label: s.name }))); })
        .on("pointerleave", ev => { ch.style("opacity", 0); hideTip(ev); });
      if (spec.endValues === "right") {
        // value of the highest group for every series, pushed apart if they would overlap
        const n = X.length - 1, cx = x(X[n]);
        const labs = p.series.map(s => ({ s, v: s.values[n] })).filter(l => l.v != null).map(l => ({ ...l, y: y(l.v) })).sort((a, b) => a.y - b.y);
        labs.forEach((l, i) => { l.ty = l.y - 6; if (i && l.ty < labs[i - 1].ty + 12) l.ty = labs[i - 1].ty + 12; });
        if (labs.length && labs[0].ty < m.t + 8) { const d = m.t + 8 - labs[0].ty; labs.forEach(l => l.ty += d); }
        for (const l of labs) {
          svg.append("circle").attr("cx", cx).attr("cy", l.y).attr("r", 3).attr("fill", l.s.color).style("pointer-events", "none");
          svg.append("text").attr("class", "endval").attr("x", cx - 5).attr("y", l.ty).attr("text-anchor", "end").style("pointer-events", "none").text(fmt(l.v, spec.yFmt));
        }
      } else if (spec.endValues) {
        // first and last value of the main series, so the size of the gap can be read without the axis
        const s = p.series[p.series.length - 1], n = s.values.length - 1;
        [[0, "start", 4], [n, "end", -4]].forEach(([i, anc, dx]) => {
          const v = s.values[i]; if (v == null) return;
          const cx = x(X[i]), cy = y(v);
          svg.append("circle").attr("cx", cx).attr("cy", cy).attr("r", 3).attr("fill", s.color).style("pointer-events", "none");
          svg.append("text").attr("class", "endval").attr("x", cx + dx).attr("y", cy < m.t + 14 ? cy + 13 : cy - 6).attr("text-anchor", anc).style("pointer-events", "none").text(fmt(v, spec.yFmt));
        });
      }
    }
  }

  // ---------- stat tiles ----------
  function tiles(spec, body) {
    const row = body.append("div").attr("class", "tiles");
    for (const t of spec.tiles) {
      const c = row.append("div").attr("class", "tile");
      c.append("div").attr("class", "tile-v").text(t.value);
      c.append("div").attr("class", "tile-l").text(t.label);
      if (t.sub) c.append("div").attr("class", "tile-s").text(t.sub);
    }
  }

  // ---------- fact cards ----------
  function facts(spec, body) {
    const row = body.append("ol").attr("class", "facts");
    for (const f of spec.items) {
      const c = row.append("li").attr("class", "fact");
      c.append("div").attr("class", "fact-tag").text(f.tag);
      const h = c.append("div").attr("class", "fact-h");
      h.append("span").attr("class", "fact-lead").text(f.lead + " ");
      f.title.split(/==(.+?)==/).forEach((t, i) => t && h.append("span").attr("class", i % 2 ? "mark" : null).text(t));
      if (f.bars) {
        const mx = d3.max(f.bars.rows, d => Math.max(d.exp, d.act));
        const g = c.append("div").attr("class", "fbars");
        for (const b of f.bars.rows) {
          g.append("div").attr("class", "fb-l").text(b.label);
          const t = g.append("div").attr("class", "fb-t");
          for (const [k, v] of [["exp", b.exp], ["act", b.act]]) {
            const row = t.append("div").attr("class", "fb-r " + k);
            row.append("div").attr("class", "fb-b").style("width", (100 * v / mx * 0.66) + "%");
            row.append("span").attr("class", "fb-v").text(fmt(v, f.bars.fmt) + (k === "act" ? (f.bars.unit[0] === "-" ? "" : " ") + f.bars.unit : ""));
          }
        }
      }
      c.append("div").attr("class", "fact-t").text(f.text);
    }
  }

  const R = { timeseries, bars, ranking, scatter, choropleth, heatmap, multiples, tiles, facts };
  // resolve "var(--x)" color strings to concrete colors for the current theme
  function resolve(o) {
    if (typeof o === "string") return o.startsWith("var(--") ? css(o.slice(4, -1)) : o;
    if (Array.isArray(o)) return o.map(resolve);
    if (o && typeof o === "object") { const r = {}; for (const k in o) r[k] = resolve(o[k]); return r; }
    return o;
  }
  window.renderAll = function (root) {
    d3.select(root).selectAll("*").remove();
    for (const sec0 of window.DATA.sections) {
      const sec = { ...sec0, charts: sec0.charts.map(resolve) };
      const s = d3.select(root).append("section");
      s.append("h3").attr("class", "sec").text(sec.title);
      if (sec.intro) s.append("p").attr("class", "intro").text(sec.intro);
      const grid = s.append("div").attr("class", "grid2");
      for (const spec of sec.charts) {
        try { R[spec.type](spec, frame(spec, grid.node())); }
        catch (e) { console.error(spec.id, e); }
      }
    }
  };
})();
