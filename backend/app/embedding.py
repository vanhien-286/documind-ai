import os
import time
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
MODEL = "gemini-embedding-001"
DIMENSIONS = 768
BATCH_SIZE = 50  

_api_key = os.getenv("GEMINI_API_KEY")
if not _api_key:
    raise RuntimeError("Chưa đặt GEMINI_API_KEY trong backend/.env")
_client = genai.Client(api_key=_api_key)

def _normalize(v: list[float]) -> list[float]:
    arr = np.array(v, dtype=float)
    return (arr / np.linalg.norm(arr)).tolist()


def _embed(texts: list[str], task_type: str) -> list[list[float]]:
    for attempt in range(4):
        try:
            result = _client.models.embed_content(
                model=MODEL,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=DIMENSIONS,
                ),
            )
            vectors = []
            for e in result.embeddings:
                vector = _normalize(e.values)
                vectors.append(vector)
            return vectors
        except Exception as e:
            # Gói free hay chạm giới hạn tốc độ (429): chờ rồi thử lại
            if attempt < 3 and ("429" in str(e) or "RESOURCE_EXHAUSTED" in str(e)):
                time.sleep(10 * (attempt + 1))
                continue
            raise


def embed_documents(texts: list[str]) -> list[list[float]]:
    vectors = []

    for i in range(0, len(texts), BATCH_SIZE):
        batch = texts[i:i + BATCH_SIZE]
        batch_vectors = _embed(
            batch,
            "RETRIEVAL_DOCUMENT"
        )
        for vector in batch_vectors:
            vectors.append(vector)
    return vectors

def embed_query(text: str) -> list[float]:
    texts = [text]
    vectors = _embed(texts, "RETRIEVAL_QUERY")
    query_vector = vectors[0]
    return query_vector