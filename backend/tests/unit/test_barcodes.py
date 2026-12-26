import pytest

from app.services.barcodes import gtin_check_digit_valid, normalize_gtin


@pytest.mark.parametrize(
    ("raw", "canonical"),
    [
        ("036000291452", "00036000291452"),  # UPC-A
        ("0036000291452", "00036000291452"),  # same item as EAN-13
        ("4006381333931", "04006381333931"),  # EAN-13
        ("96385074", "00000096385074"),  # EAN-8
        ("10036000291459", "10036000291459"),  # GTIN-14
        ("4006 3813-33931", "04006381333931"),  # separators ignored
    ],
)
def test_normalize_valid(raw: str, canonical: str) -> None:
    assert normalize_gtin(raw) == canonical


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("036000291453", "check digit"),
        ("1234567", "8, 12, 13 or 14"),
        ("123456789012345", "8, 12, 13 or 14"),
        ("03600029145X", "only digits"),
        ("٠٣٦٠٠٠٢٩١٤٥٢", "only digits"),  # non-ASCII digits are rejected
        ("", "only digits"),
    ],
)
def test_normalize_invalid(raw: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        normalize_gtin(raw)


def test_check_digit() -> None:
    assert gtin_check_digit_valid("4006381333931")
    assert not gtin_check_digit_valid("4006381333932")
