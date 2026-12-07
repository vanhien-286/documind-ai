import re
from langchain_text_splitters import RecursiveCharacterTextSplitter
CHUNK_SIZE = 500
CHUNK_OVERLAP = 80
MARKDOWN_SEPARATORS = [
    "\n#{1,6} ",
    "```\n",
    "\n\\*\\*\\*+\n",
    "\n---+\n",
    "\n___+\n",
    "\n\n",
    "\n",
    " ",
    "",
]
text_splitter = RecursiveCharacterTextSplitter(
    chunk_size =CHUNK_SIZE,
    chunk_overlap =CHUNK_OVERLAP,
    add_start_index = True,
    strip_whitespace =True,
    separators=MARKDOWN_SEPARATORS,
)
def clean_text(text: str) -> str:
    lines = text.split("\n")
    if lines and lines[0].strip().isdigit():   # bỏ số trang in sẵn ở đầu trang
        lines = lines[1:]
    text = "\n".join(lines)
    text = re.sub(r"[ \t]+", " ", text)        # gộp khoảng trắng thừa
    text = re.sub(r"\n\s*\n", "\n\n", text)    # chuẩn hóa ranh giới đoạn
    return text.strip()

def split_text(text: str) -> list[tuple[int, str]]:
    docs = text_splitter.create_documents([clean_text(text)])
    return [(d.metadata["start_index"], d.page_content) for d in docs]