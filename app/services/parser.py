import io
import fitz  # pymupdf
from docx import Document


def extract_pages(file_bytes: bytes, content_type: str) -> list[dict]:
    pages: list[dict] = []

    if content_type == "application/pdf":
        with fitz.open(stream=file_bytes, filetype="pdf") as pdf:
            for page_index, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()
                if text:
                    pages.append({"page_number": page_index, "text": text})

    elif (
        content_type
        == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ):
        doc = Document(io.BytesIO(file_bytes))
        full_text = "\n".join(p.text.strip() for p in doc.paragraphs if p.text.strip())
        if full_text:
            pages.append({"page_number": 1, "text": full_text})

    return pages