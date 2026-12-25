/* Painel Cortes — JavaScript puro, sem dependências.
 * SEGURANÇA: títulos, descrições, transcrições e respostas de IA são dado NÃO confiável. Todo texto vindo da API
 * entra no DOM por textContent / createTextNode (função el). Nunca usar innerHTML com dados.
 */
"use strict";

// ------------------------------------------------------------------ utilitários de DOM
function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === null || v === undefined || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = String(v);
      else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
      else if (k === "dataset") Object.assign(node.dataset, v);
      else if (k === "style") Object.assign(node.style, v);  // CSSOM (permitido pela CSP), nunca atributo style
      else node.setAttribute(k, v === true ? "" : String(v));
    }
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    node.appendChild(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return node;
}

const SVGNS = "http://www.w3.org/2000/svg";
function svg(tag, attrs, ...children) {
  const node = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "text") node.textContent = String(v);
    else node.setAttribute(k, String(v));
  }
  for (const c of children.flat()) if (c) node.appendChild(c);
  return node;
}

// link externo seguro: só http(s); abre em nova aba sem opener/referrer
function extLink(href, text) {
  const ok = typeof href === "string" && /^https?:\/\//i.test(href);
  if (!ok) return document.createTextNode(text || "");
  return el("a", { href, target: "_blank", rel: "noopener noreferrer", onclick: (e) => e.stopPropagation(), text });
}

// ------------------------------------------------------------------ formatação
const nf = new Intl.NumberFormat("pt-BR");
const nf1 = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });
const nfc = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 });
const fmtN = (v) => (v === null || v === undefined ? "—" : nf.format(v));
const fmt1 = (v) => (v === null || v === undefined ? "—" : nf1.format(v));
const fmtC = (v) => (v === null || v === undefined ? "—" : nfc.format(v));
function fmtDate(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  return isNaN(d) ? "—" : d.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}
function fmtAgo(iso) {
  if (!iso) return "—";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return "agora";
  if (s < 3600) return `há ${Math.round(s / 60)} min`;
  if (s < 86400) return `há ${Math.round(s / 3600)} h`;
  return `há ${Math.round(s / 86400)} d`;
}
function fmtDur(sec) {
  if (sec === null || sec === undefined) return "—";
  sec = Math.round(sec);
  const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
  const p = (x) => String(x).padStart(2, "0");
  return h ? `${h}:${p(m)}:${p(s)}` : `${m}:${p(s)}`;
}
function fmtBytes(b) {
  if (b === null || b === undefined) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
  return `${nf1.format(b)} ${u[i]}`;
}

// ------------------------------------------------------------------ API
const SESSION = { user: null, csrf: null, authRequired: true };
async function api(path, opts = {}) {
  const write = opts.method && !["GET", "HEAD"].includes(opts.method);
  const res = await fetch(path, {
    ...opts,
    credentials: "same-origin",
    headers: { Accept: "application/json", ...(opts.body || write ? { "Content-Type": "application/json" } : {}),
      ...(write && SESSION.csrf ? { "X-CSRF-Token": SESSION.csrf } : {}) },
    body: opts.body || (write ? "{}" : undefined),
  });
  let data = null;
  try { data = await res.json(); } catch { /* corpo vazio */ }
  if (res.status === 401 && !path.startsWith("/api/auth/") && typeof showLogin === "function") {
    showLogin();
    throw new Error("sessão expirada: faça login");
  }
  if (!res.ok) {
    const detail = data && data.detail ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : res.statusText;
    throw new Error(`${res.status}: ${detail}`);
  }
  return data;
}

function toast(msg, kind = "") {
  const t = el("div", { class: `toast ${kind}`, text: msg });
  document.getElementById("toasts").appendChild(t);
  setTimeout(() => t.remove(), 7000);
}

function actor() {
  return (SESSION.user && SESSION.user.username) || "painel";
}

// ------------------------------------------------------------------ peças visuais
function meter(label, used, total, opts = {}) {
  const pct = total > 0 ? Math.min(100, (used / total) * 100) : 0;
  const cls = pct >= 90 ? "fill crit" : pct >= 70 ? "fill warn" : "fill";
  const bar = el("div", { class: "meter", role: "meter", "aria-valuemin": 0, "aria-valuemax": total || 0,
    "aria-valuenow": used || 0, "aria-label": label },
  el("div", { class: cls, style: { width: `${pct}%` } }));
  if (opts.markPct !== undefined) bar.appendChild(el("div", { class: "mark", style: { left: `${opts.markPct}%` },
    title: opts.markTitle || "" }));
  return el("div", { class: "meter-row" },
    el("div", { class: "meter-head" }, el("span", { text: label }),
      el("span", { class: "v", text: opts.valueText || `${fmtN(used)} / ${fmtN(total)} (${nf1.format(pct)}%)` })),
    bar);
}

function kpi(label, value, hint) {
  return el("div", { class: "card kpi" }, el("div", { class: "label", text: label }),
    el("div", { class: "value", text: value }), hint ? el("div", { class: "hint", text: hint }) : null);
}

function chips(obj, labels = {}) {
  const entries = Object.entries(obj || {});
  if (!entries.length) return el("span", { class: "muted small", text: "nenhum" });
  return el("div", { class: "chips" }, entries.sort((a, b) => b[1] - a[1]).map(([k, v]) =>
    el("span", { class: "chip" }, labels[k] || k, el("b", { text: fmtN(v) }))));
}

function table(headers, rows) {
  return el("div", { class: "table-wrap" },
    el("table", null,
      el("thead", null, el("tr", null, headers.map((h) =>
        el("th", { class: h.num ? "num" : null, scope: "col", text: h.label ?? h })))),
      el("tbody", null, rows)));
}

function tooltipShow(evt, title, value) {
  const tt = document.getElementById("tooltip");
  tt.replaceChildren(el("div", { class: "t-title", text: title }), el("div", { class: "t-val", text: value }));
  tt.hidden = false;
  const x = Math.min(window.innerWidth - tt.offsetWidth - 8, evt.clientX + 14);
  const y = Math.max(8, evt.clientY - tt.offsetHeight - 10);
  tt.style.left = `${x}px`;
  tt.style.top = `${y}px`;
}
function tooltipHide() { document.getElementById("tooltip").hidden = true; }

function niceTicks(max, n = 4) {
  if (max <= 0) return [0, 1];
  const raw = max / n;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) || raw;
  const ticks = [];
  for (let v = 0; v <= max + step * 0.001; v += step) ticks.push(v);
  if (ticks[ticks.length - 1] < max) ticks.push(ticks[ticks.length - 1] + step);
  return ticks;
}

/* Gráfico de linha (uma série: views ao longo dos snapshots). Eixo y começa em zero; crosshair + tooltip. */
function lineChart(points, opts = {}) {
  const W = 760, H = 260, m = { l: 56, r: 16, t: 12, b: 30 };
  const iw = W - m.l - m.r, ih = H - m.t - m.b;
  const wrap = el("div", { class: "chart-wrap" });
  if (!points.length) { wrap.appendChild(el("div", { class: "empty", text: "Sem snapshots para este vídeo." })); return wrap; }
  const xs = points.map((p) => p.t.getTime());
  let x0 = Math.min(...xs), x1 = Math.max(...xs);
  if (x0 === x1) { x0 -= 3600e3; x1 += 3600e3; }
  const yMax = Math.max(...points.map((p) => p.y), 1);
  const ticks = niceTicks(yMax);
  const yTop = ticks[ticks.length - 1];
  const sx = (t) => m.l + ((t - x0) / (x1 - x0)) * iw;
  const sy = (v) => m.t + ih - (v / yTop) * ih;

  const root = svg("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": opts.label || "gráfico" });
  const gAxis = svg("g", { class: "axis" });
  for (const tv of ticks) {
    const y = sy(tv);
    root.appendChild(svg("line", { class: tv === 0 ? "baseline" : "grid-line", x1: m.l, x2: W - m.r, y1: y, y2: y }));
    gAxis.appendChild(svg("text", { x: m.l - 8, y: y + 4, "text-anchor": "end", text: fmtC(tv) }));
  }
  const nx = Math.min(5, Math.max(2, points.length));
  for (let i = 0; i < nx; i++) {
    const t = x0 + ((x1 - x0) * i) / (nx - 1);
    const d = new Date(t);
    const lbl = d.toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
    gAxis.appendChild(svg("text", { x: sx(t), y: H - 8, "text-anchor": i === 0 ? "start" : i === nx - 1 ? "end" : "middle", text: lbl }));
  }
  root.appendChild(gAxis);
  const pts = points.map((p) => [sx(p.t.getTime()), sy(p.y)]);
  if (pts.length > 1) {
    const d = pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)},${p[1].toFixed(1)}`).join(" ");
    root.appendChild(svg("path", { class: "area", d: `${d} L${pts[pts.length - 1][0].toFixed(1)},${sy(0)} L${pts[0][0].toFixed(1)},${sy(0)} Z` }));
    root.appendChild(svg("path", { class: "line", d }));
  }
  if (pts.length <= 40) for (const p of pts) root.appendChild(svg("circle", { class: "dot", cx: p[0], cy: p[1], r: 4 }));
  // camada de hover
  const cross = svg("line", { class: "crosshair", y1: m.t, y2: m.t + ih, x1: 0, x2: 0, visibility: "hidden" });
  const hdot = svg("circle", { class: "hover-dot", r: 5, cx: 0, cy: 0, visibility: "hidden" });
  const hit = svg("rect", { x: m.l, y: m.t, width: iw, height: ih, fill: "transparent" });
  root.append(cross, hdot, hit);
  const toLocalX = (evt) => {
    const r = root.getBoundingClientRect();
    return ((evt.clientX - r.left) / r.width) * W;
  };
  hit.addEventListener("mousemove", (evt) => {
    const x = toLocalX(evt);
    let best = 0;
    for (let i = 1; i < pts.length; i++) if (Math.abs(pts[i][0] - x) < Math.abs(pts[best][0] - x)) best = i;
    const [px, py] = pts[best];
    cross.setAttribute("x1", px); cross.setAttribute("x2", px); cross.setAttribute("visibility", "visible");
    hdot.setAttribute("cx", px); hdot.setAttribute("cy", py); hdot.setAttribute("visibility", "visible");
    const p = points[best];
    tooltipShow(evt, fmtDate(p.t.toISOString()), `${fmtN(p.y)} ${opts.unit || ""}`.trim() + (p.extra ? ` · ${p.extra}` : ""));
  });
  hit.addEventListener("mouseleave", () => {
    cross.setAttribute("visibility", "hidden"); hdot.setAttribute("visibility", "hidden"); tooltipHide();
  });
  wrap.appendChild(root);
  return wrap;
}

// ------------------------------------------------------------------ abas
const TABS = {
  visao: renderOverview, radar: renderRadar, fontes: renderSources,
  assuntos: renderTopics, cortes: renderClips, tarefas: renderJobs,
};
const AUTO_REFRESH = new Set(["visao", "tarefas"]);
let current = null;

function currentTab() {
  const h = location.hash.replace("#", "");
  return TABS[h] ? h : "visao";
}

async function show(tab, { silent = false } = {}) {
  current = tab;
  for (const a of document.querySelectorAll(".tabs a")) a.setAttribute("aria-selected", a.dataset.tab === tab ? "true" : "false");
  for (const s of document.querySelectorAll(".tab")) s.hidden = s.id !== `tab-${tab}`;
  const sec = document.getElementById(`tab-${tab}`);
  if (!silent && !sec.dataset.loaded) sec.replaceChildren(el("p", { class: "muted", text: "Carregando…" }));
  try {
    await TABS[tab](sec, { silent });
    sec.dataset.loaded = "1";
    document.getElementById("refresh-state").textContent = `Atualizado ${new Date().toLocaleTimeString("pt-BR")}`;
  } catch (e) {
    if (!silent) sec.replaceChildren(el("p", { class: "error", text: `Erro ao carregar: ${e.message}` }));
    else document.getElementById("refresh-state").textContent = `Falha ao atualizar: ${e.message}`;
  }
}

// ------------------------------------------------------------------ Visão geral
const CLIP_STATUS = { candidate: "candidato", selected: "selecionado", rendered: "renderizado", approved: "aprovado",
  rejected: "rejeitado", failed: "falhou", superseded: "substituído" };
const JOB_STATUS = { queued: "na fila", running: "rodando", done: "concluída", failed: "falhou (nova tentativa)",
  dead: "morta", cancelled: "cancelada" };

async function renderOverview(sec) {
  const d = await api("/api/overview");
  const c = d.counts;
  const kpis = el("div", { class: "grid kpis" },
    kpi("Vídeos no radar", fmtN(c.videos_radar), `${fmtN(c.videos_tracking)} em acompanhamento · ${fmtN(c.videos_total)} no total`),
    kpi("Fontes monitoradas", `${fmtN(c.sources_monitored)} / ${fmtN(c.sources_total)}`,
      `${fmtN(c.sources_auto)} descobertas automaticamente`),
    kpi("Perfis de descoberta", fmtN(c.discovery_profiles), `${fmtN(c.discovery_profiles_active)} ativos`),
    kpi("Licenças ativas", fmtN(c.licenses_active), "registros não revogados"),
    kpi("Mídias autorizadas", fmtN(c.media_assets), "arquivos que entraram no sistema"),
    kpi("Cortes", fmtN(c.clips_total), `${fmtN(d.clips_by_status.approved || 0)} aprovados · ${fmtN(d.clips_by_status.rendered || 0)} renderizados`),
  );

  const quota = el("div", { class: "card" }, el("h3", { text: "Cota da YouTube Data API (hoje)" }),
    d.quota.map((q) => meter(q.bucket, q.used, q.limit, {
      markPct: (1 - q.reserve_pct) * 100, markTitle: `reserva de ${Math.round(q.reserve_pct * 100)}% para uso manual/urgente`,
    })),
    el("p", { class: "muted small", text: `Dia da cota: ${d.quota[0] ? d.quota[0].day : "—"} (fuso do Pacífico). A marca indica o início da reserva manual.` }));

  const l = d.llm_24h;
  const llm = el("div", { class: "card" }, el("h3", { text: "IA — últimas 24 h" }),
    meter("Chamadas", l.calls, l.max_calls_day),
    meter("Custo estimado (US$)", l.cost_usd_est, l.max_usd_day, { valueText: `US$ ${l.cost_usd_est.toFixed(4)} / ${l.max_usd_day.toFixed(2)}` }),
    el("dl", { class: "kv" },
      el("dt", { text: "Tokens de entrada" }), el("dd", { text: fmtN(l.input_tokens) }),
      el("dt", { text: "Tokens de saída" }), el("dd", { text: fmtN(l.output_tokens) })));

  const r = d.resources;
  const res = el("div", { class: "card" }, el("h3", { text: "Recursos da máquina" }),
    meter(`CPU (${r.cpu_count} núcleos)`, r.cpu_pct, 100, { valueText: `${nf1.format(r.cpu_pct)}%` }),
    meter("RAM", r.ram_used, r.ram_total, { valueText: `${fmtBytes(r.ram_used)} / ${fmtBytes(r.ram_total)}` }),
    r.disks.map((k) => meter(`Disco — ${k.label} (${k.path})`, k.total - k.free, k.total,
      { valueText: `${fmtBytes(k.free)} livres de ${fmtBytes(k.total)}` })));

  const flags = el("div", { class: "card" }, el("h3", { text: "Estado" }),
    el("dl", { class: "kv" },
      el("dt", { text: "Métricas derivadas" }),
      el("dd", null, el("span", { class: d.derived_metrics ? "badge good" : "badge warn", text: d.derived_metrics ? "ligadas" : "desligadas" })),
      el("dt", { text: "Publicação externa" }),
      el("dd", null, el("span", { class: "badge crit", text: "desativada" })),
      el("dt", { text: "Modo automático" }),
      el("dd", { text: d.allow_auto_mode ? "permitido (CORTES_ALLOW_AUTO=1)" : "bloqueado" })),
    d.derived_off_msg ? el("p", { class: "muted small", text: d.derived_off_msg }) : null,
    el("h4", { text: "Cortes por status" }), chips(d.clips_by_status, CLIP_STATUS),
    el("h4", { text: "Tarefas por status" }), chips(d.jobs_by_status, JOB_STATUS),
    el("h4", { text: "Workers" }),
    d.workers.length ? el("div", { class: "chips" }, d.workers.map((w) =>
      el("span", { class: "chip", title: `visto ${fmtDate(w.last_seen_at)}` },
        el("span", { class: w.online ? "badge good" : "badge", text: w.online ? "online" : "offline" }), w.id)))
      : el("span", { class: "muted small", text: "nenhum worker registrado" }));

  sec.replaceChildren(el("h2", { text: "Visão geral" }), kpis, el("div", { class: "grid panels" }, flags, quota, llm, res));
}

// ------------------------------------------------------------------ Radar
const radarState = { limit: 50, minMinutes: 0, allLanguages: false, selected: null };
const VIA = { source: "fonte monitorada", search: "busca", trending: "em alta", related: "relacionado", manual: "manual" };

async function renderRadar(sec) {
  const d = await api(`/api/radar?limit=${radarState.limit}&min_minutes=${radarState.minMinutes}` +
    `&all_languages=${radarState.allLanguages}&sort=${encodeURIComponent(radarState.sort || "avg_views_per_hour")}`);
  const limitSel = el("select", { "aria-label": "Quantidade" }, [25, 50, 100, 200, 500].map((n) =>
    el("option", { value: n, selected: n === radarState.limit, text: n })));
  const minIn = el("input", { type: "number", min: 0, step: 1, value: radarState.minMinutes, style: { width: "5rem" } });
  const allLang = el("input", { type: "checkbox", checked: radarState.allLanguages });
  const sortSel = el("select", { "aria-label": "Ordenar" }, Object.entries(d.sorts || {}).map(([k, t]) =>
    el("option", { value: k, text: t, selected: k === (radarState.sort || "avg_views_per_hour") })));
  const go = el("button", { class: "primary", text: "Aplicar", onclick: () => {
    radarState.limit = Number(limitSel.value); radarState.minMinutes = Math.max(0, Number(minIn.value) || 0);
    radarState.allLanguages = allLang.checked; radarState.sort = sortSel.value; show("radar");
  } });
  const langs = (d.languages || []).join(", ") || "todos";
  const toolbar = el("div", { class: "toolbar" },
    el("label", null, "Mostrar", limitSel), el("label", null, "Duração mínima (min)", minIn),
    el("label", null, allLang, "Outros idiomas"), d.derived_metrics ? null : el("label", null, "Ordenar por", sortSel), go,
    el("span", { class: "grow" }), el("span", { class: "muted small", text: `${d.videos.length} vídeos · idioma do radar: ${langs}` +
      (d.hidden_off_language ? ` · ${fmtN(d.hidden_off_language)} de outros idiomas ocultos` : "") }));
  const note = d.derived_metrics
    ? el("p", { class: "note info" }, el("strong", { text: "Trend Score: " }), d.score_label, ". Ordenado pela nota.")
    : el("p", { class: "note", text: `${d.note}. Ordenação por número bruto ou conta simples (permitido pelo guia oficial).` });

  const detail = el("div", { id: "radar-detail" });
  const headers = [{ label: "Título" }, { label: "Canal" }, { label: "Idioma" }, { label: "Via" }, { label: "Duração", num: true },
    { label: "Publicado" }, { label: "Views", num: true }, { label: "Views/h", num: true }, { label: "Ganho recente", num: true }];
  if (d.derived_metrics) headers.push({ label: "Trend Score", num: true });

  const rows = d.videos.map((v) => {
    const m = v.metrics || {};
    const gained = m.views_gained !== undefined ? `+${fmtN(m.views_gained)} em ${fmt1(m.interval_h)} h` : "—";
    const tr = el("tr", { class: "clickable", tabindex: 0, dataset: { id: v.id } },
      el("td", { class: "title-cell" }, extLink(v.url, v.title), el("div", { class: "muted small", text: `${v.snapshots} snapshot(s)` })),
      el("td", null, v.source ? v.source.name : "—",
        v.source && !v.source.monitored ? el("div", { class: "muted small", text: "não monitorada" }) : null),
      el("td", { text: v.language || "?", title: v.language_check || "",
        class: v.status === "off_language" ? "muted" : null }),
      el("td", { text: VIA[v.discovered_via] || v.discovered_via }),
      el("td", { class: "num", text: fmtDur(v.duration_s) }),
      el("td", { text: fmtDate(v.published_at), title: fmtAgo(v.published_at) }),
      el("td", { class: "num", text: fmtN(m.views) }),
      el("td", { class: "num", text: fmt1(m.avg_views_per_hour) }),
      el("td", { class: "num", text: gained }),
      d.derived_metrics ? el("td", { class: "num", text: fmt1(v.trend_score) }) : null);
    const open = () => {
      for (const x of tr.parentNode.querySelectorAll("tr.selected")) x.classList.remove("selected");
      tr.classList.add("selected");
      radarState.selected = v.id;
      loadGrowth(detail, v, d);
    };
    tr.addEventListener("click", open);
    tr.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    return tr;
  });

  sec.replaceChildren(el("h2", { text: "Radar — vídeos em ascensão" }), note, toolbar, detail,
    rows.length ? table(headers, rows)
      : el("div", { class: "empty", text: "Nenhum vídeo com métricas ainda. Rode a descoberta (cortes.cli discover auto / due)." }));
  const sel = radarState.selected && d.videos.find((v) => v.id === radarState.selected);
  if (sel) loadGrowth(detail, sel, d);
}

async function loadGrowth(box, v, radar) {
  box.replaceChildren(el("div", { class: "card chart-card" }, el("p", { class: "muted", text: "Carregando série…" })));
  let data;
  try { data = await api(`/api/videos/${v.id}/snapshots`); }
  catch (e) { box.replaceChildren(el("p", { class: "error", text: e.message })); return; }
  const snaps = data.snapshots;
  const points = snaps.map((s, i) => ({ t: new Date(s.taken_at), y: s.views,
    extra: i ? `+${fmtN(s.views - snaps[i - 1].views)}` : null }));
  const card = el("div", { class: "card chart-card" },
    el("div", { class: "clip-head" },
      el("h3", null, "Crescimento de views — ", extLink(v.url, v.title)),
      el("button", { text: "Fechar", onclick: () => { radarState.selected = null; box.replaceChildren();
        for (const x of document.querySelectorAll("#tab-radar tr.selected")) x.classList.remove("selected"); } })),
    el("p", { class: "muted small", text: `Publicado ${fmtDate(v.published_at)} · ${snaps.length} snapshot(s) da YouTube Data API` }),
    snaps.length === 1 ? el("p", { class: "muted small", text: "Só um snapshot até agora: a curva aparece a partir do segundo." }) : null,
    lineChart(points, { label: `Views ao longo do tempo: ${v.title}`, unit: "views" }));
  if (radar.derived_metrics && v.trend) {
    const comp = v.trend.components || {};
    const dl = el("dl", { class: "kv" });
    for (const [k, val] of Object.entries(comp)) {
      if (k === "_metrics") continue;
      dl.append(el("dt", { text: k }), el("dd", { text: typeof val === "number" ? fmt1(val) : JSON.stringify(val) }));
    }
    card.append(el("h4", { text: `Componentes do Trend Score (${radar.score_label})` }), dl);
    if (comp._metrics) card.append(el("details", null, el("summary", { text: "Métricas usadas no cálculo" }),
      el("pre", { class: "text-block small", text: JSON.stringify(comp._metrics, null, 1) })));
  }
  card.append(el("details", null, el("summary", { text: "Ver tabela" }),
    table([{ label: "Momento" }, { label: "Views", num: true }, { label: "Likes", num: true }, { label: "Comentários", num: true }],
      snaps.map((s) => el("tr", null, el("td", { text: fmtDate(s.taken_at) }), el("td", { class: "num", text: fmtN(s.views) }),
        el("td", { class: "num", text: fmtN(s.likes) }), el("td", { class: "num", text: fmtN(s.comments) }))))));
  box.replaceChildren(card);
}

// ------------------------------------------------------------------ Fontes
const srcState = { monitored: "", q: "" };

async function renderSources(sec) {
  const qs = srcState.monitored ? `?monitored=${srcState.monitored}` : "";
  const d = await api(`/api/sources${qs}`);
  const sel = el("select", { "aria-label": "Filtro de monitoramento", onchange: (e) => { srcState.monitored = e.target.value; show("fontes"); } },
    el("option", { value: "", text: "Todas", selected: srcState.monitored === "" }),
    el("option", { value: "true", text: "Monitoradas", selected: srcState.monitored === "true" }),
    el("option", { value: "false", text: "Não monitoradas", selected: srcState.monitored === "false" }));
  const search = el("input", { type: "search", placeholder: "Filtrar por nome…", value: srcState.q });
  const tbody = el("tbody");
  const draw = () => {
    const q = srcState.q.toLowerCase();
    const list = d.sources.filter((s) => !q || (s.name || "").toLowerCase().includes(q) || (s.niche || "").toLowerCase().includes(q));
    tbody.replaceChildren(...list.map((s) => el("tr", null,
      el("td", { class: "title-cell" }, extLink(s.url, s.name || s.external_id),
        s.niche ? el("div", { class: "muted small", text: s.niche }) : null),
      el("td", { text: VIA[s.discovered_via] || s.discovered_via }),
      el("td", { text: s.discovery_profile || "—" }),
      el("td", { class: "num", text: fmtC(s.profile && s.profile.subscribers) }),
      el("td", { class: "num", text: fmt1(s.candidate_score) }),
      el("td", null, el("span", { class: s.monitored ? "badge info" : "badge", text: s.monitored ? "sim" : "não" })),
      el("td", null, el("div", { class: "reason", text: s.monitor_reason || "—" })),
      el("td", { class: "num", text: fmtN(s.videos) }),
      el("td", null, el("span", { class: s.has_license ? "badge good" : "badge", text: s.has_license ? "sim" : "não",
        title: `${s.license_rows} registro(s) de licença` })))));
    count.textContent = `${list.length} de ${d.sources.length}`;
  };
  const count = el("span", { class: "muted small" });
  search.addEventListener("input", () => { srcState.q = search.value; draw(); });
  draw();
  const headers = ["Fonte", "Descoberta via", "Perfil", { label: "Inscritos", num: true }, { label: "Nota candidato", num: true },
    "Monitorada", "Motivo", { label: "Vídeos", num: true }, "Licença"];
  sec.replaceChildren(el("h2", { text: "Fontes (canais de origem)" }),
    el("p", { class: "note info", text: `Descobrir uma fonte não autoriza nada. ${d.note}` }),
    el("div", { class: "toolbar" }, el("label", null, "Mostrar", sel), search, el("span", { class: "grow" }), count),
    d.sources.length ? el("div", { class: "table-wrap" }, el("table", null,
      el("thead", null, el("tr", null, headers.map((h) => el("th", { class: h.num ? "num" : null, text: h.label ?? h })))), tbody))
      : el("div", { class: "empty", text: "Nenhuma fonte ainda." }));
}

// ------------------------------------------------------------------ Assuntos
async function renderTopics(sec) {
  const d = await api("/api/topics");
  const parts = [el("h2", { text: "Assuntos e personalidades em ascensão" })];
  if (!d.derived_metrics) {
    parts.push(el("p", { class: "note", text: d.note }),
      el("div", { class: "empty", text: "A detecção de assuntos é uma métrica derivada e fica desligada até a aprovação da emenda." }));
  } else {
    parts.push(el("p", { class: "note info" }, el("strong", { text: "Nota: " }), d.score_label));
    parts.push(d.topics.length ? table(["Assunto", "Tipo", { label: "Nota", num: true }, { label: "Vídeos", num: true },
      { label: "Canais", num: true }, { label: "Momentum", num: true }, "Visto por último"],
    d.topics.map((t) => el("tr", null,
      el("td", { text: t.label }),
      el("td", { text: t.kind === "entity" ? "personalidade/entidade" : "termo" }),
      el("td", { class: "num", text: fmt1(t.score) }),
      el("td", { class: "num", text: fmtN(t.snapshot && t.snapshot.videos) }),
      el("td", { class: "num", text: fmtN(t.snapshot && t.snapshot.channels) }),
      el("td", { class: "num", text: fmt1(t.snapshot && t.snapshot.momentum) }),
      el("td", { text: fmtAgo(t.last_seen_at) }))))
      : el("div", { class: "empty", text: "Nenhum assunto detectado ainda (cortes.cli topics --refresh)." }));
  }
  sec.replaceChildren(...parts);
}

// ------------------------------------------------------------------ Cortes
const clipState = { status: "" };
const RUBRIC = { hook: "Gancho", standalone: "Faz sentido sozinho", payoff: "Conclusão", value_emotion: "Valor/emoção",
  clarity: "Clareza", quotability: "Citável" };
const VERDICT = { manter: "good", ajustar: "warn", descartar: "crit" };
const STATUS_BADGE = { approved: "good", rendered: "info", selected: "info", rejected: "crit", failed: "crit" };

async function renderClips(sec) {
  const qs = clipState.status === "*" ? "?include_superseded=true" : clipState.status ? `?status=${encodeURIComponent(clipState.status)}` : "";
  const d = await api(`/api/clips${qs}`);
  const sel = el("select", { "aria-label": "Status", onchange: (e) => { clipState.status = e.target.value; show("cortes"); } },
    [["", "Ativos (sem substituídos)"], ["selected", "Selecionados"], ["rendered", "Renderizados"], ["approved", "Aprovados"],
      ["rejected", "Rejeitados"], ["candidate", "Candidatos"], ["failed", "Falhos"], ["superseded", "Substituídos"], ["*", "Todos"]]
      .map(([v, t]) => el("option", { value: v, text: t, selected: clipState.status === v })));
  const grid = el("div", { class: "grid clips" }, d.clips.map(clipCard));
  sec.replaceChildren(el("h2", { text: "Cortes" }),
    el("div", { class: "toolbar" }, el("label", null, "Status", sel), el("span", { class: "grow" }),
      el("span", { class: "muted small", text: `${d.clips.length} corte(s)` })),
    d.clips.length ? grid : el("div", { class: "empty", text: "Nenhum corte neste filtro." }));
}

function scoreBox(label, value, extra) {
  return el("div", { class: "score" }, el("div", { class: "label", text: label }),
    el("div", { class: "value", text: value }), extra ? el("div", { class: "extra" }, extra) : null);
}

function clipCard(c) {
  const media = el("div", { class: "clip-media" });
  if (c.has_render) {
    const v = el("video", { controls: true, preload: "metadata", playsinline: true, src: c.video_url });
    if (c.thumb_url) v.poster = c.thumb_url;
    media.appendChild(v);
  } else if (c.has_thumb) {
    media.appendChild(el("img", { src: c.thumb_url, alt: "Miniatura do corte", loading: "lazy" }));
  } else {
    media.appendChild(el("div", { class: "placeholder", text: "Ainda não renderizado" }));
  }
  const comp = c.components || {};
  const j = c.judge || {};
  const rubric = el("div", { class: "rubric" });
  for (const [k, v] of Object.entries(comp.rubric || {})) {
    const n = Number(v) || 0;
    rubric.append(el("span", { text: RUBRIC[k] || k }),
      el("div", { class: "bar", role: "meter", "aria-valuemin": 0, "aria-valuemax": 5, "aria-valuenow": n, "aria-label": RUBRIC[k] || k },
        el("span", { style: { width: `${Math.max(0, Math.min(100, (n / 5) * 100))}%` } })),
      el("span", { class: "v", text: `${n}/5` }));
  }
  const timings = c.render && c.render.timings_s ? Object.entries(c.render.timings_s) : [];
  const card = el("article", { class: "card clip-card" },
    media,
    el("div", { class: "clip-head" },
      el("span", { class: `badge ${STATUS_BADGE[c.status] || ""}`, text: CLIP_STATUS[c.status] || c.status }),
      el("span", { class: "muted small", text: `#${c.id} · mídia ${c.media_id} · ${fmtDur(c.start_s)}–${fmtDur(c.end_s)} (${fmt1(c.duration_s)} s)` })),
    el("h3", { text: c.title || "(sem título)" }),
    c.hook ? el("p", { class: "hook", text: c.hook }) : null,
    el("div", { class: "scores" },
      scoreBox("Viral Score", fmt1(c.viral_score), comp.adjustment ? `ajuste ${fmt1(comp.adjustment)}` : null),
      scoreBox("Juiz", fmt1(c.judge_score), j.verdict ? el("span", { class: `badge ${VERDICT[j.verdict] || ""}`, text: j.verdict }) : null),
      scoreBox("Qualidade (QA)", fmt1(c.quality_score), null)),
    Object.keys(comp.rubric || {}).length ? [el("h4", { text: "Rubrica" }), rubric] : null,
    c.rationale ? [el("h4", { text: "Justificativa" }), el("p", { class: "text-block", text: c.rationale })] : null,
    c.context_note ? [el("h4", { text: "Contexto necessário" }), el("p", { class: "text-block", text: c.context_note })] : null,
    j.analysis ? [el("h4", { text: "Análise do juiz" }), el("p", { class: "text-block", text: j.analysis }),
      el("p", { class: "muted small", text: `Risco de distorção: ${j.distortion_risk || "—"} · início ok: ${j.start_ok ? "sim" : "não"} · fim ok: ${j.end_ok ? "sim" : "não"}` })] : null,
    (comp.adjustment_reasons || []).length ? [el("h4", { text: "Ajustes do código" }),
      el("ul", { class: "issues" }, comp.adjustment_reasons.map((r) => el("li", { text: typeof r === "string" ? r : JSON.stringify(r) })))] : null,
    comp.risks && comp.risks !== "Nenhum." ? [el("h4", { text: "Riscos" }), el("p", { class: "text-block", text: comp.risks })] : null,
    (c.qa_warnings || []).length ? [el("h4", { text: "⚠ Alertas para revisão humana" }),
      el("ul", { class: "issues warn" }, c.qa_warnings.map((r) => el("li", { text: String(r) })))] : null,
    (c.qa_issues || []).length ? [el("h4", { text: "Problemas do QA" }),
      el("ul", { class: "issues" }, c.qa_issues.map((r) => el("li", { text: typeof r === "string" ? r : JSON.stringify(r) })))] : null,
    timings.length ? el("details", null, el("summary", { text: `Tempos de produção: ${fmt1(c.render.total_s)} s no total${c.render.encoder ? ` · ${c.render.encoder}` : ""}` }),
      el("dl", { class: "kv" }, timings.map(([k, v]) => [el("dt", { text: k }), el("dd", { text: `${fmt1(v)} s` })]))) : null,
    Object.keys(comp.signals || {}).length ? el("details", null, el("summary", { text: "Sinais medidos" }),
      el("dl", { class: "kv" }, Object.entries(comp.signals).map(([k, v]) => [el("dt", { text: k }), el("dd", { text: typeof v === "number" ? fmt1(v) : String(v) })]))) : null,
    c.status === "rejected" && c.reject_reason ? el("p", { class: "note", text: `Motivo da rejeição: ${c.reject_reason}` }) : null,
    c.reviewed_by ? el("p", { class: "muted small", text: `Revisado por ${c.reviewed_by} em ${fmtDate(c.reviewed_at)}` }) : null);

  if (c.status !== "superseded") {
    const ok = el("button", { class: "primary", text: c.status === "approved" ? "Aprovado ✓" : "Aprovar", disabled: c.status === "approved" });
    const no = el("button", { class: "danger", text: "Rejeitar", disabled: c.status === "rejected" });
    ok.addEventListener("click", () => review(c, "approve", card, [ok, no]));
    no.addEventListener("click", () => review(c, "reject", card, [ok, no]));
    card.appendChild(el("div", { class: "actions" }, ok, no));
  }
  return card;
}

async function review(c, action, card, buttons) {
  let reason = "";
  if (action === "reject") {
    const r = window.prompt(`Motivo da rejeição do corte #${c.id}:`);
    if (r === null) return;
    reason = r.trim();
    if (!reason) { toast("Rejeição cancelada: o motivo é obrigatório.", "err"); return; }
  }
  buttons.forEach((b) => (b.disabled = true));
  try {
    const res = await api(`/api/clips/${c.id}/${action}`, { method: "POST", body: JSON.stringify({ reason, actor: actor() }) });
    toast(res.message, "ok");
    card.replaceWith(clipCard(res.clip));
  } catch (e) {
    toast(`Falha: ${e.message}`, "err");
    buttons.forEach((b) => (b.disabled = false));
  }
}

// ------------------------------------------------------------------ Tarefas
const jobState = { status: "" };

async function renderJobs(sec, { silent } = {}) {
  const d = await api(`/api/jobs${jobState.status ? `?status=${jobState.status}` : ""}`);
  const sel = el("select", { "aria-label": "Status", onchange: (e) => { jobState.status = e.target.value; show("tarefas"); } },
    el("option", { value: "", text: "Todas", selected: !jobState.status }),
    Object.entries(JOB_STATUS).map(([k, t]) => el("option", { value: k, text: t, selected: jobState.status === k })));
  const rows = d.jobs.map((j) => {
    const pct = Math.max(0, Math.min(1, j.progress || 0)) * 100;
    const cls = j.status === "done" ? "progress done" : ["dead", "failed"].includes(j.status) ? "progress bad" : "progress";
    return el("tr", null,
      el("td", { class: "num", text: j.id }),
      el("td", { text: j.kind }),
      el("td", null, el("span", { class: `badge ${j.status === "done" ? "good" : j.status === "running" ? "info" : ["dead", "failed"].includes(j.status) ? "crit" : ""}`,
        text: JOB_STATUS[j.status] || j.status })),
      el("td", null,
        el("div", { class: cls, role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": Math.round(pct) },
          el("span", { style: { width: `${pct}%` } })),
        el("div", { class: "muted small", text: `${Math.round(pct)}%${j.progress_msg ? ` · ${j.progress_msg}` : ""}` }),
        j.last_error ? el("details", null, el("summary", { text: "Último erro" }), el("pre", { class: "err", text: j.last_error })) : null),
      el("td", { class: "num", text: `${j.attempts}/${j.max_attempts}` }),
      el("td", { text: j.lease_owner || "—" }),
      el("td", { text: fmtAgo(j.updated_at), title: fmtDate(j.updated_at) }));
  });
  sec.replaceChildren(el("h2", { text: "Tarefas" }),
    el("div", { class: "toolbar" }, el("label", null, "Status", sel), el("span", { class: "grow" }), chips(d.by_status, JOB_STATUS)),
    rows.length ? table([{ label: "#", num: true }, "Tipo", "Status", "Progresso", { label: "Tentativas", num: true }, "Worker", "Atualizada"], rows)
      : el("div", { class: "empty", text: "Nenhuma tarefa na fila." }),
    el("p", { class: "muted small", text: "Atualiza sozinho a cada 10 s." }));
}

// ------------------------------------------------------------------ início
document.addEventListener("DOMContentLoaded", async () => {
  window.addEventListener("hashchange", () => show(currentTab()));
  if (typeof boot === "function" && !(await boot())) return;   // login (ops.js)
  show(currentTab());
  setInterval(() => {
    if (document.hidden || !AUTO_REFRESH.has(current)) return;
    // não reconstrói enquanto o usuário interage com um seletor da aba
    const sec = document.getElementById(`tab-${current}`);
    if (sec.contains(document.activeElement) && document.activeElement.tagName === "SELECT") return;
    show(current, { silent: true });
  }, 10000);
});
