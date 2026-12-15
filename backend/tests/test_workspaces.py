from tests.conftest import SAMPLE_DIR, create_workspace, make_user, upload_dataset


def test_workspace_crud(client, user):
    ws = create_workspace(client, user, "Finance Team")
    r = client.get("/api/v1/workspaces", headers=user["headers"])
    assert any(w["id"] == ws and w["my_role"] == "workspace_admin" for w in r.json())
    r = client.patch(f"/api/v1/workspaces/{ws}", headers=user["headers"], json={"name": "Finance & Ops"})
    assert r.json()["name"] == "Finance & Ops"
    r = client.get(f"/api/v1/workspaces/{ws}/activity", headers=user["headers"])
    assert {a["action"] for a in r.json()["items"]} >= {"workspace.created", "workspace.updated"}
    assert client.delete(f"/api/v1/workspaces/{ws}", headers=user["headers"]).status_code == 204
    assert client.get(f"/api/v1/workspaces/{ws}", headers=user["headers"]).status_code == 404


def test_tenant_isolation(client, user, other_user):
    ws = create_workspace(client, user)
    ds = upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv")
    h = other_user["headers"]
    # Non-members cannot see the workspace or anything inside it (404, no existence leak)
    assert client.get(f"/api/v1/workspaces/{ws}", headers=h).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws}/datasets", headers=h).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws}/datasets/{ds['id']}/preview", headers=h).status_code == 404
    assert client.delete(f"/api/v1/workspaces/{ws}", headers=h).status_code == 404
    assert all(w["id"] != ws for w in client.get("/api/v1/workspaces", headers=h).json())
    # A dataset id from workspace A cannot be read through workspace B the attacker owns
    ws_b = create_workspace(client, other_user, "Mallory Inc")
    assert client.get(f"/api/v1/workspaces/{ws_b}/datasets/{ds['id']}", headers=h).status_code == 404
    assert client.get(f"/api/v1/workspaces/{ws_b}/datasets/{ds['id']}/preview", headers=h).status_code == 404


def test_member_roles_enforced(client, user):
    ws = create_workspace(client, user)
    viewer = make_user(client, "viewer")
    analyst = make_user(client, "analyst")
    r = client.post(f"/api/v1/workspaces/{ws}/members", headers=user["headers"], json={"email": viewer["email"], "role": "viewer"})
    assert r.status_code == 201
    r = client.post(f"/api/v1/workspaces/{ws}/members", headers=user["headers"], json={"email": analyst["email"], "role": "analyst"})
    analyst_member_id = r.json()["id"]
    # viewer can read but not upload or manage members
    assert client.get(f"/api/v1/workspaces/{ws}", headers=viewer["headers"]).json()["my_role"] == "viewer"
    r = client.post(f"/api/v1/workspaces/{ws}/uploads", headers=viewer["headers"], files={"file": ("a.csv", b"a,b\n1,2\n")})
    assert r.status_code == 403
    r = client.post(f"/api/v1/workspaces/{ws}/members", headers=viewer["headers"], json={"email": analyst["email"], "role": "viewer"})
    assert r.status_code == 403
    # analyst can upload but not rename workspace
    r = client.post(f"/api/v1/workspaces/{ws}/uploads", headers=analyst["headers"], files={"file": ("a.csv", b"a,b\n1,2\n")})
    assert r.status_code == 200
    assert client.patch(f"/api/v1/workspaces/{ws}", headers=analyst["headers"], json={"name": "x" * 5}).status_code == 403
    # admin promotes analyst, then cannot remove the last admin (themselves) after demotion attempts
    r = client.patch(f"/api/v1/workspaces/{ws}/members/{analyst_member_id}", headers=user["headers"], json={"role": "workspace_admin"})
    assert r.json()["role"] == "workspace_admin"
    members = client.get(f"/api/v1/workspaces/{ws}/members", headers=user["headers"]).json()
    assert len(members) == 3


def test_last_admin_cannot_be_removed(client, user):
    ws = create_workspace(client, user)
    me = client.get(f"/api/v1/workspaces/{ws}/members", headers=user["headers"]).json()[0]
    assert client.delete(f"/api/v1/workspaces/{ws}/members/{me['id']}", headers=user["headers"]).status_code == 400
    r = client.patch(f"/api/v1/workspaces/{ws}/members/{me['id']}", headers=user["headers"], json={"role": "viewer"})
    assert r.status_code == 400
