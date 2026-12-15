"""Offline check of the JWT step with a throwaway key (no GitHub call)."""
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from harness.github_app import make_jwt


def test_jwt_is_signed_and_short_lived():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    token = make_jwt("6237444", pem, now=1_000_000)
    claims = jwt.decode(token, key.public_key(), algorithms=["RS256"], options={"verify_exp": False})
    assert claims["iss"] == "6237444"
    assert claims["exp"] - claims["iat"] <= 600  # GitHub's maximum is 10 minutes
