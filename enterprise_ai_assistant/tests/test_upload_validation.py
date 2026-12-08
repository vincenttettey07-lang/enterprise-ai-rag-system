from pathlib import Path

import pytest
from fastapi import HTTPException

from backend.admin.document_routes import validate_file_content


def test_pdf_with_valid_header_is_accepted(tmp_path: Path):
    pdf = tmp_path / "handbook.pdf"
    pdf.write_bytes(b"%PDF-1.4\n%EOF")

    validate_file_content(pdf, ".pdf")


def test_pdf_content_mismatch_is_rejected(tmp_path: Path):
    pdf = tmp_path / "wrong.pdf"
    pdf.write_bytes(b"plain text")

    with pytest.raises(HTTPException) as exc:
        validate_file_content(pdf, ".pdf")

    assert exc.value.status_code == 400


@pytest.mark.parametrize("extension", [".jpg", ".jpeg"])
def test_jpeg_content_is_accepted(tmp_path: Path, extension: str):
    image = tmp_path / f"photo{extension}"
    image.write_bytes(b"\xff\xd8\xff\xe0test")

    validate_file_content(image, extension)
