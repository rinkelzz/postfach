"use strict";
// ---------- Auf der NAS ablegen: Mail als PDF und Anhänge direkt in einen freigegebenen Ordner ----------
const sv = { msg: null, targets: [], share: "", path: "", busy: false, done: false };

function svLast() {
  try { return JSON.parse(store.get("pf_save_last") || "null") || {}; } catch (e) { return {}; }
}

async function openSaveDialog(m, onlyAttId) {
  Object.assign(sv, { msg: m, done: false, busy: false });
  $("svErr").textContent = ""; $("svWhere").textContent = "";
  $("svGo").textContent = "Ablegen"; $("svGo").disabled = false;
  $("svItems").innerHTML = [
    `<label class="svitem"><input type="checkbox" data-kind="pdf" ${onlyAttId ? "" : "checked"}>
      <span class="ico">${ic("file-text")}</span><input class="svname" data-name="pdf" value="${esc(m.pdf_name)}" aria-label="Dateiname des PDF">
      <small>Mail als PDF</small></label>`,
    ...m.attachments.map(a => `<label class="svitem"><input type="checkbox" data-kind="att" data-id="${a.id}"
      ${!onlyAttId || onlyAttId === a.id ? "checked" : ""}>
      <span class="ico">${ic("paperclip")}</span><input class="svname" data-name="${a.id}" value="${esc(a.filename)}" aria-label="Dateiname">
      <small>${fmtBytes(a.size)}</small></label>`),
  ].join("");
  $("saveModal").classList.remove("hidden");
  $("svDirs").innerHTML = '<div class="muted small">wird geladen …</div>';
  let r;
  try { r = await api("files/targets"); }
  catch (e) { $("svDirs").innerHTML = ""; $("svErr").textContent = e.message; return; }
  sv.targets = r.targets;
  if (!sv.targets.length) {
    $("svShare").innerHTML = ""; $("svCrumbs").innerHTML = "";
    $("svDirs").innerHTML = `<div class="svnone">${r.configured
      ? "Du hast keine Freigabe, in die du ablegen darfst. Bitte beim Admin melden – er hakt sie unter Verwaltung → Benutzer an (bzw. die Rechte in DSM)."
      : "Die Ablage ist noch nicht eingerichtet. Ein Admin schaltet unter <b>Verwaltung → Ablage</b> die freigegebenen Ordner ein."}</div>`;
    $("svGo").disabled = true;
    return;
  }
  $("svShare").innerHTML = sv.targets.map(t => `<option value="${esc(t.name)}">${esc(t.name)}${t.writable ? "" : " (Schreibrecht fehlt)"}</option>`).join("");
  const last = svLast();
  const t = sv.targets.find(x => x.name === last.share) || sv.targets[0];
  $("svShare").value = t.name;
  await svOpen(t.name, last.share === t.name ? last.path : t.start).catch(() => svOpen(t.name, t.start));
}

function svTarget() { return sv.targets.find(t => t.name === sv.share) || { start: "" }; }

async function svOpen(share, path) {
  const r = await api(`files/dirs?share=${encodeURIComponent(share)}&path=${encodeURIComponent(path || "")}`);
  sv.share = r.share; sv.path = r.path;
  const start = svTarget().start;
  const parts = r.path ? r.path.split("/") : [];
  const skip = start ? start.split("/").length : 0;  // homes: erst ab dem eigenen Ordner
  const crumbs = [{ label: start ? "Mein Ordner" : r.share, path: start }];
  parts.forEach((p, i) => { if (i >= skip) crumbs.push({ label: p, path: parts.slice(0, i + 1).join("/") }); });
  $("svCrumbs").innerHTML = crumbs.map((c, i) => i === crumbs.length - 1 ? `<b>${esc(c.label)}</b>`
    : `<a href="#" data-crumb="${esc(c.path)}">${esc(c.label)}</a>`).join(' <span class="muted">/</span> ');
  $("svDirs").innerHTML = (parts.length > skip ? `<button class="svdir up" data-dir="${esc(parts.slice(0, -1).join("/"))}">${ic("corner-left-up")}eine Ebene höher</button>` : "") +
    (r.dirs.length ? r.dirs.map(d => `<button class="svdir" data-dir="${esc(r.path ? r.path + "/" + d : d)}">${ic("folder")}${esc(d)}</button>`).join("")
      : '<div class="muted small svempty">Keine Unterordner – hier ablegen oder unten einen neuen anlegen.</div>');
  $$("#svDirs [data-dir]").forEach(b => b.onclick = () => svOpen(sv.share, b.dataset.dir).catch(e => { $("svErr").textContent = e.message; }));
  $$("#svCrumbs [data-crumb]").forEach(a => a.onclick = (e) => { e.preventDefault(); svOpen(sv.share, a.dataset.crumb).catch(er => { $("svErr").textContent = er.message; }); });
  $("svWhere").textContent = "Ziel: " + [r.share, r.path].filter(Boolean).join("/");
  $("svErr").textContent = "";
}

async function svMkdir() {
  const name = $("svNewName").value.trim();
  if (!name) { $("svNewName").focus(); return; }
  try {
    const r = await api("files/mkdir", { method: "POST", body: { share: sv.share, path: sv.path, name } });
    $("svNewName").value = "";
    await svOpen(sv.share, r.path);
  } catch (e) { $("svErr").textContent = e.message; }
}

async function svSave() {
  if (sv.done) { closeSaveDialog(); return; }
  if (sv.busy) return;
  const items = $$("#svItems input[type=checkbox]").filter(b => b.checked);
  if (!items.length) { $("svErr").textContent = "Bitte die Mail als PDF oder einen Anhang auswählen."; return; }
  const name = (key) => ($(`svItems`).querySelector(`[data-name="${key}"]`) || {}).value || "";
  const body = { share: sv.share, path: sv.path, pdf: items.some(b => b.dataset.kind === "pdf"), pdf_name: name("pdf").trim() || null,
                 attachments: items.filter(b => b.dataset.kind === "att").map(b => ({ id: Number(b.dataset.id), name: name(b.dataset.id).trim() || null })) };
  sv.busy = true; $("svGo").disabled = true; $("svGo").textContent = "wird abgelegt …"; $("svErr").textContent = "";
  try {
    const r = await api(`messages/${sv.msg.id}/save`, { method: "POST", body });
    store.set("pf_save_last", JSON.stringify({ share: r.share, path: r.path }));
    sv.done = true;
    $("svWhere").innerHTML = `<span class="ok">${ic("circle-check")} Abgelegt in ${esc([r.share, r.path].filter(Boolean).join("/"))}: ${r.saved.map(f => esc(f.name)).join(", ")}</span>`;
    $("svGo").textContent = "Fertig";
  } catch (e) {
    $("svErr").textContent = e.message; $("svGo").textContent = "Ablegen";
  } finally { sv.busy = false; $("svGo").disabled = false; }
}

function closeSaveDialog() { $("saveModal").classList.add("hidden"); }

$("svClose").onclick = closeSaveDialog;
$("svGo").onclick = svSave;
$("svMk").onclick = svMkdir;
$("svNewName").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); svMkdir(); } });
$("svShare").onchange = () => { const t = sv.targets.find(x => x.name === $("svShare").value); if (t) svOpen(t.name, t.start).catch(e => { $("svErr").textContent = e.message; }); };
$("saveModal").addEventListener("click", (e) => { if (e.target === $("saveModal")) closeSaveDialog(); });
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && !$("saveModal").classList.contains("hidden")) { closeSaveDialog(); e.stopImmediatePropagation(); }
}, true);
