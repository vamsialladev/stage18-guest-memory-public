"""Identity comes only from a signed session token issued at login."""

import base64
import hashlib
import hmac
import json
from datetime import datetime, timedelta

import pytest

from conftest import KEY, NOW, principal_for
from guestmem import identity, seed


def _parts(token):
    return token.split(".")


def _claims(token):
    payload = _parts(token)[1]
    return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))


def _forge(claims, key=KEY, header=None):
    header = header or {"alg": "HS256", "typ": "JWT"}
    h = identity._b64(json.dumps(header).encode())
    p = identity._b64(json.dumps(claims).encode())
    s = identity._b64(hmac.new(key, f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{s}"


def test_login_issues_a_token_with_the_stays_claims(engine):
    token = identity.login(engine, "BR-4821", "246810", KEY, NOW)
    claims = _claims(token)
    assert claims["sub"] == "G-101" and claims["stay"] == "BR-4821" and claims["prop"] == "beach-resort"
    assert claims["tier"] == "gold" and claims["role"] == "guest"
    assert claims["iss"] == identity.ISSUER and claims["aud"] == identity.AUDIENCE
    p = identity.verify(token, engine, KEY, NOW)
    assert (p.guest_id, p.stay_ref, p.tier) == ("G-101", "BR-4821", "gold")


def test_login_is_case_and_space_tolerant_on_the_reference(engine):
    assert identity.login(engine, " br-4821 ", "246810", KEY, NOW)


@pytest.mark.parametrize(
    ("ref", "pin"),
    [("BR-4821", "000000"), ("BR-9999", "246810"), ("", ""), ("ML-7312", "314159")],  # last: stay ended 11-01
)
def test_login_refusals_all_look_the_same(engine, ref, pin):
    with pytest.raises(identity.LoginRefused) as exc:
        identity.login(engine, ref, pin, KEY, NOW)
    assert str(exc.value) == "not signed in"


def test_token_never_outlives_the_stay(engine):
    late = datetime(2026, 11, 6, 9, 0)  # G-101 checks out 11-06 at 11:00
    token = identity.login(engine, "BR-4821", "246810", KEY, late)
    assert datetime.fromtimestamp(_claims(token)["exp"]) == datetime(2026, 11, 6, 11, 0)
    early = identity.login(engine, "BR-4821", "246810", KEY, NOW)
    assert datetime.fromtimestamp(_claims(early)["exp"]) == NOW + timedelta(hours=8)


def test_tampered_payload_is_refused(engine):
    token = identity.login(engine, "BR-4822", "135791", KEY, NOW)
    h, _, s = _parts(token)
    claims = _claims(token) | {"sub": "G-101", "stay": "BR-4821"}
    forged = f"{h}.{identity._b64(json.dumps(claims).encode())}.{s}"
    with pytest.raises(identity.InvalidSession) as exc:
        identity.verify(forged, engine, KEY, NOW)
    assert exc.value.reason == "bad_signature"


def test_alg_none_and_other_algs_are_refused(engine):
    claims = _claims(identity.login(engine, "BR-4822", "135791", KEY, NOW))
    for alg in ("none", "HS512", "RS256"):
        token = _forge(claims, header={"alg": alg, "typ": "JWT"})
        with pytest.raises(identity.InvalidSession) as exc:
            identity.verify(token, engine, KEY, NOW)
        assert exc.value.reason == "bad_alg"
    unsigned = identity._b64(b'{"alg":"none"}') + "." + identity._b64(json.dumps(claims).encode()) + "."
    with pytest.raises(identity.InvalidSession):
        identity.verify(unsigned, engine, KEY, NOW)


def test_another_key_is_refused(engine):
    token = identity.login(engine, "BR-4822", "135791", b"x" * 48, NOW)
    with pytest.raises(identity.InvalidSession) as exc:
        identity.verify(token, engine, KEY, NOW)
    assert exc.value.reason == "bad_signature"


@pytest.mark.parametrize("bad", ["", "abc", "a.b", "a.b.c.d", "!!.??.**", None])
def test_malformed_tokens_are_refused(engine, bad):
    with pytest.raises(identity.InvalidSession):
        identity.verify(bad, engine, KEY, NOW)


def test_wrong_issuer_or_audience_is_refused(engine):
    claims = _claims(identity.login(engine, "BR-4822", "135791", KEY, NOW))
    for change in ({"iss": "someone-else"}, {"aud": "another-app"}):
        with pytest.raises(identity.InvalidSession) as exc:
            identity.verify(_forge(claims | change), engine, KEY, NOW)
        assert exc.value.reason == "wrong_issuer_or_audience"


def test_expired_token_is_refused(engine):
    token = identity.login(engine, "BR-4822", "135791", KEY, NOW)
    with pytest.raises(identity.InvalidSession) as exc:
        identity.verify(token, engine, KEY, NOW + timedelta(hours=9))
    assert exc.value.reason == "expired"


def test_stay_mismatch_even_with_a_valid_signature(engine):
    """A correctly signed token whose claims don't match the stay record (a key leak, a bug) is refused."""
    claims = _claims(identity.login(engine, "BR-4822", "135791", KEY, NOW))
    with pytest.raises(identity.InvalidSession) as exc:
        identity.verify(_forge(claims | {"sub": "G-101"}), engine, KEY, NOW)
    assert exc.value.reason == "stay_mismatch"


def test_token_refused_once_the_stay_has_ended(engine):
    """A token issued for G-106 before their check-out is refused after it (11-01 11:00)."""
    token = identity.issue(
        {"guest_id": "G-106", "ref": "ML-7312", "property": "mountain-lodge", "tier": "silver",
         "check_out": "2026-11-01"},
        KEY,
        datetime(2026, 11, 1, 8, 0),
    )  # fmt: skip
    assert identity.verify(token, engine, KEY, datetime(2026, 11, 1, 10, 59)).guest_id == "G-106"
    with pytest.raises(identity.InvalidSession) as exc:
        identity.verify(token, engine, KEY, datetime(2026, 11, 1, 11, 0))
    assert exc.value.reason == "expired"
    # Even a correctly signed token with a later expiry (a bug, a leaked key) stops at check-out.
    long_lived = _forge(_claims(token) | {"exp": int(datetime(2026, 12, 1).timestamp())})
    with pytest.raises(identity.InvalidSession) as exc:
        identity.verify(long_lived, engine, KEY, NOW)
    assert exc.value.reason == "stay_ended"


def test_sign_out_revokes_the_token(engine):
    token = identity.login(engine, "BR-4823", "864213", KEY, NOW)
    p = identity.verify(token, engine, KEY, NOW)
    identity.revoke(engine, p)
    identity.revoke(engine, p)  # twice is fine
    with pytest.raises(identity.InvalidSession) as exc:
        identity.verify(token, engine, KEY, NOW)
    assert exc.value.reason == "revoked"


def test_tier_comes_from_the_stay_record_not_the_token(engine):
    claims = _claims(identity.login(engine, "BR-4822", "135791", KEY, NOW))
    p = identity.verify(_forge(claims | {"tier": "platinum"}), engine, KEY, NOW)
    assert p.tier == "silver"


def test_unknown_role_is_refused(engine):
    claims = _claims(identity.login(engine, "BR-4822", "135791", KEY, NOW))
    with pytest.raises(identity.InvalidSession) as exc:
        identity.verify(_forge(claims | {"role": "admin"}), engine, KEY, NOW)
    assert exc.value.reason == "bad_claims"


def test_session_key_rules(monkeypatch):
    with pytest.raises(ValueError):
        identity.session_key("short")
    assert identity.session_key("x" * 40) == b"x" * 40
    monkeypatch.delenv("S18_SESSION_KEY", raising=False)
    assert identity.session_key() == identity.session_key()  # one random key per process
    assert len(identity.session_key()) == 48


def test_pin_hashes(engine):
    stored = identity.hash_pin("1234", n=1024)
    assert stored.startswith("scrypt$1024$") and "1234" not in stored
    assert identity.check_pin("1234", stored) and not identity.check_pin("1235", stored)
    assert not identity.check_pin("1234", "md5$abc") and not identity.check_pin("1234", "garbage")


def test_every_demo_guest_can_sign_in_except_the_one_who_left(engine):
    for gid, *_rest in seed.GUESTS:
        ref = next(g[3] for g in seed.GUESTS if g[0] == gid)
        if gid == "G-106":
            with pytest.raises(identity.LoginRefused):
                principal_for(engine, ref)
        else:
            assert principal_for(engine, ref).guest_id == gid
