import hashlib
import hmac
import secrets


def password_hash(password: str) -> str:
    salt = secrets.token_hex(16)
    return salt + ':' + hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()


def password_matches(password: str, encoded: str) -> bool:
    salt, expected = encoded.split(':')
    actual = hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
    return hmac.compare_digest(expected, actual)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
