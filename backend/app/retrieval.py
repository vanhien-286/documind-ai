import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.embedding import embed_query
from app.models import Chunk, Document


def retrieve(db: Session, question: str, k: int = 5,
             document_ids: list[uuid.UUID] | None = None) -> list[dict]:
    query_vec = embed_query(question)
    distance = Chunk.embedding.cosine_distance(query_vec).label("distance")

    stmt = (
        select(Chunk, Document.original_name, distance)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.embedding.is_not(None))
    )
    if document_ids:
        stmt = stmt.where(Chunk.document_id.in_(document_ids))

    rows = db.execute(stmt.order_by(distance.asc()).limit(k)).all()
    return [
        {
            "document_id": str(chunk.document_id),
            "original_name": name,
            "page_number": chunk.page_number,
            "chunk_index": chunk.chunk_index,
            "similarity": round(1 - float(dist), 4),
            "text": chunk.text,
        }
        for chunk, name, dist in rows
    ]