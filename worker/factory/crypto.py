import base64, json, os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def _key(b64: str) -> bytes:
    k = base64.b64decode(b64)
    if len(k) != 32: raise ValueError("TOKEN_ENCRYPTION_KEY must be base64 of 32 bytes")
    return k

def encrypt_json(obj: dict, b64key: str) -> str:
    n = os.urandom(12); ct = AESGCM(_key(b64key)).encrypt(n, json.dumps(obj).encode(), None)
    return base64.b64encode(n + ct).decode()

def decrypt_json(blob: str, b64key: str) -> dict:
    raw = base64.b64decode(blob); return json.loads(AESGCM(_key(b64key)).decrypt(raw[:12], raw[12:], None))
