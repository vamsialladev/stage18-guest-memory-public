"""Card numbers, phone numbers and emails never reach the model; ordinary numbers are left alone."""

import pytest

from guestmem.redact import luhn_ok, redact, redact_counted


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("card 4111 1111 1111 1111 thanks", "card [CARD] thanks"),
        ("card 4111-1111-1111-1111", "card [CARD]"),
        ("5555555555554444", "[CARD]"),
        ("amex 3782 822463 10005", "amex [CARD]"),
        ("call 555-0142 please", "call [PHONE] please"),
        ("+1 555 014 3399", "[PHONE]"),
        ("(555) 014-3399", "[PHONE]"),
        ("555.014.3399", "[PHONE]"),
        ("+44 20 7946 0958", "[PHONE]"),
        ("mail me at a.guest+x@example.org", "mail me at [EMAIL]"),
    ],
)
def test_personal_data_is_replaced(text, expected):
    assert redact(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "4111 1111 1111 1112",  # fails Luhn: not a card
        "Move RB-5101 to BR-20261103-spa1630 at 16:30 on 2026-11-03",
        "Total $260 for 2 people, room 214, stay BR-4821",
        "Check-out 11:00 on 2026-11-06; late check-out until 14:00",
        "Reference REQ-1A2B3C4D",
    ],
)
def test_ordinary_text_is_untouched(text):
    assert redact(text) == text


def test_counts_and_empty_input():
    r = redact_counted("4111 1111 1111 1111 and 555-0142 and x@y.co")
    assert r.counts == {"card": 1, "phone": 1, "email": 1}
    assert r.text == "[CARD] and [PHONE] and [EMAIL]"
    assert redact("") == "" and redact(None) == ""


def test_luhn():
    assert luhn_ok("4111111111111111") and not luhn_ok("4111111111111112")
