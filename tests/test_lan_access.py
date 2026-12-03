"""Direktzugriff im Netzwerk (http://NAS:Port) abschaltbar – config.env PF_HOST."""
import os

from fastapi.testclient import TestClient

from app import portcfg
from app.config import settings
from app.main import app


def test_write_host_replaces_and_keeps_other_lines(tmp_path):
    p = tmp_path / "config.env"
    p.write_text("# Kopf\nPF_PORT=9000\n# PF_HOST=127.0.0.1   # Hinweis\n", encoding="utf-8")
    portcfg.write_host("0.0.0.0", p)
    text = p.read_text(encoding="utf-8")
    assert "PF_HOST=0.0.0.0\n" in text and "PF_PORT=9000" in text and text.count("PF_HOST") == 1
    q = tmp_path / "neu.env"
    portcfg.write_host("127.0.0.1", q)
    assert "PF_HOST=127.0.0.1" in q.read_text(encoding="utf-8")


def test_lan_access_flag(monkeypatch):
    monkeypatch.setattr(settings, "host", "0.0.0.0")
    assert portcfg.lan_access()
    monkeypatch.setattr(settings, "host", "127.0.0.1")
    assert not portcfg.lan_access()


def test_settings_endpoint(tmp_path, monkeypatch, admin_client=None):
    cfg = tmp_path / "config.env"
    monkeypatch.setattr(settings, "config_file", cfg)
    monkeypatch.setattr(settings, "self_restart", False)
    monkeypatch.setattr(settings, "host", "0.0.0.0")
    monkeypatch.setenv("PF_HOST", "0.0.0.0")
    with TestClient(app) as c:
        assert c.post("/api/v1/auth/login", json={"username": "admin", "password": os.environ["PF_ADMIN_PASSWORD"]}).status_code == 200
        assert c.get("/api/v1/settings").json()["lan_access"] is True
        r = c.post("/api/v1/settings/lan", json={"lan": False}).json()
        assert r["restart"] is True and "PF_HOST=127.0.0.1" in cfg.read_text(encoding="utf-8")
        assert c.post("/api/v1/settings/lan", json={"lan": True}).json()["restart"] is False  # läuft ja noch im LAN-Modus
