import re
from pathlib import Path

import pymupdf
import tiktoken
from langchain_text_splitters import RecursiveCharacterTextSplitter

from .schemas import Clause, Source

heading = re.compile(
    r"^(?:#{1,6}\s+.+|(?:Section\s+|§\s*)?\d+(?:\.\d+)*[.)]?(?:\s+.+)?|[A-Z][A-Z &/-]{3,})$"
)
meta = re.compile(
    r"^(version|effective[ _-]date)\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE
)


def chunks(body):
    if len(body.encode()) <= 500:
        return [body]
    enc = tiktoken.get_encoding("cl100k_base")

    def size(s):
        return len(enc.encode_ordinary(s))

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=500,
        chunk_overlap=50,
        length_function=size,
        separators=["\n\n", "\n", r"(?<=[.!?;])\s+", r"\s+"],
        is_separator_regex=True,
        keep_separator=True,
    )
    pieces = splitter.split_text(body)
    if any(size(p) > 500 or p not in body for p in pieces):
        raise ValueError("Unsplit clause exceeds token budget or lost source alignment")
    return pieces


def parse(name, raw):
    if name.lower().endswith(".pdf"):
        with pymupdf.open(stream=raw, filetype="pdf") as doc:
            pages = [p.get_text(sort=True) for p in doc]
        if any(not p.strip() for p in pages):
            raise ValueError("Empty PDF page. Remove blank pages or run OCR first.")
    else:
        pages = [raw.decode("utf-8-sig")]
    info = {
        k.lower().replace("-", "_").replace(" ", "_"): v.strip()
        for k, v in meta.findall(pages[0])
    }
    section = "Preamble"
    result = []
    for number, page in enumerate(pages, 1):
        lines = []

        def flush(lines, section, number):
            body = "\n".join(lines).strip()
            if body:
                src = Source(
                    doc_name=name,
                    version=info.get("version", "unknown"),
                    effective_date=info.get("effective_date", "unknown"),
                    section_id=section,
                    page=number,
                )
                result.extend(Clause(source=src, text=p) for p in chunks(body))
            lines.clear()

        for line in page.splitlines():
            s = line.strip()
            if meta.fullmatch(s):
                continue
            if heading.fullmatch(s):
                flush(lines, section, number)
                section = s.lstrip("# ").strip()
                if not s.startswith("#"):
                    lines.append(line)
            else:
                lines.append(line)
        flush(lines, section, number)
    if not result:
        raise ValueError("No policy text found")
    return result


def load(folder="data"):
    return [
        parse(p.name, p.read_bytes())
        for p in sorted(Path(folder).iterdir())
        if p.suffix.lower() in {".pdf", ".md"}
    ]


if __name__ == "__main__":
    from openai import OpenAI

    from .retriever import Index

    index = Index(OpenAI(), ".chroma")
    for doc in load():
        print(doc[0].source.doc_name, index.add(doc))
