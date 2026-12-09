# Checks the API against the contract table in the brief: every endpoint
# exists with the right method and success code, request and response fields are
# documented in /docs, and the example bodies from the brief work as written.

from datetime import datetime, timedelta, timezone

import pytest

# (method, path, success code) exactly as in the contract table.
CONTRACT = [
    ("post", "/auth/register", "201"),
    ("post", "/auth/login", "200"),
    ("post", "/posts", "201"),
    ("get", "/posts", "200"),
    ("get", "/posts/{post_id}", "200"),
    ("put", "/posts/{post_id}/reaction", "200"),
    ("post", "/posts/{post_id}/comments", "201"),
    ("get", "/topics/{topic}/most-active", "200"),
    ("get", "/health", "200"),
]


@pytest.fixture
def spec(client):
    return client.get("/openapi.json").json()


def future():
    return (datetime.now(timezone.utc) + timedelta(days=30)).isoformat()


# ============================ the interface in /docs ============================

@pytest.mark.parametrize("method,path,code", CONTRACT)
def test_endpoint_exists_with_success_code(spec, method, path, code):
    assert code in spec["paths"][path][method]["responses"]


@pytest.mark.parametrize("method,path,code", CONTRACT)
def test_endpoint_has_a_summary(spec, method, path, code):
    assert spec["paths"][path][method].get("summary")


@pytest.mark.parametrize("schema", [
    "UserCreate", "LoginRequest", "PostCreate", "ReactionIn", "CommentCreate",  # requests
    "UserOut", "Token", "PostOut", "CommentOut", "TopicOut",  # responses
])
def test_schema_has_an_example(spec, schema):
    assert spec["components"]["schemas"][schema].get("examples")


@pytest.mark.parametrize("schema", ["UserCreate", "LoginRequest", "PostCreate", "ReactionIn", "CommentCreate"])
def test_every_request_field_is_described(spec, schema):
    for name, field in spec["components"]["schemas"][schema]["properties"].items():
        assert field.get("description"), f"{schema}.{name} has no description"


def test_reaction_documents_every_error_code(spec):
    codes = spec["paths"]["/posts/{post_id}/reaction"]["put"]["responses"]
    assert {"200", "401", "403", "404", "409", "422"} <= set(codes)


def test_comment_documents_the_error_codes(spec):
    codes = spec["paths"]["/posts/{post_id}/comments"]["post"]["responses"]
    assert {"201", "401", "404", "409", "422"} <= set(codes)


def test_register_and_login_document_their_errors(spec):
    assert "409" in spec["paths"]["/auth/register"]["post"]["responses"]
    assert "401" in spec["paths"]["/auth/login"]["post"]["responses"]


def test_login_and_register_take_json_not_a_form(spec):
    for path in ("/auth/register", "/auth/login"):
        content = spec["paths"][path]["post"]["requestBody"]["content"]
        assert list(content) == ["application/json"]


def test_docs_offer_a_bearer_token_box(spec):
    scheme = spec["components"]["securitySchemes"]["HTTPBearer"]
    assert scheme["type"] == "http" and scheme["scheme"] == "bearer"


# ============================ the brief's example bodies ============================

def test_register_and_login_with_the_brief_example(client):
    body = {"email": "olga@example.com", "password": "example-test-password"}
    assert client.post("/auth/register", json=body).status_code == 201
    login = client.post("/auth/login", json=body)
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer" and login.json()["access_token"]


def test_post_creation_with_the_brief_example(client, auth_headers):
    body = {
        "title": "Cloud computing discussion",
        "body": "What are the advantages of containers?",
        "topics": ["Tech"],
        "expires_at": future(),  
    }
    response = client.post("/posts", json=body, headers=auth_headers)
    assert response.status_code == 201
    assert response.json()["status"] == "Live"


def test_reaction_and_comment_with_the_brief_examples(client, auth_headers, other_auth_headers):
    post = {"title": "T", "body": "B", "topics": ["Tech"], "expires_at": future()}
    pid = client.post("/posts", json=post, headers=auth_headers).json()["post_id"]
    like = client.put(f"/posts/{pid}/reaction", json={"value": "like"}, headers=other_auth_headers)
    assert like.status_code == 200 and like.json()["likes"] == 1
    dislike = client.put(f"/posts/{pid}/reaction", json={"value": "dislike"}, headers=other_auth_headers)
    assert dislike.status_code == 200 and dislike.json()["dislikes"] == 1
    comment = client.post(f"/posts/{pid}/comments", json={"body": "A comment"}, headers=other_auth_headers)
    assert comment.status_code == 201


# ============================ the error-code table ============================

def test_interaction_checks_run_in_the_order_the_brief_gives(client, db_session, auth_headers):
    # An author reacting to their OWN EXPIRED post gets 409 (expired).
    from app.models import Post
    from app.utils import utcnow

    post = {"title": "T", "body": "B", "topics": ["Tech"], "expires_at": future()}
    pid = client.post("/posts", json=post, headers=auth_headers).json()["post_id"]
    row = db_session.get(Post, pid)
    row.created_at = utcnow() - timedelta(days=2)
    row.expires_at = utcnow() - timedelta(days=1)
    db_session.commit()
    r = client.put(f"/posts/{pid}/reaction", json={"value": "like"}, headers=auth_headers)
    assert r.status_code == 409


def test_unknown_post_beats_the_self_reaction_rule(client, auth_headers):
    assert client.put("/posts/999/reaction", json={"value": "like"}, headers=auth_headers).status_code == 404


def test_invalid_status_filter_is_422(client, auth_headers):
    assert client.get("/posts?status=live", headers=auth_headers).status_code == 422


def test_no_matching_posts_is_200_with_empty_list(client, auth_headers):
    response = client.get("/posts?topic=Tech&status=Live", headers=auth_headers)
    assert response.status_code == 200 and response.json() == []