import json

import pytest

from app.db import connect
from .test_mail_api import env, ACC, mail

URL = "/api/v1/mcp-access"


def grant(c, aid, read=True, trash=False):
    r = c.post(URL, json=[dict(account_id=aid, read=read, trash=trash)])
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def rpc(c, h, method="tools/list", **params):
    return c.post("/mcp", headers=h, json=dict(jsonrpc="2.0", id=1, method=method, params=params))


def call(c, h, name, **args):
    return rpc(c, h, "tools/call", name=name, arguments=args).json()


def setup_mail(env):
    c = env["anna"]
    env["server"].add("INBOX", mail(subject="Test", text="Privater Inhalt"))
    aid = c.post("/api/v1/accounts", json=ACC).json()["id"]
    with connect() as db:
        mid = db.execute("SELECT id FROM messages WHERE account_id=?", (aid,)).fetchone()[0]
    return c, aid, mid


def test_read_and_revoke(env):
    c, aid, mid = setup_mail(env)
    assert not c.get(URL).json()[0]["can_read"]
    assert rpc(c, {}).status_code == 401
    assert env["ben"].post(URL, json=[dict(account_id=aid, read=True, trash=True)]).status_code == 400
    h = grant(c, aid)
    assert rpc(c, h, "initialize").json()["result"]["capabilities"] == {"tools": {}}
    assert [t["name"] for t in rpc(c, h).json()["result"]["tools"]] == ["mail_search", "mail_read"]
    assert "error" in call(c, h, "mail_trash", message_id=mid)
    assert "Privater Inhalt" in str(call(c, h, "mail_read", message_id=mid))
    with connect() as db:
        assert not db.execute("SELECT seen FROM messages WHERE id=?", (mid,)).fetchone()[0]
    assert c.post(URL, json=[]).status_code == 200
    assert rpc(c, h).status_code == 401


def test_trash_only(env):
    c, aid, mid = setup_mail(env)
    old = grant(c, aid)
    h = grant(c, aid, False, True)
    assert rpc(c, old).status_code == 401
    assert "error" in call(c, h, "mail_read", message_id=mid)
    results = call(c, h, "mail_search", query="Test")["result"]["content"][0]["text"]
    assert "Privater Inhalt" not in results and json.loads(results)[0]["message_id"] == mid
    assert not call(c, h, "mail_trash", message_id=mid)["result"]["isError"]
    assert len(env["server"].folders["Trash"]["msgs"]) == 1
    with connect() as db:
        tid = db.execute("SELECT id FROM messages WHERE account_id=?", (aid,)).fetchone()[0]
    assert call(c, h, "mail_trash", message_id=tid)["result"]["isError"]
    assert len(env["server"].folders["Trash"]["msgs"]) == 1


@pytest.mark.parametrize("reason", ["missing", "uid", "move", "other"])
def test_fail_closed(env, reason):
    c, aid, mid = setup_mail(env)
    h = grant(c, aid, True, True)
    server = env["server"]
    if reason == "missing":
        with connect() as db:
            db.execute("DELETE FROM folders WHERE role='trash'")
    elif reason == "uid":
        server.folders["INBOX"]["uidvalidity"] += 1
    elif reason == "move":
        server.capabilities.remove("MOVE")
    else:
        c = env["ben"]
        h = grant(c, c.post("/api/v1/accounts", json=ACC).json()["id"], True, True)
        assert call(c, h, "mail_read", message_id=mid)["result"]["isError"]
    assert call(c, h, "mail_trash", message_id=mid)["result"]["isError"]
    assert len(server.folders["INBOX"]["msgs"]) == 1


def test_mixed_grants_and_disable(env):
    c, aid, mid = setup_mail(env)
    second = c.post("/api/v1/accounts", json={**ACC, "email": "second@example.org"}).json()["id"]
    grants = [dict(account_id=aid, read=True, trash=False), dict(account_id=second, read=False, trash=True)]
    h = {"Authorization": "Bearer " + c.post(URL, json=grants).json()["token"]}
    assert call(c, h, "mail_trash", message_id=mid)["result"]["isError"]
    with connect() as db:
        other = db.execute("SELECT id FROM messages WHERE account_id=?", (second,)).fetchone()[0]
        assert call(c, h, "mail_read", message_id=other)["result"]["isError"]
        db.execute("UPDATE users SET active=0 WHERE username='anna'")
        db.execute("UPDATE users SET active=1 WHERE username='anna'")
    assert rpc(c, h).status_code == 401
