"""Store review connectors: official API shapes, paging limits, key-free errors. No network."""
import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization

from cfi.services.connectors import store_reviews as sr


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_play_reviews_map_to_records_and_drop_reviewer_name_and_follow_tokens():
    pages = {
        None: {"reviews": [{"reviewId": "r1", "authorName": "Private Name",
                            "comments": [{"userComment": {"text": "Great coffee", "starRating": 5,
                                                          "lastModified": {"seconds": "1765296000"}}}]}],
               "tokenPagination": {"nextPageToken": "next-1"}},
        "next-1": {"reviews": [{"reviewId": "r2", "comments": [{"userComment": {"text": "Slow", "starRating": 2}}]}]},
    }
    seen = []

    def handler(request):
        seen.append(request.url.params.get("token"))
        assert request.headers["Authorization"] == "Bearer play-token"
        assert "/applications/com.example.cafe/reviews" in request.url.path
        return httpx.Response(200, json=pages[request.url.params.get("token")])

    records = sr.fetch_play_reviews("com.example.cafe", "play-token", client=_client(handler))
    assert seen == [None, "next-1"]
    assert records[0]["external_id"] == "play:r1" and records[0]["rating"] == 5
    assert records[0]["text"] == "Great coffee" and "occurred_at" in records[0]
    assert "authorName" not in str(records) and "Private Name" not in str(records)
    assert records[1] == {"external_id": "play:r2", "rating": 2, "text": "Slow"}


def test_play_rejects_bad_package_name_and_missing_token_without_calling():
    with pytest.raises(ValueError, match="invalid_package_name"):
        sr.fetch_play_reviews("not a package", "t", client=_client(lambda r: 1 / 0))
    with pytest.raises(ValueError, match="token_missing"):
        sr.fetch_play_reviews("com.example.cafe", "", client=_client(lambda r: 1 / 0))


def test_play_http_error_is_short_code_and_leaks_no_token():
    def handler(request):
        return httpx.Response(403, text="forbidden for token play-token")

    with pytest.raises(sr.StoreAPIError) as info:
        sr.fetch_play_reviews("com.example.cafe", "play-token", client=_client(handler))
    assert str(info.value) == "provider_http_403" and "play-token" not in str(info.value)


def test_app_store_reviews_follow_next_link_on_host_only_and_map_fields():
    def handler(request):
        if request.url.params.get("cursor") == "c2":
            return httpx.Response(200, json={"data": [{"id": "9", "attributes": {"rating": 4, "body": "Nice"}}]})
        return httpx.Response(200, json={
            "data": [{"id": "8", "attributes": {"rating": 5, "title": "Love it", "body": "Fast service",
                                               "reviewerNickname": "someone",
                                               "createdDate": "2026-12-01T10:00:00Z"}}],
            "links": {"next": "https://api.appstoreconnect.apple.com/v1/apps/123456/customerReviews?cursor=c2"},
        })

    records = sr.fetch_app_store_reviews("123456", "asc-token", client=_client(handler))
    assert records[0] == {"external_id": "appstore:8", "rating": 5, "text": "Love it Fast service",
                          "occurred_at": "2026-12-01T10:00:00Z"}
    assert records[1]["external_id"] == "appstore:9" and "someone" not in str(records)


def test_app_store_refuses_next_link_on_another_host():
    def handler(request):
        return httpx.Response(200, json={"data": [{"id": "1", "attributes": {"rating": 3}}],
                                         "links": {"next": "https://evil.example.com/steal"}})

    with pytest.raises(sr.StoreAPIError, match="unexpected_paging_host"):
        sr.fetch_app_store_reviews("123456", "asc-token", client=_client(handler))


def test_app_store_jwt_is_es256_with_key_id_and_short_expiry():
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    token = sr.app_store_jwt("KEYID123", "issuer-uuid", pem)
    header = jwt.get_unverified_header(token)
    assert header["alg"] == "ES256" and header["kid"] == "KEYID123"
    claims = jwt.decode(token, key.public_key(), algorithms=["ES256"], audience="appstoreconnect-v1")
    assert claims["iss"] == "issuer-uuid" and claims["exp"] - claims["iat"] == 600
