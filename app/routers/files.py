"""Ablage auf der NAS: Mail als PDF und Anhänge direkt in freigegebene Ordner speichern.

Benutzer sehen nur Freigaben, die der Admin eingeschaltet hat und in die sie schreiben dürfen (siehe shares.py).
"""
import sqlite3
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .. import logo, mailparse, pdfmail, shares, sync
from ..db import audit, get_db, get_setting
from ..security import admin_user, current_user
from .messages import _imap_fail, _own_message

router = APIRouter(prefix="/api/v1", tags=["Ablage auf der NAS"])


def _fail(e: shares.ShareError):
    raise HTTPException(e.status, str(e))


# --- Ordner wählen -------------------------------------------------------------

@router.get("/files/targets")
def targets(user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    """Freigaben, in die die angemeldete Person ablegen darf."""
    return {"targets": shares.targets(conn, user), "configured": bool(
        conn.execute("SELECT 1 FROM shares WHERE enabled = 1 LIMIT 1").fetchone())}


@router.get("/files/dirs")
def dirs(share: str = Query(..., max_length=64), path: str = Query("", max_length=2000),
         user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    try:
        return shares.list_dirs(conn, user, share, path)
    except shares.ShareError as e:
        _fail(e)


class MkdirIn(BaseModel):
    share: str = Field(..., max_length=64)
    path: str = Field("", max_length=2000)
    name: str = Field(..., min_length=1, max_length=200)


@router.post("/files/mkdir")
def mkdir(data: MkdirIn, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    try:
        rel = shares.make_dir(conn, user, data.share, data.path, data.name)
    except shares.ShareError as e:
        _fail(e)
    audit(conn, user["id"], "folder_created", f"share:{data.share}", rel)
    return {"share": data.share, "path": rel}


# --- Ablegen --------------------------------------------------------------------

class AttIn(BaseModel):
    id: int
    name: Optional[str] = Field(None, max_length=255)


class SaveIn(BaseModel):
    share: str = Field(..., max_length=64)
    path: str = Field("", max_length=2000)
    pdf: bool = False
    pdf_name: Optional[str] = Field(None, max_length=255)
    attachments: List[AttIn] = Field(default_factory=list, max_length=100)


def _visible_attachments(conn, m) -> list:
    rows = [dict(r) for r in conn.execute(
        "SELECT id, idx, filename, mime, size, inline, content_id FROM attachments WHERE message_id = ? ORDER BY idx", (m["id"],))]
    return [a for a in rows if not (a["inline"] and a["content_id"] and a["mime"].startswith("image/") and m["body_html"])]


@router.post("/messages/{message_id}/save")
def save(message_id: int, data: SaveIn, user=Depends(current_user), conn: sqlite3.Connection = Depends(get_db)):
    """Mail als PDF und/oder Anhänge in einen Ordner auf der NAS schreiben. Vorhandene Dateien bleiben unberührt
    (gleicher Name → „(2)“)."""
    if not data.pdf and not data.attachments:
        raise HTTPException(400, "Bitte die Mail als PDF oder mindestens einen Anhang auswählen")
    m, account = _own_message(conn, user, message_id)
    try:
        share = shares.allowed(conn, user, data.share, data.path)
        folder = shares.resolve(conn, share, data.path)
    except shares.ShareError as e:
        _fail(e)
    if not folder.is_dir():
        raise HTTPException(404, "Ordner nicht gefunden")

    raw = None
    try:
        if m["body_text"] is None:  # Inhalt noch nicht geladen – holen, ohne als gelesen zu markieren
            raw = sync.load_body(conn, account, m, mark_seen=False)
            if raw is None:
                raise HTTPException(404, "Die Nachricht gibt es am Server nicht mehr")
            m = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
        if data.attachments and raw is None:
            raw = sync.fetch_raw(conn, account, m)
            if raw is None:
                raise HTTPException(404, "Die Nachricht gibt es am Server nicht mehr")
    except Exception as e:  # noqa: BLE001
        _imap_fail(e)

    visible = _visible_attachments(conn, m)
    by_id = {a["id"]: a for a in conn.execute("SELECT * FROM attachments WHERE message_id = ?", (message_id,))}
    files = []  # (Name, Inhalt, Art)
    if data.pdf:
        msg = dict(m)
        msg["text"] = m["body_text"] or mailparse.html_to_text(m["body_html"] or "")
        msg["account_email"] = account["email"]
        company = get_setting(conn, "company_name")
        try:
            img = logo.pdf_image(conn)
        except Exception:  # noqa: BLE001 – ein kaputtes Logo darf das Ablegen nicht verhindern
            img = None
        name = (data.pdf_name or "").strip() or pdfmail.default_name(msg)
        if not name.lower().endswith(".pdf"):
            name += ".pdf"
        files.append((name, pdfmail.build(msg, visible, company, img), "pdf"))
    for a in data.attachments:
        att = by_id.get(a.id)
        if not att:
            raise HTTPException(404, "Anhang nicht gefunden")
        got = mailparse.attachment_data(raw, att["idx"])
        if not got:
            raise HTTPException(404, f"Anhang „{att['filename']}“ ist am Server nicht mehr vorhanden")
        files.append(((a.name or "").strip() or got[0], got[2], "att"))

    saved = []
    try:
        for name, blob, kind in files:
            saved.append({"name": shares.write_file(folder, name, blob), "kind": kind, "size": len(blob)})
    except shares.ShareError as e:
        if saved:  # Teilerfolg melden
            audit(conn, user["id"], "saved_to_nas", f"message:{message_id}",
                  f"{share}/{shares.clean_relpath(data.path)}: " + ", ".join(s["name"] for s in saved))
        _fail(e)
    rel = shares.clean_relpath(data.path)
    audit(conn, user["id"], "saved_to_nas", f"message:{message_id}",
          f"{share}/{rel}: " + ", ".join(s["name"] for s in saved))
    return {"share": share, "path": rel, "saved": saved}


# --- Verwaltung -------------------------------------------------------------------

class SharesIn(BaseModel):
    enabled: List[str] = Field(default_factory=list, max_length=500)


@router.get("/settings/shares")
def list_shares(admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    """Alle freigegebenen Ordner der NAS mit Schalter und Rechten des Paketbenutzers."""
    return {"shares": shares.all_shares(conn)}


@router.put("/settings/shares")
def set_shares(data: SharesIn, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    on = shares.set_enabled(conn, data.enabled)
    audit(conn, admin["id"], "shares_updated", "settings", ", ".join(on) or "keine")
    return {"shares": shares.all_shares(conn)}


class UserSharesIn(BaseModel):
    shares: List[str] = Field(default_factory=list, max_length=500)


def _user(conn, user_id: int):
    row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Benutzer nicht gefunden")
    return row


@router.get("/users/{user_id}/shares")
def user_shares(user_id: int, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    """Für eigene Konten (ohne DSM): angehakte Freigaben. Bei DSM-Konten: was DSM zuletzt gemeldet hat."""
    row = _user(conn, user_id)
    dsm = [r["share"] for r in conn.execute(
        "SELECT share FROM share_access WHERE user_id = ? AND source = 'dsm' AND can_write = 1 ORDER BY share", (user_id,))]
    return {"dsm": bool(row["dsm_synced_at"]), "dsm_shares": dsm, "shares": shares.manual_access(conn, user_id)}


@router.put("/users/{user_id}/shares")
def set_user_shares(user_id: int, data: UserSharesIn, admin=Depends(admin_user), conn: sqlite3.Connection = Depends(get_db)):
    _user(conn, user_id)
    shares.set_manual_access(conn, user_id, data.shares)
    audit(conn, admin["id"], "user_shares_updated", f"user:{user_id}", ", ".join(data.shares) or "keine")
    return user_shares(user_id, admin, conn)
