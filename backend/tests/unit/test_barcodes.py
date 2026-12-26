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


# ---- UPC-E (Checkpoint 3) ---------------------------------------------------------------

from app.services.barcodes import expand_upce, normalize_scanned  # noqa: E402


@pytest.mark.parametrize(
    ("upce", "upca"),
    [
        ("04252614", "042100005264"),  # last digit 0-2 rule
        ("01234565", "012345000065"),  # last digit 5-9 rule
        ("01234531", "012300000451"),  # last digit 3 rule
        ("01234548", "012340000058"),  # last digit 4 rule
    ],
)
def test_expand_upce(upce: str, upca: str) -> None:
    assert expand_upce(upce) == upca


def test_scanned_upce_matches_its_upca_product() -> None:
    assert normalize_scanned("04252614", "upc_e") == normalize_gtin("042100005264")


def test_typed_eight_digits_are_ean8_not_upce() -> None:
    assert normalize_scanned("96385074") == "00000096385074"
    with pytest.raises(ValueError, match="check digit"):
        normalize_scanned("04252614")  # not a valid EAN-8


@pytest.mark.parametrize("code", ["24252614", "0425261", "0425261X"])
def test_bad_upce(code: str) -> None:
    with pytest.raises(ValueError, match="barcode"):
        normalize_scanned(code, "upc_e")
