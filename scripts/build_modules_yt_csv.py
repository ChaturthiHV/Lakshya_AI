"""Turn the 'All Branches (Master)' sheet into 3 clean CSVs for the app.

    python scripts/build_modules_yt_csv.py [path/to/workbook.xlsx]

Outputs (data/modules_yt/): modules.csv, youtube_links.csv, needs_review.csv
Only semesters 3-8 are kept (the workbook currently has 5-8).
Every YouTube "link" in the workbook is a youtube.com/results?search_query=... URL, not a video; they are kept as search links.
"""
import csv, re, sys
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
SRC = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "modules_yt" / "VTU_2022_Syllabus_Workbook.xlsx"
OUT = ROOT / "data" / "modules_yt"
KEEP_SEMS = {3, 4, 5, 6, 7, 8}
CODE = re.compile(r"\b[A-Z]{2,5}\d{3}[A-Za-z]?\b")

def sem_of(s):
    m = re.match(r"\s*(\d)", str(s)); return int(m.group(1)) if m else None

def clean_name(n):
    return re.sub(r"\s*\((?:IPCC|PCC|PCCL|HSMC|Core)\)\s*$", "", str(n or "").strip())

def num(code):
    m = re.search(r"(\d{3})", code); return m.group(1) if m else None

def link_module(label, url):
    q = parse_qs(urlparse(url).query).get("search_query", [""])[0]
    m = re.search(r"Module\s*(\d)", q, re.I) or re.search(r"Module\s*(\d)", label or "", re.I)
    return int(m.group(1)) if m else None

ws = load_workbook(SRC)["All Branches (Master)"]
rows = []
for r in ws.iter_rows(min_row=5):
    v = [c.value for c in r]
    if not v[0] or not v[1]:
        continue
    links = [(str(c.value).strip(), c.hyperlink.target) for c in r[8:18] if c.value and c.hyperlink and c.hyperlink.target]
    rows.append(dict(branch=str(v[0]).strip(), sem=sem_of(v[1]), code=str(v[2]).strip(), name=clean_name(v[3]),
                     ctype=str(v[4] or ""), credits=v[5], mod=str(v[6] or "").strip(), desc=str(v[7] or "").strip(), links=links))

modules, subj_rows, review, yt = [], [], [], []
groups = {}  # (branch, sem, code-cell) -> rows
for r in rows:
    if r["sem"] in KEEP_SEMS:
        groups.setdefault((r["branch"], r["sem"], r["code"]), []).append(r)

for (br, sem, code_cell), grp in groups.items():
    single = " / " not in code_cell
    exp_no = 0
    group_subjects = []  # codes defined in this group
    for r in grp:
        m = re.match(r"Module\s*(\d)\s*:\s*(.+)$", r["mod"])
        e = re.match(r"(Experiments?\s*[\d–-]+.*)$", r["mod"])
        s = re.match(r"^([A-Z]{2,5}\d{3}[A-Za-z]?)\s*:\s*(.+?)\s*(?:\((\d+)\s*Credits?\))?$", r["mod"])
        if single and m:
            modules.append([br, sem, code_cell, r["name"], r["ctype"], "", int(m.group(1)), m.group(2).strip(), r["desc"]])
        elif single and e:
            exp_no += 1
            modules.append([br, sem, code_cell, r["name"], r["ctype"], "", exp_no, e.group(1).strip(), r["desc"]])
        elif s and not s.group(1).lower().endswith("x"):
            c = s.group(1); group_subjects.append(c)
            subj_rows.append([br, sem, c, s.group(2).strip(), r["ctype"], s.group(3) or "", "", "", r["desc"]])
        else:
            review.append([br, sem, code_cell, "row skipped (grouped or elective placeholder)", r["mod"]])
    # subject credits for single-code groups = first row credits
    if single and grp[0]["credits"] not in (None, "", 0):
        for m_ in modules:
            if m_[0] == br and m_[1] == sem and m_[2] == code_cell:
                m_[5] = int(grp[0]["credits"])
    # ---- YouTube links (dedupe per group by url) ----
    seen = set()
    for r in grp:
        for label, url in r["links"]:
            if url in seen:
                continue
            seen.add(url)
            if "youtube.com/results" not in url:
                review.append([br, sem, code_cell, "non-search link ignored", url]); continue
            if single:
                yt.append([br, sem, code_cell, link_module(label, url), label, url])
            else:
                q = parse_qs(urlparse(url).query).get("search_query", [""])[0]
                found = {num(c) for c in CODE.findall(q + " " + label)}
                cands = [c for c in group_subjects if num(c) in found]
                if len(cands) == 1:
                    yt.append([br, sem, cands[0], link_module(label, url), label, url])
                else:
                    review.append([br, sem, code_cell, "YT link not tied to one subject (generic or shared)", f"{label} | {url}"])

def w(name, header, data):
    with (OUT / name).open("w", newline="", encoding="utf-8") as f:
        cw = csv.writer(f); cw.writerow(header); cw.writerows(data)
w("modules.csv", ["branch","semester","subject_code","subject_name","course_type","credits","module_no","module_title","description"], modules + subj_rows)
w("youtube_links.csv", ["branch","semester","subject_code","module_no","label","url"], yt)
w("needs_review.csv", ["branch","semester","code_cell","issue","detail"], review)
print(len(modules), "module rows;", len(subj_rows), "subject-level rows;", len(yt), "YT links;", len(review), "to review")
