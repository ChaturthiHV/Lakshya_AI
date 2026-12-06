"""Read any uploaded calendar / timetable file: PDF, Word, Excel, CSV, ICS or a photo / scan (printed or handwritten).

The output is always the same shape so callers do not care about the format:
    DocContent(text=<text we could read directly>, images=[(jpeg_bytes, "image/jpeg"), ...], kind=..., ocr_text=...)

* text PDFs, .docx and spreadsheets give clean text (tables keep their rows and columns).
* scanned PDFs, phone photos and screenshots give cleaned-up page images that a vision model reads
  (handwriting included). Photos are rotated upright from EXIF, flattened and sharpened first.
* Tesseract OCR (if installed) gives a plain-text backup for printed pages when the AI is off or fails.
Everything happens in memory; nothing is stored.
"""
from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from typing import Optional

log = logging.getLogger(__name__)

MAX_BYTES = 12 * 1024 * 1024
MAX_PDF_PAGES = 4
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif", ".gif")
SHEET_EXT = (".xlsx", ".xlsm", ".xls")
WORD_EXT = (".docx", ".docm")
SUPPORTED_LABEL = "PDF, Word (.docx), Excel (.xlsx/.xls), CSV, ICS, or a photo/scan (JPG, PNG, WEBP, HEIC)"

try:  # phone photos are often HEIC; optional dependency
    from pillow_heif import register_heif_opener

    register_heif_opener()
except Exception:  # pragma: no cover
    pass


class UnsupportedDocument(ValueError):
    pass


@dataclass
class DocContent:
    kind: str  # pdf | pdf_scanned | docx | sheet | csv | ics | image
    text: str = ""
    images: list[tuple[bytes, str]] = field(default_factory=list)
    ocr_text: str = ""
    grids: list[list[list[str]]] = field(default_factory=list)  # tables as rows of cells (Word tables, sheets, PDF tables, CSV)
    raw: bytes = b""
    notes: list[str] = field(default_factory=list)

    @property
    def any_text(self) -> str:
        return (self.text or "").strip() or (self.ocr_text or "").strip()


# ---------------------------------------------------------------- images

def prepare_image(data: bytes, max_side: int = 2400) -> tuple[bytes, str]:
    """Make a phone photo / scan easier to read: upright, RGB, sensible size, better contrast."""
    from PIL import Image, ImageEnhance, ImageOps

    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception as ex:
        raise UnsupportedDocument("That image could not be opened. Try a JPG or PNG.") from ex
    try:
        im = ImageOps.exif_transpose(im)  # photos taken sideways
    except Exception:
        pass
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        rgba = im.convert("RGBA")
        bg.paste(rgba, mask=rgba.split()[-1])
        im = bg
    else:
        im = im.convert("RGB")
    w, h = im.size
    longest = max(w, h)
    if longest > max_side:
        r = max_side / longest
        im = im.resize((int(w * r), int(h * r)), Image.LANCZOS)
    elif longest < 1200:  # small screenshots: enlarge so thin text is legible
        r = 1600 / longest
        im = im.resize((int(w * r), int(h * r)), Image.LANCZOS)
    im = ImageOps.autocontrast(im, cutoff=1)
    im = ImageEnhance.Sharpness(im).enhance(1.4)
    out = io.BytesIO()
    im.save(out, format="JPEG", quality=90, optimize=True)
    return out.getvalue(), "image/jpeg"


def ocr_images(images: list[tuple[bytes, str]]) -> str:
    """Printed-text backup using Tesseract when it is installed. Returns '' when it is not."""
    try:
        import pytesseract
        from PIL import Image, ImageOps
    except Exception:
        return ""
    chunks: list[str] = []
    for data, _ in images:
        try:
            im = ImageOps.grayscale(Image.open(io.BytesIO(data)))
            chunks.append(pytesseract.image_to_string(im, config="--psm 6"))
        except Exception as ex:  # tesseract binary missing, bad image...
            log.info("OCR skipped: %s", ex)
            return "\n".join(chunks).strip()
    return "\n".join(chunks).strip()


# ---------------------------------------------------------------- PDF

def _render_pdf_pages(data: bytes, max_pages: int = MAX_PDF_PAGES, scale: float = 2.0) -> list[tuple[bytes, str]]:
    try:
        import pypdfium2 as pdfium
    except Exception:
        return []
    out: list[tuple[bytes, str]] = []
    try:
        pdf = pdfium.PdfDocument(data)
        for i in range(min(len(pdf), max_pages)):
            pil = pdf[i].render(scale=scale).to_pil()
            buf = io.BytesIO()
            pil.convert("RGB").save(buf, format="PNG")
            out.append(prepare_image(buf.getvalue()))
    except Exception as ex:
        log.info("PDF render failed: %s", ex)
    return out


def _pdf_grids(data: bytes) -> list[list[list[str]]]:
    grids: list[list[list[str]]] = []
    try:
        import pdfplumber

        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages[:MAX_PDF_PAGES]:
                for tbl in page.extract_tables() or []:
                    g = [[re.sub(r"\s*\n\s*", " / ", (c or "").strip()) for c in row] for row in tbl]
                    g = [r for r in g if any(r)]
                    if g:
                        grids.append(g)
    except Exception as ex:
        log.info("PDF table read failed: %s", ex)
    return grids


def _read_pdf(data: bytes) -> DocContent:
    from .parsers import extract_text_from_pdf_bytes

    try:
        text = extract_text_from_pdf_bytes(data)
    except Exception:
        text = ""
    real_chars = len(re.sub(r"--- Page \d+ ---|\s", "", text))
    images = _render_pdf_pages(data)
    if real_chars < 80:  # scanned / photographed PDF: no usable text layer
        doc = DocContent(kind="pdf_scanned", text="", images=images, raw=data)
        doc.ocr_text = ocr_images(images)
        if not images:
            doc.notes.append("This PDF is a scan and could not be rendered. Upload it as a photo instead.")
        return doc
    # text PDF: keep the page pictures too so the model can see the grid layout and the * marks
    return DocContent(kind="pdf", text=text, images=images, grids=_pdf_grids(data), raw=data)


# ---------------------------------------------------------------- Word

BOLD_MARK = " [BOLD]"  # appended after a bold date so the calendar reader can treat it as a holiday
_DATEISH = re.compile(
    r"\d{1,4}[./-]\d{1,2}[./-]\d{1,4}|\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}|[A-Za-z]{3,9}\.?\s+\d{1,2}", re.I
)


def _cell_text(cell) -> str:
    txt = re.sub(r"\s*\n\s*", " / ", (cell.text or "").strip())
    if txt and _DATEISH.search(txt):
        try:
            runs = [r for p in cell.paragraphs for r in p.runs if r.text.strip()]
            if runs and all(r.bold or (r.style is not None and r.style.font.bold) for r in runs):
                txt += BOLD_MARK
        except Exception:
            pass
    return txt


def _read_docx(data: bytes) -> DocContent:
    try:
        import docx  # python-docx
    except Exception as ex:
        raise UnsupportedDocument("Word files need the python-docx package on the server.") from ex
    try:
        d = docx.Document(io.BytesIO(data))
    except Exception as ex:
        raise UnsupportedDocument("That Word file could not be opened (.doc is not supported, save it as .docx).") from ex

    lines: list[str] = []
    grids: list[list[list[str]]] = []
    body = d.element.body
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    for child in body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            t = Paragraph(child, d).text.strip()
            if t:
                lines.append(t)
        elif tag == "tbl":
            tbl = Table(child, d)
            lines.append("[TABLE]")
            grid: list[list[str]] = []
            for row in tbl.rows:
                grid.append([_cell_text(c) for c in row.cells])  # merged cells repeat, which keeps columns aligned
            grid = [r for r in grid if any(r)]
            if grid:
                grids.append(grid)
            for row in tbl.rows:
                seen, cells = set(), []
                for c in row.cells:  # merged cells repeat; keep each once
                    if id(c._tc) in seen:
                        continue
                    seen.add(id(c._tc))
                    cells.append(_cell_text(c))
                if any(cells):
                    lines.append(" | ".join(cells))
            lines.append("[/TABLE]")

    images: list[tuple[bytes, str]] = []
    try:  # a photo of the timetable pasted into the document
        for rel in d.part.rels.values():
            if "image" in rel.reltype:
                try:
                    images.append(prepare_image(rel.target_part.blob))
                except UnsupportedDocument:
                    continue
                if len(images) >= MAX_PDF_PAGES:
                    break
    except Exception:
        pass
    doc = DocContent(kind="docx", text="\n".join(lines), images=images, grids=grids, raw=data)
    if not doc.text.strip() and images:
        doc.ocr_text = ocr_images(images)
    return doc


# ---------------------------------------------------------------- Excel / CSV

def _fmt_cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.date().isoformat() if v.time() == time(0, 0) else v.strftime("%Y-%m-%d %H:%M")
    if isinstance(v, date):
        return v.isoformat()
    if isinstance(v, time):
        return v.strftime("%H:%M")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return re.sub(r"\s*\n\s*", " / ", str(v).strip())


def sheet_rows(data: bytes, filename: str) -> list[tuple[str, list[list[str]]]]:
    """[(sheet name, rows)] for .xlsx/.xlsm (merged cells filled in) and .xls."""
    fname = filename.lower()
    out: list[tuple[str, list[list[str]]]] = []
    if fname.endswith((".xlsx", ".xlsm")):
        import openpyxl

        try:
            wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
        except Exception as ex:
            raise UnsupportedDocument("That Excel file could not be opened.") from ex
        for ws in wb.worksheets:
            if ws.sheet_state != "visible":
                continue
            grid = []
            for row in ws.iter_rows():
                out_row = []
                for c in row:
                    txt = _fmt_cell(c.value)
                    if txt and _DATEISH.search(txt) and getattr(c.font, "b", False):
                        txt += BOLD_MARK
                    out_row.append(txt)
                grid.append(out_row)
            # a merged lab block (e.g. 2 periods wide) should read the same in every cell it covers
            for rng in ws.merged_cells.ranges:
                try:
                    val = grid[rng.min_row - 1][rng.min_col - 1]
                except IndexError:
                    continue
                for r in range(rng.min_row - 1, min(rng.max_row, len(grid))):
                    for c in range(rng.min_col - 1, min(rng.max_col, len(grid[r]))):
                        grid[r][c] = val
            grid = [r for r in grid if any(x for x in r)]
            if grid:
                out.append((ws.title, grid))
    else:
        import pandas as pd

        try:
            sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None, dtype=object)
        except Exception as ex:
            raise UnsupportedDocument("That Excel file could not be opened.") from ex
        for name, df in sheets.items():
            grid = [[_fmt_cell(None if pd.isna(v) else v) for v in row] for row in df.itertuples(index=False)]
            grid = [r for r in grid if any(x for x in r)]
            if grid:
                out.append((str(name), grid))
    return out


def _read_sheet(data: bytes, filename: str) -> DocContent:
    parts = []
    grids = []
    for name, grid in sheet_rows(data, filename):
        parts.append(f"[SHEET {name}]")
        parts.extend(" | ".join(r).rstrip(" |") for r in grid[:200])
        grids.append(grid)
    return DocContent(kind="sheet", text="\n".join(parts), grids=grids, raw=data)


def _decode_text(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="ignore")


# ---------------------------------------------------------------- entry point

def read_document(data: bytes, filename: str) -> DocContent:
    """Turn any supported upload into text and/or cleaned page images."""
    if not data:
        raise UnsupportedDocument("The file is empty.")
    if len(data) > MAX_BYTES:
        raise UnsupportedDocument(f"File exceeds {MAX_BYTES // (1024 * 1024)} MB. Compress it or upload a cropped photo.")
    fname = (filename or "").lower()
    if fname.endswith(".pdf") or data[:5] == b"%PDF-":
        return _read_pdf(data)
    if fname.endswith(WORD_EXT):
        return _read_docx(data)
    if fname.endswith(SHEET_EXT):
        return _read_sheet(data, fname)
    if fname.endswith(".csv"):
        import csv

        text = _decode_text(data)
        grid = [[c.strip() for c in r] for r in csv.reader(io.StringIO(text)) if any(c.strip() for c in r)]
        return DocContent(kind="csv", text=text, grids=[grid] if grid else [], raw=data)
    if fname.endswith(".ics"):
        return DocContent(kind="ics", text="", raw=data)
    if fname.endswith(IMAGE_EXT):
        img = prepare_image(data)
        doc = DocContent(kind="image", images=[img], raw=data)
        doc.ocr_text = ocr_images([img])
        return doc
    if fname.endswith(".doc"):
        raise UnsupportedDocument("Old .doc files are not supported. Save it as .docx or PDF and upload again.")
    raise UnsupportedDocument(f"Unsupported file type. Use {SUPPORTED_LABEL}.")
