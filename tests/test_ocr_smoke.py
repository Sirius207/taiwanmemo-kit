import importlib.util
from pathlib import Path
import pytest

pytestmark = pytest.mark.skipif(
    importlib.util.find_spec("Vision") is None, reason="pyobjc Vision framework not available"
)

FIXTURE = Path(__file__).parent / "fixtures" / "ocr_sample.png"


def test_ocr_image_reads_known_text():
    from twmemokit.ocr import ocr_image
    if not FIXTURE.exists():
        pytest.skip("fixture ocr_sample.png not present")
    text = ocr_image(FIXTURE)
    assert "測試" in text
