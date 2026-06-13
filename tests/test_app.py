"""Smoke tests for app wiring: health, OpenAPI schema and routes."""
from tests.conftest import API


async def test_health(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_openapi_available(client):
    resp = await client.get("/openapi.json")
    assert resp.status_code == 200
    spec = resp.json()
    assert spec["info"]["title"] == "Users API"
    # Bearer security scheme is exposed for Swagger "Authorize".
    assert "HTTPBearer" in spec["components"]["securitySchemes"]


async def test_swagger_docs_served(client):
    assert (await client.get("/docs")).status_code == 200
    assert (await client.get("/redoc")).status_code == 200


async def test_all_expected_routes_present(client):
    spec = (await client.get("/openapi.json")).json()
    paths = set(spec["paths"].keys())
    for expected in [
        f"{API}/auth/signup",
        f"{API}/auth/login",
        f"{API}/auth/refresh",
        f"{API}/auth/verify",
        f"{API}/me",
        f"{API}/users",
        f"{API}/users/{{user_id}}",
    ]:
        assert expected in paths


async def test_endpoints_have_summaries(client):
    spec = (await client.get("/openapi.json")).json()
    for _, methods in spec["paths"].items():
        for _, op in methods.items():
            assert op.get("summary"), f"missing summary: {op.get('operationId')}"
