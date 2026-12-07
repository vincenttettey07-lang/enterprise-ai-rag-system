
import io
import mimetypes
import re
import uuid
import logging

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]

IMAGE_STORAGE = PROJECT_ROOT / "data" / "extracted_images"


def save_extracted_image(
    document_id: int,
    image_bytes: bytes,
    extension: str
):
    """
    Save an extracted image using a unique filename.
    Return its relative storage path.
    """

    extension = extension.lower().lstrip(".")

    if not re.fullmatch(r"[a-z0-9]{1,10}", extension):
        extension = "bin"

    document_folder = IMAGE_STORAGE / str(document_id)
    document_folder.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4().hex}.{extension}"

    image_path = document_folder / filename

    image_path.write_bytes(image_bytes)

    relative_path = f"{document_id}/{filename}"

    return relative_path


def extract_image_text(image_bytes: bytes) -> str:
    """
    Recognize text inside an image using Tesseract OCR.
    """

    try:
        from PIL import Image
        import pytesseract

    except ImportError as exc:
        raise RuntimeError(
            "Install Pillow and pytesseract to enable OCR."
        ) from exc

    try:

        image = Image.open(io.BytesIO(image_bytes))

        # OCR works with a standard RGB image
        if image.mode not in ("RGB", "L"):
            image = image.convert("RGB")

        text = pytesseract.image_to_string(
            image,
            lang="eng"
        )

        return text.strip()

    except Exception as exc:
        logging.getLogger("enterprise.ingestion").warning(
            "ocr_failed",
            extra={"error_type": type(exc).__name__},
        )
        return ""


def extract_pdf(file_path: Path, document_id: int):
    """
    Extract text and embedded images from a PDF.
    Use OCR for scanned pages.
    """

    import fitz

    contents = []
    assets = []

    with fitz.open(file_path) as pdf:

        if pdf.is_encrypted:
            raise ValueError(
                "Password-protected PDFs are not supported yet."
            )

        for page_index, page in enumerate(pdf):

            page_number = page_index + 1

            native_text = page.get_text("text").strip()

            page_text = native_text

            # A page with little native text may be scanned.
            # Render it and use OCR.
            if len(native_text) < 30:

                pixmap = page.get_pixmap(
                    matrix=fitz.Matrix(2, 2),
                    alpha=False
                )

                page_image = pixmap.tobytes("png")

                ocr_text = extract_image_text(page_image)

                if ocr_text:
                    page_text = (
                        native_text + "\n" + ocr_text
                    ).strip()

                # Preserve the complete scanned page for vision
                stored_filename = save_extracted_image(
                    document_id,
                    page_image,
                    "png"
                )

                assets.append({
                    "stored_filename": stored_filename,
                    "mime_type": "image/png",
                    "page_number": page_number,
                    "ocr_text": ocr_text
                })
            if page_text:

                contents.append({
                    "content_type": "text",
                    "content_text": page_text,
                    "page_number": page_number,
                    "source_label": f"PDF page {page_number}"
                })

            # Extract images embedded on this PDF page
            for image_index, image_info in enumerate(
                page.get_images(full=True),
                start=1
            ):

                xref = image_info[0]

                image_data = pdf.extract_image(xref)

                if not image_data:
                    continue

                image_bytes = image_data["image"]

                extension = image_data.get("ext", "bin")

                mime_type = (
                    mimetypes.guess_type(
                        f"image.{extension}"
                    )[0]
                    or "application/octet-stream"
                )

                stored_filename = save_extracted_image(
                    document_id,
                    image_bytes,
                    extension
                )

                # Avoid repeating full-page OCR when a scanned
                # page has already been recognized.
                image_ocr = ""

                if len(native_text) >= 30:
                    image_ocr = extract_image_text(image_bytes)

                assets.append({
                    "stored_filename": stored_filename,
                    "mime_type": mime_type,
                    "page_number": page_number,
                    "ocr_text": image_ocr,
                })

                if image_ocr:

                    contents.append({
                        "content_type": "image_ocr",
                        "content_text": image_ocr,
                        "page_number": page_number,
                        "source_label": (
                            f"Image {image_index} on page "
                            f"{page_number}"
                        )
                    })

    return contents, assets


def extract_word_document(
    file_path: Path,
    document_id: int
):
    """
    Extract paragraphs, tables and embedded images
    from a Word document.
    """

    from docx import Document as WordDocument

    doc = WordDocument(file_path)

    contents = []
    assets = []

    text_parts = []

    # Extract paragraphs
    for paragraph in doc.paragraphs:

        paragraph_text = paragraph.text.strip()

        if paragraph_text:
            text_parts.append(paragraph_text)

    # Extract tables
    for table_index, table in enumerate(
        doc.tables,
        start=1
    ):

        table_text = []

        for row in table.rows:

            cells = [
                cell.text.strip()
                for cell in row.cells
            ]

            table_text.append(" | ".join(cells))

        if table_text:

            text_parts.append(
                f"Table {table_index}:\n"
                + "\n".join(table_text)
            )

    full_text = "\n\n".join(text_parts)

    if full_text:

        contents.append({
            "content_type": "text",
            "content_text": full_text,
            "page_number": None,
            "source_label": "Word document"
        })

    # Extract embedded images
    for relationship in doc.part.rels.values():

        if (
            relationship.is_external
            or not relationship.reltype.endswith("/image")
        ):
            continue

        image_part = relationship.target_part

        image_bytes = image_part.blob

        extension = Path(
            str(image_part.partname)
        ).suffix.lstrip(".")

        mime_type = image_part.content_type

        stored_filename = save_extracted_image(
            document_id,
            image_bytes,
            extension or "bin"
        )

        image_ocr = extract_image_text(image_bytes)

        assets.append({
            "stored_filename": stored_filename,
            "mime_type": mime_type,
            "page_number": None,
            "ocr_text": image_ocr
        })

        if image_ocr:

            contents.append({
                "content_type": "image_ocr",
                "content_text": image_ocr,
                "page_number": None,
                "source_label": "Embedded Word image"
            })

    return contents, assets


def extract_text_file(file_path: Path):

    text = file_path.read_text(
        encoding="utf-8-sig"
    )

    contents = []

    if text.strip():

        contents.append({
            "content_type": "text",
            "content_text": text.strip(),
            "page_number": None,
            "source_label": "Text document"
        })

    return contents, []


def extract_standalone_image(
    file_path: Path,
    document_id: int
):

    image_bytes = file_path.read_bytes()

    extension = file_path.suffix.lower().lstrip(".")

    mime_type = (
        mimetypes.guess_type(file_path.name)[0]
        or "application/octet-stream"
    )

    stored_filename = save_extracted_image(
        document_id,
        image_bytes,
        extension
    )

    image_ocr = extract_image_text(image_bytes)

    assets = [{
        "stored_filename": stored_filename,
        "mime_type": mime_type,
        "page_number": None,
        "ocr_text": image_ocr
    }]

    contents = []

    if image_ocr:

        contents.append({
            "content_type": "image_ocr",
            "content_text": image_ocr,
            "page_number": None,
            "source_label": "Uploaded image"
        })

    return contents, assets


def extract_document(file_path: Path, document_id: int):
    """
    Main extraction function.
    Selects the correct extractor based on file type.
    """

    extension = file_path.suffix.lower()

    if extension == ".pdf":

        return extract_pdf(
            file_path,
            document_id
        )

    elif extension == ".docx":

        return extract_word_document(
            file_path,
            document_id
        )

    elif extension == ".txt":

        return extract_text_file(file_path)

    elif extension in [
        ".png",
        ".jpg",
        ".jpeg",
        ".webp",
        ".tif",
        ".tiff"
    ]:

        return extract_standalone_image(
            file_path,
            document_id
        )

    else:

        raise ValueError(
            "Unsupported document format."
        )
