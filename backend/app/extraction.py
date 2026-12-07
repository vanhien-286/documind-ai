from pathlib import Path
from docx import Document as DocxDocument
from pypdf import PdfReader

def extract_pdf(path: Path) -> list[tuple[int | None, str]]:
    reader = PdfReader(path)
    result = []

    for page_number, page in enumerate(reader.pages, start=1):
        content = (page.extract_text() or "").strip()

        result.append((page_number, content))

    return result

def extract_docx(path: Path) -> list[tuple[int | None, str]]:
    docx = DocxDocument(path)
    paragraphs = []

    for p in docx.paragraphs:
        if p.text.strip():
            paragraphs.append(p.text)

    text = "\n".join(paragraphs)
    return [(None, text)]

def extract_txt(path: Path) -> list[tuple[int | None, str]]:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")  
    except UnicodeDecodeError:
        raise ValueError("Không giải mã được file TXT (hãy lưu lại với mã hóa UTF-8).")
    return [(None, text.strip())]

EXTRACTORS = {"pdf": extract_pdf, "docx": extract_docx, "txt": extract_txt}


def extract(path: Path, file_type: str) -> list[tuple[int | None, str]]:
    return EXTRACTORS[file_type](path)

