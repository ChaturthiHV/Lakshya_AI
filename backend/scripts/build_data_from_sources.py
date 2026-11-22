"""Turn the author's working files into the CSVs that scripts/import_csv.py reads.

    cd backend
    python -m scripts.build_data_from_sources \
        --skills skills_expanded.csv --goals career_goals_expanded.csv --goal-skills career_goal_skills.csv \
        --prereqs prerequisites.csv --subject-skills subject_skill_map.csv \
        --syllabus VTU_Syllabus_Modules.xlsx --youtube VTU_YouTube_Links.xlsx [--out ../data]

Needs openpyxl (only this script; the app does not). Output is deterministic, so re-running overwrites the same files.
Nothing is invented: a value that is not in the inputs is left blank, defaulted as stated below, or the row is skipped
and listed in data/BUILD_REPORT.md.

Decisions baked in (change the constants if the team decides otherwise):
  * Branch codes follow the CSVs (AIDS, CIVIL); the workbooks' "AI&DS" and "Civil" are renamed.
  * subject_id = "<BRANCH>-<code>". Shared first-year codes such as 1BAIA103/203 become two subjects (sem 1 and sem 2).
  * credits are not in any input, so they are written as 0, which the planner reads as "unknown".
  * Rows with no URL keep their "Gap-fill ..." label; rows with no label at all are given a generic one.
    date_checked for those rows is the date they were labelled (GAP_FILL_LABEL_DATE), not a verification date.
  * Every YouTube link in the workbook is a YouTube *search* URL, not one video. Loaded as link_type youtube_search*,
    level "beginner" (a stated default, not a judgement), source_url = the search URL itself.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path

import openpyxl

GAP_FILL_LABEL_DATE = "2026-11-22"
GENERIC_GAP_FILL = "Gap-fill: author-assigned, no external source (not web-verified)"
VTU_SCHEME_URL = "https://vtu.ac.in/b-e-scheme-syllabus/"
VTU_SCHEME_DATE = "2026-11-21"  # the check date the author's own subject_skill_map rows give for this page
SCHEME_YEAR = 2025
LOAD_DATE = GAP_FILL_LABEL_DATE
DEFAULT_LINK_LEVEL = "beginner"

BRANCH_RENAME = {"AI&DS": "AIDS", "Civil": "CIVIL"}
BRANCH_NAMES = {
    "CSE": "Computer Science and Engineering",
    "ISE": "Information Science and Engineering",
    "AIML": "Artificial Intelligence and Machine Learning",
    "AIDS": "Artificial Intelligence and Data Science",
    "CSD": "Computer Science and Design",
    "CSBS": "Computer Science and Business Systems",
    "ECE": "Electronics and Communication Engineering",
    "ME": "Mechanical Engineering",
    "CIVIL": "Civil Engineering",
}
SRC = ["source_url", "source_name", "date_checked"]


def read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [{k: (v or "").strip() for k, v in r.items()} for r in csv.DictReader(f)]


def write_csv(path: Path, columns: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def fix_source(r: dict, counts: Counter, kind: str) -> dict:
    """Make sure the three source columns are importable without inventing a link."""
    r = dict(r)
    if r.get("source_url"):
        counts[f"{kind}: with source link"] += 1
        return r
    if not r.get("source_name"):
        r["source_name"] = GENERIC_GAP_FILL
        counts[f"{kind}: unlabelled, generic gap-fill label added"] += 1
    else:
        counts[f"{kind}: gap-fill label kept"] += 1
    if not r.get("date_checked"):
        r["date_checked"] = GAP_FILL_LABEL_DATE
    return r


def sheet_rows(path: Path, sheet: str, first_col: str) -> list[dict]:
    wb = openpyxl.load_workbook(path)  # not read_only: we need cell hyperlinks
    ws = wb[sheet]
    rows = list(ws.iter_rows())
    hdr = next(i for i, r in enumerate(rows) if r and r[0].value == first_col)
    names = [c.value for c in rows[hdr]]
    out = []
    for r in rows[hdr + 1:]:
        if not any(c.value for c in r):
            continue
        d = {}
        for n, c in zip(names, r):
            d[n] = c.value
            if c.hyperlink is not None and c.hyperlink.target:
                d[f"{n}#url"] = c.hyperlink.target
        out.append(d)
    return out


def expand_code(code: str, sem_text: str) -> list[tuple[str, int]]:
    """'1BAIA103/203' with 'Sem 1 / Sem 2' -> [('1BAIA103', 1), ('1BAIA203', 2)]."""
    sems = [int(x) for x in re.findall(r"\d+", sem_text)]
    if "/" not in code:
        return [(code, sems[0])]
    first, second = code.split("/")
    parts = [first, first[: len(first) - len(second)] + second]
    return list(zip(parts, sems[:2]))


def is_lab(name: str) -> bool:
    return bool(re.search(r"\blab(oratory)?\b", name, re.I))


def module_numbers(labels: list[str]) -> list[int]:
    """'Module 1'..'Module 5' keep their numbers; 'Lab', 'All Modules', 'DMS-1' ... are numbered in file order."""
    nums = [re.fullmatch(r"Module (\d+)", l.strip()) for l in labels]
    if all(nums) and len({int(m.group(1)) for m in nums}) == len(nums):
        return [int(m.group(1)) for m in nums]
    return list(range(1, len(labels) + 1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("skills", "goals", "goal-skills", "prereqs", "subject-skills", "syllabus", "youtube"):
        ap.add_argument(f"--{a}", required=True, type=Path)
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[2] / "data")
    a = ap.parse_args()
    out: Path = a.out
    counts: Counter = Counter()
    report: list[str] = []

    # ---- skills, career goals, goal-skill links, prerequisites: same columns plus a clean source
    skills = [fix_source(r, counts, "skills") for r in read_csv(a.skills)]
    write_csv(out / "skills/skills.csv", ["skill_id", "name", "category", *SRC, "skill_type", "branches"], skills)

    goals = []
    for r in read_csv(a.goals):
        r = fix_source(r, counts, "career_goals")
        r["branches"] = "|".join(b for b in r["branches"].split(";") if b)
        goals.append(r)
    write_csv(out / "skills/career_goals.csv", ["goal_id", "name", "description", "branches", *SRC, "goal_type"], goals)

    cgs = [fix_source(r, counts, "career_goal_skills") for r in read_csv(a.goal_skills)]
    write_csv(out / "skills/career_goal_skills.csv", ["goal_id", "skill_id", "target_level", "importance", *SRC], cgs)

    pre = [fix_source(r, counts, "prerequisites") for r in read_csv(a.prereqs)]
    write_csv(out / "graphs/prerequisites.csv", ["skill_id", "prerequisite_id", *SRC, "min_level"], pre)

    # ---- subjects: workbook rows first, then anything only the subject_skill_map knows (e.g. semester 8)
    syl = sheet_rows(a.syllabus, "All Branches", "Branch")
    ssm = read_csv(a.subject_skills)
    subjects: dict[str, dict] = {}

    def add_subject(branch: str, code: str, name: str, sem: int, source: dict) -> str:
        sid = f"{branch}-{code}"
        if sid not in subjects:
            subjects[sid] = {
                "subject_id": sid, "code": code, "name": name, "credits": 0, "type": "lab" if is_lab(name) else "theory",
                "scheme_year": SCHEME_YEAR, "branch_code": branch, "branch_name": BRANCH_NAMES[branch], "semester": sem, **source,
            }
        return sid

    wb_source = {"source_url": VTU_SCHEME_URL, "source_name": "VTU 2025 scheme: subject and module list from the author's syllabus workbook", "date_checked": VTU_SCHEME_DATE}
    for r in syl:
        branch = BRANCH_RENAME.get(r["Branch"], r["Branch"])
        for code, sem in expand_code(r["Subject Code"], r["Semester"]):
            add_subject(branch, code, r["Subject Name"], sem, wb_source)
    ssm_only = 0
    for r in ssm:
        sid = f"{r['branch']}-{r['subject_code']}"
        if sid not in subjects:
            ssm_only += 1
            add_subject(r["branch"], r["subject_code"], r["subject_name"], int(r["semester"]),
                        {k: r[k] for k in SRC} | {"source_name": r["source_name"]})
    write_csv(out / "vtu/scheme_subjects.csv",
              ["subject_id", "code", "name", "credits", "type", "scheme_year", "branch_code", "branch_name", "semester", *SRC],
              sorted(subjects.values(), key=lambda s: (s["branch_code"], s["semester"], s["code"])))

    # ---- modules
    by_subject: dict[str, list[dict]] = defaultdict(list)
    for r in syl:
        branch = BRANCH_RENAME.get(r["Branch"], r["Branch"])
        for code, _ in expand_code(r["Subject Code"], r["Semester"]):
            by_subject[f"{branch}-{code}"].append(r)
    modules, label_to_no = [], {}
    for sid, rs in by_subject.items():
        nums = module_numbers([str(r["Module Number"]) for r in rs])
        for r, n in zip(rs, nums):
            label_to_no[(sid, str(r["Module Number"]).strip())] = n
            modules.append({"subject_id": sid, "module_no": n, "title": str(r["Module Name"]).strip(), **wb_source})
    write_csv(out / "vtu/modules.csv", ["subject_id", "module_no", "title", *SRC], modules)

    # ---- subject -> skill map (link_strength and confidence are kept as extra columns)
    skill_ids = {s["skill_id"] for s in skills}
    ssm_rows, ssm_skipped = [], 0
    for r in ssm:
        if r["skill_id"] not in skill_ids:
            ssm_skipped += 1
            continue
        ssm_rows.append({"subject_id": f"{r['branch']}-{r['subject_code']}", "skill_id": r["skill_id"],
                         **{k: r[k] for k in SRC}, "link_strength": r["link_strength"], "confidence": r["confidence"]})
    write_csv(out / "skills/subject_skill_map.csv",
              ["subject_id", "skill_id", *SRC, "link_strength", "confidence"], ssm_rows)

    # ---- subject links: every URL in the YouTube workbook is a search page
    links: dict[str, dict] = {}
    skipped_codes: Counter = Counter()

    def add_link(code: str, module_no, title: str, url: str, link_type: str) -> None:
        lid = "yt-" + hashlib.sha1(f"{code}|{module_no}|{url}".encode()).hexdigest()[:12]
        links.setdefault(lid, {
            "link_id": lid, "subject_code": code, "module_no": module_no if module_no else "", "title": title[:300], "url": url,
            "link_type": link_type, "provider_or_channel": "YouTube search", "level": DEFAULT_LINK_LEVEL, "language": "", "duration_min": "",
            "source_url": url, "source_name": "YouTube search link from the author's VTU YouTube workbook (search results, not a reviewed video)",
            "date_checked": LOAD_DATE,
        })

    known_codes = {s["code"] for s in subjects.values()}
    for r in sheet_rows(a.youtube, "All Links", "Branch"):
        branch = BRANCH_RENAME.get(r["Branch"], r["Branch"])
        url = r.get("YouTube Link#url")
        if not url:
            continue
        for code, _ in expand_code(r["Subject Code"], r["Semester"]):
            if code not in known_codes:
                skipped_codes[(branch, code)] += 1
                continue
            n = label_to_no.get((f"{branch}-{code}", str(r["Module"]).strip()))
            add_link(code, n, r["Module Topic"], url, "youtube_search")
    kinds = {"Playlists Search": ("Playlists", "youtube_search_playlists"),
             "Full Course / One-Shot": ("Full course", "youtube_search_full_course"),
             "PYQ Solutions": ("Question paper solutions", "youtube_search_pyq")}
    for r in sheet_rows(a.youtube, "Subject Playlists", "Branch"):
        for col, (label, ltype) in kinds.items():
            url = r.get(f"{col}#url")
            if not url:
                continue
            for code, _ in expand_code(r["Subject Code"], r["Semester"]):
                if code in known_codes:
                    add_link(code, None, f"{label}: {r['Subject Name']}", url, ltype)
                else:
                    skipped_codes[(BRANCH_RENAME.get(r["Branch"], r["Branch"]), code)] += 1

    # verified course playlists: matched to subjects by exact name (or "<name> (Online)")
    vp_ws = openpyxl.load_workbook(a.youtube)["Verified Playlists"]
    vp_rows = [r for r in vp_ws.iter_rows(values_only=True)]
    vp_hdr = next(i for i, r in enumerate(vp_rows) if r and r[0] == "Subject")
    vp_unmatched = set()
    for subj, src_label, url in (r[:3] for r in vp_rows[vp_hdr + 1:] if r and r[0]):
        codes = sorted({s["code"] for s in subjects.values() if s["name"] == subj or s["name"].startswith(subj + " (")})
        if not codes:
            vp_unmatched.add(subj)
        for code in codes:
            lid = "vp-" + hashlib.sha1(f"{code}|{url}".encode()).hexdigest()[:12]
            links[lid] = {
                "link_id": lid, "subject_code": code, "module_no": "", "title": f"{subj}: {src_label}"[:300], "url": url,
                "link_type": "course_playlist", "provider_or_channel": src_label.split(" ")[0], "level": DEFAULT_LINK_LEVEL,
                "language": "", "duration_min": "", "source_url": url,
                "source_name": "Author's 'Verified Playlists' sheet (NPTEL / Class Central); date is the load date, not re-checked by this script",
                "date_checked": LOAD_DATE,
            }
    write_csv(out / "links/subject_links.csv",
              ["link_id", "subject_code", "module_no", "title", "url", "link_type", "provider_or_channel", "level", "language", "duration_min", *SRC],
              sorted(links.values(), key=lambda l: (l["subject_code"], str(l["module_no"]).zfill(3), l["link_id"])))

    # ---- report
    report += ["# Build report (generated by scripts/build_data_from_sources.py)", ""]
    report += ["## Rows written", ""]
    for name, n in [("skills", len(skills)), ("career_goals", len(goals)), ("career_goal_skills", len(cgs)), ("prerequisites", len(pre)),
                    ("subjects", len(subjects)), ("subject_modules", len(modules)), ("subject_skill_map", len(ssm_rows)), ("subject_links", len(links))]:
        report.append(f"- {name}: {n}")
    report += ["", "## Where the source columns came from", ""]
    report += [f"- {k}: {v}" for k, v in sorted(counts.items())]
    report += ["", "## Things to know", ""]
    report.append(f"- {ssm_only} subjects exist only in subject_skill_map (for example semester 8 internships) and have no modules.")
    report.append(f"- {ssm_skipped} subject_skill_map rows skipped because their skill_id is not in skills.")
    report.append(f"- credits are 0 for all {len(subjects)} subjects (not in any input); the planner treats 0 as unknown.")
    report.append(f"- Links skipped because the workbook lists a subject that is not in the subject list: {sum(skipped_codes.values())} rows across {len(skipped_codes)} subject codes.")
    for (b, c), n in sorted(skipped_codes.items())[:40]:
        report.append(f"    - {b} {c}: {n} links")
    if vp_unmatched:
        report.append("- Verified playlists with no matching subject name: " + ", ".join(sorted(vp_unmatched)))
    (out / "BUILD_REPORT.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print("\n".join(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
