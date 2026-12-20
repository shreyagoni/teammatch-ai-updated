"""Registration and login. Passwords are never stored: only a salted scrypt hash is.

Uses only the Python standard library (hashlib, hmac), so there is nothing to install.
"""
import hashlib
import hmac
import os
import re

import db

# Organizers must know this code to register. Change it (set the env var) before real use.
ORGANIZER_CODE = os.environ.get("TEAMMATCH_ORGANIZER_CODE", "shreya26")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AuthError(ValueError):
    """A problem with the registration or login input, safe to show to the user."""


def hash_password(password):
    salt = os.urandom(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${digest.hex()}"


def verify_password(password, stored):
    try:
        scheme, salt_hex, digest_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex),
                                n=2 ** 14, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest.hex(), digest_hex)  # constant-time comparison
    except ValueError:
        return False


def register(username, name, password, role, organizer_code="", email=""):
    """Create an account and return the user dict. Raises AuthError on bad input."""
    username, name = username.strip().lower(), name.strip()
    if not re.fullmatch(r"[a-z0-9_]{3,30}", username):
        raise AuthError("Username must be 3-30 characters: letters, digits or underscore.")
    if len(name) < 2:
        raise AuthError("Please enter your name.")
    email = email.strip().lower()
    if email and not EMAIL_RE.fullmatch(email):
        raise AuthError("Please enter a valid email address.")
    if len(password) < 8:
        raise AuthError("Password must be at least 8 characters.")
    if role not in ("student", "organizer"):
        raise AuthError("Pick a role.")
    if role == "organizer" and not hmac.compare_digest(organizer_code, ORGANIZER_CODE):
        raise AuthError("Wrong organizer code.")
    try:
        return db.create_user(username, name, hash_password(password), role, email=email)
    except ValueError as e:
        raise AuthError(str(e))


def authenticate(username, password):
    """Return the user dict (without the hash) if the credentials are right, else None."""
    user = db.get_user_by_username(username.strip().lower())
    if user and verify_password(password, user["password_hash"]):
        return {"id": user["id"], "username": user["username"], "name": user["name"],
                "email": user.get("email", ""), "role": user["role"]}
    return None


def change_password(user_id, current_password, new_password):
    user = db.get_user_by_id(user_id)
    stored = db.get_user_by_username(user["username"] if user else "")
    if not stored or not verify_password(current_password, stored["password_hash"]):
        raise AuthError("Current password is wrong.")
    if len(new_password) < 8:
        raise AuthError("New password must be at least 8 characters.")
    db.update_password_hash(user_id, hash_password(new_password))
