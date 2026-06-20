import io

import fitz
import pdfplumber
import pytesseract

from PIL import Image


MIN_TEXT_LENGTH = 50


def extract_digital_pdf(pdf_path: str) -> str:

    text_parts = []

    try:
        with pdfplumber.open(pdf_path) as pdf:

            for page in pdf.pages:

                page_text = page.extract_text()

                if page_text:
                    text_parts.append(page_text)

    except Exception:
        pass

    return "\n".join(text_parts)


def extract_ocr_pdf(pdf_path: str) -> str:

    text_parts = []

    doc = fitz.open(pdf_path)

    for page in doc:

        pix = page.get_pixmap(matrix=fitz.Matrix(3, 3))

        image = Image.open(
            io.BytesIO(
                pix.tobytes("png")
            )
        )

        page_text = pytesseract.image_to_string(image)

        text_parts.append(page_text)

    doc.close()

    return "\n".join(text_parts)


def extract_text(pdf_path: str) -> str:

    text = extract_digital_pdf(pdf_path)

    if len(text.strip()) >= MIN_TEXT_LENGTH:
        return text

    return extract_ocr_pdf(pdf_path)