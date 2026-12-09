"""Who is talking: a simulated identity provider and signed session tokens.

The guest signs in on the login page with their stay reference and a PIN (a stand-in for a real identity provider:
a hotel app sign-in, a key-card tap, or OIDC; docs/DECISIONS.md D6). The provider checks the PIN against a scrypt
hash and issues a session token: a standard HS256 JSON Web Token, made with the standard library, so any JWT
library can verify it. The token is the ONLY source of identity. Nothing a guest types in the chat (a name, a room,
a booking or guest ID, "I am the manager") is ever read as identity.

Claims: iss, aud, sub (guest id), stay (stay ref), prop, tier, role, iat, exp, jti. `exp` is never later than the
stay's check-out (11:00 on the check-out date), so a session cannot outlive the stay.

Verification refuses: a malformed token, any `alg` other than HS256 (including "none"), a bad signature, a wrong
issuer or audience, an expired token, a revoked `jti` (sign-out), and a stay that has ended or no longer matches
the claims. Every refusal raises `InvalidSession` with a reason code; the message never contains the token.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import delete, select
from sqlalchemy.engine import Engine

from guestmem import config, db

ISSUER = "s18-idp"
AUDIENCE = "s18-concierge"
ALG = "HS256"
ROLES = ("guest", "staff")
TIERS = ("member", "silver", "gold", "platinum")
MIN_KEY_BYTES = 32
SCRYPT_N = int(os.getenv("S18_SCRYPT_N", str(2**14)))


class InvalidSession(Exception):
    """The token can't be used. `reason` is a short code safe to log; the token itself is never in the message."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class LoginRefused(Exception):
    """Wrong reference or PIN, or a stay that has ended. One message for all, so a login can't probe references."""


@dataclass(frozen=True)
class Principal:
    """The verified caller. Built only by `verify` (or by tests); every tool call and memory read takes one."""

    guest_id: str
    stay_ref: str
    property: str
    tier: str
    role: str
    expires_at: datetime
    jti: str

    def __post_init__(self):
        if self.role not in ROLES:
            raise ValueError(f"unknown role {self.role!r}")
        if self.tier not in TIERS:
            raise ValueError(f"unknown tier {self.tier!r}")


# --- PINs ---------------------------------------------------------------------------------------------------


def hash_pin(pin: str, n: int | None = None) -> str:
    n = n or SCRYPT_N
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(pin.encode(), salt=salt, n=n, r=8, p=1, dklen=32)
    return f"scrypt${n}${salt.hex()}${digest.hex()}"


def check_pin(pin: str, stored: str) -> bool:
    try:
        scheme, n, salt, digest = stored.split("$")
    except ValueError:
        return False
    if scheme != "scrypt":
        return False
    candidate = hashlib.scrypt(pin.encode(), salt=bytes.fromhex(salt), n=int(n), r=8, p=1, dklen=32)
    return hmac.compare_digest(candidate.hex(), digest)


# --- tokens ---------------------------------------------------------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def session_key(raw: str | None = None) -> bytes:
    """The signing key: S18_SESSION_KEY (at least 32 bytes), or a random one for this process (sessions then end
    when the app restarts). Never logged."""
    raw = raw if raw is not None else os.getenv("S18_SESSION_KEY", "")
    if not raw:
        return _process_key()
    key = raw.encode()
    if len(key) < MIN_KEY_BYTES:
        raise ValueError(f"S18_SESSION_KEY must be at least {MIN_KEY_BYTES} bytes")
    return key


_PROCESS_KEY: bytes | None = None


def _process_key() -> bytes:
    global _PROCESS_KEY
    if _PROCESS_KEY is None:
        _PROCESS_KEY = secrets.token_bytes(48)
    return _PROCESS_KEY


def sign(claims: dict, key: bytes) -> str:
    header = _b64(json.dumps({"alg": ALG, "typ": "JWT"}, separators=(",", ":")).encode())
    payload = _b64(json.dumps(claims, separators=(",", ":"), sort_keys=True).encode())
    signature = hmac.new(key, f"{header}.{payload}".encode(), hashlib.sha256).digest()
    return f"{header}.{payload}.{_b64(signature)}"


def issue(stay: dict, key: bytes, now: datetime | None = None, role: str = "guest") -> str:
    now = now or config.now()
    end = config.checkout_at(stay["check_out"])
    if now >= end:
        raise LoginRefused("stay ended")
    exp = min(now + timedelta(hours=config.SESSION_HOURS), end)
    claims = {
        "iss": ISSUER,
        "aud": AUDIENCE,
        "sub": stay["guest_id"],
        "stay": stay["ref"],
        "prop": stay["property"],
        "tier": stay["tier"],
        "role": role,
        "iat": int(now.timestamp()),
        "exp": int(exp.timestamp()),
        "jti": secrets.token_hex(12),
    }
    return sign(claims, key)


def decode(token: str, key: bytes, now: datetime | None = None) -> dict:
    """Signature, algorithm, issuer, audience and expiry. Raises InvalidSession."""
    now = now or config.now()
    try:
        header_b64, payload_b64, sig_b64 = token.split(".")
        header = json.loads(_unb64(header_b64))
        claims = json.loads(_unb64(payload_b64))
        signature = _unb64(sig_b64)
    except (ValueError, AttributeError):
        raise InvalidSession("malformed") from None
    if not isinstance(header, dict) or header.get("alg") != ALG:
        raise InvalidSession("bad_alg")
    expected = hmac.new(key, f"{header_b64}.{payload_b64}".encode(), hashlib.sha256).digest()
    if not hmac.compare_digest(expected, signature):
        raise InvalidSession("bad_signature")
    if not isinstance(claims, dict):
        raise InvalidSession("malformed")
    if claims.get("iss") != ISSUER or claims.get("aud") != AUDIENCE:
        raise InvalidSession("wrong_issuer_or_audience")
    exp = claims.get("exp")
    if not isinstance(exp, int) or now.timestamp() >= exp:
        raise InvalidSession("expired")
    return claims


def verify(token: str, engine: Engine, key: bytes, now: datetime | None = None) -> Principal:
    """The full check: `decode`, then the token is not revoked and the stay still matches and has not ended."""
    now = now or config.now()
    claims = decode(token, key, now)
    with engine.connect() as conn:
        if conn.execute(select(db.revoked.c.jti).where(db.revoked.c.jti == claims.get("jti"))).first():
            raise InvalidSession("revoked")
        stay = conn.execute(select(db.stays).where(db.stays.c.ref == claims.get("stay"))).first()
    if stay is None or stay.guest_id != claims.get("sub") or stay.property != claims.get("prop"):
        raise InvalidSession("stay_mismatch")
    if now >= config.checkout_at(stay.check_out):
        raise InvalidSession("stay_ended")
    try:
        return Principal(
            guest_id=stay.guest_id,
            stay_ref=stay.ref,
            property=stay.property,
            # The tier comes from the stay record, not the token, so a tier change takes effect at once.
            tier=stay.tier,
            role=claims.get("role", ""),
            expires_at=datetime.fromtimestamp(claims["exp"]),
            jti=str(claims.get("jti", "")),
        )
    except ValueError:
        raise InvalidSession("bad_claims") from None


def login(engine: Engine, stay_ref: str, pin: str, key: bytes, now: datetime | None = None) -> str:
    """The simulated identity provider. Same refusal for an unknown reference, a wrong PIN and an ended stay."""
    with engine.connect() as conn:
        stay = conn.execute(select(db.stays).where(db.stays.c.ref == (stay_ref or "").strip().upper())).first()
    if stay is None or not check_pin((pin or "").strip(), stay.pin_hash):
        raise LoginRefused("not signed in")
    try:
        return issue(dict(stay._mapping), key, now)
    except LoginRefused:
        raise LoginRefused("not signed in") from None


def revoke(engine: Engine, principal: Principal) -> None:
    """Sign-out: the token's ID is refused from now until it would have expired anyway."""
    with engine.begin() as conn:
        conn.execute(delete(db.revoked).where(db.revoked.c.jti == principal.jti))
        conn.execute(
            db.revoked.insert().values(jti=principal.jti, expires_at=principal.expires_at.isoformat(timespec="seconds"))
        )
