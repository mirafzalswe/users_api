"""Tests for user endpoints and role-based access control."""
from app.modules.users.models import UserRole
from tests.conftest import API, TEST_PASSWORD, access_token, auth, make_user


#  /me 


async def test_me_returns_current_user(client, db_session):
    await make_user(db_session, "me@example.com")
    token = await access_token(client, "me@example.com")
    resp = await client.get(f"{API}/me", headers=auth(token))
    assert resp.status_code == 200
    assert resp.json()["email"] == "me@example.com"


async def test_me_without_token(client):
    resp = await client.get(f"{API}/me")
    assert resp.status_code == 403


async def test_me_with_malformed_token(client):
    resp = await client.get(f"{API}/me", headers=auth("not.a.jwt"))
    assert resp.status_code == 401


async def test_me_rejects_refresh_token(client, db_session):
    await make_user(db_session, "me@example.com")
    from tests.conftest import login

    refresh = (await login(client, "me@example.com"))["refresh_token"]
    resp = await client.get(f"{API}/me", headers=auth(refresh))
    assert resp.status_code == 401


#  list /users 


async def test_list_users_forbidden_for_regular_user(client, db_session):
    await make_user(db_session, "plain@example.com")
    token = await access_token(client, "plain@example.com")
    resp = await client.get(f"{API}/users", headers=auth(token))
    assert resp.status_code == 403


async def test_list_users_requires_auth(client):
    resp = await client.get(f"{API}/users")
    assert resp.status_code == 403


async def test_list_users_allowed_for_admin(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    await make_user(db_session, "u1@example.com")
    token = await access_token(client, "admin@example.com")
    resp = await client.get(f"{API}/users", headers=auth(token))
    assert resp.status_code == 200
    assert len(resp.json()) == 2


async def test_list_users_pagination(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    for i in range(5):
        await make_user(db_session, f"u{i}@example.com")
    token = await access_token(client, "admin@example.com")
    resp = await client.get(f"{API}/users?skip=2&limit=2", headers=auth(token))
    assert resp.status_code == 200
    assert len(resp.json()) == 2


async def test_list_users_invalid_limit(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    token = await access_token(client, "admin@example.com")
    assert (await client.get(f"{API}/users?limit=0", headers=auth(token))).status_code == 422
    assert (await client.get(f"{API}/users?limit=999", headers=auth(token))).status_code == 422


#  get /users/{id} 


async def test_get_user_by_id_admin(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    target = await make_user(db_session, "target@example.com")
    token = await access_token(client, "admin@example.com")
    resp = await client.get(f"{API}/users/{target.id}", headers=auth(token))
    assert resp.status_code == 200
    assert resp.json()["email"] == "target@example.com"


async def test_get_user_by_id_not_found(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    token = await access_token(client, "admin@example.com")
    resp = await client.get(f"{API}/users/99999", headers=auth(token))
    assert resp.status_code == 404


async def test_get_user_by_id_forbidden_for_user(client, db_session):
    await make_user(db_session, "plain@example.com")
    target = await make_user(db_session, "target@example.com")
    token = await access_token(client, "plain@example.com")
    resp = await client.get(f"{API}/users/{target.id}", headers=auth(token))
    assert resp.status_code == 403


#  patch /users/{id} 


async def test_user_can_patch_own_profile(client, db_session):
    user = await make_user(db_session, "self@example.com")
    token = await access_token(client, "self@example.com")
    resp = await client.patch(
        f"{API}/users/{user.id}", headers=auth(token), json={"first_name": "Updated"}
    )
    assert resp.status_code == 200
    assert resp.json()["first_name"] == "Updated"


async def test_user_cannot_patch_others(client, db_session):
    await make_user(db_session, "self@example.com")
    other = await make_user(db_session, "other@example.com")
    token = await access_token(client, "self@example.com")
    resp = await client.patch(
        f"{API}/users/{other.id}", headers=auth(token), json={"first_name": "Hack"}
    )
    assert resp.status_code == 403


async def test_user_cannot_escalate_role(client, db_session):
    user = await make_user(db_session, "self@example.com")
    token = await access_token(client, "self@example.com")
    resp = await client.patch(
        f"{API}/users/{user.id}", headers=auth(token), json={"role": "admin"}
    )
    assert resp.status_code == 200
    assert resp.json()["role"] == "user"  # silently ignored for non-admins


async def test_user_cannot_self_verify(client, db_session):
    user = await make_user(db_session, "self@example.com", is_verified=False)
    token = await access_token(client, "self@example.com")
    resp = await client.patch(
        f"{API}/users/{user.id}", headers=auth(token), json={"is_verified": True}
    )
    assert resp.status_code == 200
    assert resp.json()["is_verified"] is False  # ignored for non-admins


async def test_user_can_change_own_password(client, db_session):
    user = await make_user(db_session, "self@example.com")
    token = await access_token(client, "self@example.com")
    patch = await client.patch(
        f"{API}/users/{user.id}", headers=auth(token), json={"password": "new-password-123"}
    )
    assert patch.status_code == 200
    # Old password no longer works, new one does.
    old = await client.post(
        f"{API}/auth/login", json={"email": "self@example.com", "password": TEST_PASSWORD}
    )
    assert old.status_code == 401
    new = await client.post(
        f"{API}/auth/login", json={"email": "self@example.com", "password": "new-password-123"}
    )
    assert new.status_code == 200


async def test_patch_short_password_rejected(client, db_session):
    user = await make_user(db_session, "self@example.com")
    token = await access_token(client, "self@example.com")
    resp = await client.patch(
        f"{API}/users/{user.id}", headers=auth(token), json={"password": "short"}
    )
    assert resp.status_code == 422


async def test_admin_can_patch_anyone_and_change_role(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    target = await make_user(db_session, "target@example.com")
    token = await access_token(client, "admin@example.com")
    resp = await client.patch(
        f"{API}/users/{target.id}",
        headers=auth(token),
        json={"role": "admin", "is_verified": True, "first_name": "Promoted"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["role"] == "admin"
    assert body["is_verified"] is True
    assert body["first_name"] == "Promoted"


async def test_admin_patch_nonexistent(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    token = await access_token(client, "admin@example.com")
    resp = await client.patch(
        f"{API}/users/99999", headers=auth(token), json={"first_name": "X"}
    )
    assert resp.status_code == 404


#  delete /users/{id} 


async def test_user_cannot_delete(client, db_session):
    await make_user(db_session, "plain@example.com")
    target = await make_user(db_session, "victim@example.com")
    token = await access_token(client, "plain@example.com")
    resp = await client.delete(f"{API}/users/{target.id}", headers=auth(token))
    assert resp.status_code == 403


async def test_delete_requires_auth(client, db_session):
    target = await make_user(db_session, "victim@example.com")
    resp = await client.delete(f"{API}/users/{target.id}")
    assert resp.status_code == 403


async def test_admin_can_delete(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    target = await make_user(db_session, "victim@example.com")
    token = await access_token(client, "admin@example.com")
    resp = await client.delete(f"{API}/users/{target.id}", headers=auth(token))
    assert resp.status_code == 204
    gone = await client.get(f"{API}/users/{target.id}", headers=auth(token))
    assert gone.status_code == 404


async def test_admin_delete_nonexistent(client, db_session):
    await make_user(db_session, "admin@example.com", role=UserRole.ADMIN)
    token = await access_token(client, "admin@example.com")
    resp = await client.delete(f"{API}/users/99999", headers=auth(token))
    assert resp.status_code == 404
