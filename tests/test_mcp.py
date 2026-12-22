import json

import pytest

from app.db import connect
from .test_mail_api import env, ACC, mail

URL = "/api/v1/mcp-access"


def grant(c, aid, read=True, trash=False, **rights):
    r = c.post(URL, json=[dict(account_id=aid, read=read, trash=trash, **rights)])
    assert r.status_code == 200, r.text
    return {"Authorization": "Bearer " + r.json()["token"]}


def rpc(c, h, method="tools/list", **params):
    return c.post("/mcp", headers=h, json=dict(jsonrpc="2.0", id=1, method=method, params=params))


def call(c, h, tool_name, **args):
    return rpc(c, h, "tools/call", name=tool_name, arguments=args).json()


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


def ok(c, h, tool, **args):
    data = call(c, h, tool, **args)["result"]
    assert not data["isError"], data
    return json.loads(data["content"][0]["text"])


def test_create_and_move(env):
    c, aid, mid = setup_mail(env)
    h = grant(c, aid, read=False, create=True)
    assert "error" in call(c, h, "mail_move", message_id=mid, folder_id=3)
    new = ok(c, h, "mail_create_folder", account_id=aid, name="Kunden & Büro")
    sub = ok(c, h, "mail_create_folder", account_id=aid, parent_id=new["folder_id"], name="Müller")
    assert sub["created"] == "Kunden & Büro/Müller"
    h = grant(c, aid, read=False, move=True)
    assert "error" in call(c, h, "mail_create_folder", account_id=aid, name="Test")
    assert "error" in call(c, h, "mail_read", message_id=mid)
    info = ok(c, h, "mail_folders", account_id=aid)[0]
    assert info["can_move"] and not info["can_create"]
    assert sub["folder_id"] in [f["folder_id"] for f in info["folders"]]
    result = ok(c, h, "mail_move", message_id=mid, folder_id=sub["folder_id"])
    assert result["moved"] == [mid]
    assert not env["server"].folders["INBOX"]["msgs"]
    assert len(ok(c, h, "mail_search", folder_id=sub["folder_id"])) == 1


def test_reject_unsafe_destinations(env):
    c, aid, mid = setup_mail(env)
    h = grant(c, aid, move=True, create=True, trash=True)
    roles = {f["role"]: f["folder_id"] for f in ok(c, h, "mail_folders")[0]["folders"]}
    for role in ["trash", "inbox"]:
        assert call(c, h, "mail_move", message_id=mid, folder_id=roles[role])["result"]["isError"]
    for bad in ["Trash", "Spam", "INBOX", "X/Y", "..", "Bad\r\nX", " ", "Kunden*", "x"*101]:
        assert call(c, h, "mail_create_folder", account_id=aid, name=bad)["result"]["isError"]
    assert call(c, h, "mail_create_folder", account_id=aid, name="Bad",
                parent_id=roles["trash"])["result"]["isError"]
    assert len(env["server"].folders["INBOX"]["msgs"]) == 1


def test_bulk_and_pagination(env):
    for i in range(32):
        env["server"].add("INBOX", mail(subject="Test " + str(i)))
    c, aid, _ = setup_mail(env)
    h = grant(c, aid, read=False, move=True, create=True)
    first = ok(c, h, "mail_search", query="Test", account_id=aid)
    assert len(first) == 30
    dest = ok(c, h, "mail_create_folder", account_id=aid, name="Kunden")["folder_id"]
    ids = [row["message_id"] for row in first]
    for invalid in [[], [True], ids[:1]*2, ids + [900000], list(range(1, 52))]:
        assert call(c, h, "mail_move_bulk", message_ids=invalid, folder_id=dest)["result"]["isError"]
    assert len(env["server"].folders["INBOX"]["msgs"]) == 33
    assert ok(c, h, "mail_move_bulk", message_ids=ids, folder_id=dest)["moved"] == ids
    last = ok(c, h, "mail_search", query="Test", account_id=aid, cursor=first[-1]["next_cursor"])
    assert len(last) == 3 and not set(ids).intersection(r["message_id"] for r in last)
    assert len(env["server"].folders["Kunden"]["msgs"]) == 30


def test_no_cross_account_move(env):
    c, aid, mid = setup_mail(env)
    other = c.post("/api/v1/accounts", json={**ACC, "email": "second@example.org"}).json()["id"]
    grants = [dict(account_id=a, read=True, trash=False, move=a == aid, create=True) for a in (aid, other)]
    h = {"Authorization": "Bearer " + c.post(URL, json=grants).json()["token"]}
    fid = ok(c, h, "mail_create_folder", account_id=other, name="Ziel")["folder_id"]
    assert call(c, h, "mail_move", message_id=mid, folder_id=fid)["result"]["isError"]
    assert call(c, h, "mail_create_folder", account_id=aid, parent_id=fid, name="Test")["result"]["isError"]
    second = ok(c, h, "mail_search", account_id=other)[0]["message_id"]
    dest = ok(c, h, "mail_create_folder", account_id=aid, name="Ablage")["folder_id"]
    assert call(c, h, "mail_move_bulk", message_ids=[mid, second], folder_id=dest)["result"]["isError"]
    assert call(c, h, "mail_move", message_id=second, folder_id=fid)["result"]["isError"]
    env["server"].capabilities.remove("MOVE")
    assert call(c, h, "mail_move", message_id=mid, folder_id=dest)["result"]["isError"]
    assert len(env["server"].folders["INBOX"]["msgs"]) == 1
