from fastapi import FastAPI, UploadFile, File,HTTPException ,Depends, Query
from pathlib import Path
import uuid
from contextlib import asynccontextmanager
UPLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from app.database import get_db
from app.extraction import extract
from app.models import Document, Page
from app.chunking import split_text
from app.models import Document, Page, Chunk
from app.models import Document, Page, Chunk
from app.embedding import embed_documents, embed_query
app = FastAPI(title="AI Document Assistant")
ALLOWED_EXTENDSIONS = {".pdf", ".docx", ".txt"}
MAGIC_BYTES = {
    ".pdf": b"%PDF-",
    ".docx": b"PK\x03\x04",
}
MAX_FILE_SIZE = 20 * 1024 * 1024
READ_BLOCK_SIZE= 1024 * 1024



def check_first_block(extension: str, block: bytes) -> None:
    expected = MAGIC_BYTES.get(extension)
    if expected:
        if not block.startswith(expected):
            raise HTTPException(
                status_code=400,
                detail= f"nội dung file không khớp với định dạng"
            )
        return
    
    if block.startswith(b"%PDF-") or block.startswith(b"PK\x03\x04") or b"\x00" in block:
        raise HTTPException(
            status_code=400,
            detail="file .txt nhưng nội dung là dữ liệu nhị phân"
        )

    
@app.post("/documents")
async def upload_doccument(file: UploadFile = File(...), db: Session = Depends(get_db)):
    original_name = Path(file.filename or "").name
    extension = Path(original_name).suffix.lower()

    if extension not in ALLOWED_EXTENDSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Định dạng {extension} Không được hỗ trợ.",
        )

    document_id = uuid.uuid4()
    stored_path = UPLOAD_DIR / f"{document_id.hex}{extension}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

    size = 0
    is_first_block = True
    with open(stored_path, "wb") as out:
        while block := await file.read(READ_BLOCK_SIZE):
                if is_first_block:
                    check_first_block(extension, block)
                    is_first_block=False
        
                size += len(block)
                if(size > MAX_FILE_SIZE):
                    raise HTTPException(
                        status_code=413,
                        detail= f"file vượt quá {{MAX_FILE_SIZE // (1024 * 1024)}} MB."
                    )
                out.write(block)
    if size == 0:
        raise HTTPException(400,"File rỗng")

    db.add(Document(
        id = document_id,
        original_name = original_name,
        stored_name = stored_path.name,
        file_type = extension.lstrip("."),
        size_bytes = size,
    ))
    db.commit()
    return {
        "document_id": str(document_id),
        "filename": original_name,
        "size": size,
    }

@app.get("/documents")
def list_doccuments(db: Session = Depends(get_db)):
     docs = db.scalars(select(Document).order_by(Document.created_at.desc())).all()
     return [
        {
            "id": str(d.id),
            "original_name": d.original_name,
            "file_type": d.file_type,
            "size_bytes": d.size_bytes,
            "status": d.status,
            "created_at": d.created_at,
        }
        for d in docs
    ]

@app.post("/documents/{document_id}/process")
def process_document(document_id: uuid.UUID, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None: 
        raise HTTPException(404, "Không tìm thấy tài liệu")
    if doc.status != "uploaded":
        raise HTTPException(409, f"Tài liệu đang ở trạng thái '{doc.status}', không xử lý lại.")

    path = UPLOAD_DIR / doc.stored_name
    try:
        segments = extract(path, doc.file_type)
    except Exception as e:
        raise HTTPException(422, f"Không đọc được tài liệu: {e}")
    if not any(text for _, text in segments):
         raise HTTPException(
            422, "Không trích được text nào (có thể là PDF scan, cần OCR)."
        )

    db.add_all(
        Page(document_id=doc.id, page_number=page_number, text=text)
        for page_number, text in segments
    )
    doc.status = "processed"
    db.commit()
    return {
        "document_id": str(doc.id),
        "status": doc.status,
        "pages": len(segments),
        "total_chars": sum(len(text) for _, text in segments),
    }

@app.get("/documents/{document_id}/pages")
def get_pages(document_id: uuid.UUID, db: Session = Depends(get_db)):
    pages = db.scalars(
        select(Page)
        .where(Page.document_id == document_id)
        .order_by(Page.page_number)
    ).all()

    result = []
    for p in pages:
        result.append({
            "page_number": p.page_number,
            "chars": len(p.text),
            "preview": p.text[:200]
        })
    return result
@app.post("/documents/{document_id}/chunk")
def chunk_document(document_id: uuid.UUID, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    if doc.status != "processed":
        raise HTTPException(409, f"Cần ở trạng thái 'processed', hiện là '{doc.status}'.")

    pages = db.scalars(
        select(Page)
        .where(Page.document_id == doc.id)
        .order_by(Page.page_number)
    ).all()

    chunk_index = 0
    for page in pages:
        for start, piece in split_text(page.text):
            db.add(Chunk(
                document_id=doc.id,
                page_number=page.page_number,
                chunk_index=chunk_index,
                start_index=start,
                text=piece,
            ))
            chunk_index += 1

    if chunk_index == 0:
        raise HTTPException(422, "Không tạo được chunk nào.")

    doc.status = "chunked"
    db.commit()
    return {"document_id": str(doc.id), "status": doc.status, "chunks": chunk_index}


@app.get("/documents/{document_id}/chunks")
def get_chunks(document_id: uuid.UUID, db: Session = Depends(get_db)):
    chunks = db.scalars(
        select(Chunk)
        .where(Chunk.document_id == document_id)
        .order_by(Chunk.chunk_index)
    ).all()
    result = []
    for c in chunks:
        item = {
            "chunk_index": c.chunk_index,
            "page_number": c.page_number,
            "start_index": c.start_index,
            "chars": len(c.text),
            "text": c.text,
        }

    result.append(item)


@app.post("/documents/{document_id}/embed")
def embed_document(
    document_id: uuid.UUID,
    db: Session = Depends(get_db),
):
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(404, "Không tìm thấy tài liệu.")

    if doc.status != "chunked":
        raise HTTPException(
            409,
            f"Cần ở trạng thái 'chunked', hiện là '{doc.status}'.",
        )

    chunks = db.scalars(
        select(Chunk)
        .where(Chunk.document_id == doc.id)
        .order_by(Chunk.chunk_index)
    ).all()

    if not chunks:
        raise HTTPException(422, "Tài liệu chưa có chunk nào.")

    vectors = embed_documents([chunk.text for chunk in chunks])

    if len(vectors) != len(chunks):
        raise HTTPException(
            502,
            "Số embedding trả về không khớp với số chunk.",
        )

    for chunk, vector in zip(chunks, vectors):
        chunk.embedding = vector

    doc.status = "embedded"
    db.commit()

    return {
        "document_id": str(doc.id),
        "status": doc.status,
        "embedded_chunks": len(chunks),
        "dimensions": len(vectors[0]),
    }


from app.retrieval import retrieve
@app.get("/search")
def search(
    q: str = Query(..., min_length=2, max_length=500),
    k: int = Query(5, ge=1, le=20),
    document_ids: list[uuid.UUID] | None = Query(None),
    db: Session = Depends(get_db),
):
    try:
        matches = retrieve(db, q,k,document_ids)
    except Exception as e:
        raise HTTPException(
            502,
            detail=f"Gọi dịch vụ embedding thất bại: {e}",
        )
    return {"count": len(matches), "matches": matches}

from pydantic import BaseModel, Field, field_validator
from app.generation import extract_citations, generate_answer


def repair_mojibake(text: str) -> str:
    if not any(marker in text for marker in ("Ã", "Â", "â")):
        return text
    try:
        repaired = text.encode("latin1").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return text
    return repaired if "�" not in repaired else text

class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=500)
    k: int = Field(5, ge=1 , le=10)
    document_ids: list[uuid.UUID]| None= None

    @field_validator("question")
    @classmethod
    def normalize_question(cls, value: str) -> str:
        return repair_mojibake(value)

@app.post("/ask")
def ask(body: AskRequest, db: Session = Depends(get_db)):
    if body.document_id is not None:
        document = db.get(Document, body.document_id)
        if document is None:
            raise HTTPException(404, "Không tìm thấy tài liệu.")
        if document.status != "embedded":
            raise HTTPException(
                409,
                f"Tài liệu chưa sẵn sàng để hỏi; trạng thái hiện tại là '{document.status}'.",
            )

    try:
        matches = retrieve(db, body.question, body.k, body.document_id)
    except Exception as e:
        raise HTTPException(
            502,
            detail=f"Gọi dịch vụ embedding thất bại: {e}",
        )
    if not matches:
        return {"answer": "Chưa có tài liệu nào để tra cứu", 
                "sources": [], "retrieval": None}
    try:
        answer = generate_answer(body.question, matches)
    except Exception as e:
        raise HTTPException(
            502, 
            detail=f"Gọi dịch vụ sinh câu trả lời thất bại: {e}",
        )
    used = extract_citations(answer, len(matches))
    sources = []
    for n in used:
        match = matches[n - 1]
        source = {
            "n": n,
            "original_name": match["original_name"],
            "page_number": match["page_number"],
            "similarity": match["similarity"],
            "text": match["text"],
        }
        sources.append(source)
    sims = []
    for m in matches:
        similarity = m["similarity"]
        sims.append(similarity)
    return {
        "answer": answer,
        "sources": sources,
        "retrieval": {
            "top_similarity": sims[0],
            "margin": round(sims[0] - sims[1], 4) if len(sims) > 1 else None,
        },
    }

@app.post("/documents/{document_id}/ingest")
def ingest_document(document_id: uuid.UUID, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(404, "Không tìm thấy tài liệu.")
    steps = [
        ("uploaded", process_document),
        ("processed", chunk_document),
        ("chunked", embed_document),
    ]
    for required_status, step in steps:
        db.refresh(doc)
        if doc.status == required_status:
            step(document_id, db)
    return {"document_id": str(doc.id), "status": doc.status}

@app.delete("/documents/{document_id}", status_code=204)
def delete_document(document_id: uuid.UUID, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if doc is None:
        raise HTTPException(
            404,
            "không tìm thấy tài liệu"
        )
    stored_path = UPLOAD_DIR / doc.stored_name
    db.delete(doc)
    db.commit()                        
    stored_path.unlink(missing_ok=True)