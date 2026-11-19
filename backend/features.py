import csv, io, os, pathlib
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from rapidfuzz import fuzz
from .auth import current_user

D = pathlib.Path(__file__).resolve().parent.parent / "data"
router = APIRouter(prefix="/api")
read = lambda n: list(csv.DictReader(open(D / n)))

@router.get("/resources")
def resources(user: str = Depends(current_user)): return read("resources.csv")

@router.get("/catalog")
def catalog(user: str = Depends(current_user)):
    return {"subjects": read("subjects.csv"), "skills": [r["skill"] for r in read("skills.csv")]}

@router.get("/academics")
def academics(user: str = Depends(current_user)):
    from .main import Entry, Session
    with Session() as s:
        return [{"code": e.code, "subject": e.name, "exam_date": e.exam_date, "attended": e.attended, "total": e.total,
                 "percent": round(100 * e.attended / e.total) if e.total else None,
                 "shortage": bool(e.total) and e.attended / e.total < 0.75} for e in s.query(Entry).filter(Entry.user == user)]

class JD(BaseModel):
    text: str

@router.post("/jd")
def jd(b: JD, user: str = Depends(current_user)):
    from .main import Session, Task
    with Session() as s: done = {t.skill for t in s.query(Task).filter(Task.user == user, Task.status == "done") if t.skill}
    res = {"must": [], "good": [], "covered": []}; seen = set()
    for line in b.text.lower().splitlines():
        for sk in (r["skill"] for r in read("skills.csv")):
            if len(sk) >= 3 and sk not in seen and fuzz.partial_ratio(sk.lower(), line) >= 90:
                seen.add(sk)
                res["covered" if sk in done else "good" if any(w in line for w in ("nice", "plus", "prefer", "good to")) else "must"].append(sk)
    return res  # student reviews before anything is saved

class Chat(BaseModel):
    message: str
    consent: bool = False

@router.post("/copilot")
def copilot(b: Chat, user: str = Depends(current_user)):
    from .main import Session, Task
    with Session() as s: ts = s.query(Task).filter(Task.user == user).all()
    ctx = {"done": [t.title for t in ts if t.status == "done"], "pending": [t.title for t in ts if t.status != "done"]}  # no name, email or USN
    key = os.getenv("GEMINI_API_KEY")
    if key and b.consent:
        try:
            from google import genai
            r = genai.Client(api_key=key).models.generate_content(model=os.getenv("GEMINI_MODEL", "gemini-2.0-flash"), contents=f"You are a calm study coach. Student data: {ctx}\nQuestion: {b.message}")
            return {"reply": r.text, "ai": True}
        except Exception: pass
    nxt = ctx["pending"][0] if ctx["pending"] else "nothing, enjoy the buffer"
    return {"reply": f"{len(ctx['done'])} done, {len(ctx['pending'])} to go. Next up: {nxt}. AI help is off or busy, so this comes from your plan.", "ai": False}

COLS = {"resources": ["title", "type", "level", "hours", "skill", "url"], "skills": ["skill"], "subjects": ["code", "name", "semester", "branch"]}
OPTIONAL = {"url", "hours"}

class Imp(BaseModel):
    kind: str
    csv_text: str

@router.post("/admin/import")
def import_csv(b: Imp, user: str = Depends(current_user)):
    admins = os.getenv("ADMIN_IDS")
    if admins and user not in admins.split(","): raise HTTPException(403, "Admin access only.")
    if b.kind not in COLS: raise HTTPException(400, "Unknown kind.")
    ok, errs = [], []
    for i, r in enumerate(csv.DictReader(io.StringIO(b.csv_text)), start=2):
        miss = [c for c in COLS[b.kind] if c not in OPTIONAL and not (r.get(c) or "").strip()]
        bad = [c for c in ("semester", "hours") if c in COLS[b.kind] and r.get(c) and not r[c].replace(".", "").isdigit()]
        if miss or bad: errs.append({"row": i, "error": f"Fix: {', '.join(miss + bad)}"})
        else: ok.append({c: r.get(c, "") for c in COLS[b.kind]})
    if ok:
        with open(D / (b.kind + ".csv"), "a", newline="") as f: csv.DictWriter(f, COLS[b.kind]).writerows(ok)
    return {"added": len(ok), "errors": errs, "preview": ok[:5]}
