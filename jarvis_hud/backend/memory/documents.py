import codecs
import os
from itertools import chain
from pathlib import Path
from zipfile import ZipFile

TEXT = set(".txt .md .markdown .rst .log .py .js .jsx .ts .tsx .css .html .htm .json .xml .yaml .yml .toml .ini .sql .ps1 .psm1 .bat .cmd .sh .c .h .cpp .hpp .cs .java .kt .go .rs .rb .php .swift .vue .svelte .tex .r .lua .ipynb".split())
SUPPORTED = TEXT | {".pdf", ".docx"}
MAX_BYTES = 32 * 1024 * 1024
CHUNK = 1100


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def inventory(root: Path) -> dict[str, tuple[int, int]]:
    if is_link(root) or not root.is_dir():
        raise ValueError("Der Tresorordner ist nicht verfügbar.")
    inventory = {}

    def on_error(error):
        raise error

    for folder, dirs, names in os.walk(root, onerror=on_error, followlinks=False):
        dirs[:] = [name for name in dirs if not name.startswith(".") and not is_link(Path(folder, name))]
        for name in names:
            path = Path(folder, name)
            if name.startswith((".", "~$")) or path.suffix.casefold() not in SUPPORTED:
                continue
            try:
                if not is_link(path) and path.is_file():
                    stat = path.stat()
                    inventory[str(path)] = (stat.st_mtime_ns, stat.st_size)
            except FileNotFoundError:
                continue
    return inventory


def pieces(text):
    text = text.replace("\0", "").rstrip()
    while len(text) > CHUNK:
        end = text.rfind(" ", CHUNK // 2, CHUNK)
        end = CHUNK if end < 0 else end
        yield text[:end]
        text = text[max(1, end - 120):].lstrip()
    if text:
        yield text


def grouped(lines, unit):
    first = last = 0
    block = []
    size = 0
    for number, line in enumerate(lines, start=1):
        for part in pieces(line):
            if block and size + len(part) > CHUNK:
                yield f"{unit} {first}" + (f"–{last}" if last != first else ""), "\n".join(block)
                block, size = [], 0
            if not block:
                first = number
            block.append(part)
            last = number
            size += len(part) + 1
    if block:
        yield f"{unit} {first}" + (f"–{last}" if last != first else ""), "\n".join(block)


def text_file(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return raw.decode("utf-16")
    if b"\0" in raw:
        raise ValueError("Datei enthält Binärdaten.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace")


def read(path: Path) -> list[tuple[str, str]]:
    if is_link(path) or path.stat().st_size > MAX_BYTES:
        raise ValueError("Datei ist verlinkt oder größer als 32 MiB.")
    ext = path.suffix.casefold()
    if ext == ".pdf":
        from pypdf import PdfReader

        with path.open("rb") as file:
            pdf = PdfReader(file)
            if pdf.is_encrypted:
                raise ValueError("PDF ist verschlüsselt.")
            chunks = [(f"Seite {number}", part) for number, page in enumerate(pdf.pages, start=1)
                      for part in pieces(page.extract_text() or "")]
    elif ext == ".docx":
        from docx import Document
        from docx.text.paragraph import Paragraph

        with ZipFile(path) as archive:
            if sum(item.file_size for item in archive.infolist()) > 128 * 1024 * 1024:
                raise ValueError("DOCX ist entpackt größer als 128 MiB.")
        paragraphs = []
        chunks = []
        tables = 0
        for item in Document(path).iter_inner_content():
            if isinstance(item, Paragraph):
                paragraphs.append(item.text)
            else:
                tables += 1
                for number, row in enumerate(item.rows, start=1):
                    cells = {cell._tc: cell.text.strip() for cell in row.cells}
                    text = " | ".join(cells.values())
                    chunks.extend((f"Tabelle {tables}, Zeile {number}", part) for part in pieces(text))
        chunks = list(chain(grouped(paragraphs, "Absatz"), chunks))
    else:
        chunks = list(grouped(text_file(path).splitlines(), "Zeile"))
    if not chunks:
        raise ValueError("Kein Text extrahierbar. Bildseiten benötigen OCR.")
    if len(chunks) > 5000:
        raise ValueError("Datei ergibt mehr als 5.000 Textabschnitte.")
    return chunks
