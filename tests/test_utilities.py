import pytest
from PIL import Image

from cogs.utilities import calculate, qr_image, rate_text
from database.store import Denied


def test_utilities():
    assert calculate("(0,1+0.2)*10") == "3"
    assert calculate("2**3+9%7") == "10"
    for expr in ["0/0", "abs(1)", "2**5000", "open('x')", "(1,2,3)", "1//2"]:
        with pytest.raises(Denied):
            calculate(expr)
    with Image.open(qr_image("Gülümse")) as qr:
        assert qr.size[0] == qr.size[1]
        qr.verify()
    assert "2,00 TL" in rate_text(
        {"date": "2026-01-01", "try": dict.fromkeys(["usd", "eur", "btc", "xau"], 0.5)}
    )
