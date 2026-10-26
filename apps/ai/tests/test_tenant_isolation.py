import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

from tests.conftest import TENANT_A, TENANT_B

# Markers that exist only in tenant B's fixtures (domain-fixtures.sql)
TENANT_B_RESTAURANT_ID = "00000000-0000-0000-0000-00000000000e"
TENANT_B_PRODUCT_ID = "00000000-0000-0000-0000-0000000000b1"


def auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64url_json(obj: dict) -> str:
    return b64url(json.dumps(obj, separators=(",", ":")).encode())

def decode_payload(token: str) -> dict:
    payload_b64 = token.split(".")[1]
    return json.loads(base64.urlsafe_b64decode(payload_b64 + "=" * (-len(payload_b64) % 4)))


# --- 1-3: isolation -----------------------------------------------------------

def test_tenant_a_sees_only_own_rows(client, make_token):
    response = client.get("/stock", headers=auth(make_token(TENANT_A)))
    assert response.status_code == 200, "Expected status code 200"
    assert len(response.json()) > 0, "Expected at least one row"
    assert all(row["tenant_id"] == str(TENANT_A) for row in response.json()), "Expected all rows to have tenant_id == str(TENANT_A)"


def test_tenant_b_sees_only_own_rows(client, make_token):
    response = client.get("/stock", headers=auth(make_token(TENANT_B)))
    assert response.status_code == 200, "Expected status code 200"
    assert len(response.json()) > 0, "Expected at least one row"
    assert all(row["tenant_id"] == str(TENANT_B) for row in response.json()), "Expected all rows to have tenant_id == str(TENANT_B)"


def test_tenant_a_response_contains_no_tenant_b_markers(client, make_token):
    response = client.get("/stock", headers=auth(make_token(TENANT_A)))
    assert response.status_code == 200
    assert len(response.json()) > 0
    assert TENANT_B_RESTAURANT_ID not in response.text
    assert TENANT_B_PRODUCT_ID not in response.text

# --- 4: rejected tokens -------------------------------------------------------

def test_missing_token_is_rejected(client):
    response = client.get("/stock")
    assert response.status_code == 401, "Expected status code 401"
    


def test_tampered_payload_is_rejected(client, make_token):
    original = make_token(TENANT_A)
    header_b64, _payload_b64, signature_b64 = original.split(".")

    payload = decode_payload(original)
    payload["tenant_id"] = str(TENANT_B)

    token = f"{header_b64}.{b64url_json(payload)}.{signature_b64}"
    response = client.get("/stock", headers=auth(token))
    assert response.status_code == 401


def test_expired_token_is_rejected(client, make_token):
    past = datetime.now(timezone.utc) - timedelta(minutes=10)
    token = make_token(TENANT_A, iat=past, exp=past + timedelta(minutes=1))
    response = client.get("/stock", headers=auth(token))
    assert response.status_code == 401, "Expected status code 401"



def test_alg_none_is_rejected(client, make_token):
    payload_b64 = make_token(TENANT_A).split(".")[1]
    header_b64 = b64url_json({"alg": "none", "typ": "JWT"})
    token = f"{header_b64}.{payload_b64}."
    response = client.get("/stock", headers=auth(token))
    assert response.status_code == 401


def test_hs256_signed_with_public_key_is_rejected(client, make_token, rsa_keys):
    _header_b64, payload_b64, _signature_b64 = make_token(TENANT_A).split(".")
    header = {"alg": "HS256", "typ": "JWT"}
    header_b64 = b64url_json(header)
    signature = hmac.new(rsa_keys["public"].encode(), f"{header_b64}.{payload_b64}".encode(), hashlib.sha256).digest()
    signature_b64 = b64url(signature)
    token = f"{header_b64}.{payload_b64}.{signature_b64}"
    response = client.get("/stock", headers=auth(token))
    assert response.status_code == 401, "Expected status code 401"


def test_token_signed_with_foreign_key_is_rejected(client, make_token):
    payload = decode_payload(make_token(TENANT_A))
    foreign_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    token = jwt.encode(payload, foreign_key, algorithm="RS256")
    response = client.get("/stock", headers=auth(token))
    assert response.status_code == 401
    
    
