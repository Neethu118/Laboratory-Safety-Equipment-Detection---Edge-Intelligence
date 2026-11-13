"""Passwords, sign-in tokens and login throttling."""
import hashlib
import hmac
import os
import time

import jwt

from server import settings

_N, _R, _P = 2 ** 14, 8, 1
_failures = {}        # (client, username) -> [count, locked_until]


def hash_password(password):
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(password, stored):
    try:
        _, salt, h = stored.split("$")
        got = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=_N, r=_R, p=_P, dklen=32)
        return hmac.compare_digest(got.hex(), h)
    except (ValueError, TypeError):
        return False


_DUMMY = hash_password("dummy-password-for-timing")


def check_login(user_row, password):
    """Always does one hash comparison, so a wrong username takes as long as a wrong password."""
    return verify_password(password, user_row["password_hash"] if user_row else _DUMMY) and user_row is not None


def make_token(username):
    now = int(time.time())
    return jwt.encode({"sub": username, "iat": now, "exp": now + settings.TOKEN_HOURS * 3600},
                      settings.SECRET_KEY, algorithm="HS256")


def read_token(token):
    """Returns the username, or None for a bad or expired token."""
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=["HS256"])["sub"]
    except jwt.PyJWTError:
        return None


def locked_for(client, username):
    count, until = _failures.get((client, username.lower()), (0, 0))
    return max(0, int(until - time.time())) if count >= settings.LOGIN_MAX_FAILURES else 0


def record_failure(client, username):
    key = (client, username.lower())
    count, until = _failures.get(key, (0, 0))
    if until and time.time() > until:      # an old lock has expired: start counting again
        count = 0
    count += 1
    _failures[key] = (count, time.time() + settings.LOGIN_LOCK_SECONDS)
    return count


def record_success(client, username):
    _failures.pop((client, username.lower()), None)
