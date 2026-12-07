"""Ablage auf der NAS: Freigaben, Rechte, Ordner wählen/anlegen, Mail als PDF und Anhänge speichern."""
import re
import zlib

import pytest
from fastapi.testclient import TestClient

from app import dsm_auth, pdfmail, shares
from app.main import app

from .mailfake import mail
from .test_mail_api import ACC, FakeSMTP, env  # noqa: F401

PDF_BYTES = b"%PDF-1.4 Testanhang"


def _pdf_text(data: bytes) -> str:
    """Text aller Seiten (Inhalts-Streams entpackt, Tj-Strings, cp1252)."""
    out = []
    for m in re.finditer(rb"stream\n(.*?)\nendstream", data, re.S):
        try:
            raw = zlib.decompress(m.group(1))
        except zlib.error:
            continue
        out += [s.decode("cp1252") for s in re.findall(rb"\((.*?)\) Tj", raw.replace(b"\\(", b"[").replace(b"\\)", b"]"))]
    return "\n".join(out)


@pytest.fixture()
def nas(env, tmp_path, monkeypatch):
    vol = tmp_path / "volume1"
    for d in ("Dokumente/Rechnungen", "Privat", "homes/anna", "homes/ben", "@eaDir", "docker", "Dokumente/#recycle"):
        (vol / d).mkdir(parents=True)
    monkeypatch.setenv("PF_SHARE_ROOTS", str(vol))
    return {**env, "vol": vol}


def _user_id(admin, name):
    return next(u["id"] for u in admin.get("/api/v1/users").json() if u["username"] == name)


def test_pdf_layout_umlaut_and_pages():
    long_text = "\n".join(f"Zeile {i}: Grüße aus Isenbüttel – Straße ä ö ü ß € „Zitat“ łódź 漢字" for i in range(160))
    data = pdfmail.build({"subject": "Rechnung (4711) für März", "from_name": "Müller GmbH", "from_addr": "rechnung@mueller.example",
                          "to_addrs": "tim@test.de", "cc_addrs": "", "date_utc": "2026-12-07T09:30:00Z", "text": long_text,
                          "account_email": "info@praxis.de"},
                         [{"filename": "Rechnung.pdf", "size": 34567}], company="Praxis Henze")
    assert data.startswith(b"%PDF-1.4") and data.rstrip().endswith(b"%%EOF")
    text = _pdf_text(data)
    assert "Rechnung [4711] für März" in text and "Müller GmbH <rechnung@mueller.example>" in text
    assert "Straße ä ö ü ß € „Zitat“ lódz ??" in text      # ł → l, ź → z, unbekannte Schriftzeichen → ?
    assert "Rechnung.pdf  [34 KB]" in text and "Praxis Henze" in text
    pages = int(re.search(rb"/Type /Pages /Count (\d+)", data).group(1))
    assert pages >= 3 and f"Seite {pages} von {pages}" in text and "aus dem Postfach info@praxis.de" in text


def test_wrap_breaks_long_words():
    lines = pdfmail.wrap("a" * 400 + " ende", 200, 10)
    assert len(lines) > 2 and all(pdfmail.text_width(ln, 10) <= 200 for ln in lines) and lines[-1].endswith("ende")
    assert pdfmail.wrap("eins\n\nzwei", 200, 10) == ["eins", "", "zwei"]


def test_default_name_and_safe_name():
    n = pdfmail.default_name({"date_utc": "2026-12-07T09:30:00Z", "from_name": "Max Muster", "subject": "Re: Angebot 12/26?"})
    assert n == "2026-12-07 Max Muster – Re: Angebot 12/26?.pdf"
    assert shares.safe_name(n) == "2026-12-07 Max Muster – Re Angebot 12 26 .pdf"
    assert shares.safe_name("../../etc/passwd") == "etc passwd"
    assert shares.safe_name("..") == "Datei" and shares.safe_name("#recycle") == "recycle"
    assert len(shares.safe_name("x" * 400 + ".pdf")) <= shares.MAX_NAME and shares.safe_name("x" * 400 + ".pdf").endswith(".pdf")


def test_write_file_never_overwrites(tmp_path):
    assert shares.write_file(tmp_path, "a.pdf", b"1") == "a.pdf"
    assert shares.write_file(tmp_path, "a.pdf", b"2") == "a (2).pdf"
    assert shares.write_file(tmp_path, "a.pdf", b"3") == "a (3).pdf"
    assert (tmp_path / "a.pdf").read_bytes() == b"1" and (tmp_path / "a (3).pdf").read_bytes() == b"3"
    assert shares.write_file(tmp_path, "README", b"x") == "README" and shares.write_file(tmp_path, "README", b"x") == "README (2)"


def test_admin_enables_shares_and_assigns_users(nas):
    admin, anna = nas["admin"], nas["anna"]
    names = [s["name"] for s in admin.get("/api/v1/settings/shares").json()["shares"]]
    assert names == ["Dokumente", "homes", "Privat"]           # DSM-Systemordner und docker ausgeblendet
    assert anna.get("/api/v1/settings/shares").status_code == 403
    assert anna.get("/api/v1/files/targets").json() == {"targets": [], "configured": False}
    r = admin.put("/api/v1/settings/shares", json={"enabled": ["dokumente", "homes"]})
    assert [s["name"] for s in r.json()["shares"] if s["enabled"]] == ["Dokumente", "homes"]
    assert r.json()["shares"][0]["writable"]
    # Admin ohne DSM: alle eingeschalteten Freigaben
    assert [t["name"] for t in admin.get("/api/v1/files/targets").json()["targets"]] == ["Dokumente", "homes"]
    # eigenes Konto: nichts, bis der Admin anhakt – in homes nur der eigene Ordner
    assert anna.get("/api/v1/files/targets").json()["targets"] == []
    aid = _user_id(admin, "anna")
    assert admin.put(f"/api/v1/users/{aid}/shares", json={"shares": ["Dokumente", "homes", "Privat"]}).json()["shares"] == \
        ["Dokumente", "homes", "Privat"]
    t = anna.get("/api/v1/files/targets").json()["targets"]
    assert [(x["name"], x["start"]) for x in t] == [("Dokumente", ""), ("homes", "anna")]   # Privat ist nicht eingeschaltet
    assert anna.get("/api/v1/files/dirs", params={"share": "homes", "path": "anna"}).status_code == 200
    assert anna.get("/api/v1/files/dirs", params={"share": "homes", "path": "ben"}).status_code == 403
    assert anna.get("/api/v1/files/dirs", params={"share": "homes", "path": ""}).status_code == 403
    assert anna.get("/api/v1/files/dirs", params={"share": "Privat"}).status_code == 403
    d = anna.get("/api/v1/files/dirs", params={"share": "Dokumente"}).json()
    assert d == {"share": "Dokumente", "path": "", "dirs": ["Rechnungen"]}   # #recycle ausgeblendet
    for bad in ("../Privat", "Rechnungen/../../Privat", "#recycle"):
        assert anna.get("/api/v1/files/dirs", params={"share": "Dokumente", "path": bad}).status_code == 400
    assert nas["ben"].get("/api/v1/files/dirs", params={"share": "Dokumente"}).status_code == 403


def test_mkdir(nas):
    admin, anna = nas["admin"], nas["anna"]
    admin.put("/api/v1/settings/shares", json={"enabled": ["Dokumente"]})
    admin.put(f"/api/v1/users/{_user_id(admin, 'anna')}/shares", json={"shares": ["Dokumente"]})
    r = anna.post("/api/v1/files/mkdir", json={"share": "Dokumente", "path": "Rechnungen", "name": "2026/Dezember"})
    assert r.json() == {"share": "Dokumente", "path": "Rechnungen/2026 Dezember"}
    assert (nas["vol"] / "Dokumente/Rechnungen/2026 Dezember").is_dir()
    assert anna.post("/api/v1/files/mkdir", json={"share": "Dokumente", "path": "", "name": "@eaDir"}).json()["path"] == "eaDir"
    assert anna.post("/api/v1/files/mkdir", json={"share": "Dokumente", "path": "..", "name": "x"}).status_code == 400
    assert nas["ben"].post("/api/v1/files/mkdir", json={"share": "Dokumente", "path": "", "name": "x"}).status_code == 403


def test_save_pdf_and_attachments(nas):
    admin, anna, ben, server = nas["admin"], nas["anna"], nas["ben"], nas["server"]
    admin.put("/api/v1/settings/shares", json={"enabled": ["Dokumente"]})
    admin.put(f"/api/v1/users/{_user_id(admin, 'anna')}/shares", json={"shares": ["Dokumente"]})
    server.add("INBOX", mail(subject="Rechnung 4711", frm=("Müller GmbH", "rechnung@mueller.example"),
                             text="Sehr geehrte Damen und Herren,\nanbei die Rechnung.",
                             attachments=[("Rechnung 4711.pdf", PDF_BYTES, "application/pdf"),
                                          ("Liste.csv", b"a;b\n1;2\n", "text/csv")]))
    anna.post("/api/v1/accounts", json=ACC)
    mid = anna.get("/api/v1/messages?unified=1").json()["items"][0]["id"]
    # Liste geladen, Inhalt noch nicht: Ablegen holt ihn, ohne die Mail als gelesen zu markieren
    m = anna.get(f"/api/v1/messages/{mid}?peek=1").json()
    assert m["pdf_name"].endswith(" Müller GmbH – Rechnung 4711.pdf")
    atts = {a["filename"]: a["id"] for a in m["attachments"]}
    body = {"share": "Dokumente", "path": "Rechnungen", "pdf": True,
            "attachments": [{"id": atts["Rechnung 4711.pdf"]}, {"id": atts["Liste.csv"], "name": "Positionen.csv"}]}
    r = anna.post(f"/api/v1/messages/{mid}/save", json=body)
    assert r.status_code == 200, r.text
    saved = r.json()["saved"]
    assert [s["kind"] for s in saved] == ["pdf", "att", "att"]
    folder = nas["vol"] / "Dokumente/Rechnungen"
    pdf_name = saved[0]["name"]
    assert pdf_name == m["pdf_name"] and (folder / pdf_name).read_bytes().startswith(b"%PDF-1.4")
    text = _pdf_text((folder / pdf_name).read_bytes())
    assert "Rechnung 4711" in text and "anbei die Rechnung." in text and "Liste.csv" in text
    assert (folder / "Rechnung 4711.pdf").read_bytes() == PDF_BYTES
    assert (folder / "Positionen.csv").read_bytes().replace(b"\r\n", b"\n") == b"a;b\n1;2\n"
    # nochmal → nichts überschrieben
    r2 = anna.post(f"/api/v1/messages/{mid}/save", json={**body, "pdf_name": "Eigener Name"}).json()["saved"]
    assert [s["name"] for s in r2] == ["Eigener Name.pdf", "Rechnung 4711 (2).pdf", "Positionen (2).csv"]
    # Protokoll
    entries = admin.get("/api/v1/audit", params={"category": "ablage"}).json()["entries"]
    assert len(entries) == 2 and "Dokumente/Rechnungen" in entries[0]["text"]
    # Fehlerfälle
    assert anna.post(f"/api/v1/messages/{mid}/save", json={"share": "Dokumente", "path": ""}).status_code == 400
    assert anna.post(f"/api/v1/messages/{mid}/save", json={**body, "path": "../Privat"}).status_code == 400
    assert anna.post(f"/api/v1/messages/{mid}/save", json={**body, "path": "fehlt"}).status_code == 404
    assert anna.post(f"/api/v1/messages/{mid}/save", json={**body, "attachments": [{"id": 999999}]}).status_code == 404
    assert anna.post(f"/api/v1/messages/{mid}/save", json={**body, "share": "Privat"}).status_code == 403
    # fremde Mail
    admin.put(f"/api/v1/users/{_user_id(admin, 'ben')}/shares", json={"shares": ["Dokumente"]})
    assert ben.post(f"/api/v1/messages/{mid}/save", json=body).status_code == 404
    assert len(list(folder.iterdir())) == 6


def test_dsm_user_rights_from_proxy(nas):
    admin = nas["admin"]
    admin.put("/api/v1/settings/shares", json={"enabled": ["Dokumente", "homes", "Privat"]})
    import json
    from urllib.parse import quote

    def headers(user, shares_list):
        return {"X-PF-Proxy-Secret": dsm_auth.proxy_secret(), "X-PF-Proxy-Base": "app.cgi", "X-DSM-User": user,
                "X-DSM-Admin": "0", "X-DSM-Shares": quote(json.dumps(shares_list))}

    with TestClient(app, client=("127.0.0.1", 50000)) as c:
        # DSM meldet: Dokumente nur lesen, Privat schreiben, eigenes home
        me = c.get("/api/v1/me", headers=headers("anna", [["Dokumente", False], ["Privat", True], ["home", True]]))
        assert me.status_code == 200
        h = {k: v for k, v in headers("anna", []).items() if k != "X-DSM-Shares"}
        t = c.get("/api/v1/files/targets", headers=h).json()["targets"]
        assert [(x["name"], x["start"]) for x in t] == [("homes", "anna"), ("Privat", "")]
        assert c.get("/api/v1/files/dirs", params={"share": "Dokumente"}, headers=h).status_code == 403
        # Rechte in DSM geändert → beim nächsten Laden übernommen; manuelle Haken zählen für DSM-Konten nicht
        c.get("/api/v1/me", headers=headers("anna", [["Dokumente", True]]))
        assert [x["name"] for x in c.get("/api/v1/files/targets", headers=h).json()["targets"]] == ["Dokumente"]
    info = admin.get(f"/api/v1/users/{_user_id(admin, 'anna')}/shares").json()
    assert info["dsm"] and info["dsm_shares"] == ["Dokumente"]


def test_parse_share_list():
    body = {"success": True, "data": {"shares": [
        {"name": "Dokumente", "additional": {"perm": {"share_right": "RW"}}},
        {"name": "Archiv", "additional": {"perm": {"share_right": "RO"}}},
        {"name": "Geheim", "additional": {"perm": {"share_right": "NA"}}},
        {"name": "Acl", "additional": {"perm": {"share_right": "", "acl": {"write": True}}}},
        {"kaputt": 1}]}}
    assert dsm_auth.parse_share_list(body) == [("Dokumente", True), ("Archiv", False), ("Acl", True)]
    assert dsm_auth.parse_share_list({"success": False}) is None
