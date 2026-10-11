import csv, datetime as dt, os, pathlib, secrets, uuid
import networkx as nx
from fastapi import Depends, FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import inspect, text, Boolean, Column, Float, Integer, String, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from .auth import current_user, hash_pw, make_token, make_verify_token, read_verify_token
from .mailer import send_verification
from .features import router, read
from planner.planner import blocked, plan, risk, why

ROOT = pathlib.Path(__file__).resolve().parent.parent
engine = create_engine(os.getenv("DATABASE_URL", "sqlite:///lakshya.db"))  # a Supabase Postgres URL works too
Session = sessionmaker(engine); Base = declarative_base()

class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True); user = Column(String, index=True); title = Column(String); type = Column(String)
    h = Column(Float); due = Column(Integer); diff = Column(Integer); pre = Column(Integer, nullable=True); skill = Column(String, nullable=True)
    status = Column(String, default="pending"); rem = Column(Float); missed = Column(Boolean, default=False); min_day = Column(Integer, default=0)

class User(Base):  # name and email live only here, never in planning tables
    __tablename__ = "users"
    id = Column(String, primary_key=True); email = Column(String, unique=True, index=True); name = Column(String)
    salt = Column(String); pw_hash = Column(String); verified = Column(Boolean, default=False); terms_at = Column(String)

class Entry(Base):  # one row per subject a student chose
    __tablename__ = "student_subjects"
    id = Column(Integer, primary_key=True); user = Column(String, index=True); code = Column(String); name = Column(String)
    difficulty = Column(Integer); exam_date = Column(String); attended = Column(Integer); total = Column(Integer)

Base.metadata.create_all(engine)

def upgrade():
    """Add columns that older databases are missing, so nobody has to delete lakshya.db after an update."""
    insp = inspect(engine)
    with engine.begin() as c:
        for t in Base.metadata.tables.values():
            have = {x["name"] for x in insp.get_columns(t.name)}
            for col in t.columns:
                if col.name not in have:
                    c.execute(text(f'ALTER TABLE {t.name} ADD COLUMN {col.name} {col.type.compile(engine.dialect)}'))
                    if t.name == "users" and col.name == "verified": c.execute(text("UPDATE users SET verified = :v"), {"v": True})
upgrade()
as_dict = lambda t: {c.name: getattr(t, c.name) for c in Task.__table__.columns}
app = FastAPI(title="Lakshya AI")
app.include_router(router)

def snapshot(s, user):
    rows = [as_dict(x) for x in s.query(Task).filter(Task.user == user).all()]
    by_id = {r["id"]: r for r in rows}; plan(rows)
    for r in rows: r["blocked"] = blocked(r, by_id); r["why"] = why(r)
    return rows

class Reg(BaseModel):
    name: str; email: str; password: str; accepted: bool = False

class Log(BaseModel):
    email: str; password: str

class Em(BaseModel):
    email: str

class Tok(BaseModel):
    token: str

class Goog(BaseModel):
    credential: str

APP_URL = lambda: os.getenv("APP_URL", "http://localhost:5173")

def mail_link(u):
    return send_verification(u.email, f"{APP_URL()}/verify?token={make_verify_token(u.id)}")

@app.post("/api/auth/register")
def register(b: Reg):
    email = b.email.strip().lower(); pw = b.password
    if not b.accepted: raise HTTPException(400, "Accept the Terms and Privacy Policy to continue.")
    if "@" not in email or not b.name.strip(): raise HTTPException(400, "Enter your full name and a valid email.")
    if len(pw) < 8 or not any(c.isalpha() for c in pw) or not any(c.isdigit() for c in pw):
        raise HTTPException(400, "Use at least 8 characters with a letter and a number.")
    with Session() as s:
        if s.query(User).filter(User.email == email).first(): raise HTTPException(409, "This email already has an account. Log in instead.")
        salt, h = hash_pw(pw); u = User(id=uuid.uuid4().hex, email=email, name=b.name.strip(), salt=salt, pw_hash=h, verified=False, terms_at=dt.datetime.utcnow().isoformat())
        s.add(u); s.commit(); emailed = mail_link(u)
    return {"verify": True, "email": email, "emailed": emailed}

@app.post("/api/auth/resend")
def resend(b: Em):
    with Session() as s:
        u = s.query(User).filter(User.email == b.email.strip().lower()).first()
        emailed = mail_link(u) if u and not u.verified else False
    return {"ok": True, "emailed": emailed}  # same reply either way, so emails are not exposed

@app.post("/api/auth/verify")
def verify(b: Tok):
    uid = read_verify_token(b.token)
    with Session() as s:
        u = s.get(User, uid)
        if not u: raise HTTPException(400, "This link is invalid or has expired. Request a new one.")
        u.verified = True; s.commit(); return {"token": make_token(u.id), "name": u.name}

@app.post("/api/auth/login")
def login(b: Log):
    with Session() as s:
        u = s.query(User).filter(User.email == b.email.strip().lower()).first()
        if not u or not secrets.compare_digest(hash_pw(b.password, u.salt)[1], u.pw_hash): raise HTTPException(401, "Email or password is incorrect.")
        if not u.verified: raise HTTPException(403, "Please verify your email first. Check your inbox.")
        return {"token": make_token(u.id), "name": u.name}

@app.post("/api/auth/google")
def google(b: Goog):
    import json, urllib.parse, urllib.request
    cid = os.getenv("GOOGLE_CLIENT_ID")
    if not cid: raise HTTPException(503, "Google sign-in is not set up on this server.")
    try: info = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode({"id_token": b.credential}), timeout=10))
    except Exception: raise HTTPException(401, "Google sign-in failed. Try again.")
    if info.get("aud") != cid or str(info.get("email_verified")).lower() != "true": raise HTTPException(401, "Google sign-in failed. Try again.")
    email = info["email"].lower()
    with Session() as s:
        u = s.query(User).filter(User.email == email).first()
        if not u:
            salt, h = hash_pw(secrets.token_hex(16)); u = User(id=uuid.uuid4().hex, email=email, name=info.get("name") or email.split("@")[0], salt=salt, pw_hash=h, verified=True, terms_at=dt.datetime.utcnow().isoformat()); s.add(u)
        else: u.verified = True
        s.commit(); return {"token": make_token(u.id), "name": u.name}

@app.get("/api/roadmap")
def roadmap(user: str = Depends(current_user)):
    with Session() as s:
        onboarded = s.query(Entry).filter(Entry.user == user).count() > 0; rows = snapshot(s, user)
    return {"tasks": rows, "risk": risk(rows), "onboarded": onboarded}

class Sub(BaseModel):
    code: str; difficulty: int = 2; exam_date: str; attended: int = 0; total: int = 0

class Onb(BaseModel):
    subjects: list[Sub]; skills: list[str] = []

@app.post("/api/onboarding")
def onboarding(b: Onb, user: str = Depends(current_user)):
    cat = {r["code"]: r for r in read("subjects.csv")}; res = read("resources.csv"); today = dt.date.today(); skipped = []
    with Session() as s:
        s.query(Task).filter(Task.user == user).delete(); s.query(Entry).filter(Entry.user == user).delete()
        for x in b.subjects:
            if x.code not in cat: raise HTTPException(400, f"Unknown subject {x.code}.")
            try: days = max(1, (dt.date.fromisoformat(x.exam_date) - today).days)
            except ValueError: raise HTTPException(400, f"Enter a valid exam date for {x.code}.")
            d = min(3, max(1, x.difficulty)); h = float(d)  # planned hours: 1, 2 or 3 by difficulty
            s.add(Entry(user=user, code=x.code, name=cat[x.code]["name"], difficulty=d, exam_date=x.exam_date, attended=x.attended, total=x.total))
            s.add(Task(user=user, title=f"Revise {cat[x.code]['name']}", type="exam" if days <= 7 else "academic", h=h, rem=h, due=days, diff=d))
        for sk in b.skills:
            r = next((r for r in res if r["skill"] == sk), None)
            if r: s.add(Task(user=user, title=f"Study: {r['title']}", type="career", h=1.0, rem=1.0, due=14, diff=1, skill=sk))
            else: skipped.append(sk)
        s.commit()
    return {"ok": True, "no_resource_yet": skipped}

class CheckIn(BaseModel):
    id: int; status: str  # done | partly | missed

@app.post("/api/checkin")
def checkin(c: CheckIn, user: str = Depends(current_user)):
    with Session() as s:
        t = s.get(Task, c.id)
        if not t or t.user != user: raise HTTPException(404, "Task not found.")
        if c.status == "done": t.status = "done"
        else:
            t.missed = True; t.min_day = min(6, t.min_day + 1)
            if c.status == "partly": t.rem = max(0.5, t.rem / 2)
        s.commit(); rows = snapshot(s, user)
    return {"tasks": rows, "risk": risk(rows), "onboarded": True}

@app.get("/api/graph")
def graph(user: str = Depends(current_user)):
    with Session() as s: rows = snapshot(s, user)
    g = nx.DiGraph(); by_id = {r["id"]: r for r in rows}
    for r in rows:
        if r["skill"]: g.add_node(r["id"])
        if r["pre"]: g.add_edge(r["pre"], r["id"])
    assert nx.is_directed_acyclic_graph(g), "Prerequisite cycle found"
    nodes = []
    for x, gen in enumerate(nx.topological_generations(g)):
        for y, i in enumerate(gen):
            r = by_id[i]; st = "done" if r["status"] == "done" else "locked" if r["blocked"] else "ready"
            nodes.append({"id": str(i), "label": r["skill"] or r["title"], "state": st, "x": x * 240, "y": y * 110})
    return {"nodes": nodes, "edges": [{"id": f"{a}-{b}", "source": str(a), "target": str(b)} for a, b in g.edges]}

dist = ROOT / "frontend" / "dist"
if dist.exists(): app.mount("/", StaticFiles(directory=dist, html=True))
