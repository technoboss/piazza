# UNIT: password hashing and JWT handling (app/security.py), 
# no HTTP involved.

from datetime import timedelta

import jwt
import pytest

from app.config import settings
from app.security import create_access_token, decode_access_token, hash_password, verify_password


def test_password_is_hashed_and_verifies():
    hashed = hash_password("S3cret-pass")
    assert hashed != "S3cret-pass"  # never stored as plain text
    assert verify_password("S3cret-pass", hashed) is True


def test_wrong_password_does_not_verify():
    assert verify_password("wrong-password", 
                           hash_password("S3cret-pass")) is False


def test_same_password_gives_different_hashes():
    # every hash carries its own random salt
    assert hash_password("S3cret-pass") != hash_password("S3cret-pass")


def test_token_round_trip_keeps_the_user_id():
    token = create_access_token(42)
    assert decode_access_token(token)["sub"] == "42"


def test_expired_token_is_rejected():
    token = create_access_token(1, expires_delta=timedelta(seconds=-5))
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_tampered_token_is_rejected():
    token = create_access_token(1)
    last = "A" if token[-1] != "A" else "B"  # change the last signature character
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token[:-1] + last)


def test_token_signed_with_another_key_is_rejected():
    forged = jwt.encode({"sub": "1", "exp": 9999999999}, 
                         "another-secret-key-0123456789abcdef", 
                         algorithm=settings.algorithm)
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(forged)


def test_token_without_expiry_is_rejected():
    no_exp = jwt.encode({"sub": "1"}, settings.secret_key, algorithm=settings.algorithm)
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(no_exp)
