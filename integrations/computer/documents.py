"""Reading supported documents (text, code, Word, PDF)."""
import os

TEXT_EXT = {".txt", ".md", ".py", ".json", ".csv", ".log", ".html", ".htm", ".css", ".js",
            ".c", ".h", ".cpp", ".ini", ".yaml", ".yml", ".xml", ".bat"}
MAX_BYTES = 5 * 1024 * 1024


class DocumentError(Exception):
    pass


def read_document(path, max_chars=12000):
    """Return (text, was_truncated)."""
    if os.path.getsize(path) > MAX_BYTES:
        raise DocumentError("That file is larger than 5 MB, so I will not read it.")
    ext = os.path.splitext(path)[1].lower()
    if ext in TEXT_EXT:
        with open(path, "rb") as f:
            text = f.read(max_chars * 4).decode("utf-8", errors="replace")
    elif ext == ".docx":
        try:
            import docx
        except ImportError:
            raise DocumentError("To read Word files, run: pip install python-docx")
        try:
            text = "\n".join(p.text for p in docx.Document(path).paragraphs)
        except Exception:
            raise DocumentError("I could not read that Word file.")
    elif ext == ".pdf":
        try:
            from pypdf import PdfReader
        except ImportError:
            raise DocumentError("To read PDF files, run: pip install pypdf")
        try:
            reader = PdfReader(path)
            text = "\n".join((page.extract_text() or "") for page in reader.pages[:30])
        except Exception:
            raise DocumentError("I could not read that PDF (it may be encrypted or a scan).")
        if not text.strip():
            raise DocumentError("That PDF has no readable text (it may be a scanned image).")
    else:
        raise DocumentError(f"I cannot read {ext or 'this'} files yet. "
                            "I support text, code, .docx and .pdf.")
    text = text.replace("\r\n", "\n").strip()
    return text[:max_chars], len(text) > max_chars
