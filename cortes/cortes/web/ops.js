/* Painel Cortes — operação (login, mídia, editor de cortes, publicação, parceiros, canais, licenças).
 * Mesmas regras de app.js: dado da API só entra no DOM por textContent (função el). Nunca innerHTML.
 */
"use strict";

// ------------------------------------------------------------------ login
async function boot() {
  const st = await api("/api/auth/state");
  SESSION.authRequired = st.auth_required;
  if (st.user || !st.auth_required) {
    SESSION.user = st.user || { username: "local", role: "admin" };
    SESSION.csrf = st.csrf;
    renderUserBar();
    refreshAlerts();
    setInterval(refreshAlerts, 30000);
    return true;
  }
  showLogin(st);
  return false;
}

function showLogin(st) {
  const main = document.getElementById("main");
  const setup = st ? st.can_setup : false;
  const u = el("input", { type: "text", autocomplete: "username", required: true, maxlength: 64 });
  const p = el("input", { type: "password", autocomplete: setup ? "new-password" : "current-password", required: true });
  const code = el("input", { type: "text", autocomplete: "off", maxlength: 64 });
  const msg = el("p", { class: "muted small", text: setup
    ? `Primeiro acesso: crie o administrador (só funciona neste computador). Cole o código de uso único do arquivo ${st.setup_code_file || "setup-token.txt"} (também aparece no terminal do painel). Senha com 10+ caracteres, maiúsculas, minúsculas e números.`
    : "Entre com seu usuário do painel." });
  const btn = el("button", { class: "primary", type: "submit", text: setup ? "Criar administrador" : "Entrar" });
  const form = el("form", { class: "card login" }, el("h2", { text: setup ? "Configurar acesso" : "Entrar" }), msg,
    setup ? el("label", null, "Código de primeiro acesso", code) : null,
    el("label", null, "Usuário", u), el("label", null, "Senha", p), btn);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    btn.disabled = true;
    try {
      const r = await api(setup ? "/api/auth/setup" : "/api/auth/login", { method: "POST",
        body: JSON.stringify({ username: u.value.trim(), password: p.value, setup_code: code.value.trim() }) });
      SESSION.user = r.user; SESSION.csrf = r.csrf;
      location.reload();
    } catch (err) { toast(err.message, "err"); btn.disabled = false; }
  });
  for (const s of document.querySelectorAll(".tab")) s.hidden = true;
  document.querySelector(".tabs").hidden = true;
  const box = document.getElementById("login-box") || el("section", { id: "login-box" });
  box.replaceChildren(form);
  main.prepend(box);
  if (!st) api("/api/auth/state").then((x) => { if (x.can_setup) showLogin(x); }).catch(() => {});
}

function renderUserBar() {
  const right = document.querySelector(".topbar-right");
  const out = el("button", { class: "small", text: "Sair", onclick: async () => {
    await api("/api/auth/logout", { method: "POST" }).catch(() => {});
    location.reload();
  } });
  right.replaceChildren(el("span", { class: "muted small", text: `${SESSION.user.username} (${SESSION.user.role})` }), out,
    el("span", { id: "refresh-state", class: "muted small", "aria-live": "polite" }));
}

async function refreshAlerts() {
  const box = document.getElementById("alerts");
  if (!box) return;
  try {
    const [a, p] = await Promise.all([api("/api/alerts"), api("/api/publishing/state")]);
    const banner = document.querySelector(".banner");
    banner.replaceChildren(el("strong", { text: p.real_enabled ? "Publicação REAL ligada." : "Publicação externa desativada nesta fase." }),
      " ", p.real_enabled ? `Uso do mês: ${p.monthly_used}/${p.monthly_cap}.`
        : `Envios ficam como "simulado" (nada sai). Motivo: ${p.reason}.`);
    banner.classList.toggle("live", p.real_enabled);
    box.replaceChildren(...a.alerts.slice(0, 5).map((x) => el("div", { class: `alert ${x.severity}` },
      el("strong", { text: x.kind === "copyright" ? "Direitos autorais" : x.kind === "license_revoked" ? "Licença revogada" : x.kind }),
      " ", x.message, " ",
      el("button", { class: "small", text: "Resolver", onclick: async () => {
        const note = window.prompt("O que foi feito? (fica na auditoria)");
        if (!note || note.trim().length < 3) return;
        try { const r = await api(`/api/alerts/${x.id}/resolve`, { method: "POST", body: JSON.stringify({ reason: note.trim() }) });
          toast(r.note, "ok"); refreshAlerts(); } catch (e) { toast(e.message, "err"); }
      } }))));
  } catch { /* silencioso: o painel principal mostra os erros */ }
}

// ------------------------------------------------------------------ utilitários
function field(label, input, hint) {
  return el("label", { class: "field" }, el("span", { text: label }), input, hint ? el("small", { class: "muted", text: hint }) : null);
}
function inp(attrs) { return el("input", { type: "text", ...attrs }); }
function chk(checked) { return el("input", { type: "checkbox", checked }); }
function sel(options, value) {
  return el("select", null, options.map(([v, t]) => el("option", { value: v, text: t, selected: String(v) === String(value) })));
}
async function act(btn, fn, okMsg) {
  btn.disabled = true;
  try { const r = await fn(); if (okMsg) toast(typeof okMsg === "function" ? okMsg(r) : okMsg, "ok"); return r; }
  catch (e) { toast(e.message, "err"); return null; }
  finally { btn.disabled = false; }
}
const post = (path, body, method = "POST") => api(path, { method, body: JSON.stringify(body || {}) });
const PLATFORMS = ["youtube", "tiktok", "instagram", "facebook"];

// ------------------------------------------------------------------ Mídia
async function renderMedia(sec) {
  const [inc, med, srcs] = await Promise.all([api("/api/incoming"), api("/api/media"), api("/api/sources?limit=5000")]);
  const srcOpts = srcs.sources.map((s) => [s.id, `${s.name || s.external_id} (${s.platform})${s.has_license ? " · licença" : ""}`]);
  const rows = inc.files.map((f) => {
    const s = sel([["", "fonte…"], ...srcOpts], "");
    const title = inp({ placeholder: "título", value: f.path.split("/").pop().replace(/\.[^.]+$/, "") });
    const b = el("button", { class: "primary small", text: "Dar entrada", disabled: f.ingested });
    b.addEventListener("click", () => act(b, () => {
      if (!s.value) throw new Error("escolha a fonte (com licença) do arquivo");
      return post("/api/media/ingest", { path: f.path, source_id: Number(s.value), title: title.value, in_place: true });
    }, (r) => `Mídia #${r.media_id} registrada`).then((r) => r && show("midia")));
    return el("tr", null, el("td", { text: f.path }), el("td", { class: "num", text: fmtBytes(f.size) }),
      el("td", null, f.ingested ? el("span", { class: "badge good", text: "já registrada" }) : s),
      el("td", null, f.ingested ? null : title), el("td", null, f.ingested ? null : b));
  });
  const mrows = med.media.filter((m) => m.status !== "deleted").map((m) => {
    const tr = el("button", { class: "small", text: "Transcrever" });
    tr.addEventListener("click", () => act(tr, () => post(`/api/media/${m.id}/transcribe`), (r) =>
      r.created ? `Transcrição na fila (tarefa #${r.job_id})` : `Já na fila (tarefa #${r.job_id})`));
    const an = el("button", { class: "small primary", text: "Encontrar cortes (IA)" });
    an.addEventListener("click", () => act(an, () => post(`/api/media/${m.id}/analyze`, { min_s: 30, max_s: 75 }), (r) =>
      r.created ? `Análise na fila (tarefa #${r.job_id})` : `Já na fila (tarefa #${r.job_id})`));
    return el("tr", null, el("td", { class: "num", text: m.id }), el("td", { class: "title-cell", text: m.title }),
      el("td", { text: m.source || "—" }), el("td", { class: "num", text: fmtDur(m.duration_s) }),
      el("td", { text: m.status }), el("td", null, chips(m.clips, CLIP_STATUS)),
      el("td", null, el("div", { class: "actions" }, tr, an,
        el("a", { href: "#cortes", class: "small", text: "ver cortes", onclick: () => { clipFilter.media_id = m.id; } }))));
  });
  sec.replaceChildren(el("h2", { text: "Mídia" }),
    el("p", { class: "note", text: inc.note }),
    el("h3", { text: `Pasta de entrada (${inc.root})` }),
    rows.length ? table(["Arquivo", { label: "Tamanho", num: true }, "Fonte", "Título", ""], rows)
      : el("div", { class: "empty", text: "Nenhum arquivo na pasta de entrada." }),
    el("h3", { text: "Mídias registradas" }),
    mrows.length ? table([{ label: "#", num: true }, "Título", "Fonte", { label: "Duração", num: true }, "Status", "Cortes", "Ações"], mrows)
      : el("div", { class: "empty", text: "Nenhuma mídia." }));
}

// ------------------------------------------------------------------ Cortes (lista com filtros + editor)
const clipFilter = { status: "", niche: "", source_id: "", media_id: "", topic: "", q: "", min_quality: "", sort: "viral" };

async function renderClips2(sec) {
  const qs = new URLSearchParams(Object.entries(clipFilter).filter(([, v]) => v !== "" && v !== null)).toString();
  const d = await api(`/api/clips/search${qs ? `?${qs}` : ""}`);
  const st = sel([["", "Ativos"], ["selected", "Selecionados"], ["rendered", "Renderizados"], ["approved", "Aprovados"],
    ["rejected", "Rejeitados"], ["candidate", "Candidatos"], ["failed", "Falhos"], ["superseded", "Substituídos"]], clipFilter.status);
  const niche = sel([["", "todos"], ...d.facets.niches.map((n) => [n, n])], clipFilter.niche);
  const src = sel([["", "todas"], ...d.facets.sources.map((s) => [s.id, s.name])], clipFilter.source_id);
  const topic = inp({ value: clipFilter.topic, placeholder: "assunto", size: 12 });
  const q = inp({ value: clipFilter.q, placeholder: "texto no título/justificativa", size: 18 });
  const minq = el("input", { type: "number", min: 0, max: 100, value: clipFilter.min_quality, style: { width: "4.5rem" } });
  const sort = sel([["viral", "Viral Score"], ["quality", "Qualidade (QA)"], ["recent", "Mais recentes"]], clipFilter.sort);
  const go = el("button", { class: "primary", text: "Filtrar", onclick: () => {
    Object.assign(clipFilter, { status: st.value, niche: niche.value, source_id: src.value, topic: topic.value.trim(),
      q: q.value.trim(), min_quality: minq.value, sort: sort.value });
    show("cortes");
  } });
  const clear = el("button", { text: "Limpar", onclick: () => { Object.keys(clipFilter).forEach((k) => (clipFilter[k] = "")); clipFilter.sort = "viral"; show("cortes"); } });
  const editor = el("div", { id: "clip-editor" });
  const grid = el("div", { class: "grid clips" }, d.clips.map((c) => {
    const card = clipCard(c);
    const tags = el("div", { class: "muted small" }, `${c.source_name || "?"}${c.niche ? ` · ${c.niche}` : ""}${c.topic ? ` · ${c.topic}` : ""}`,
      c.edits && c.edits.dirty ? el("span", { class: "badge warn", text: " alterado: renderizar de novo" }) : null);
    const edit = el("button", { class: "primary", text: "Abrir editor", onclick: () => openEditor(c.id, editor) });
    card.insertBefore(tags, card.children[2] || null);
    const actions = card.querySelector(".actions") || card.appendChild(el("div", { class: "actions" }));
    actions.prepend(edit);
    return card;
  }));
  sec.replaceChildren(el("h2", { text: "Cortes" }),
    el("div", { class: "toolbar wrap" }, el("label", null, "Status", st), el("label", null, "Nicho", niche),
      el("label", null, "Fonte", src), el("label", null, "Assunto", topic), el("label", null, "Busca", q),
      el("label", null, "QA ≥", minq), el("label", null, "Ordem", sort), go, clear,
      clipFilter.media_id ? el("span", { class: "chip", text: `mídia #${clipFilter.media_id}` }) : null,
      el("span", { class: "grow" }), el("span", { class: "muted small", text: `${d.clips.length} corte(s)` })),
    editor,
    d.clips.length ? grid : el("div", { class: "empty", text: "Nenhum corte neste filtro." }));
}

async function openEditor(id, box) {
  box.replaceChildren(el("p", { class: "muted", text: "Carregando editor…" }));
  const [c, chans] = await Promise.all([api(`/api/clips/${id}`), api("/api/channels")]);
  box.scrollIntoView({ behavior: "smooth", block: "start" });
  const close = el("button", { text: "Fechar editor", onclick: () => box.replaceChildren() });
  const reload = () => openEditor(id, box);

  // --- prévia: corte renderizado + vídeo de origem nas bordas atuais
  const preview = el("div", { class: "editor-media" });
  if (c.video_url) preview.appendChild(el("figure", null, el("video", { controls: true, preload: "metadata", src: c.video_url, poster: c.thumb_url || null }),
    el("figcaption", { class: "muted small", text: `Renderizado v${c.render_version || "?"} · estilo ${c.caption_style || "padrão"}` })));
  let srcVideo = null;
  if (c.media && c.media.source_url) {
    srcVideo = el("video", { controls: true, preload: "metadata", src: `${c.media.source_url}#t=${c.start_s},${c.end_s}` });
    preview.appendChild(el("figure", null, srcVideo, el("figcaption", { class: "muted small", text: "Origem (para conferir as bordas)" })));
  }

  // --- bordas
  const s0 = el("input", { type: "number", step: 0.1, min: 0, value: c.start_s, style: { width: "7rem" } });
  const s1 = el("input", { type: "number", step: 0.1, min: 0, value: c.end_s, style: { width: "7rem" } });
  const hereA = el("button", { class: "small", text: "início = posição do vídeo", disabled: !srcVideo, onclick: () => { s0.value = srcVideo.currentTime.toFixed(2); } });
  const hereB = el("button", { class: "small", text: "fim = posição do vídeo", disabled: !srcVideo, onclick: () => { s1.value = srcVideo.currentTime.toFixed(2); } });
  const saveB = el("button", { class: "primary", text: "Salvar bordas" });
  const bmsg = el("div", { class: "muted small" });
  saveB.addEventListener("click", () => act(saveB, () => post(`/api/clips/${id}/bounds`, { start_s: Number(s0.value), end_s: Number(s1.value) }, "PATCH"))
    .then((r) => { if (!r) return; bmsg.replaceChildren(`Ajustado para ${fmt1(r.start_s)}–${fmt1(r.end_s)} s${r.snapped ? " (encostado nas palavras)" : ""}.`,
      ...(r.warnings || []).map((w) => el("div", { class: "warn-text", text: `⚠ ${w}` }))); toast("Bordas salvas: renderize de novo para ver", "ok"); }));
  const ctx = el("p", { class: "transcript" }, (c.context_words || []).map((w) => el("span", {
    class: w.inside ? "in" : "out", title: `${fmt1(w.s)} s`, text: `${w.w} `,
    onclick: () => { if (srcVideo) srcVideo.currentTime = w.s; } })));

  // --- texto
  const title = inp({ value: c.title, maxlength: 200, size: 60 });
  const hook = inp({ value: c.hook, maxlength: 90, size: 60 });
  const desc = el("textarea", { rows: 4, maxlength: 4000, cols: 60 }); desc.value = c.description || "";
  const tags = inp({ value: (c.hashtags || []).join(" "), size: 60, placeholder: "palavras separadas por espaço" });
  const alts = (c.alt_titles || []).map((t) => el("button", { class: "chip", type: "button", text: t, onclick: () => { title.value = t; } }));
  const saveT = el("button", { class: "primary", text: "Salvar textos" });
  saveT.addEventListener("click", () => act(saveT, () => post(`/api/clips/${id}/text`, { title: title.value, hook: hook.value,
    description: desc.value, hashtags: tags.value.split(/\s+/).filter(Boolean) }, "PATCH"), (r) => `Salvo: ${r.changed.join(", ") || "nada mudou"}`));

  // --- legendas: palavra por palavra (correção vale pelo tempo na fonte)
  const fixes = new Map((c.caption_fixes || []).map((f) => [`${f.s}|${f.from}`, f]));
  const words = el("div", { class: "caption-words" }, (c.caption_words || []).map((w) => {
    const key = `${w.s}|${w.w}`;
    const i = el("input", { type: "text", value: fixes.has(key) ? fixes.get(key).to : w.w, size: Math.max(3, w.w.length), title: `${fmt1(w.s)} s · original: ${w.w}`,
      class: fixes.has(key) ? "fixed" : null });
    i.addEventListener("change", () => {
      if (i.value === w.w) fixes.delete(key); else fixes.set(key, { s: w.s, from: w.w, to: i.value });
      i.classList.toggle("fixed", fixes.has(key));
    });
    return i;
  }));
  const style = sel([["", "padrão do canal"], ...Object.entries(chans.caption_presets)], (c.edits && c.edits.style) || "");
  const saveC = el("button", { class: "primary", text: "Salvar legenda" });
  saveC.addEventListener("click", () => act(saveC, () => api(`/api/clips/${id}/captions`, { method: "PUT",
    body: JSON.stringify({ fixes: [...fixes.values()], style: style.value }) }), (r) => `${r.caption_fixes.length} correção(ões) salvas`));

  // --- canal, render, aprovação
  const chan = sel([["", "sem canal"], ...chans.channels.map((x) => [x.id, x.name])], c.channel_id || "");
  chan.addEventListener("change", () => post(`/api/clips/${id}/channel`, { channel_id: chan.value ? Number(chan.value) : null })
    .then(() => toast("Canal definido (estilo de legenda do canal vale no próximo render)", "ok")).catch((e) => toast(e.message, "err")));
  const layout = sel([["auto", "enquadramento automático"], ["single", "uma pessoa"], ["split", "tela dividida"], ["fit", "quadro inteiro"]], "auto");
  const renderB = el("button", { class: "primary", text: "Renderizar de novo" });
  renderB.addEventListener("click", () => act(renderB, () => post(`/api/clips/${id}/render`, { layout: layout.value }), (r) => `${r.message} (tarefa #${r.job_id})`));
  const editorial = chk(c.editorial_value);
  const approveB = el("button", { class: "primary", text: c.status === "approved" ? "Aprovado ✓" : "Aprovar" });
  approveB.addEventListener("click", () => act(approveB, () => post(`/api/clips/${id}/approve`, { editorial_value: editorial.checked }), (r) => r.message).then((r) => r && reload()));
  const rejectB = el("button", { class: "danger", text: "Rejeitar" });
  rejectB.addEventListener("click", () => { const why = window.prompt("Motivo da rejeição:"); if (!why || !why.trim()) return;
    act(rejectB, () => post(`/api/clips/${id}/reject`, { reason: why.trim() }), "Rejeitado").then((r) => r && reload()); });

  // --- publicação (fila)
  const pchan = sel(chans.channels.map((x) => [x.id, x.name]), c.channel_id || (chans.channels[0] || {}).id);
  const nets = PLATFORMS.map((p) => [p, chk(false)]);
  const when = el("input", { type: "datetime-local" });
  const monet = chk(false);
  const pubB = el("button", { class: "primary", text: "Agendar publicação" });
  pubB.addEventListener("click", () => act(pubB, () => {
    const platforms = nets.filter(([, x]) => x.checked).map(([p]) => p);
    if (!platforms.length) throw new Error("marque ao menos uma rede");
    return post(`/api/clips/${id}/publish`, { channel_id: Number(pchan.value), platforms, monetized: monet.checked,
      when: when.value ? new Date(when.value).toISOString() : "" });
  }, (r) => r.publications.map((p) => `${p.platform}: ${p.status === "blocked" ? "BLOQUEADO — " + (p.rights.reasons || []).join("; ") : p.status}`).join(" · ")).then((r) => r && reload()));

  const qa = c.qa || {};
  const measured = qa.measured || {};
  box.replaceChildren(el("section", { class: "card editor" },
    el("div", { class: "toolbar" }, el("h3", { text: `Editor — corte #${c.id}` }), el("span", { class: "grow" }), close),
    preview,
    el("div", { class: "editor-cols" },
      el("div", null,
        el("h4", { text: "Bordas (segundos na origem)" }),
        el("div", { class: "toolbar wrap" }, field("Início", s0), field("Fim", s1), hereA, hereB, saveB), bmsg,
        el("details", { open: true }, el("summary", { text: "Transcrição em volta (clique numa palavra para ir até ela; em destaque = dentro do corte)" }), ctx),
        el("h4", { text: "Título, gancho e descrição" }), field("Título", title), alts.length ? el("div", { class: "chips" }, "Alternativas da IA: ", alts) : null,
        field("Gancho (aparece no vídeo)", hook), field("Descrição", desc), field("Hashtags", tags), saveT,
        el("h4", { text: "Legenda (corrija palavra por palavra; apagar = tirar da legenda)" }), words,
        el("div", { class: "toolbar" }, field("Estilo", style), saveC)),
      el("div", null,
        el("h4", { text: "Por que a IA escolheu" }), el("p", { class: "text-block", text: c.rationale || "—" }),
        c.judge && c.judge.analysis ? [el("h4", { text: "Avaliador independente" }), el("p", { class: "text-block", text: c.judge.analysis })] : null,
        el("h4", { text: "Indicadores de qualidade" }),
        el("dl", { class: "kv" }, [["QA", fmt1(c.quality_score)], ["Viral Score", fmt1(c.viral_score)], ["Avaliador", fmt1(c.judge_score)],
          ["Duração final", `${fmt1((c.render || {}).output_duration_s)} s`], ["Pausas removidas", `${fmt1((c.render || {}).pauses_removed_s)} s`],
          ["Loudness", measured.lufs !== undefined ? `${fmt1(measured.lufs)} LUFS` : "—"], ["Pico", measured.true_peak !== undefined ? `${fmt1(measured.true_peak)} dBTP` : "—"],
          ["Encoder", (c.render || {}).encoder || "—"]].map(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })])),
        (c.qa_warnings || []).length ? el("ul", { class: "issues warn" }, c.qa_warnings.map((w) => el("li", { text: String(w) }))) : null,
        (c.qa_issues || []).length ? el("ul", { class: "issues" }, c.qa_issues.map((w) => el("li", { text: typeof w === "string" ? w : JSON.stringify(w) }))) : null,
        (qa.checklist || []).length ? el("details", null, el("summary", { text: `Checklist de referência (OpusClip/Captions/Submagic): ${qa.checklist_ok}/${qa.checklist_total}` }),
          table(["", "Critério", "Medido", "Origem"], qa.checklist.map((x) => el("tr", null, el("td", { text: x.ok ? "✓" : "✗", class: x.ok ? "" : "warn-text" }),
            el("td", { text: `${x.id} ${x.criterion}` }), el("td", { text: String(x.value) }), el("td", { class: "muted small", text: x.source }))))) : null,
        el("h4", { text: "Canal e render" }), field("Canal", chan), field("Enquadramento", layout), renderB,
        el("h4", { text: "Revisão" }), el("label", null, editorial, " Tem contribuição editorial própria (contexto/comentário/análise) — exigido para canal monetizado"),
        el("div", { class: "actions" }, approveB, rejectB),
        el("h4", { text: "Publicação" }), el("p", { class: "muted small", text: "A trava de direitos confere de novo na hora do envio. Com a publicação real desligada, o envio fica como \"simulado\"." }),
        field("Canal", pchan), el("div", { class: "chips" }, nets.map(([p, x]) => el("label", { class: "chip" }, x, ` ${p}`))),
        field("Quando (vazio = assim que a fila permitir)", when), el("label", null, monet, " Canal monetizado"), pubB,
        (c.publications || []).length ? table(["Rede", "Status", "Detalhe"], c.publications.map((p) => el("tr", null,
          el("td", { text: p.platform }), el("td", null, el("span", { class: `badge ${p.status === "done" ? "good" : p.status === "blocked" ? "crit" : ""}`, text: p.status })),
          el("td", { class: "small", text: p.post_url || p.last_error || (p.rights.reasons || []).join("; ") || ((p.history || []).slice(-1)[0] || {}).detail || "" })))) : null))));
}

// ------------------------------------------------------------------ Publicações
async function renderPubs(sec) {
  const [d, st] = await Promise.all([api("/api/publications"), api("/api/publishing/state")]);
  const rows = d.publications.map((p) => {
    const cancel = el("button", { class: "small", text: "Cancelar", disabled: !["scheduled", "failed", "blocked"].includes(p.status) });
    cancel.addEventListener("click", () => act(cancel, () => post(`/api/publications/${p.id}/cancel`), "Cancelada").then((r) => r && show("publicacoes")));
    const conf = [];
    if (p.needs_confirmation) {
      const yes = el("button", { class: "small", text: "Saiu" });
      const no = el("button", { class: "small", text: "Não saiu" });
      yes.addEventListener("click", () => { const url = prompt("Endereço do post (opcional):") || "";
        act(yes, () => post(`/api/publications/${p.id}/confirm`, { published: true, url }), "Marcado como publicado").then((r) => r && show("publicacoes")); });
      no.addEventListener("click", () => { if (confirm("Conferiu na rede e o vídeo NÃO está lá? Ele volta para a fila e pode ser enviado de novo."))
        act(no, () => post(`/api/publications/${p.id}/confirm`, { published: false }), "Volta para a fila").then((r) => r && show("publicacoes")); });
      conf.push(el("div", { class: "small warn-text", text: "Conferir na rede:" }), yes, no);
    }
    return el("tr", null, el("td", { class: "num", text: p.id }), el("td", { text: p.channel }), el("td", { text: p.platform }),
      el("td", { class: "title-cell", text: p.clip_title }),
      el("td", null, el("span", { class: `badge ${p.status === "done" ? "good" : ["blocked", "gave_up"].includes(p.status) ? "crit" : p.simulated ? "info" : ""}`, text: p.status })),
      el("td", { text: fmtDate(p.scheduled_at) }), el("td", { class: "num", text: p.attempts }),
      el("td", null, p.post_url ? extLink(p.post_url, "abrir") : null,
        el("details", null, el("summary", { text: "histórico" }), el("ul", { class: "small" }, (p.history || []).map((h) =>
          el("li", { text: `${fmtDate(h.at)} — ${h.event}${h.detail ? `: ${h.detail}` : ""}` }))))),
      el("td", null, cancel, ...conf));
  });
  sec.replaceChildren(el("h2", { text: "Publicações" }),
    el("p", { class: st.real_enabled ? "note crit" : "note" }, st.real_enabled ? "Publicação REAL ligada." : `Publicação real desligada: ${st.reason}.`,
      ` Filas independentes por rede, com limite diário por canal, intervalo mínimo e cota mensal (${st.monthly_used}/${st.monthly_cap}).`),
    chips(st.by_status),
    rows.length ? table([{ label: "#", num: true }, "Canal", "Rede", "Corte", "Status", "Agendado", { label: "Tent.", num: true }, "Detalhe", ""], rows)
      : el("div", { class: "empty", text: "Nada na fila. Aprove um corte e agende pelo editor." }));
}

// ------------------------------------------------------------------ Parceiros
const partnerState = { flags: "", status: "", sort: "long_30d" };
async function renderPartners(sec) {
  const d = await api(`/api/partners?flags=${encodeURIComponent(partnerState.flags)}&status=${partnerState.status}&sort=${partnerState.sort}`);
  const flagBoxes = Object.entries(d.criteria).map(([k, t]) => [k, chk(partnerState.flags.split(",").includes(k)), t]);
  const status = sel([["", "todos"], ["new", "novos"], ["shortlisted", "selecionados"], ["contacted", "contatados (manual)"], ["dismissed", "descartados"]], partnerState.status);
  const sort = sel(d.sortable.map((k) => [k, { long_30d: "vídeos longos (30 d)", uploads_30d: "uploads (30 d)", subscribers: "inscritos",
    views_recent_total: "views somadas (recentes)", comments_recent_total: "comentários somados (recentes)" }[k] || k]), partnerState.sort);
  const go = el("button", { class: "primary", text: "Filtrar", onclick: () => {
    partnerState.flags = flagBoxes.filter(([, x]) => x.checked).map(([k]) => k).join(","); partnerState.status = status.value; partnerState.sort = sort.value; show("parceiros");
  } });
  const refresh = el("button", { text: "Atualizar lista (sem gastar cota)" });
  refresh.addEventListener("click", () => act(refresh, () => post("/api/partners/refresh"), (r) => `Na fila (tarefa #${r.job_id})`));
  const enrich = el("button", { text: "Buscar frequência real de upload (≈40 unidades de cota)" });
  enrich.addEventListener("click", () => act(enrich, () => post("/api/partners/refresh", { enrich: true, limit: 20 }), (r) => `Na fila (tarefa #${r.job_id}); ${r.note}`));
  const cards = d.partners.map((p) => {
    const f = p.facts || {};
    const st = sel([["new", "novo"], ["shortlisted", "selecionado"], ["contacted", "contatado (manual)"], ["dismissed", "descartado"]], p.status);
    const notes = el("textarea", { rows: 2, cols: 40, placeholder: "anotações" }); notes.value = p.notes || "";
    const save = el("button", { class: "small", text: "Salvar" });
    save.addEventListener("click", () => act(save, () => post(`/api/partners/${p.id}`, { status: st.value, notes: notes.value }, "PATCH"), "Salvo"));
    return el("article", { class: "card partner" },
      el("h3", null, extLink(p.url, p.name || "(sem nome)")),
      el("div", { class: "chips" }, (p.flags || []).map((k) => el("span", { class: "chip", text: k.replace(/_/g, " ") })), p.has_license ? el("span", { class: "badge good", text: "já tem licença" }) : null),
      el("dl", { class: "kv" }, [["Nicho", p.niche || "—"], ["Inscritos", fmtN(f.subscribers)], ["Uploads (30 d)", fmtN(f.uploads_30d)],
        ["Longos ≥ 20 min (30 d)", fmtN(f.long_30d)], ["Duração mediana", f.median_duration_min ? `${fmt1(f.median_duration_min)} min` : "—"],
        ["Último vídeo", fmtDate(f.last_published_at)], ["Base da frequência", f.uploads_source || "—"], ["Comentários somados", fmtN(f.comments_recent_total)], ["Coletado", fmtDate(f.collected_at)]]
        .map(([k, v]) => [el("dt", { text: k }), el("dd", { text: v })])),
      el("h4", { text: "Por que pode ser oportunidade" }), el("ul", null, (p.reasons || []).map((r) => el("li", { text: r }))),
      (f.titles || []).length ? el("details", null, el("summary", { text: "Títulos recentes" }), el("ul", { class: "small" }, f.titles.map((t) => el("li", { text: t })))) : null,
      el("div", { class: "toolbar" }, st, notes, save));
  });
  sec.replaceChildren(el("h2", { text: "Possíveis parceiros" }), el("p", { class: "note", text: d.note }),
    el("div", { class: "toolbar wrap" }, flagBoxes.map(([k, x, t]) => el("label", { title: t }, x, ` ${k.replace(/_/g, " ")}`)),
      el("label", null, "Status", status), el("label", null, "Ordenar por", sort), go, el("span", { class: "grow" }), refresh, enrich),
    cards.length ? el("div", { class: "grid partners" }, cards) : el("div", { class: "empty", text: "Nenhum criador nesse filtro. A lista sai dos canais que o radar já perfilou." }));
}

// ------------------------------------------------------------------ Assuntos (indicador externo + YouTube)
async function renderTopics2(sec) {
  const ext = await api("/api/trends/external");
  const collect = el("button", { text: "Coletar agora" });
  collect.addEventListener("click", () => act(collect, () => post("/api/trends/external/collect"), (r) => `Coleta na fila (tarefa #${r.job_id})`));
  const rows = ext.items.map((t) => el("tr", null,
    el("td", { class: "title-cell" }, t.url ? extLink(t.url, t.label) : t.label),
    el("td", { text: t.kind === "podcast" ? "podcast" : "assunto" }), el("td", { text: (t.sources || [t.source]).join(", ") }),
    el("td", { class: "num", text: fmt1(t.score) }), el("td", { class: "num", text: t.new ? "novo" : `${fmt1(t.momentum)}×` }),
    el("td", { class: "small", text: ((t.details || {}).news || []).join(" · ") })));
  const box = el("section", null);
  sec.replaceChildren(el("h2", { text: "Assuntos e personalidades em alta" }),
    el("p", { class: "note info" }, el("strong", { text: "Indicador próprio: " }), ext.label,
      ` Última coleta: ${ext.last_collected ? fmtDate(ext.last_collected) : "nunca"}.`,
      ext.wikipedia_ready ? "" : " Wikipedia desligada: falta CORTES_HTTP_CONTACT (a Wikimedia exige contato no User-Agent)."),
    el("div", { class: "toolbar" }, el("span", { class: "grow" }), collect),
    rows.length ? table(["Termo", "Tipo", "Fontes", { label: "Nota própria", num: true }, { label: "Momento", num: true }, "Notícias (Trends)"], rows)
      : el("div", { class: "empty", text: "Sem coleta ainda: clique em \"Coletar agora\"." }),
    (ext.podcasts || []).length ? [el("h3", { text: "Podcasts em alta (Apple Podcasts Brasil)" }),
      el("ol", { class: "small" }, ext.podcasts.map((p) => el("li", null, p.url ? extLink(p.url, p.label) : p.label,
        ` — ${((p.details || {}).artist) || ""}`)))] : null,
    el("h3", { text: "Assuntos tirados dos títulos do YouTube" }), box);
  await renderTopics(box);
}

// ------------------------------------------------------------------ Fontes + licenças
async function renderSources2(sec) {
  await renderSources(sec);
  const lic = await api("/api/licenses");
  const srcs = await api("/api/sources?limit=5000");
  // cadastro de fonte
  const sf = { platform: sel(["youtube", "commons", "file", "tiktok", "instagram", "facebook", "other"].map((x) => [x, x]), "youtube"),
    external_id: inp({ placeholder: "id do canal / identificador" }), name: inp({ placeholder: "nome" }), url: inp({ placeholder: "link público" }),
    niche: inp({ placeholder: "nicho" }), owned: chk(false) };
  const addS = el("button", { class: "primary", text: "Cadastrar fonte" });
  addS.addEventListener("click", () => act(addS, () => post("/api/sources", { platform: sf.platform.value, external_id: sf.external_id.value.trim(),
    name: sf.name.value, url: sf.url.value, niche: sf.niche.value, owned: sf.owned.checked }), "Fonte cadastrada").then((r) => r && show("fontes")));
  // licença
  const lf = { source: sel(srcs.sources.map((s) => [s.id, s.name || s.external_id]), ""), type: sel([["cc_by", "CC BY (página guardada)"], ["written_license", "autorização por escrito"],
    ["creator_program", "programa do criador"], ["public_domain", "domínio público"], ["own", "própria"]], "cc_by"),
    video: inp({ placeholder: "vazio = fonte inteira" }), platforms: inp({ value: "*", placeholder: "* ou youtube,tiktok" }), channels: inp({ value: "*" }),
    monet: chk(false), consent: chk(false), allow: chk(false), ai: chk(false), attr: inp({ placeholder: "texto de crédito", size: 40 }),
    maxs: el("input", { type: "number", min: 5, style: { width: "6rem" } }), until: el("input", { type: "date" }), evidence: inp({ placeholder: "link/descrição da evidência", size: 40 }),
    file: el("input", { type: "file", accept: ".pdf,.png,.jpg,.jpeg,.html,.htm,.txt,.eml,.webp" }), notes: inp({ size: 40 }) };
  const addL = el("button", { class: "primary", text: "Registrar licença" });
  addL.addEventListener("click", () => act(addL, async () => {
    let b64 = "", name = "";
    if (lf.file.files[0]) {
      const f = lf.file.files[0]; name = f.name;
      if (f.size > 6 * 1024 * 1024) throw new Error("evidência acima de 6 MB");
      const buf = new Uint8Array(await f.arrayBuffer());
      let bin = ""; for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
      b64 = btoa(bin);
    }
    const list = (v) => v.split(",").map((x) => x.trim()).filter(Boolean).map((x) => (/^\d+$/.test(x) ? Number(x) : x));
    return post("/api/licenses", { source_id: Number(lf.source.value), license_type: lf.type.value, video_external_id: lf.video.value.trim(),
      allowed_platforms: list(lf.platforms.value), allowed_channel_ids: list(lf.channels.value), allow_monetization: lf.monet.checked,
      people_consent: lf.consent.checked, content_id_allowlisted: lf.allow.checked, allow_external_ai: lf.ai.checked,
      attribution_text: lf.attr.value, max_clip_seconds: lf.maxs.value ? Number(lf.maxs.value) : null, valid_until: lf.until.value,
      evidence: lf.evidence.value, evidence_file_name: name, evidence_file_b64: b64, notes: lf.notes.value });
  }, (r) => `Licença #${r.id} registrada`).then((r) => r && show("fontes")));
  const rows = lic.licenses.map((l) => {
    const rev = el("button", { class: "small danger", text: "Revogar", disabled: !!l.revoked_at });
    rev.addEventListener("click", () => { const why = window.prompt(`Motivo da revogação da licença #${l.id}:`); if (!why || why.trim().length < 3) return;
      act(rev, () => post(`/api/licenses/${l.id}/revoke`, { reason: why.trim() }), (r) => `Revogada: ${r.cancelled} envio(s) cancelado(s), ${r.published.length} já publicado(s) para avaliar`).then((r) => r && show("fontes")); });
    return el("tr", null, el("td", { class: "num", text: l.id }), el("td", { text: l.source_name }), el("td", { text: l.license_type }),
      el("td", { text: l.video_external_id || "fonte inteira" }), el("td", { class: "small", text: `redes: ${(l.allowed_platforms || []).join(",") || "nenhuma"} · canais: ${(l.allowed_channel_ids || []).join(",") || "nenhum"}` }),
      el("td", { class: "small", text: [l.allow_monetization ? "monetiza" : "sem monetização", l.people_consent ? "consentimento" : "sem consentimento",
        l.max_clip_seconds ? `máx ${l.max_clip_seconds}s` : null, l.evidence_sha256 ? "evidência com hash" : "sem arquivo de evidência"].filter(Boolean).join(" · ") }),
      el("td", { text: l.revoked_at ? `revogada ${fmtDate(l.revoked_at)}` : l.valid_until ? `até ${fmtDate(l.valid_until)}` : "ativa" }), el("td", null, rev));
  });
  sec.append(
    el("h3", { text: "Licenças (autorização de reutilização)" }),
    el("p", { class: "muted small", text: "Descobrir um vídeo não autoriza nada: só com licença ativa a mídia entra, é transcrita, analisada, renderizada e publicada (a trava confere em cada etapa)." }),
    rows.length ? table([{ label: "#", num: true }, "Fonte", "Tipo", "Escopo", "Onde", "Termos", "Validade", ""], rows) : el("div", { class: "empty", text: "Nenhuma licença." }),
    el("details", null, el("summary", { text: "Registrar licença" }), el("div", { class: "form-grid" },
      field("Fonte", lf.source), field("Tipo", lf.type), field("Vídeo específico", lf.video), field("Redes", lf.platforms), field("Canais (ids ou *)", lf.channels),
      field("Crédito exigido", lf.attr), field("Duração máx. (s)", lf.maxs), field("Válida até", lf.until), field("Evidência", lf.evidence), field("Arquivo da evidência", lf.file),
      el("label", null, lf.monet, " permite monetização"), el("label", null, lf.consent, " consentimento de imagem/voz de quem aparece"),
      el("label", null, lf.allow, " allowlist no Content ID"), el("label", null, lf.ai, " transcrição pode ir para IA externa gratuita (o provedor pode usar o conteúdo; sem isso, só IA local)"), field("Notas", lf.notes), addL)),
    el("details", null, el("summary", { text: "Cadastrar fonte" }), el("div", { class: "form-grid" },
      field("Plataforma", sf.platform), field("Identificador", sf.external_id), field("Nome", sf.name), field("Link", sf.url), field("Nicho", sf.niche),
      el("label", null, sf.owned, " é um canal nosso"), addS)));
}

// ------------------------------------------------------------------ Canais, usuários, disco, auditoria
async function renderAdmin(sec) {
  const [ch, st, us, au] = await Promise.all([api("/api/channels"), api("/api/storage"), api("/api/users").catch(() => ({ users: [] })),
    api("/api/audit?limit=60").catch(() => ({ events: [] }))]);
  const chanCards = ch.channels.map((c) => {
    const preset = sel(Object.entries(ch.caption_presets), (c.caption || {}).preset || "destaque-amarelo");
    const perDay = el("input", { type: "number", min: 1, max: 20, value: c.max_publications_per_day, style: { width: "4rem" } });
    const pub = chk(c.publish_enabled);
    const priv = sel([["private", "privado"], ["unlisted", "não listado"], ["public", "público"]], (c.youtube || {}).privacy || "private");
    const save = el("button", { class: "primary small", text: "Salvar" });
    save.addEventListener("click", () => act(save, () => post(`/api/channels/${c.id}`, { caption_preset: preset.value,
      max_publications_per_day: Number(perDay.value), publish_enabled: pub.checked, youtube_privacy: priv.value }, "PATCH"), "Canal salvo"));
    const unpause = el("button", { class: "small", text: "Despausar", disabled: !c.paused });
    unpause.addEventListener("click", () => { const why = window.prompt("Por que o canal pode voltar a publicar?"); if (!why || !why.trim()) return;
      act(unpause, () => post(`/api/channels/${c.id}`, { unpause_reason: why.trim() }, "PATCH"), "Canal despausado").then((r) => r && show("admin")); });
    const claim = el("button", { class: "small danger", text: "Registrar reivindicação/strike" });
    claim.addEventListener("click", () => { const t = window.prompt("O que chegou (rede, vídeo, aviso)? O canal será pausado."); if (!t || t.trim().length < 3) return;
      act(claim, () => post(`/api/channels/${c.id}/copyright`, { text: t.trim() }), "Canal pausado e alerta criado").then((r) => r && show("admin")); });
    const acc = { platform: sel(PLATFORMS.map((p) => [p, p]), "tiktok"), handle: inp({ placeholder: "@perfil" }), profile: inp({ placeholder: "perfil no Upload-Post" }) };
    const addA = el("button", { class: "small", text: "Salvar conta" });
    addA.addEventListener("click", () => act(addA, () => post(`/api/channels/${c.id}/accounts`, { platform: acc.platform.value, handle: acc.handle.value,
      upload_post_profile: acc.profile.value }), "Conta salva").then((r) => r && show("admin")));
    return el("article", { class: "card" }, el("h3", { text: `${c.name} (${c.slug})` }),
      c.paused ? el("p", { class: "note crit", text: `PAUSADO: ${c.paused_reason}` }) : null,
      el("div", { class: "form-grid" }, field("Estilo de legenda", preset), field("Publicações por dia por rede", perDay),
        field("Privacidade no YouTube", priv), el("label", null, pub, " publicação habilitada neste canal (só vale com CORTES_PUBLISH_ENABLED=1)"), save),
      el("h4", { text: "Contas" }), el("ul", null, c.accounts.map((a) => el("li", { text: `${a.platform}: ${a.handle || "—"} · Upload-Post: ${a.upload_post_profile || "—"}` }))),
      el("div", { class: "toolbar wrap" }, acc.platform, acc.handle, acc.profile, addA),
      el("div", { class: "actions" }, unpause, claim));
  });
  const nc = { slug: inp({ placeholder: "identificador-sem-espaco" }), name: inp({ placeholder: "nome" }), niche: inp({ placeholder: "nicho" }) };
  const addC = el("button", { class: "primary", text: "Criar canal" });
  addC.addEventListener("click", () => act(addC, () => post("/api/channels", { slug: nc.slug.value.trim(), name: nc.name.value, niche: nc.niche.value }), "Canal criado").then((r) => r && show("admin")));
  const nu = { u: inp({ placeholder: "usuário" }), p: el("input", { type: "password", placeholder: "senha forte" }), r: sel([["reviewer", "revisor"], ["viewer", "leitura"], ["admin", "administrador"]], "reviewer") };
  const addU = el("button", { text: "Criar usuário" });
  addU.addEventListener("click", () => act(addU, () => post("/api/users", { username: nu.u.value, password: nu.p.value, role: nu.r.value }), "Usuário criado").then((r) => r && show("admin")));
  const dry = el("button", { text: "Simular limpeza" });
  const real = el("button", { class: "danger", text: "Limpar agora" });
  const cleanOut = el("pre", { class: "small" });
  dry.addEventListener("click", () => act(dry, () => post("/api/storage/cleanup", { dry_run: true })).then((r) => r && (cleanOut.textContent = JSON.stringify(r, null, 1))));
  real.addEventListener("click", () => { if (!window.confirm("Apagar temporários e renders de cortes rejeitados antigos? (nunca mexe em mídia de origem)")) return;
    act(real, () => post("/api/storage/cleanup", { dry_run: false })).then((r) => r && (cleanOut.textContent = JSON.stringify(r, null, 1))); });
  sec.replaceChildren(el("h2", { text: "Canais e administração" }),
    el("div", { class: "grid partners" }, chanCards, el("article", { class: "card" }, el("h3", { text: "Novo canal" }),
      el("div", { class: "form-grid" }, field("Identificador", nc.slug), field("Nome", nc.name), field("Nicho", nc.niche), addC))),
    el("h3", { text: "Disco" }),
    el("dl", { class: "kv" }, Object.entries(st.parts_gb).map(([k, v]) => [el("dt", { text: k }), el("dd", { text: `${fmt1(v)} GB` })]),
      el("dt", { text: "total" }), el("dd", { text: `${fmt1(st.used_gb)} GB${st.limit_gb ? ` de ${fmt1(st.limit_gb)} GB` : " (sem limite: CORTES_DATA_MAX_GB)"}` })),
    el("div", { class: "toolbar" }, dry, real), cleanOut,
    el("h3", { text: "Usuários" }), table(["Usuário", "Papel", "Último acesso", "Situação", ""], us.users.map((u) => {
      const tog = el("button", { class: "small", text: u.disabled ? "Reativar" : "Desativar" });
      tog.addEventListener("click", () => act(tog, () => post(`/api/users/${u.id}`, { disabled: !u.disabled }, "PATCH"),
        u.disabled ? "Usuário reativado" : "Usuário desativado (sessões encerradas)").then((r) => r && show("admin")));
      const pw = el("button", { class: "small", text: "Nova senha" });
      pw.addEventListener("click", () => { const v = prompt(`Nova senha para ${u.username} (10+ caracteres, maiúsculas, minúsculas e números):`);
        if (v) act(pw, () => post(`/api/users/${u.id}`, { password: v }, "PATCH"), "Senha redefinida (sessões encerradas)"); });
      return el("tr", null, el("td", { text: u.username }), el("td", { text: u.role }), el("td", { text: fmtDate(u.last_login_at) }),
        el("td", { text: u.disabled ? "desativado" : "ativo" }), el("td", null, tog, pw));
    })),
    el("div", { class: "toolbar wrap" }, nu.u, nu.p, nu.r, addU),
    el("h3", { text: "Auditoria (últimos eventos)" }),
    table(["Quando", "Quem", "Ação", "Entidade"], au.events.map((e) => el("tr", null, el("td", { text: fmtDate(e.at) }), el("td", { text: e.actor }),
      el("td", { text: e.action }), el("td", { class: "small", text: `${e.entity_type} ${e.entity_id}` })))));
}

// ------------------------------------------------------------------ Tarefas: ações
async function renderJobs2(sec, opts) {
  await renderJobs(sec, opts);
  const kinds = [["discover.due", "Atualizar métricas (cota: stats)"], ["discover.auto", "Descoberta automática (cota: busca)"],
    ["discover.sources", "Uploads das fontes monitoradas"], ["discover.purge", "Expurgo 30 dias (sem cota)"]];
  const bar = el("div", { class: "toolbar wrap" }, el("strong", { text: "Rodar agora:" }), kinds.map(([k, t]) => {
    const b = el("button", { class: "small", text: t });
    b.addEventListener("click", () => act(b, () => post("/api/discover/run", { kind: k }), (r) => `Na fila (tarefa #${r.job_id}). ${r.note}`));
    return b;
  }));
  sec.insertBefore(bar, sec.children[1] || null);
  for (const tr of sec.querySelectorAll("tbody tr")) {
    const id = Number(tr.firstChild.textContent);
    const status = tr.children[2].textContent;
    const cell = el("td");
    if (["na fila", "falhou (nova tentativa)"].includes(status)) {
      const b = el("button", { class: "small", text: "Cancelar" });
      b.addEventListener("click", () => act(b, () => post(`/api/jobs/${id}/cancel`), "Cancelada").then((r) => r && show("tarefas")));
      cell.appendChild(b);
    } else if (["morta", "cancelada"].includes(status)) {
      const b = el("button", { class: "small", text: "Tentar de novo" });
      b.addEventListener("click", () => act(b, () => post(`/api/jobs/${id}/retry`), "Na fila de novo").then((r) => r && show("tarefas")));
      cell.appendChild(b);
    }
    tr.appendChild(cell);
  }
}

// ------------------------------------------------------------------ registro das abas
Object.assign(TABS, { midia: renderMedia, cortes: renderClips2, publicacoes: renderPubs, parceiros: renderPartners,
  assuntos: renderTopics2, fontes: renderSources2, admin: renderAdmin, tarefas: renderJobs2 });
