from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Dict, List

DOC_DIRS = [Path("docs"), Path(".")]
OUT_FILE = Path("data") / "knowledge_index.json"
ALLOW_SUFFIX = {".md", ".txt", ".html", ".htm"}
SKIP_NAMES = {"backend.err.log", "backend.out.log", "sms8010.err.log", "sms8010.out.log"}


def clean_text(text: str) -> str:
    text = text.replace("\ufeff", "")
    text = re.sub(r"\r\n?", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def split_chunks(text: str, size: int = 700, overlap: int = 120) -> List[str]:
    chunks: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        j = min(n, i + size)
        part = text[i:j].strip()
        if part:
            chunks.append(part)
        if j >= n:
            break
        i = max(i + 1, j - overlap)
    return chunks


def extract_image_hints_from_md(text: str) -> List[str]:
    hints: List[str] = []
    # markdown image: ![alt](url)
    for alt, url in re.findall(r"!\[([^\]]*)\]\(([^\)]+)\)", text):
        alt = alt.strip() or "(无描述)"
        hints.append(f"文档图片线索：alt='{alt}'，地址='{url}'。请用文字描述其关键信息。")
    return hints


def collect_files() -> List[Path]:
    files: List[Path] = []
    for base in DOC_DIRS:
        if not base.exists():
            continue
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            if p.name in SKIP_NAMES:
                continue
            if p.suffix.lower() in ALLOW_SUFFIX:
                files.append(p)
    return files


def build_index() -> List[Dict[str, str]]:
    index: List[Dict[str, str]] = []
    for fp in collect_files():
        try:
            raw = fp.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue

        text = clean_text(raw)
        if not text:
            continue

        if fp.suffix.lower() == ".md":
            hints = extract_image_hints_from_md(text)
            if hints:
                text += "\n\n" + "\n".join(hints)

        chunks = split_chunks(text)
        for idx, chunk in enumerate(chunks):
            index.append(
                {
                    "file": str(fp.as_posix()),
                    "chunk_id": idx,
                    "content": chunk,
                }
            )
    return index


def main() -> None:
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    index = build_index()
    OUT_FILE.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Indexed {len(index)} chunks -> {OUT_FILE}")


if __name__ == "__main__":
    main()
