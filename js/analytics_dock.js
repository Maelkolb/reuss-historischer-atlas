window.REUSS_DOCK = (() => {
  const I = window.REUSS_I18N;
  const S = window.REUSS_SYMBOLOGY;

  let bundle = null;
  let handlers = {};
  let isOpen = false;
  let activeTab = "transect";
  let activeCorrId = null;
  let compareMode = "landestheil";

  function init(atlasBundle, cb) {
    bundle = atlasBundle;
    handlers = cb || {};
    const corrs = (bundle.analytics && bundle.analytics.correlations) || [];
    if (corrs.length) activeCorrId = corrs[0].id;
  }

  function open(tab) {
    if (tab) activeTab = tab;
    isOpen = true;
    const dock = document.getElementById("analytics-dock");
    if (dock) dock.hidden = false;
    const btn = document.getElementById("btn-dock-toggle");
    if (btn) {
      btn.setAttribute("aria-expanded", "true");
      btn.classList.add("is-active");
    }
    syncTabButtons();
    render();
    if (handlers.onResize) handlers.onResize();
  }

  function close() {
    isOpen = false;
    const dock = document.getElementById("analytics-dock");
    if (dock) dock.hidden = true;
    const btn = document.getElementById("btn-dock-toggle");
    if (btn) {
      btn.setAttribute("aria-expanded", "false");
      btn.classList.remove("is-active");
    }
    window.REUSS_LAYERS.hideTransectPoint();
    if (handlers.onResize) handlers.onResize();
  }

  function setTab(tab) {
    activeTab = tab;
    if (!isOpen) open(tab);
    else {
      syncTabButtons();
      render();
    }
  }

  function setCorrId(id) {
    activeCorrId = id;
    if (isOpen && activeTab === "corr") render();
  }

  function syncTabButtons() {
    document.querySelectorAll(".dock-tab").forEach((el) => {
      const on = el.dataset.dock === activeTab;
      el.classList.toggle("is-active", on);
      el.setAttribute("aria-selected", on ? "true" : "false");
    });
  }

  function render() {
    if (!isOpen || !bundle) return;
    const ctxEl = document.getElementById("dock-contextual");
    const bodyEl = document.getElementById("dock-body");
    ctxEl.innerHTML = "";

    if (activeTab === "transect") renderTransect(ctxEl, bodyEl);
    else if (activeTab === "corr") renderCorrelation(ctxEl, bodyEl);
    else if (activeTab === "compare") renderCompare(ctxEl, bodyEl);
    else if (activeTab === "export") renderExport(ctxEl, bodyEl);
  }

  function renderTransect(ctxEl, bodyEl) {
    const tr = bundle.analytics && bundle.analytics.transect;
    const pts = (tr && Array.isArray(tr.points) && tr.points) || [];
    if (!pts.length) {
      bodyEl.innerHTML = `<p style="color:var(--muted)">${esc(I.t("legend_no_data"))}</p>`;
      return;
    }

    const title = I.pick(tr, "title") || I.t("dock_transect");
    const maxKm = Math.max(...pts.map((p) => Number(p.km || 0)), 1);
    const maxElev = Math.max(...pts.map((p) => Number(p.elev_m || 0)), 750);
    const minElev = 150;

    const W = 920;
    const H = 178;
    const padL = 44;
    const padR = 18;
    const padT = 18;
    const padB = 56;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    const xOf = (km) => padL + (Number(km) / maxKm) * plotW;
    const yOf = (e) => padT + plotH - ((Math.max(minElev, Number(e)) - minElev) / Math.max(1, maxElev - minElev)) * plotH;

    const lineD = pts.map((p, i) => `${i === 0 ? "M" : "L"}${xOf(p.km).toFixed(1)},${yOf(p.elev_m).toFixed(1)}`).join(" ");
    const areaD = `${lineD} L${xOf(pts[pts.length - 1].km).toFixed(1)},${(padT + plotH).toFixed(1)} L${xOf(pts[0].km).toFixed(1)},${(padT + plotH).toFixed(1)} Z`;

    const geoY = padT + plotH + 6;
    const dialY = padT + plotH + 18;
    const segsGeo = [];
    const segsDial = [];

    for (let i = 0; i < pts.length - 1; i += 1) {
      const x1 = xOf(pts[i].km);
      const x2 = xOf(pts[i + 1].km);
      const w = Math.max(1, x2 - x1 + 0.5);
      const gc = S.geologyCategory({ geology_unit: pts[i].geology || "" }).color;
      const dc = S.dialectCategory({ dialect_zone: pts[i].dialect || "" }).color;
      segsGeo.push(`<rect x="${x1.toFixed(1)}" y="${geoY}" width="${w.toFixed(1)}" height="9" fill="${gc}" opacity="0.86"/>`);
      segsDial.push(`<rect x="${x1.toFixed(1)}" y="${dialY}" width="${w.toFixed(1)}" height="9" fill="${dc}" opacity="0.86"/>`);
    }

    const labelled = [];
    let lastX = -80;
    for (const p of pts) {
      if (!p.label) continue;
      const x = xOf(p.km);
      if (x - lastX < 62) continue;
      labelled.push({ ...p, x, y: yOf(p.elev_m) });
      lastX = x;
    }

    const dark = S.isDark();
    const ink = dark ? "#e5decb" : "#25231f";
    const muted = dark ? "#968d7b" : "#6e6659";
    const rule = dark ? "#38342c" : "#d8cebc";
    const accent = dark ? "#d9a473" : "#743d25";
    const gridTicks = [200, 400, 600, 750].filter((v) => v <= maxElev + 40);

    bodyEl.innerHTML = `
      <div class="transect-wrap">
        <div class="transect-bar">
          <span><strong>${esc(title)}</strong></span>
          <span id="transect-readout" class="transect-readout">${esc(I.t("transect_hint"))}</span>
        </div>
        <svg id="transect-svg" class="chart-svg" viewBox="0 0 ${W} ${H}" preserveAspectRatio="xMidYMid meet">
          ${gridTicks.map((v) => {
            const y = yOf(v).toFixed(1);
            return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="${rule}" stroke-width="1"/>
                    <text x="${padL - 6}" y="${Number(y) + 3}" text-anchor="end" font-size="10" font-family="IBM Plex Mono, monospace" fill="${muted}">${v} m</text>`;
          }).join("")}
          <path d="${areaD}" fill="${accent}" fill-opacity="0.16"/>
          <path d="${lineD}" fill="none" stroke="${accent}" stroke-width="2"/>
          ${segsGeo.join("")}
          ${segsDial.join("")}
          <text x="${padL - 6}" y="${geoY + 7.5}" text-anchor="end" font-size="9" fill="${muted}">${esc(I.t("fact_geology"))}</text>
          <text x="${padL - 6}" y="${dialY + 7.5}" text-anchor="end" font-size="9" fill="${muted}">${esc(I.t("fact_dialect"))}</text>
          ${labelled.map((p) => {
            const anchor = p.x < padL + 42 ? "start" : (p.x > W - 82 ? "end" : "middle");
            const shortLbl = String(p.label).replace(/\s*\/\s*Frankenwald/i, "");
            return `
            <line x1="${p.x.toFixed(1)}" y1="${p.y.toFixed(1)}" x2="${p.x.toFixed(1)}" y2="${padT + plotH}" stroke="${muted}" stroke-width="0.8" stroke-dasharray="2 2"/>
            <circle cx="${p.x.toFixed(1)}" cy="${p.y.toFixed(1)}" r="2.8" fill="${ink}"/>
            <text x="${p.x.toFixed(1)}" y="${H - 12}" text-anchor="${anchor}" font-size="10" font-family="Source Serif 4, serif" fill="${ink}">${esc(shortLbl)}</text>
            <text x="${p.x.toFixed(1)}" y="${H - 2}" text-anchor="${anchor}" font-size="8.5" font-family="IBM Plex Mono, monospace" fill="${muted}">${Math.round(p.km)} km</text>
          `;
          }).join("")}
          <line id="transect-cursor" x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + plotH + 27}" stroke="${ink}" stroke-width="1.2" visibility="hidden"/>
          <circle id="transect-dot" cx="${padL}" cy="${padT}" r="4.2" fill="${accent}" stroke="${ink}" stroke-width="1.2" visibility="hidden"/>
          <rect id="transect-hit" x="${padL}" y="${padT}" width="${plotW}" height="${plotH + 28}" fill="transparent" style="cursor:crosshair"/>
        </svg>
      </div>
    `;

    const svg = document.getElementById("transect-svg");
    const hit = document.getElementById("transect-hit");
    const cursor = document.getElementById("transect-cursor");
    const dot = document.getElementById("transect-dot");
    const readout = document.getElementById("transect-readout");
    let hoveredPt = null;

    function nearestByClientX(clientX) {
      const rect = svg.getBoundingClientRect();
      const svgX = ((clientX - rect.left) / Math.max(1, rect.width)) * W;
      const km = Math.max(0, Math.min(maxKm, ((svgX - padL) / plotW) * maxKm));
      let best = pts[0];
      let bestDist = Infinity;
      for (const p of pts) {
        const d = Math.abs(Number(p.km) - km);
        if (d < bestDist) {
          bestDist = d;
          best = p;
        }
      }
      return best;
    }

    hit.addEventListener("mousemove", (ev) => {
      const p = nearestByClientX(ev.clientX);
      hoveredPt = p;
      const cx = xOf(p.km).toFixed(1);
      const cy = yOf(p.elev_m).toFixed(1);
      cursor.setAttribute("x1", cx);
      cursor.setAttribute("x2", cx);
      cursor.setAttribute("visibility", "visible");
      dot.setAttribute("cx", cx);
      dot.setAttribute("cy", cy);
      dot.setAttribute("visibility", "visible");
      const parts = [
        `${I.fmtDec(p.km, 1)} km`,
        `${I.fmtInt(p.elev_m)} m`,
        p.label || p.nearest_place_id || "",
        p.geology || "",
        p.dialect || ""
      ].filter(Boolean);
      readout.textContent = parts.join("  ");
      window.REUSS_LAYERS.showTransectPoint(p);
      if (p.nearest_place_id) window.REUSS_POLYGONS.highlightPlace(p.nearest_place_id, false);
    });

    hit.addEventListener("mouseleave", () => {
      cursor.setAttribute("visibility", "hidden");
      dot.setAttribute("visibility", "hidden");
      readout.textContent = I.t("transect_hint");
      window.REUSS_LAYERS.hideTransectPoint();
      window.REUSS_POLYGONS.clearHighlight();
    });

    hit.addEventListener("click", () => {
      if (hoveredPt && hoveredPt.nearest_place_id && handlers.onSelectPlace) {
        handlers.onSelectPlace(hoveredPt.nearest_place_id, true);
      }
    });
  }

  function renderCorrelation(ctxEl, bodyEl) {
    const corrs = (bundle.analytics && bundle.analytics.correlations) || [];
    if (!corrs.length) {
      bodyEl.innerHTML = `<p style="color:var(--muted)">${esc(I.t("legend_no_data"))}</p>`;
      return;
    }

    const active = corrs.find((c) => c.id === activeCorrId) || corrs[0];
    activeCorrId = active.id;

    ctxEl.innerHTML = `
      <select id="corr-select" class="dock-select" aria-label="${esc(I.t("dock_corr"))}">
        ${corrs.map((c) => {
          const lbl = I.pick(c, "title") || `${I.pick(c, "x_label")} × ${I.pick(c, "y_label")}`;
          return `<option value="${esc(c.id)}"${c.id === active.id ? " selected" : ""}>${esc(lbl)}</option>`;
        }).join("")}
      </select>
    `;
    document.getElementById("corr-select").addEventListener("change", (ev) => {
      activeCorrId = ev.target.value;
      if (handlers.onCorrChange) handlers.onCorrChange(activeCorrId);
      render();
    });

    const pts = Array.isArray(active.points) ? active.points.filter((p) => p.x != null && p.y != null) : [];
    const isToponym = active.id === "elev_vs_toponym";
    const xs = pts.map((p) => Number(p.x));
    const ys = pts.map((p) => Number(p.y));
    const minX = xs.length ? Math.floor(Math.min(...xs) / 25) * 25 : 0;
    const maxX = xs.length ? Math.ceil(Math.max(...xs) / 25) * 25 : 1;
    const minY = isToponym ? 0.5 : (ys.length ? Math.min(...ys) : 0);
    const maxY = isToponym ? 3.5 : (ys.length ? Math.max(...ys) : 1);
    const spanX = Math.max(1e-6, maxX - minX);
    const spanY = Math.max(1e-6, maxY - minY);

    const W = 620;
    const H = 186;
    const padL = isToponym ? 74 : 52;
    const padR = 16;
    const padT = 14;
    const padB = 32;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const xOf = (v) => padL + ((Number(v) - minX) / spanX) * plotW;
    const yOf = (v) => padT + plotH - ((Number(v) - minY) / spanY) * plotH;

    const reg = active.slope != null && active.intercept != null
      ? { slope: Number(active.slope), intercept: Number(active.intercept) }
      : computeRegression(pts);
    const dark = S.isDark();
    const rule = dark ? "#38342c" : "#d8cebc";
    const muted = dark ? "#968d7b" : "#6e6659";
    const ink = dark ? "#e5decb" : "#25231f";

    const regLine = reg
      ? `<line x1="${xOf(minX).toFixed(1)}" y1="${yOf(reg.slope * minX + reg.intercept).toFixed(1)}" x2="${xOf(maxX).toFixed(1)}" y2="${yOf(reg.slope * maxX + reg.intercept).toFixed(1)}" stroke="${ink}" stroke-width="1.3" stroke-dasharray="4 3" opacity="0.72"/>`
      : "";

    const yTicksHtml = isToponym
      ? [
          [1, I.getLang() === "de" ? "Slawisch" : "Slavic"],
          [2, I.getLang() === "de" ? "Altdeutsch" : "Old German"],
          [3, I.getLang() === "de" ? "Rodung" : "Clearing"]
        ].map(([yv, lbl]) => `
          <line x1="${padL}" y1="${yOf(yv).toFixed(1)}" x2="${W - padR}" y2="${yOf(yv).toFixed(1)}" stroke="${rule}" stroke-width="1" stroke-dasharray="2 3"/>
          <text x="${padL - 6}" y="${(yOf(yv) + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="${muted}">${esc(lbl)}</text>
        `).join("")
      : `
          <text x="${padL - 6}" y="${padT + 8}" text-anchor="end" font-size="9.5" font-family="IBM Plex Mono, monospace" fill="${muted}">${I.fmtInt(maxY)}</text>
          <text x="${padL - 6}" y="${padT + plotH}" text-anchor="end" font-size="9.5" font-family="IBM Plex Mono, monospace" fill="${muted}">${I.fmtInt(minY)}</text>
        `;

    const noteText = I.pick(active, "note");

    bodyEl.innerHTML = `
      <div class="scatter-layout">
        <svg id="scatter-svg" class="chart-svg" viewBox="0 0 ${W} ${H}">
          <line x1="${padL}" y1="${padT + plotH}" x2="${W - padR}" y2="${padT + plotH}" stroke="${rule}" stroke-width="1"/>
          <line x1="${padL}" y1="${padT}" x2="${padL}" y2="${padT + plotH}" stroke="${rule}" stroke-width="1"/>
          <text x="${padL + plotW / 2}" y="${H - 5}" text-anchor="middle" font-size="10.5" fill="${muted}">${esc(I.pick(active, "x_label"))}</text>
          ${isToponym ? "" : `<text x="14" y="${padT + plotH / 2}" text-anchor="middle" font-size="10.5" fill="${muted}" transform="rotate(-90 14 ${padT + plotH / 2})">${esc(I.pick(active, "y_label"))}</text>`}
          <text x="${padL}" y="${padT + plotH + 14}" font-size="9.5" font-family="IBM Plex Mono, monospace" fill="${muted}">${I.fmtInt(minX)}</text>
          <text x="${W - padR}" y="${padT + plotH + 14}" text-anchor="end" font-size="9.5" font-family="IBM Plex Mono, monospace" fill="${muted}">${I.fmtInt(maxX)}</text>
          ${yTicksHtml}
          ${regLine}
          ${pts.map((p, idx) => {
            const tc = S.TERRITORY_COLORS[S.territoryKey({ landestheil: p.landestheil })] || S.TERRITORY_COLORS.gera;
            const col = dark ? tc.darkStroke : tc.stroke;
            const jitter = isToponym ? (((idx % 9) - 4) * 0.055) : 0;
            const yLabelVal = isToponym ? (I.pick(p, "group") || p.y) : p.y;
            return `<circle class="scatter-dot" data-place-id="${esc(p.place_id)}" data-name="${esc(p.name)}" data-x="${p.x}" data-y="${esc(String(yLabelVal))}" cx="${xOf(p.x).toFixed(1)}" cy="${yOf(Number(p.y) + jitter).toFixed(1)}" r="4.1" fill="${col}" fill-opacity="0.78" stroke="${ink}" stroke-width="0.6" style="cursor:pointer"/>`;
          }).join("")}
        </svg>
        <div class="scatter-meta">
          <div class="stat-pair"><span>${esc(I.t("corr_r"))}</span><strong class="mono-num">${I.fmtDec(active.r, 3)}</strong></div>
          ${active.rho != null ? `<div class="stat-pair"><span>${esc(I.t("corr_rho"))}</span><strong class="mono-num">${I.fmtDec(active.rho, 3)}</strong></div>` : ""}
          <div class="stat-pair"><span>${esc(I.t("corr_n"))}</span><strong class="mono-num">${I.fmtInt(active.n || pts.length)}</strong></div>
          <div id="scatter-hover-info" style="color:var(--ink-2);font-size:12px;line-height:1.4">${esc(noteText || I.t("corr_hover_hint"))}</div>
          <div style="display:flex;flex-wrap:wrap;gap:8px;margin-top:auto;font-size:11.5px">
            <span class="legend-row"><span class="legend-swatch" style="background:${S.TERRITORY_COLORS.gera.stroke}"></span>Gera</span>
            <span class="legend-row"><span class="legend-swatch" style="background:${S.TERRITORY_COLORS.schleiz.stroke}"></span>Schleiz</span>
            <span class="legend-row"><span class="legend-swatch" style="background:${S.TERRITORY_COLORS.lobenstein.stroke}"></span>Lobenstein</span>
          </div>
        </div>
      </div>
    `;

    const infoEl = document.getElementById("scatter-hover-info");
    bodyEl.querySelectorAll(".scatter-dot").forEach((dot) => {
      dot.addEventListener("mouseenter", () => {
        dot.setAttribute("r", "6.2");
        const pid = dot.dataset.placeId;
        const yDisp = Number.isNaN(Number(dot.dataset.y)) ? dot.dataset.y : I.fmtDec(dot.dataset.y, 0);
        infoEl.innerHTML = `<strong>${esc(dot.dataset.name)}</strong><br><span class="mono-num">${I.fmtDec(dot.dataset.x, 0)} m / ${esc(yDisp)}</span>`;
        if (pid) window.REUSS_POLYGONS.highlightPlace(pid, false);
      });
      dot.addEventListener("mouseleave", () => {
        dot.setAttribute("r", "4.1");
        infoEl.textContent = noteText || I.t("corr_hover_hint");
        window.REUSS_POLYGONS.clearHighlight();
      });
      dot.addEventListener("click", () => {
        const pid = dot.dataset.placeId;
        if (pid && handlers.onSelectPlace) handlers.onSelectPlace(pid, true);
      });
    });
  }

  function computeRegression(pts) {
    if (pts.length < 3) return null;
    const n = pts.length;
    const mx = pts.reduce((a, p) => a + Number(p.x), 0) / n;
    const my = pts.reduce((a, p) => a + Number(p.y), 0) / n;
    let num = 0;
    let den = 0;
    for (const p of pts) {
      const dx = Number(p.x) - mx;
      num += dx * (Number(p.y) - my);
      den += dx * dx;
    }
    if (den === 0) return null;
    const slope = num / den;
    return { slope, intercept: my - slope * mx };
  }

  function renderCompare(ctxEl, bodyEl) {
    const tm = (bundle.analytics && bundle.analytics.territorial_matrix) || {};
    ctxEl.innerHTML = `
      <div class="basemap-group">
        <button type="button" class="seg-btn${compareMode === "landestheil" ? " is-active" : ""}" data-cmp="landestheil">${esc(I.t("compare_landestheile"))}</button>
        <button type="button" class="seg-btn${compareMode === "justizamt" ? " is-active" : ""}" data-cmp="justizamt">${esc(I.t("compare_justizaemter"))}</button>
      </div>
    `;
    ctxEl.querySelectorAll("[data-cmp]").forEach((btn) => {
      btn.addEventListener("click", () => {
        compareMode = btn.dataset.cmp;
        render();
      });
    });

    const rows = compareMode === "justizamt" ? (tm.by_justizamt || []) : (tm.by_landestheil || []);
    if (!rows.length) {
      bodyEl.innerHTML = `<p style="color:var(--muted)">${esc(I.t("legend_no_data"))}</p>`;
      return;
    }

    const maxPop = Math.max(...rows.map((r) => Number(r.pop_1867 || r.inhabitants_1867 || 0)), 1);
    const maxElev = Math.max(...rows.map((r) => Number(r.mean_elevation_m || r.avg_elevation_m || 0)), 1);

    bodyEl.innerHTML = `
      <table class="data-table">
        <thead>
          <tr>
            <th>${esc(I.t("col_unit"))}</th>
            <th class="num">${esc(I.t("col_places"))}</th>
            <th>${esc(I.t("col_elev"))}</th>
            <th>${esc(I.t("col_pop"))}</th>
            <th class="num">${esc(I.t("col_growth"))}</th>
            <th class="num">${esc(I.t("col_economy"))}</th>
            <th class="num">${esc(I.t("col_inst"))}</th>
          </tr>
        </thead>
        <tbody>
          ${rows.map((r) => {
            const name = r.name || r.landestheil || r.justizamt || r.id || "";
            const elev = Number(r.mean_elevation_m ?? r.avg_elevation_m ?? 0);
            const pop = Number(r.pop_1867 ?? r.inhabitants_1867 ?? 0);
            const wElev = Math.round((elev / maxElev) * 56);
            const wPop = Math.round((pop / maxPop) * 64);
            const econ = r.economy_count ?? ((r.mining_count || 0) + (r.industry_count || 0));
            const inst = r.institutions_count ?? ((r.churches_count || 0) + (r.schools_count || 0));
            return `
              <tr data-cmp-name="${esc(name)}">
                <td style="font-family:var(--serif);font-weight:600">${esc(name)}</td>
                <td class="num">${I.fmtInt(r.places_count ?? r.villages_count)}</td>
                <td><span class="bar-cell"><span class="inline-bar" style="width:${wElev}px"></span><span class="mono-num">${elev ? I.fmtInt(elev) : "–"}</span></span></td>
                <td><span class="bar-cell"><span class="inline-bar" style="width:${wPop}px"></span><span class="mono-num">${pop ? I.fmtInt(pop) : "–"}</span></span></td>
                <td class="num">${I.fmtPct(r.pop_growth_pct)}</td>
                <td class="num">${I.fmtInt(econ)}</td>
                <td class="num">${I.fmtInt(inst)}</td>
              </tr>
            `;
          }).join("")}
        </tbody>
      </table>
    `;

    const entityType = compareMode === "justizamt" ? "justizamt" : "territory";
    bodyEl.querySelectorAll("tbody tr").forEach((tr) => {
      tr.addEventListener("mouseenter", () => {
        window.REUSS_POLYGONS.highlightEntity(entityType, tr.dataset.cmpName, false);
      });
      tr.addEventListener("mouseleave", () => {
        window.REUSS_POLYGONS.clearHighlight();
      });
      tr.addEventListener("click", () => {
        if (handlers.onSelectEntity) {
          handlers.onSelectEntity({ type: entityType, id: tr.dataset.cmpName, zoomTo: true });
        }
      });
    });
  }

  function renderExport(ctxEl, bodyEl) {
    const counts = (bundle.meta && bundle.meta.counts) || {};
    const regional = (bundle.analytics && bundle.analytics.regional_records) || [];
    const baseEd = (bundle.meta && bundle.meta.edition_base_url) || "https://maelkolb.github.io/Thuringia-digital-edition";

    const geoLayers = [
      ["poly", "fluren_1870", "fluren_1870.geojson"],
      ["poly", "territories_1870", "territories_1870.geojson"],
      ["poly", "justizaemter_1870", "justizaemter_1870.geojson"],
      ["poly", "parochien_1870", "parochien_1870.geojson"],
      ["poly", "geology_1870", "geology_1870.geojson"],
      ["poly", "forests_1870", "forests_1870.geojson"],
      ["poly", "dialect_zones_1870", "dialect_zones_1870.geojson"],
      ["base", "rivers", "rivers_watershed.geojson"],
      ["base", "transport_1870", "transport_1870.geojson"],
      ["pts", "thematic_points", "thematic_points.geojson"]
    ];

    bodyEl.innerHTML = `
      <div class="export-grid">
        <div class="export-col">
          <h3>${esc(I.t("method_title"))}</h3>
          <p>${esc(I.t("method_p1"))}</p>
          <p>${esc(I.t("method_p2"))}</p>
          <p class="mono-num" style="color:var(--muted)">
            Fluren: ${I.fmtInt(counts.villages_fluren)}  Justizämter: ${I.fmtInt(counts.justizaemter)}  Parochien: ${I.fmtInt(counts.parochien)}  Forstreviere: ${I.fmtInt(counts.forstreviere)}  Belege: ${I.fmtInt(counts.thematic_features)}  Seiten: ${I.fmtInt(counts.cited_pages)}
          </p>
        </div>
        <div class="export-col">
          <h3>${esc(I.t("regional_title"))} (${I.fmtInt(regional.length)})</h3>
          <div class="regional-list">
            ${regional.slice(0, 30).map((r) => {
              const pg = r.page || "";
              const url = r.edition_url || (pg ? `${baseEd}/seite/${String(pg).replace(/[^\d]/g, "")}.html` : baseEd);
              return `<div class="regional-item"><strong>${esc(I.pick(r, "title") || r.topic || r.domain || r.scope || "")}</strong> ${esc(I.pick(r, "summary") || r.quote || r.text || "")} ${pg ? `<a class="edition-link" href="${esc(url)}" target="_blank" rel="noopener">S. ${esc(pg)}</a>` : ""}</div>`;
            }).join("")}
          </div>
        </div>
        <div class="export-col">
          <h3>${esc(I.t("export_title"))}</h3>
          <div class="export-links">
            <button type="button" class="export-btn" data-dl="bundle"><span>${esc(I.t("download_bundle"))}</span><span class="mono-num">JSON</span></button>
            ${geoLayers.map(([kind, key, fname]) => {
              let n = 0;
              if (kind === "poly") {
                const fc = bundle.polygons && bundle.polygons[key];
                n = fc && Array.isArray(fc.features) ? fc.features.length : 0;
              } else if (kind === "base") {
                const fc = bundle.basemap && bundle.basemap[key];
                n = fc && Array.isArray(fc.features) ? fc.features.length : 0;
              } else if (kind === "pts") {
                n = counts.thematic_features || 0;
              }
              return `<button type="button" class="export-btn" data-dl-kind="${esc(kind)}" data-dl-key="${esc(key)}" data-fname="${esc(fname)}"><span>${esc(fname)}</span><span class="mono-num">${I.fmtInt(n)}</span></button>`;
            }).join("")}
          </div>
        </div>
      </div>
    `;

    bodyEl.querySelectorAll("[data-dl='bundle']").forEach((btn) => {
      btn.addEventListener("click", () => downloadJson(bundle, "reuss_1870_atlas_bundle.json"));
    });
    bodyEl.querySelectorAll("[data-dl-kind]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const kind = btn.dataset.dlKind;
        const key = btn.dataset.dlKey;
        const fname = btn.dataset.fname;
        if (kind === "poly" && bundle.polygons && bundle.polygons[key]) {
          downloadJson(bundle.polygons[key], fname);
        } else if (kind === "base" && bundle.basemap && bundle.basemap[key]) {
          if (key === "rivers") {
            const feats = []
              .concat((bundle.basemap.rivers && bundle.basemap.rivers.features) || [])
              .concat((bundle.basemap.ponds && bundle.basemap.ponds.features) || [])
              .concat((bundle.basemap.watershed && bundle.basemap.watershed.features) || []);
            downloadJson({ type: "FeatureCollection", features: feats }, fname);
          } else {
            downloadJson(bundle.basemap[key], fname);
          }
        } else if (kind === "pts") {
          const feats = [];
          for (const [lid, arr] of Object.entries(bundle.point_layers || {})) {
            for (const r of (arr || [])) {
              if (r.lat == null || r.lon == null) continue;
              feats.push({ type: "Feature", geometry: { type: "Point", coordinates: [Number(r.lon), Number(r.lat)] }, properties: { ...r, layer: lid } });
            }
          }
          downloadJson({ type: "FeatureCollection", features: feats }, fname);
        }
      });
    });
  }

  function downloadJson(obj, filename) {
    const blob = new Blob([JSON.stringify(obj, null, 2)], { type: "application/geo+json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  return {
    init,
    open,
    close,
    setTab,
    setCorrId,
    render,
    isOpen: () => isOpen,
    getTab: () => activeTab,
    getCorrId: () => activeCorrId
  };
})();
