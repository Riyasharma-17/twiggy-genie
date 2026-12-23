import hashlib
from app.db import connect


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()  # raw token is never stored


def user_for_token(token):
    if not token:
        return None
    with connect() as db:
        return db.execute("SELECT * FROM users WHERE token_hash = %s", [hash_token(token)]).fetchone()
