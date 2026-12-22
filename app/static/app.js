"use strict";
const $ = (id) => document.getElementById(id);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
// Icon aus dem Sprite in index.html (Lucide), Farbe = Textfarbe
const ic = (name, cls = "") => `<svg class="i ${cls}" aria-hidden="true"><use href="#i-${name}"/></svg>`;
const state = { me: null, settings: null, users: [], tab: null, branding: null };

// ---------- Hilfen ----------
// Sitzungs-Token zusätzlich zum Cookie: im DSM-Fenster (iframe) blocken Browser Cookies oft
const session = {
  get() { try { return sessionStorage.getItem("pf_session") || ""; } catch (e) { return session.mem || ""; } },
  set(v) { session.mem = v; try { v ? sessionStorage.setItem("pf_session", v) : sessionStorage.removeItem("pf_session"); } catch (e) { /* privat */ } },
};
// Im DSM-Fenster läuft alles über app.cgi?p=… (gleicher Ursprung wie DSM, Single Sign-on)
const PROXY = window.PF_PROXY || null;
const SYNO_TOKEN = (() => { try { return new URLSearchParams(location.search).get("SynoToken") || ""; } catch (e) { return ""; } })();
function authHeaders(extra = {}) {
  const t = session.get();
  const h = t ? { ...extra, "X-Session-Token": t } : { ...extra };
  if (SYNO_TOKEN) h["X-SYNO-TOKEN"] = SYNO_TOKEN;
  return h;
}
function url(path) {
  if (!PROXY) return path;
  return `${PROXY}?${SYNO_TOKEN ? "SynoToken=" + encodeURIComponent(SYNO_TOKEN) + "&" : ""}p=${encodeURIComponent("/" + path)}`;
}
async function api(path, opts = {}) {
  const method = (opts.method || "GET").toUpperCase();
  const extra = opts.body ? { "Content-Type": "application/json" } : {};
  let sendMethod = method;
  if (PROXY && ["PATCH", "PUT", "DELETE"].includes(method)) {
    // DSM reicht diese Methoden nicht an app.cgi durch → als POST mit Override schicken
    sendMethod = "POST";
    extra["X-HTTP-Method-Override"] = method;
  }
  let full = "api/v1/" + path;
  if (method === "GET") full += (full.includes("?") ? "&" : "?") + "_=" + Date.now();  // nie aus dem Cache
  const res = await fetch(url(full), {
    credentials: "same-origin", cache: "no-store", method: sendMethod,
    headers: authHeaders(extra), body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  if (res.status === 401 && path !== "auth/login") { session.set(""); showLogin(); throw new Error("Nicht angemeldet"); }
  const data = (res.headers.get("content-type") || "").includes("json") ? await res.json() : null;
  if (!res.ok) {
    const d = data && data.detail;
    throw new Error(typeof d === "string" ? d : Array.isArray(d) ? d.map(x => x.msg).join(", ") : "Fehler " + res.status);
  }
  return data;
}
async function downloadFile(path, fallbackName) {
  // per fetch statt Link, damit es auch im DSM-Fenster mit Header-Login klappt
  const res = await fetch(url(path), { credentials: "same-origin", cache: "no-store", headers: authHeaders() });
  if (!res.ok) {
    let msg = "Fehler " + res.status;
    try { const d = await res.json(); if (typeof d.detail === "string") msg = d.detail; } catch (e) { /* egal */ }
    throw new Error("Download fehlgeschlagen: " + msg);
  }
  const name = ((res.headers.get("content-disposition") || "").match(/filename="([^"]+)"/) || [])[1] || fallbackName;
  const blobUrl = URL.createObjectURL(await res.blob());
  const a = document.createElement("a"); a.href = blobUrl; a.download = name; document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(blobUrl), 4000);
}
const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const p2 = (n) => String(n).padStart(2, "0");
const deDate = (iso) => iso ? `${iso.slice(8, 10)}.${iso.slice(5, 7)}.${iso.slice(0, 4)}` : "";
const fmtDT = (iso) => iso ? new Date(iso).toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" }) : "";
const okMsg = (el, text) => { el.innerHTML = `<span class="ok">${esc(text)}</span>`; setTimeout(() => { if (el.textContent === text) el.textContent = ""; }, 4000); };
const isAdmin = () => state.me && state.me.is_admin;
const initials = (name) => (name || "?").split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join("").toUpperCase();
const store = { get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
                set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* egal */ } } };

// ---------- Start, Anmeldung, Reiter ----------
const TABS = ["mail", "contacts", "accounts", "admin", "me"];
function showLogin() {
  clearMcp();
  $("appView").classList.add("hidden"); $("loginView").classList.remove("hidden");
  setTimeout(() => $("lu").focus(), 0);
}

async function login() {
  $("loginErr").textContent = "";
  try {
    const body = { username: $("lu").value, password: $("lp").value };
    if (!$("otpWrap").classList.contains("hidden")) body.otp_code = $("lo").value.trim();
    let r;
    try { r = await api("auth/login", { method: "POST", body }); }
    catch (e) {
      if (e.message === "otp_required") {
        $("otpWrap").classList.remove("hidden"); $("lo").focus();
        throw new Error("Bitte den Zwei-Faktor-Code deines DSM-Kontos eingeben.");
      }
      throw e;
    }
    session.set(r.session_token || "");
    $("lp").value = ""; $("lo").value = ""; $("otpWrap").classList.add("hidden");
    await start();
  } catch (e) { $("loginErr").textContent = e.message; }
}

function applyMode() {
  $$("#tabs button").forEach(b => b.classList.toggle("hidden", b.dataset.tab === "admin" && !isAdmin()));
  $$(".admin").forEach(el => el.classList.toggle("hidden", !isAdmin()));
}

async function start() {
  state.me = await api("me");
  state.settings = await api("settings");
  if (window.pfTheme) pfTheme(state.me.theme_effective || "classic");
  $("loginView").classList.add("hidden"); $("appView").classList.remove("hidden");
  showMe();
  $("httpWarn").classList.toggle("hidden", !state.me.insecure_http);
  applyMode();
  const [wanted, sec] = ((location.hash || "").slice(1) || store.get("tab") || "mail").split("/");
  if (sec && wanted === "admin") store.set("asec", sec);
  await showTab(TABS.includes(wanted) && (wanted !== "admin" || isAdmin()) ? wanted : "mail");
  if (window.startMailPolling) startMailPolling();
}

function showMe() {
  $("userAv").textContent = initials(state.me.display_name);
  $("userName").textContent = state.me.display_name;
  $("userChip").title = "Mein Zugang" + (state.me.via_dsm ? " (über DSM angemeldet)" : "");
  // „Problem melden“: GitHub-Issue mit App-, DSM- und Python-Version plus aktuellem Design
  if (state.me.report_url && document.getElementById("bugLink")) {
    const design = { classic: "Klassisch", dsm: "Synology DSM", dark: "Dunkel", warm: "Warm & groß" }[state.me.theme_effective] || "";
    document.getElementById("bugLink").href = state.me.report_url + (design ? "&design=" + encodeURIComponent(design) : "");
  }
}

async function showTab(name) {
  if (!TABS.includes(name)) name = "mail";
  state.tab = name;
  if (name !== "me") clearMcp();
  $$("#tabs button").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  $("userChip").classList.toggle("active", name === "me");
  $$(".page").forEach(p => p.classList.toggle("hidden", p.dataset.page !== name));
  store.set("tab", name);
  history.replaceState(null, "", "#" + name + (name === "admin" ? "/" + (store.get("asec") || "benutzer") : ""));
  try {
    if (name === "mail" && window.loadMail) await loadMail();
    if (name === "contacts" && window.loadContacts) await loadContacts(false);
    if (name === "accounts" && window.loadAccounts) { if (typeof acc !== "undefined") acc.rulesLoaded = false; await loadAccounts(); }
    if (name === "admin") { showAdminSec(store.get("asec") || "benutzer"); await loadAdmin(); }
    if (name === "me") loadMe();
  } catch (e) { console.error(e); }
}

// ---------- Verwaltung ----------
const ADMIN_SECS = ["benutzer", "konten", "einstellungen", "ablage", "system", "protokoll"];
function showAdminSec(key) {
  if (!ADMIN_SECS.includes(key)) key = "benutzer";
  $$("#adminNav [data-asec]").forEach(b => b.classList.toggle("active", b.dataset.asec === key));
  $$('[data-page="admin"] section.asec').forEach(sec => sec.classList.toggle("hidden", sec.dataset.asec !== key));
  store.set("asec", key);
  if (state.tab === "admin") history.replaceState(null, "", "#admin/" + key);
}

async function loadAdmin() {
  state.settings = await api("settings");
  applyMode();
  fillSettings();
  const jobs = [loadUpdates().catch(e => { $("updErr").textContent = e.message; }),
                loadBackups().catch(e => { $("bkErr").textContent = e.message; })];
  state.users = await api("users");
  showUsers();
  jobs.push(initAudit().catch(e => { $("alErr").textContent = e.message; }));
  jobs.push(loadShares().catch(e => { $("shErr").textContent = e.message; }));
  if (window.loadAllAccounts) jobs.push(loadAllAccounts().catch(e => { $("aaErr").textContent = e.message; }));
  await Promise.all(jobs);
}

// Benutzer
function showUsers() {
  const all = state.users.filter(u => u.active || $("uShowInactive").checked);
  $("usersTable").innerHTML = `<thead><tr><th>Name</th><th>Benutzername</th><th>E-Mail</th><th>Anmeldung</th><th></th></tr></thead><tbody>` +
    all.map(u => `<tr class="urow ${u.active ? "" : "inactive"}" data-id="${u.id}">
      <td><b>${esc(u.display_name)}</b>${u.is_admin ? ' <span class="tag boss">Admin</span>' : ""}${u.active ? "" : ' <span class="tag off">deaktiviert</span>'}</td>
      <td>${esc(u.username)}</td><td>${esc(u.email || "")}</td>
      <td>${u.has_password ? "eigenes Passwort" : '<span title="meldet sich mit dem DSM-Konto an">nur DSM-Konto</span>'}</td>
      <td class="num"><button class="mini" data-uedit="${u.id}">Bearbeiten</button></td></tr>`).join("") + "</tbody>";
  $$("#usersTable [data-uedit]").forEach(b => b.onclick = () => openUserEdit(Number(b.dataset.uedit)));
}
function openUserEdit(id) {
  $$("#usersTable tr.uedit").forEach(r => r.remove());
  const u = state.users.find(x => x.id === id);
  const tr = $("usersTable").querySelector(`tr.urow[data-id="${id}"]`);
  if (!u || !tr) return;
  const row = document.createElement("tr");
  row.className = "uedit";
  row.innerHTML = `<td colspan="5"><div class="uform"><div class="ugrid">
      <label>Anzeigename <input data-f="display_name" value="${esc(u.display_name)}"></label>
      <label>E-Mail <input data-f="email" type="email" value="${esc(u.email || "")}"></label>
      <label>Neues Passwort <input data-f="password" type="password" autocomplete="new-password" placeholder="leer = unverändert"></label>
    </div><div class="row" style="margin-top:10px">
      <label class="inline"><input type="checkbox" data-f="is_admin" ${u.is_admin ? "checked" : ""}> Admin</label>
      <label class="inline"><input type="checkbox" data-f="active" ${u.active ? "checked" : ""}> aktiv</label>
      <button class="primary" data-save>Speichern</button><button data-cancel>Abbrechen</button>
    </div><div class="ushares" data-shares><span class="muted small">Ablage auf der NAS wird geladen …</span></div></div></td>`;
  tr.after(row);
  userShares(id, row.querySelector("[data-shares]")).catch(e => { row.querySelector("[data-shares]").textContent = e.message; });
  row.querySelector("[data-cancel]").onclick = () => row.remove();
  row.querySelector("[data-save]").onclick = async () => {
    $("uErr").textContent = "";
    const f = (k) => row.querySelector(`[data-f="${k}"]`);
    const body = { display_name: f("display_name").value.trim(), email: f("email").value.trim() || null,
                   is_admin: f("is_admin").checked, active: f("active").checked };
    if (f("password").value) body.password = f("password").value;
    try {
      await api(`users/${id}`, { method: "PATCH", body });
      const boxes = row.querySelectorAll("[data-ushare]");
      if (boxes.length) await api(`users/${id}/shares`, { method: "PUT",
        body: { shares: Array.from(boxes).filter(b => b.checked).map(b => b.dataset.ushare) } });
      state.users = await api("users"); showUsers(); okMsg($("uErr"), "Gespeichert.");
      if (id === state.me.id) { state.me = await api("me"); showMe(); }
    } catch (e) { $("uErr").textContent = e.message; }
  };
}
async function userShares(id, box) {
  const [info, all] = await Promise.all([api(`users/${id}/shares`), state.shares ? state.shares : api("settings/shares").then(r => r.shares)]);
  state.shares = all;
  const on = all.filter(x => x.enabled);
  if (info.dsm) {
    box.innerHTML = `<span class="muted small">Ablage auf der NAS: meldet sich mit dem DSM-Konto an – es gelten die Rechte aus DSM${info.dsm_shares.length
      ? " (zuletzt: " + info.dsm_shares.map(esc).join(", ") + ")" : ""}.</span>`;
    return;
  }
  if (!on.length) { box.innerHTML = '<span class="muted small">Ablage auf der NAS: noch keine Freigabe eingeschaltet (Verwaltung → Ablage).</span>'; return; }
  box.innerHTML = `<span class="small"><b>Darf auf der NAS ablegen in:</b></span> ` + on.map(x =>
    `<label class="inline small"><input type="checkbox" data-ushare="${esc(x.name)}" ${info.shares.some(n => n.toLowerCase() === x.name.toLowerCase()) ? "checked" : ""}> ${esc(x.name)}${x.name.toLowerCase() === "homes" ? " (nur eigener Ordner)" : ""}</label>`).join(" ");
}

// Ablage
async function loadShares() {
  state.shares = (await api("settings/shares")).shares;
  showShares();
}
function showShares() {
  const list = state.shares || [];
  $("shTable").innerHTML = list.length ? `<thead><tr><th>für die Ablage</th><th>Freigabe</th><th>Pfad</th><th>Paketbenutzer „postfach“</th></tr></thead><tbody>` +
    list.map(x => `<tr><td><input type="checkbox" data-share="${esc(x.name)}" ${x.enabled ? "checked" : ""} aria-label="${esc(x.name)} einschalten"></td>
      <td><b>${esc(x.name)}</b></td><td class="muted small">${esc(x.path)}</td>
      <td>${x.writable ? `<span class="ok">${ic("check")} darf schreiben</span>` : x.readable ? '<span class="err">nur lesen – Schreibrecht fehlt</span>'
        : `<span class="err">${ic("x")} keine Rechte</span>`}</td></tr>`).join("") + "</tbody>"
    : '<tbody><tr><td class="muted">Keine freigegebenen Ordner gefunden.</td></tr></tbody>';
}
async function saveShares() {
  $("shErr").textContent = "";
  try {
    state.shares = (await api("settings/shares", { method: "PUT",
      body: { enabled: $$("#shTable [data-share]").filter(b => b.checked).map(b => b.dataset.share) } })).shares;
    showShares(); okMsg($("shErr"), "Gespeichert.");
  } catch (e) { $("shErr").textContent = e.message; }
}

async function createUser() {
  $("uErr").textContent = "";
  const body = { username: $("nuName").value.trim(), display_name: $("nuDisplay").value.trim() || $("nuName").value.trim(),
                 email: $("nuEmail").value.trim() || null, is_admin: $("nuAdmin").checked };
  if ($("nuPw").value) body.password = $("nuPw").value;
  try {
    await api("users", { method: "POST", body });
    ["nuName", "nuDisplay", "nuEmail", "nuPw"].forEach(id => { $(id).value = ""; });
    $("nuAdmin").checked = false; $("newUserBox").open = false;
    state.users = await api("users"); showUsers(); okMsg($("uErr"), "Benutzer angelegt.");
  } catch (e) { $("uErr").textContent = e.message; }
}

// Einstellungen
function fillSettings() {
  const s = state.settings;
  $("setTheme").innerHTML = Object.entries(s.themes).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
  $("setTheme").value = s.theme_default;
  $("setUrl").value = s.public_url || "";
  $("setUrl").placeholder = s.public_url_env || "https://mail.meinedomain.de";
  $("setDsmLogin").checked = s.dsm_login; $("setDsmCreate").checked = s.dsm_auto_create; $("setDsmAdmins").checked = s.dsm_admins;
  $("setDsmUrl").value = s.dsm_url || "";
  $("setInterval").value = s.sync_interval; $("setUsersAdd").checked = s.users_add_accounts;
  $("setMsClient").value = s.ms_client_id || ""; $("setMsTenant").value = s.ms_tenant === "organizations" ? "" : (s.ms_tenant || "");
  $("portVal").value = s.port;
  $("lanAccess").checked = !!s.lan_access;
  $("lanWarn").classList.toggle("hidden", !s.lan_access);
  applyBranding(state.branding);
}

async function saveSettings() {
  $("setErr").textContent = "";
  try {
    const company = $("setCompany").value.trim();
    if (company !== ((state.branding && state.branding.company_name) || "")) {
      applyBranding(await api("branding", { method: "PATCH", body: { company_name: company } }));
    }
    state.settings = await api("settings", { method: "PATCH", body: {
      theme_default: $("setTheme").value, public_url: $("setUrl").value.trim(),
      dsm_login: $("setDsmLogin").checked, dsm_auto_create: $("setDsmCreate").checked, dsm_admins: $("setDsmAdmins").checked,
      dsm_url: $("setDsmUrl").value.trim() || null, sync_interval: Number($("setInterval").value || 5),
      users_add_accounts: $("setUsersAdd").checked, ms_client_id: $("setMsClient").value.trim(),
      ms_tenant: $("setMsTenant").value.trim() || "organizations" } });
    state.me = await api("me");
    if (window.pfTheme) pfTheme(state.me.theme_effective);
    applyMode(); fillSettings();
    okMsg($("setErr"), "Gespeichert.");
  } catch (e) { $("setErr").textContent = e.message; }
}

// Port
async function savePort() {
  $("portErr").textContent = "";
  const port = Number($("portVal").value);
  if (port === state.settings.port) { okMsg($("portErr"), "Unverändert."); return; }
  if (!confirm(`Port auf ${port} ändern?\n\nPostfach startet sich dafür neu (wenige Sekunden).`)) return;
  $("portSave").disabled = true;
  try {
    const r = await api("settings/port", { method: "POST", body: { port } });
    $("portErr").innerHTML = '<span class="ok">Port geändert – Neustart läuft …</span>';
    // Im DSM-Fenster und hinter dem Reverse Proxy bleibt die Adresse gleich; direkt aufgerufen: neuer Port
    const direct = !PROXY && location.port && Number(location.port) !== port;
    setTimeout(() => { if (direct) location.href = r.direct_url + location.hash; else location.reload(); }, 5000);
  } catch (e) { $("portErr").textContent = e.message; $("portSave").disabled = false; }
}

// Datensicherung
const fmtSize = (b) => b > 1048576 ? (b / 1048576).toFixed(1).replace(".", ",") + " MB" : Math.max(1, Math.round(b / 1024)) + " KB";
function showBackups(o) {
  if (!$("bkHour").options.length) $("bkHour").innerHTML = Array.from({ length: 24 }, (_, h) => `<option value="${h}">${p2(h)}:00</option>`).join("");
  $("bkEnabled").checked = o.enabled; $("bkHour").value = String(o.hour);
  $("bkDir").value = o.dir || ""; $("bkKeep").value = o.keep_days;
  const status = !o.last ? "noch keine Sicherung" :
    `letzte Sicherung: ${fmtDT(o.last)}` + (o.last_status && o.last_status !== "ok" ? ` – <span class="err">Ordner: ${esc(o.last_status)}</span>` : "");
  $("bkInfo").innerHTML = status + (o.dir ? "" : ' · <span class="err">kein freigegebener Ordner – nur Paketordner</span>');
  const reasons = { "manuell": "von Hand", "vor-wiederherstellung": "vor Wiederherstellung" };
  // die neueste Sicherung (erste Zeile) ist geschützt und lässt sich nicht löschen
  $("bkTable").innerHTML = o.backups.length ? `<thead><tr><th><input type="checkbox" id="bkAll" title="alle auswählen" ${o.backups.length < 2 ? "disabled" : ""}></th>` +
    `<th>Datum</th><th>Uhrzeit</th><th>Art</th><th class="num">Größe</th><th>liegt in</th><th></th></tr></thead><tbody>` +
    o.backups.map((b, i) => `<tr><td>${i === 0 ? '<span class="muted small" title="Die neueste Sicherung ist geschützt">geschützt</span>'
                                               : `<input type="checkbox" data-bksel="${esc(b.name)}">`}</td>
      <td>${deDate(b.date)}</td><td>${b.time}</td><td>${esc(reasons[b.reason] || "automatisch")}${i === 0 ? ' <span class="muted small">(neueste)</span>' : ""}</td>
      <td class="num">${fmtSize(b.size)}</td><td>${b.where.map(w => w === "lokal" ? "Paketordner" : "Freigabe").join(", ")}</td>
      <td><button class="mini" data-bkdl="${esc(b.name)}">Herunterladen</button>
          <button class="mini danger" data-bkrs="${esc(b.name)}">Wiederherstellen</button>
          ${i === 0 ? "" : `<button class="mini danger" data-bkrm="${esc(b.name)}" title="Sicherung löschen" aria-label="Sicherung löschen">${ic("trash-2")}</button>`}</td></tr>`).join("") + "</tbody>"
    : '<tbody><tr><td class="muted">Noch keine Sicherungen.</td></tr></tbody>';
  const sel = () => $$("#bkTable [data-bksel]").filter(c => c.checked).map(c => c.dataset.bksel);
  const upd = () => { const n = sel().length; $("bkDel").classList.toggle("hidden", !n); $("bkDel").textContent = `${n} ausgewählte löschen`; };
  $$("#bkTable [data-bksel]").forEach(c => c.onchange = upd);
  if ($("bkAll")) $("bkAll").onchange = () => { $$("#bkTable [data-bksel]").forEach(c => { c.checked = $("bkAll").checked; }); upd(); };
  $("bkDel").onclick = () => deleteBackups(sel());
  $$("#bkTable [data-bkrm]").forEach(b => b.onclick = () => deleteBackups([b.dataset.bkrm]));
  upd();
  $$("#bkTable [data-bkdl]").forEach(b => b.onclick = () =>
    downloadFile(`api/v1/backups/${encodeURIComponent(b.dataset.bkdl)}/download`, b.dataset.bkdl).catch(e => { $("bkErr").textContent = e.message; }));
  $$("#bkTable [data-bkrs]").forEach(b => b.onclick = () => restoreBackup(b.dataset.bkrs));
}
async function loadBackups() { showBackups(await api("backups")); }
async function deleteBackups(names) {
  if (!names.length) return;
  const what = names.length === 1 ? `die Sicherung „${names[0]}“` : `${names.length} Sicherungen`;
  if (!confirm(`Wirklich ${what} löschen?\n\nSie wird im Paketordner und im freigegebenen Ordner entfernt und lässt sich nicht zurückholen.`)) return;
  $("bkErr").textContent = "";
  try {
    const r = await api("backups/delete", { method: "POST", body: { names } });
    showBackups(r);
    if (r.errors.length) $("bkErr").textContent = `${r.deleted.length} gelöscht, ${r.errors.length} nicht: ` + r.errors.map(e => e.error).join("; ");
    else okMsg($("bkErr"), r.deleted.length === 1 ? "Sicherung gelöscht." : `${r.deleted.length} Sicherungen gelöscht.`);
  } catch (e) { $("bkErr").textContent = e.message; }
}
async function saveBackups() {
  $("bkErr").textContent = "";
  try {
    showBackups(await api("backups/settings", { method: "PATCH", body: { enabled: $("bkEnabled").checked,
      hour: Number($("bkHour").value), keep_days: Number($("bkKeep").value || 30), dir: $("bkDir").value.trim() } }));
    okMsg($("bkErr"), "Gespeichert.");
  } catch (e) { $("bkErr").textContent = e.message; }
}
async function backupNow() {
  $("bkErr").textContent = ""; $("bkNow").disabled = true;
  try {
    const r = await api("backups", { method: "POST" });
    showBackups(r);
    if (r.shared_error) $("bkErr").textContent = "Im Paketordner gesichert, aber nicht im freigegebenen Ordner: " + r.shared_error;
    else okMsg($("bkErr"), r.shared ? "Gesichert: " + r.shared : "Gesichert (nur Paketordner).");
  } catch (e) { $("bkErr").textContent = e.message; }
  finally { $("bkNow").disabled = false; }
}
async function restoreBackup(name) {
  if (!confirm(`Sicherung „${name}“ wiederherstellen?\n\nAlle Änderungen seit dieser Sicherung gehen verloren. ` +
               "Der aktuelle Stand wird vorher automatisch gesichert und kann so wieder zurückgeholt werden.")) return;
  $("bkErr").textContent = "";
  try {
    const r = await api(`backups/${encodeURIComponent(name)}/restore`, { method: "POST", body: { confirm: name } });
    alert(`Wiederhergestellt. Der vorherige Stand liegt in „${r.safety_backup}“.` +
          (r.passwords_missing.length ? "\n\nDie Passwörter der Mailkonten werden aus Sicherheitsgründen nicht mitgesichert – bitte für diese " +
                                        "Konten neu eintragen (Verwaltung → Mailkonten):\n" + r.passwords_missing.join("\n") : ""));
    location.reload();
  } catch (e) { $("bkErr").textContent = e.message; }
}

// Updates (Paketquelle fürs Paket-Zentrum)
function showUpdates(u) {
  $("updSrc").textContent = u.feed_url;
  $("updLocal").textContent = u.source_url;
  const when = u.checked_at ? new Date(u.checked_at * 1000).toLocaleString("de-DE", { dateStyle: "short", timeStyle: "short" }) : "noch nicht";
  let txt = `Installiert: <b>${esc(u.installed)}</b>`;
  if (u.latest) txt += ` · neueste auf GitHub: <b>${esc(u.latest)}</b>`;
  if (u.update_available) txt += u.ready ? ' · <span class="ok"><b>Update bereit</b> – im Paket-Zentrum „Aktualisieren“</span>' : " · wird heruntergeladen …";
  else if (u.latest) txt += ' · <span class="ok">aktuell</span>';
  txt += ` <span class="muted small">(geprüft: ${when})</span>`;
  $("updInfo").innerHTML = txt;
  $("updErr").textContent = u.error ? "GitHub nicht erreichbar: " + u.error : "";
}
async function loadUpdates() { showUpdates(await api("updates")); }
async function checkUpdates() {
  $("updCheck").disabled = true; $("updCheck").textContent = "Prüfe …";
  try { showUpdates(await api("updates/check", { method: "POST" })); }
  catch (e) { $("updErr").textContent = e.message; }
  finally { $("updCheck").disabled = false; $("updCheck").textContent = "Jetzt prüfen"; }
}

// Änderungsprotokoll
const AUDIT_PAGE = 100;
const audit = { rows: [], last: null };
async function initAudit() {
  const cur = $("alUser").value;
  $("alUser").innerHTML = '<option value="">alle</option>' + state.users.map(u => `<option value="${u.id}">${esc(u.display_name)}</option>`).join("");
  $("alUser").value = cur;
  await loadAudit(false);
}
function auditFilter() {
  const p = new URLSearchParams();
  for (const [k, id] of [["user_id", "alUser"], ["from", "alFrom"], ["to", "alTo"], ["category", "alCat"], ["q", "alQ"]]) {
    const v = $(id).value.trim(); if (v) p.set(k, v);
  }
  return p;
}
async function loadAudit(more) {
  $("alErr").textContent = "";
  const p = auditFilter(); p.set("limit", AUDIT_PAGE);
  if (more && audit.last) p.set("before_id", audit.last);
  const r = await api("audit?" + p.toString());
  if (!$("alCat").dataset.ready) {
    $("alCat").innerHTML = '<option value="">alle</option>' + Object.entries(r.categories).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("");
    $("alCat").dataset.ready = "1";
  }
  const rows = r.entries;
  audit.rows = more ? audit.rows.concat(rows) : rows;
  audit.last = rows.length ? rows[rows.length - 1].id : audit.last;
  $("alTable").innerHTML = audit.rows.length ? `<thead><tr><th>Zeitpunkt</th><th>Wer</th><th>Betrifft</th><th>Aktion</th><th>Details</th></tr></thead><tbody>` +
    audit.rows.map(a => `<tr><td class="nowrap">${fmtDT(a.ts_local)}</td>
      <td>${a.actor === "System" ? '<span class="muted">System</span>' : esc(a.actor)}</td>
      <td>${a.subject && a.subject !== a.actor ? esc(a.subject) : a.subject ? '<span class="muted">selbst</span>' : ""}</td>
      <td>${esc(a.label)}</td><td class="small wrap">${esc(a.text)}</td></tr>`).join("") + "</tbody>"
    : '<tbody><tr><td class="muted">Keine Einträge für diese Auswahl.</td></tr></tbody>';
  $("alMore").classList.toggle("hidden", rows.length < AUDIT_PAGE);
  $("alCount").textContent = audit.rows.length ? `${audit.rows.length} Einträge angezeigt` : "";
}

// ---------- Mein Zugang ----------
const THEME_SW = { classic: ["#f4f5f7", "#ffffff", "#0f766e"], dsm: ["#eef2f7", "#ffffff", "#057feb"],
                   dark: ["#0b0d10", "#15181d", "#f5a524"], warm: ["#f6efe4", "#fffdf9", "#b5400b"] };
const THEME_INFO = { classic: "Petrol, hell – bei dunklem Gerät automatisch dunkel", dsm: "Blau wie DSM 7, passt ins DSM-Fenster",
                     dark: "Immer dunkel, Bernstein als Akzent", warm: "Sandtöne, größere Schrift und Knöpfe" };
function loadMe() {
  loadMcp();
  $("meName").value = state.me.display_name;
  $("meInfo").textContent = `Benutzername: ${state.me.username}` + (state.me.is_admin ? " · Admin" : "") +
    (state.me.via_dsm ? " · angemeldet über DSM" : "");
  $("pwCard").classList.toggle("hidden", !state.me.has_password);
  $("logoutBtn").classList.toggle("hidden", !!state.me.via_dsm);
  showThemes();
}
function showThemes() {
  const themes = state.settings.themes || {};
  const def = state.settings.theme_default || "classic";
  const mine = state.me.theme || "";
  const tile = (key, name, info, sw) => `<button class="theme-opt ${key === mine ? "on" : ""}" data-theme-key="${key}">
      <span class="sw">${sw.map(c => `<i style="background:${c}"></i>`).join("")}</span>
      <b>${esc(name)}</b><span class="muted small">${esc(info)}</span></button>`;
  $("themes").innerHTML = tile("", "Standard der Firma", `zurzeit: ${themes[def] || def}`, THEME_SW[def] || THEME_SW.classic) +
    Object.entries(themes).map(([k, v]) => tile(k, v, THEME_INFO[k] || "", THEME_SW[k] || THEME_SW.classic)).join("");
  $$("#themes [data-theme-key]").forEach(b => b.onclick = async () => {
    const key = b.dataset.themeKey || null;
    if (window.pfTheme) pfTheme(key || def);            // sofort zeigen
    try {
      state.me = await api("me", { method: "PATCH", body: { theme: key } });
      if (window.pfTheme) pfTheme(state.me.theme_effective);
      showThemes();
    } catch (e) { $("meErr").textContent = e.message; }
  });
}
async function saveMe() {
  $("meErr").textContent = "";
  try {
    state.me = await api("me", { method: "PATCH", body: { display_name: $("meName").value.trim() } });
    showMe(); okMsg($("meErr"), "Gespeichert.");
  } catch (e) { $("meErr").textContent = e.message; }
}
async function savePassword() {
  $("pwErr").textContent = "";
  try {
    const r = await api("me/password", { method: "POST", body: { old_password: $("pwOld").value, new_password: $("pwNew").value } });
    session.set(r.session_token || "");
    $("pwOld").value = ""; $("pwNew").value = "";
    okMsg($("pwErr"), "Passwort geändert – andere Geräte sind abgemeldet.");
  } catch (e) { $("pwErr").textContent = e.message; }
}
async function logout() {
  try { await api("auth/logout", { method: "POST" }); } catch (e) { /* egal */ }
  session.set(""); showLogin();
}

// ---------- Firmenname und Logo ----------
async function loadBranding() {
  try {
    const res = await fetch(url("api/v1/branding"), { cache: "no-store" });
    if (res.ok) applyBranding(await res.json());
  } catch (e) { /* egal */ }
}
function applyBranding(b) {
  state.branding = b || { company_name: "", logo: null };
  const company = state.branding.company_name || "";
  $$(".brandCompany").forEach(el => { el.textContent = company; el.classList.toggle("hidden", !company); });
  state.title = company ? `Postfach – ${company}` : "Postfach";
  document.title = state.title;
  const src = state.branding.logo ? url(`api/v1/branding/logo?v=${state.branding.logo.version}`) : "";
  $$(".brandLogo").forEach(img => { img.classList.toggle("hidden", !src); if (src) img.src = src; });
  $$(".brand").forEach(h => h.classList.toggle("has-logo", !!src));
  $("logoPrev").classList.toggle("hidden", !src); if (src) $("logoPrev").src = src;
  $("logoDel").classList.toggle("hidden", !src);
  if (document.activeElement !== $("setCompany")) $("setCompany").value = company;
}
$("logoFile").onchange = () => {
  const f = $("logoFile").files[0]; $("logoErr").textContent = "";
  if (!f) return;
  if (f.size > 1024 * 1024) { $("logoErr").textContent = "Das Logo ist zu groß (höchstens 1 MB)"; return; }
  const rd = new FileReader();
  rd.onload = async () => {
    try { applyBranding(await api("branding/logo", { method: "PUT", body: { data_url: rd.result } })); okMsg($("logoErr"), "Logo gespeichert."); }
    catch (e) { $("logoErr").textContent = e.message; }
    $("logoFile").value = "";
  };
  rd.readAsDataURL(f);
};
$("logoDel").onclick = async () => {
  if (!confirm("Firmenlogo entfernen?")) return;
  try { applyBranding(await api("branding/logo", { method: "DELETE" })); } catch (e) { $("logoErr").textContent = e.message; }
};

// ---------- Ereignisse ----------
$("loginBtn").onclick = login;
["lu", "lp", "lo"].forEach(id => $(id).addEventListener("keydown", e => { if (e.key === "Enter") login(); }));
$$("#tabs button, #userChip").forEach(b => b.onclick = () => showTab(b.dataset.tab));
$$("#adminNav [data-asec]").forEach(b => b.onclick = () => showAdminSec(b.dataset.asec));
$("shSave").onclick = saveShares;
$("uShowInactive").onchange = showUsers;
$("nuSave").onclick = createUser;
$("setBtn").onclick = saveSettings;
$("portSave").onclick = savePort;
$("lanAccess").onchange = async () => {
  const lan = $("lanAccess").checked;
  $("lanErr").textContent = "";
  const msg = lan ? "Direkten Zugriff im Netzwerk (http://NAS:Port, unverschlüsselt) einschalten?"
                  : "Direkten Zugriff im Netzwerk ausschalten?\n\nDanach geht es nur noch über das DSM-Fenster und den Reverse Proxy von DSM (https). Wer die App über http://NAS:Port aufruft, kommt nicht mehr hinein.";
  if (!confirm(msg + "\n\nDie App startet dafür neu (wenige Sekunden).")) { $("lanAccess").checked = !lan; return; }
  $("lanAccess").disabled = true;
  try {
    await api("settings/lan", { method: "POST", body: { lan } });
    $("lanErr").innerHTML = '<span class="ok">Gespeichert – Neustart läuft …</span>';
    setTimeout(() => location.reload(), 5000);
  } catch (e) { $("lanErr").textContent = e.message; $("lanAccess").checked = !lan; $("lanAccess").disabled = false; }
};
$("bkSave").onclick = saveBackups;
$("bkNow").onclick = backupNow;
$("updCheck").onclick = checkUpdates;
$("updCopy").onclick = () => { try { navigator.clipboard.writeText($("updSrc").textContent); okMsg($("updErr"), "Kopiert."); } catch (e) { /* egal */ } };
$("alGo").onclick = () => loadAudit(false).catch(e => { $("alErr").textContent = e.message; });
$("alMore").onclick = () => loadAudit(true).catch(e => { $("alErr").textContent = e.message; });
$("alCsv").onclick = () => downloadFile("api/v1/audit/export.csv?" + auditFilter().toString(), "aenderungsprotokoll.csv")
  .catch(e => { $("alErr").textContent = e.message; });
$("meSave").onclick = saveMe;
$("pwSave").onclick = savePassword;
$("logoutBtn").onclick = logout;
fetch(url("api/v1/health")).then(r => r.json()).then(h => { $("version").textContent = h.version; }).catch(() => {});

loadBranding();
start().catch(showLogin);

// Höhe der Kopfzeile für die Post-Ansicht merken (je nach Design und Firmenlogo unterschiedlich)
(function () {
  const h = document.querySelector("#appView header");
  if (!h || !window.ResizeObserver) return;
  new ResizeObserver(() => { if (h.offsetHeight) document.documentElement.style.setProperty("--hh", h.offsetHeight + "px"); }).observe(h);
})();

function clearMcp() {
  $("mcpKey").value = "";
  $("mcpKey").classList.add("hidden");
  $("mcpAccounts").replaceChildren();
  $("mcpStatus").textContent = "";
  $("mcpSave").disabled = $("mcpRevoke").disabled = true;
}

async function loadMcp() {
  clearMcp();
  try {
    const accounts = await api("mcp-access");
    $("mcpAccounts").innerHTML = accounts.map(a => `
      <fieldset data-mcp="${a.id}"><legend>${esc(a.email)}</legend>
        <div class="row">
          <label><input type="checkbox" class="mcpRead" ${a.can_read ? "checked" : ""}> Mails lesen</label>
          <label><input type="checkbox" class="mcpMove" ${a.can_move ? "checked" : ""}> Mails verschieben</label>
          <label><input type="checkbox" class="mcpCreate" ${a.can_create ? "checked" : ""}> Ordner erstellen</label>
          <label><input type="checkbox" class="mcpTrash" ${a.can_trash ? "checked" : ""}> Löschen (Papierkorb)</label>
        </div>
      </fieldset>`).join("");
    $("mcpSave").disabled = !accounts.length;
    $("mcpRevoke").disabled = !accounts.some(a => a.can_read || a.can_trash || a.can_move || a.can_create);
    if (!accounts.length) $("mcpStatus").textContent = "Keine aktiven Mailkonten.";
  } catch (e) { $("mcpStatus").textContent = e.message; }
}

async function saveMcp(revoke) {
  const grants = revoke ? [] : Array.from(document.querySelectorAll("[data-mcp]"), box => ({
    move: box.querySelector(".mcpMove").checked, create: box.querySelector(".mcpCreate").checked,
    account_id: Number(box.dataset.mcp), read: box.querySelector(".mcpRead").checked,
    trash: box.querySelector(".mcpTrash").checked
  })).filter(g => g.read || g.trash || g.move || g.create);
  if (!confirm(grants.length ? "Freigaben übernehmen und bisherigen Schlüssel ungültig machen?" : "Alle MCP-Freigaben widerrufen?")) return;
  $("mcpSave").disabled = $("mcpRevoke").disabled = true;
  try {
    const {token} = await api("mcp-access", {method: "POST", body: grants});
    await loadMcp();
    $("mcpStatus").textContent = token ? "Jetzt kopieren und sicher aufbewahren. Der Schlüssel wird nur einmal angezeigt." : "Alle Freigaben widerrufen.";
    if (token && state.tab === "me" && !$("appView").classList.contains("hidden")) {
      $("mcpKey").value = token;
      $("mcpKey").classList.remove("hidden");
      $("mcpKey").select();
    }
  } catch (e) { await loadMcp(); $("mcpStatus").textContent = e.message; }
}
$("mcpSave").onclick = () => saveMcp(false);
$("mcpRevoke").onclick = () => saveMcp(true);
