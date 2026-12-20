"""Password hashing shared by the API and the dashboard (PBKDF2-SHA256, no Streamlit imports)."""
import base64
import hashlib
import hmac
import os

DUMMY_HASH = "pbkdf2_sha256$310000$ZHVtbXlzYWx0$ZHVtbXloYXNo"


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def hash_password(password: str, iterations: int = 310_000) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, iterations)
    return f"pbkdf2_sha256${iterations}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, iters, salt_b64, hash_b64 = stored.split("$")
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        expected = base64.b64decode(hash_b64)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, int(iters))
        return hmac.compare_digest(dk, expected)
    except Exception:
        return False
