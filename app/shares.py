"""Ablage auf der NAS: freigegebene Ordner finden, Rechte pro Benutzer, Pfade sicher auflösen, Dateien schreiben.

Rechte (wie im Ordner-Regal):
- DSM-Benutzer (Single Sign-on im DSM-Fenster oder Login mit DSM-Passwort): Bei der Anmeldung übernimmt Postfach,
  in welche Freigaben das DSM-Konto schreiben darf (SYNO.FileStation.List/list_share).
- Eigene Konten (ohne DSM): Der Admin hakt die Freigaben pro Benutzer an. Admins ohne DSM: alle eingeschalteten.
- In „homes“ sieht man nur den eigenen Ordner – außer DSM erlaubt die ganze Freigabe.
Grundsätzlich zählen nur Freigaben, die der Admin unter Verwaltung → Ablage eingeschaltet hat. Geschrieben wird
als Paketbenutzer „postfach“; der braucht in DSM Schreibrechte auf die Freigabe.
"""
import os
import re
import sqlite3
import unicodedata
from pathlib import Path, PurePosixPath
from typing import Dict, Iterable, List, Optional, Tuple

from .timeutil import now_utc_str

HIDDEN_PREFIXES = ("@", "#", ".")
HIDDEN_NAMES = {"@eaDir", "#recycle", "#snapshot", "@tmp", "@sharebin", "lost+found", ".DS_Store", "Thumbs.db", "desktop.ini"}
HOMES = "homes"
EXCLUDED_SHARES = {"home", "web_packages", "docker", "activebackupforbusiness", "netbackup", "surveillance"}
SHARE_NAME_RE = re.compile(r"^[^/\\\x00-\x1f]{1,64}$")
MAX_NAME = 180  # Zeichen pro Datei-/Ordnername (ext4/btrfs: 255 Bytes)


class ShareError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def volume_roots() -> List[Path]:
    """/volume1, /volume2 … (für Tests über PF_SHARE_ROOTS, mit : getrennt)."""
    env = os.environ.get("PF_SHARE_ROOTS")
    if env is not None:
        return [Path(p) for p in env.split(":") if p.strip()]
    return sorted(p for p in Path("/").glob("volume[0-9]*") if p.is_dir())


def _bad_utf8(name: str) -> bool:
    try:
        name.encode("utf-8")
        return False
    except UnicodeEncodeError:
        return True


def hidden(name: str) -> bool:
    return name in HIDDEN_NAMES or name.startswith(HIDDEN_PREFIXES) or _bad_utf8(name)


def discover() -> Dict[str, Path]:
    found: Dict[str, Path] = {}
    for root in volume_roots():
        try:
            entries = sorted(os.scandir(root), key=lambda e: e.name.lower())
        except OSError:
            continue
        for e in entries:
            if hidden(e.name) or not SHARE_NAME_RE.match(e.name) or e.name.lower() in EXCLUDED_SHARES:
                continue
            try:
                if e.is_dir(follow_symlinks=False) and e.name.lower() not in {k.lower() for k in found}:
                    found[e.name] = Path(e.path)
            except OSError:
                continue
    return found


def sync(conn: sqlite3.Connection) -> None:
    """Gefundene Freigaben übernehmen (Schalter bleibt erhalten); verschwundene, ausgeschaltete entfernen."""
    now = now_utc_str()
    found = discover()
    for name, path in found.items():
        conn.execute("INSERT INTO shares(name, path, enabled, seen_at, created_at) VALUES (?, ?, 0, ?, ?) "
                     "ON CONFLICT(name) DO UPDATE SET path = excluded.path, seen_at = excluded.seen_at",
                     (name, str(path), now, now))
    names = {n.lower() for n in found}
    for r in conn.execute("SELECT name FROM shares WHERE enabled = 0").fetchall():
        if r["name"].lower() not in names:
            conn.execute("DELETE FROM shares WHERE name = ?", (r["name"],))


def status(path: Path) -> Dict[str, bool]:
    """Darf der Paketbenutzer lesen/schreiben? (DSM: Freigabe → Berechtigungen → System-interner Benutzer.)"""
    exists = path.is_dir()
    return {"exists": exists,
            "readable": exists and os.access(path, os.R_OK | os.X_OK),
            "writable": exists and os.access(path, os.W_OK | os.X_OK)}


def all_shares(conn: sqlite3.Connection) -> List[dict]:
    sync(conn)
    return [{"name": r["name"], "path": r["path"], "enabled": bool(r["enabled"]), **status(Path(r["path"]))}
            for r in conn.execute("SELECT * FROM shares ORDER BY name COLLATE NOCASE")]


def set_enabled(conn: sqlite3.Connection, names: Iterable[str]) -> List[str]:
    sync(conn)
    wanted = {n.lower() for n in names}
    on = []
    for r in conn.execute("SELECT name FROM shares").fetchall():
        flag = r["name"].lower() in wanted
        conn.execute("UPDATE shares SET enabled = ? WHERE name = ?", (int(flag), r["name"]))
        if flag:
            on.append(r["name"])
    return on


# --- Rechte -------------------------------------------------------------------

def store_dsm_access(conn: sqlite3.Connection, user_id: int, shares: Iterable[Tuple[str, bool]]) -> None:
    """Freigaben des DSM-Kontos übernehmen (ersetzt den bisherigen Stand)."""
    conn.execute("DELETE FROM share_access WHERE user_id = ? AND source = 'dsm'", (user_id,))
    for name, can_write in shares:
        if SHARE_NAME_RE.match(name or ""):
            conn.execute("INSERT OR REPLACE INTO share_access(user_id, share, can_write, source) VALUES (?, ?, ?, 'dsm')",
                         (user_id, name, int(bool(can_write))))
    conn.execute("UPDATE users SET dsm_synced_at = ? WHERE id = ?", (now_utc_str(), user_id))


def set_manual_access(conn: sqlite3.Connection, user_id: int, names: Iterable[str]) -> None:
    conn.execute("DELETE FROM share_access WHERE user_id = ? AND source = 'manual'", (user_id,))
    for name in names:
        if SHARE_NAME_RE.match(name or ""):
            conn.execute("INSERT OR REPLACE INTO share_access(user_id, share, can_write, source) VALUES (?, ?, 1, 'manual')",
                         (user_id, name))


def manual_access(conn: sqlite3.Connection, user_id: int) -> List[str]:
    return [r["share"] for r in conn.execute(
        "SELECT share FROM share_access WHERE user_id = ? AND source = 'manual' AND can_write = 1 ORDER BY share", (user_id,))]


def _raw_access(conn: sqlite3.Connection, user) -> Tuple[Dict[str, bool], Optional[str]]:
    """(Freigabe → darf schreiben, Einschränkung in homes = Benutzername oder None)."""
    enabled = {r["name"].lower(): r["name"] for r in conn.execute("SELECT name FROM shares WHERE enabled = 1")}
    if user["dsm_synced_at"]:
        rows = {r["share"].lower(): bool(r["can_write"]) for r in
                conn.execute("SELECT share, can_write FROM share_access WHERE user_id = ? AND source = 'dsm'", (user["id"],))}
        home_only = None
        if HOMES not in rows and "home" in rows:  # DSM meldet dem Benutzer nur seinen Ordner „home“
            rows[HOMES] = rows["home"]
            home_only = user["username"]
    elif user["is_admin"]:
        return {name: True for name in enabled.values()}, None
    else:
        rows = {r["share"].lower(): bool(r["can_write"]) for r in
                conn.execute("SELECT share, can_write FROM share_access WHERE user_id = ? AND source = 'manual'", (user["id"],))}
        home_only = user["username"]
    access = {enabled[k]: w for k, w in rows.items() if k in enabled}
    return access, (home_only if any(n.lower() == HOMES for n in access) else None)


def targets(conn: sqlite3.Connection, user) -> List[dict]:
    """Freigaben, in die der Benutzer ablegen darf (für die Auswahl im Dialog)."""
    access, home = _raw_access(conn, user)
    out = []
    for r in conn.execute("SELECT name, path FROM shares WHERE enabled = 1 ORDER BY name COLLATE NOCASE"):
        if not access.get(r["name"]):
            continue
        start = home if (home and r["name"].lower() == HOMES) else ""
        if start and not (Path(r["path"]) / start).is_dir():
            continue
        out.append({"name": r["name"], "start": start, "writable": status(Path(r["path"]))["writable"]})
    return out


def _in_own_home(rel: str, username: str) -> bool:
    first = rel.split("/", 1)[0]
    return bool(first) and first.lower() == (username or "").lower()


def allowed(conn: sqlite3.Connection, user, share: str, relpath: str = "") -> str:
    """Prüft Schreibrecht des Benutzers an diesem Ort. Liefert den richtig geschriebenen Freigabe-Namen."""
    access, home = _raw_access(conn, user)
    name = next((n for n in access if n.lower() == (share or "").lower()), None)
    if not name or not access[name]:
        raise ShareError("Keine Berechtigung für diese Freigabe", 403)
    if name.lower() == HOMES and home and not _in_own_home(clean_relpath(relpath), home):
        raise ShareError("In „homes“ ist nur der eigene Ordner erlaubt", 403)
    return name


# --- Pfade --------------------------------------------------------------------

def clean_relpath(relpath: str) -> str:
    """Kein .., keine absoluten Pfade, keine DSM-Systemordner."""
    rel = (relpath or "").replace("\\", "/").strip("/")
    if "\x00" in rel or len(rel) > 2000:
        raise ShareError("Ungültiger Pfad")
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    for p in parts:
        if p == ".." or hidden(p):
            raise ShareError("Ungültiger Pfad")
    return "/".join(parts)


def resolve(conn: sqlite3.Connection, share: str, relpath: str) -> Path:
    """Absoluter Pfad in einer eingeschalteten Freigabe. Symbolische Links, die hinausführen, werden abgelehnt."""
    row = conn.execute("SELECT name, path FROM shares WHERE name = ? AND enabled = 1", (share,)).fetchone()
    if not row:
        raise ShareError("Diese Freigabe ist für die Ablage nicht eingeschaltet", 404)
    root = Path(row["path"])
    rel = clean_relpath(relpath)
    target = root / PurePosixPath(rel) if rel else root
    try:
        real_root, real = root.resolve(), target.resolve()
    except (OSError, RuntimeError):
        raise ShareError("Pfad nicht lesbar", 404)
    if real != real_root and real_root not in real.parents:
        raise ShareError("Ungültiger Pfad")
    return target


def list_dirs(conn: sqlite3.Connection, user, share: str, relpath: str) -> dict:
    name = allowed(conn, user, share, relpath)
    path = resolve(conn, name, relpath)
    if not path.is_dir():
        raise ShareError("Ordner nicht gefunden", 404)
    try:
        entries = list(os.scandir(path))
    except PermissionError:
        raise ShareError("Kein Zugriff auf diesen Ordner – der Paketbenutzer „postfach“ braucht in DSM Rechte", 403)
    rel = clean_relpath(relpath)
    dirs = []
    for e in entries:
        try:
            if not hidden(e.name) and e.is_dir():
                dirs.append(e.name)
        except OSError:
            continue
    return {"share": name, "path": rel, "dirs": sorted(dirs, key=str.lower)}


def safe_name(name: str, fallback: str = "Datei") -> str:
    """Dateiname für die NAS: keine Pfadzeichen, Steuerzeichen oder Windows-Sonderzeichen, nicht zu lang."""
    name = unicodedata.normalize("NFC", str(name or ""))
    name = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]+', " ", name)
    name = re.sub(r"\s+", " ", name).strip().strip(".").strip()
    while name.startswith(HIDDEN_PREFIXES):
        name = name[1:].lstrip()
    if not name or name in HIDDEN_NAMES:
        name = fallback
    if len(name) > MAX_NAME:
        stem, dot, ext = name.rpartition(".")
        if dot and 0 < len(ext) <= 10:
            name = stem[:MAX_NAME - len(ext) - 1].rstrip() + "." + ext
        else:
            name = name[:MAX_NAME].rstrip()
    return name


def make_dir(conn: sqlite3.Connection, user, share: str, relpath: str, name: str) -> str:
    share = allowed(conn, user, share, relpath)
    folder = resolve(conn, share, relpath)
    clean = safe_name(name, "")
    if not clean:
        raise ShareError("Bitte einen Ordnernamen angeben")
    target = folder / clean
    try:
        target.mkdir()
    except FileExistsError:
        pass
    except PermissionError:
        raise ShareError("Keine Schreibrechte – der Paketbenutzer „postfach“ braucht in DSM Schreibrechte auf die Freigabe", 403)
    except OSError as e:
        raise ShareError(f"Ordner konnte nicht angelegt werden ({e.strerror})")
    return "/".join(p for p in (clean_relpath(relpath), clean) if p)


def write_file(folder: Path, name: str, data: bytes) -> str:
    """Schreibt eine neue Datei. Gibt es den Namen schon, wird „ (2)“, „ (3)“ … angehängt – nie überschrieben."""
    name = safe_name(name)
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem or len(ext) > 10:
        stem, dot, ext = name, "", ""
    for n in range(1, 1000):
        candidate = name if n == 1 else f"{stem} ({n}){dot}{ext}"
        path = folder / candidate
        try:
            fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o664)
        except FileExistsError:
            continue
        except PermissionError:
            raise ShareError("Keine Schreibrechte – der Paketbenutzer „postfach“ braucht in DSM Schreibrechte auf die Freigabe", 403)
        except OSError as e:
            raise ShareError(f"Datei konnte nicht gespeichert werden ({e.strerror})")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
        except OSError as e:
            try:
                path.unlink()
            except OSError:
                pass
            raise ShareError(f"Datei konnte nicht gespeichert werden ({e.strerror})")
        return candidate
    raise ShareError("Zu viele Dateien mit diesem Namen")
