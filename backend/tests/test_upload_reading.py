"""Calendar / timetable uploads: PDF, Word, Excel, CSV and photos are read into the same review rows."""
import asyncio
import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.services import doc_reader as dr
from app.services import upload_pipeline as up
from app.services.timetable_parse import normalize_slots, parse_range, parse_time, slots_from_grids

GRID = [
    ["Day", "9:00-10:00", "10:00-11:00", "11:00-11:15", "11:15-12:15", "2:00-3:00", "3:00-4:00"],
    ["Mon", "DBMS", "CN", "TEA", "OS", "B1: DBMS Lab / B2: CN Lab", "B1: DBMS Lab / B2: CN Lab"],
    ["Tue", "SE", "", "TEA", "DBMS", "Mentor", "Mentor"],
    ["Wed", "CN", "OS", "TEA", "SE", "", ""],
]


def _xlsx(grid):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    for r in grid:
        ws.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


def _docx(grid):
    import docx

    d = docx.Document()
    d.add_paragraph("Class timetable")
    t = d.add_table(rows=len(grid), cols=len(grid[0]))
    for i, r in enumerate(grid):
        for j, c in enumerate(r):
            t.cell(i, j).text = c
    b = io.BytesIO()
    d.save(b)
    return b.getvalue()


def _png(grid, rotate=0):
    im = Image.new("RGB", (1500, 80 + 60 * len(grid)), "white")
    dr_ = ImageDraw.Draw(im)
    try:
        f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 22)
    except Exception:
        f = ImageFont.load_default()
    for i, r in enumerate(grid):
        for j, c in enumerate(r):
            dr_.text((20 + j * 200, 40 + i * 60), c, fill="black", font=f)
    if rotate:
        im = im.rotate(rotate, expand=True)
    b = io.BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()


def _check(slots):
    assert all(s["valid"] for s in slots)
    got = {(s["day_label"], s["start_time"], s["end_time"], s["label"], s["lab_batch"]) for s in slots}
    assert ("Mon", "09:00", "10:00", "DBMS", None) in got
    assert ("Mon", "14:00", "16:00", "DBMS Lab", "B1") in got
    assert ("Mon", "14:00", "16:00", "CN Lab", "B2") in got
    assert ("Tue", "14:00", "16:00", "Mentor", None) in got
    assert not any(s["label"].upper() == "TEA" for s in slots)


def test_time_parsing():
    assert parse_time("1.30pm") == "13:30" and parse_time("9") == "09:00" and parse_time("0930") == "09:30"
    assert parse_range("12:15-1:15") == ("12:15", "13:15") and parse_range("9 to 10 AM") == ("09:00", "10:00")
    assert parse_range("hello") is None


@pytest.mark.parametrize("make,name", [(_xlsx, "t.xlsx"), (_docx, "t.docx")])
def test_excel_and_word_grid_read_exactly_without_ai(make, name):
    res = asyncio.run(up.timetable_from_upload(make(GRID), name, ai_enabled=False))
    assert res["method"] == "grid"
    _check(res["slots"])


def test_csv_list_and_transposed_grid():
    csv_bytes = b"day,start_time,end_time,label\nMon,9:00,10:00,DBMS\nTue,10:00,11:00,CN\nFri,2:00 PM,3:00 PM,OS\n"
    res = asyncio.run(up.timetable_from_upload(csv_bytes, "t.csv", False))
    assert res["method"] == "table" and len(res["slots"]) == 3 and res["slots"][2]["start_time"] == "14:00"
    t = [list(c) for c in zip(*GRID)]
    raw, how = slots_from_grids([t])
    assert how == "grid" and len(raw) >= 8


def test_bad_rows_are_flagged_not_saved():
    s = normalize_slots([{"day": "Funday", "start_time": "9", "end_time": "8:00", "label": ""}])[0]
    assert not s["valid"] and s["confidence"] == "low" and len(s["errors"]) >= 2


def test_image_is_cleaned_upright_and_sent_to_vision(monkeypatch):
    seen = {}

    async def fake_ai(ai_enabled, raw_text="", images=None):
        seen["images"] = images
        seen["text"] = raw_text
        return [{"day": "Mon", "start_time": "9:00", "end_time": "10:00", "label": "DBMS"}]

    monkeypatch.setattr(up, "extract_timetable_with_ai", fake_ai)
    res = asyncio.run(up.timetable_from_upload(_png(GRID, rotate=0), "photo.jpg", True))
    assert res["method"] == "ai" and res["slots"][0]["start_time"] == "09:00"
    assert seen["images"] and seen["images"][0][1] == "image/jpeg"
    assert any("photo" in n for n in res["notes"])


def test_ai_off_gives_clear_note_for_photos():
    res = asyncio.run(up.timetable_from_upload(_png(GRID), "x.png", False))
    assert res["slots"] == [] and any("AI" in n for n in res["notes"])


def test_scanned_pdf_is_rendered_to_images():
    im = Image.open(io.BytesIO(_png(GRID))).convert("RGB")
    b = io.BytesIO()
    im.save(b, format="PDF")
    doc = dr.read_document(b.getvalue(), "scan.pdf")
    assert doc.kind == "pdf_scanned" and doc.images


def test_calendar_from_excel_table_needs_no_ai():
    grid = [["Event", "Date", "Type"], ["Commencement of Classes", "09-02-2026", "semester start or end"], ["Holi", "14-03-2026", "holiday"]]
    rows, text, notes = asyncio.run(up.calendar_rows_from_upload(_xlsx(grid), "cal.xlsx", False))
    assert [r["title"] for r in rows] == ["Commencement of Classes", "Holi"] and rows[1]["start_date"] == "2026-03-14"


def test_unsupported_and_old_doc():
    with pytest.raises(dr.UnsupportedDocument):
        dr.read_document(b"abc", "a.doc")
    with pytest.raises(dr.UnsupportedDocument):
        dr.read_document(b"abc", "a.xyz")
