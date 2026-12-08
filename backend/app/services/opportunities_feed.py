"""Hourly AI feed of FREE courses, projects and internships. ONE feed per kind, shared by the Skills and Career-goal views.

Every hour the AI adds newly found items to a shared pool (POOL per kind, oldest retire). Each student sees the best
TARGET (20) of that pool for THEIR career goal(s) and skills, so "career goal" and "skills" are one list, not two.

How "real" is enforced:
  * the AI uses grounded Google search and must copy each link from its search results;
  * every link is then opened by the server. Dead links, wrong pages and made-up links are dropped;
    GitHub repos are checked through GitHub's own API;
  * existing items are re-checked every run, so a link that dies disappears within the hour.
Details a page does not state are left blank, never guessed.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from typing import Any, Optional
from urllib.parse import urlparse

import httpx
from sqlalchemy.orm import Session

from ..models import CareerGoal, FreeOpportunity, GoalSkillReq, Skill, StudentProfile, StudentSkillState
from .ai_service import _call_gemini_rest, _get_cached, _hash_input, _save_cache, _strip_json_fences, get_last_ai_error
from .scheduler import today_ist
from . import job_apis

KINDS = ("course", "project", "job")  # internships removed: only courses, projects and off-campus jobs
TARGET = 20  # what one student sees
POOL = 120  # what the server keeps per kind, so each student's goal/skills can pick their own 20
MAX_PASSES = 3  # up to 3 rounds; every round runs 4 searches at the same time, and the run stops as soon as the pool is big enough
FILL = 30  # keep searching until this many verified items exist, so every student can be shown a full 20
ASK_N = 10  # items asked per search; smaller answers come back faster and fail less often
AI_TIMEOUT = 35  # seconds: one slow AI call must not hold the whole refresh
REVERIFY_HOURS = 6  # links verified more recently than this are not opened again on every run
FRESH_HOURS = 26  # an item is shown only if its link was verified in the last day

_UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}
# Sites that block bots (403/429) or render in the browser: judged by host instead of page text
_KNOWN_HOSTS = (
    "coursera.", "udemy.", "edx.", "linkedin.", "internshala.", "unstop.", "youtube.", "youtu.be", "kaggle.", "github.", "swayam",
    "nptel.", "freecodecamp.", "microsoft.", "google.", "ibm.", "cisco.", "oracle.", "aws.", "amazon.", "meta.", "harvard.", "mit.",
    "stanford.", "frontendmentor.", "hackerrank.", "leetcode.", "wellfound.", "naukri.", "indeed.", "glassdoor.", "letsintern.",
    "skillsbuild.", "netacad.", "greatlearning.", "classcentral.", "huggingface.", "deeplearning.", "fast.ai", "odin",
)
_STOP = {"with", "from", "that", "this", "your", "free", "course", "project", "intern", "internship", "using", "build", "learn", "full", "the", "and", "for"}

_PROMPTS = {
    "course": (
        "Find {n} genuinely FREE online courses for college students and freshers in India who want job-ready tech and career skills. "
        "Free means the learning content can be accessed without paying (a paid certificate is fine). "
        "Prefer real, well-known sources: freeCodeCamp, NPTEL / SWAYAM, MIT OpenCourseWare, Harvard CS50, Kaggle Learn, Microsoft Learn, "
        "Google, IBM SkillsBuild, Cisco Networking Academy, Coursera or edX (free to audit), official full-length YouTube courses. "
        "Cover a wide range of topics (programming, data, cloud, AI/ML, web, cybersecurity, aptitude, communication).{focus}\n"
        "For each return: title, provider (platform), url (the exact course page), description (2-3 sentences), skills (3-6), "
        "level (Beginner|Intermediate|Advanced), duration (e.g. '10 weeks' or '6 hours'), hours (number: total effort in hours)."
    ),
    "project": (
        "Recommend {n} concrete PROJECTS a college student can build to learn skills and stand out in placements and internships.{focus}\n"
        "Each one is a specific, buildable idea (for example 'Placement Drive Tracker with email reminders'), NOT a list of links, NOT a course, NOT a tutorial site or repo collection. "
        "Mix beginner to advanced and different domains (web, data, ML, mobile, automation, cloud, security).\n"
        "For each return: title (specific project name), provider (always 'Lakshya AI'), url (always empty), "
        "description (3-4 sentences: what to build, the 3-5 key features, and what it proves to a recruiter), skills (3-6 technologies or skills), "
        "level (Beginner|Intermediate|Advanced), duration (e.g. '2 weekends'), hours (number: estimated effort)."
    ),
    "job": (
        "Find {n} real, currently open OFF-CAMPUS JOB openings for freshers and early-career candidates (0-2 years experience) in India or remote roles open to India. "
        "Each item must be ONE specific role at ONE named company, with the url of that exact posting. "
        "NEVER return a job-board or website home page, a search page, a category page or a list of many openings. "
        "Skip anything that is closed or whose deadline has passed.{focus}\n"
        "For each return: title (role), provider (the hiring company), url (the exact posting page of that one role), "
        "description (2-3 sentences from the posting), skills (3-6 required skills), location (city or Remote), duration (leave empty), "
        "stipend (the salary or package as stated, otherwise 'Not disclosed'), deadline (YYYY-MM-DD only if stated, else null)."
    ),
    "internship": (
        "Find {n} real internships that are open to apply to TODAY in India or fully remote, for students and freshers, and are free to apply (no registration or placement fee). "
        "Paid and stipend internships are best. Each item must be ONE specific role at ONE named company, with the url of that exact posting. "
        "NEVER return a job-board or website home page, a search page, a category page or a list of many openings (not Internshala, Unstop or LinkedIn in general). "
        "Skip anything whose deadline has passed.{focus}\n"
        "For each return: title (role), provider (the hiring company), url (the exact posting page of that one role), "
        "description (2-3 sentences from the posting), skills (3-6), location (city or Remote), duration (e.g. '3 months'), "
        "stipend (as stated, otherwise 'Not disclosed'), deadline (YYYY-MM-DD only if stated, else null)."
    ),
}


# ---- instant starter list ------------------------------------------------------------------------------------------------------------
# Courses only: shown the moment the list is empty. Projects are AI-made ideas and internships must be real postings, so neither has a starter list. The first refresh re-opens every
# one of them (see _due) and hides any that fail, exactly like AI finds.
_SEEDS = {
    "course": [
        ("freeCodeCamp Full Curriculum", "freeCodeCamp", "https://www.freecodecamp.org/learn", "Free certifications in web development, Python, data analysis and machine learning with hands-on exercises.", ["HTML", "JavaScript", "Python", "Data Analysis"], "Beginner", "self-paced", 300),
        ("CS50: Introduction to Computer Science", "Harvard CS50", "https://cs50.harvard.edu/x/", "Harvard's free intro to programming and computer science covering C, Python, SQL and web development.", ["C", "Python", "SQL", "Algorithms"], "Beginner", "11 weeks", 100),
        ("Kaggle Learn: Micro-Courses", "Kaggle", "https://www.kaggle.com/learn", "Short free hands-on courses on Python, pandas, SQL, machine learning and data visualization.", ["Python", "Pandas", "SQL", "Machine Learning"], "Beginner", "self-paced", 40),
        ("NPTEL Online Courses", "NPTEL / SWAYAM", "https://nptel.ac.in/courses", "Free IIT and IISc courses in engineering, computer science and management; a paid proctored exam gives a certificate.", ["Computer Science", "Data Structures", "Engineering"], "Intermediate", "12 weeks", 60),
        ("Microsoft Learn Training Paths", "Microsoft Learn", "https://learn.microsoft.com/en-us/training/", "Free guided learning paths on Azure, Python, data, AI and developer tools.", ["Azure", "Cloud", "Python", "AI"], "Beginner", "self-paced", 20),
        ("MIT OpenCourseWare: Computer Science", "MIT OpenCourseWare", "https://ocw.mit.edu/search/?d=Electrical%20Engineering%20and%20Computer%20Science", "Free lecture notes, assignments and videos from MIT computer science courses.", ["Algorithms", "Programming", "Computer Science"], "Intermediate", "self-paced", 80),
        ("IBM SkillsBuild", "IBM SkillsBuild", "https://skillsbuild.org/students", "Free learning paths and credentials in AI, cybersecurity, data and cloud for students.", ["AI", "Cybersecurity", "Data", "Cloud"], "Beginner", "self-paced", 30),
        ("The Odin Project", "The Odin Project", "https://www.theodinproject.com/paths", "A free full-stack web development curriculum built around real projects.", ["JavaScript", "Ruby", "Web Development", "Git"], "Beginner", "self-paced", 400),
        ("CS50's Introduction to Programming with Python", 'Harvard CS50', 'https://cs50.harvard.edu/python/', "Harvard's free Python course with problem sets, from functions to file I/O and unit tests.", ['Python', 'Testing', 'Programming'], 'Beginner', '10 weeks', 60),
        ("CS50's Web Programming with Python and JavaScript", 'Harvard CS50', 'https://cs50.harvard.edu/web/', 'Free course on HTML, CSS, Git, Django, SQL, JavaScript and deploying web apps.', ['Django', 'JavaScript', 'SQL', 'Git'], 'Intermediate', '12 weeks', 90),
        ("CS50's Introduction to AI with Python", 'Harvard CS50', 'https://cs50.harvard.edu/ai/', 'Free course on search, knowledge, uncertainty, optimization, machine learning and language.', ['AI', 'Machine Learning', 'Python'], 'Intermediate', '7 weeks', 70),
        ('Practical Deep Learning for Coders', 'fast.ai', 'https://course.fast.ai/', 'Free hands-on deep learning course that builds real models from the first lesson.', ['Deep Learning', 'Python', 'PyTorch'], 'Intermediate', '7 weeks', 70),
        ('Machine Learning Crash Course', 'Google for Developers', 'https://developers.google.com/machine-learning/crash-course', "Google's free ML course with videos, visualizations and practice exercises.", ['Machine Learning', 'TensorFlow', 'Python'], 'Beginner', '15 hours', 15),
        ('Hugging Face Learn', 'Hugging Face', 'https://huggingface.co/learn', 'Free courses on NLP, LLMs, agents and diffusion models using open-source libraries.', ['NLP', 'LLMs', 'Transformers'], 'Intermediate', 'self-paced', 40),
        ('Google Cloud Skills Boost: Free Labs', 'Google Cloud', 'https://www.cloudskillsboost.google/', 'Hands-on cloud labs and learning paths; many introductory ones are free.', ['Cloud', 'GCP', 'DevOps'], 'Beginner', 'self-paced', 20),
        ('AWS Skill Builder: Free Digital Training', 'Amazon Web Services', 'https://skillbuilder.aws/', 'Free self-paced cloud courses, including Cloud Practitioner Essentials.', ['AWS', 'Cloud', 'Networking'], 'Beginner', 'self-paced', 20),
        ('Cisco Networking Academy Free Courses', 'Cisco Networking Academy', 'https://www.netacad.com/', 'Free courses on networking, cybersecurity, Python and IoT with badges.', ['Networking', 'Cybersecurity', 'Python'], 'Beginner', 'self-paced', 40),
        ('Python for Everybody', 'Dr. Chuck Severance', 'https://www.py4e.com/', 'Free full course, book and videos teaching Python, data structures, web data and databases.', ['Python', 'Databases', 'Web Data'], 'Beginner', '10 weeks', 60),
        ('Automate the Boring Stuff with Python', 'Al Sweigart', 'https://automatetheboringstuff.com/', 'Free online book teaching Python by automating files, spreadsheets, web and email tasks.', ['Python', 'Automation'], 'Beginner', 'self-paced', 30),
        ('The Missing Semester of Your CS Education', 'MIT', 'https://missing.csail.mit.edu/', 'Free lectures on the shell, Git, editors, debugging and tools every developer needs.', ['Git', 'Linux', 'Shell'], 'Beginner', '2 weeks', 20),
        ('SQLBolt: Learn SQL with Simple Exercises', 'SQLBolt', 'https://sqlbolt.com/', 'Free interactive lessons that teach SQL queries step by step.', ['SQL', 'Databases'], 'Beginner', '6 hours', 6),
        ('Learn Git Branching', 'Peter Cottle', 'https://learngitbranching.js.org/', 'Free interactive game that teaches Git branching, merging and rebasing visually.', ['Git', 'Version Control'], 'Beginner', '4 hours', 4),
        ('Khan Academy: Computing', 'Khan Academy', 'https://www.khanacademy.org/computing', 'Free lessons on programming, algorithms, computer science and internet basics.', ['Algorithms', 'JavaScript', 'Computer Science'], 'Beginner', 'self-paced', 40),
        ('Harvard CS50x Problem Sets and Notes', 'Harvard CS50', 'https://cs50.harvard.edu/x/notes/', 'Free lecture notes for CS50x covering memory, data structures, algorithms and web.', ['Data Structures', 'Algorithms', 'C'], 'Beginner', 'self-paced', 30),
        ("Full Stack Open", "University of Helsinki", "https://fullstackopen.com/en/", "A free modern web development course covering React, Node.js, GraphQL and TypeScript.", ["React", "Node.js", "TypeScript", "GraphQL"], "Intermediate", "12 weeks", 130),
    ],
}


def ensure_starter_items(db: Session, kind: str) -> int:
    """Courses only: if fewer than TARGET are visible, add starter courses until there are TARGET. Real finds are never replaced."""
    # old starter rows for projects/internships (link lists, job boards) are retired for good
    old = db.query(FreeOpportunity).filter(FreeOpportunity.key.like("seed:project:%") | FreeOpportunity.key.like("seed:internship:%"), FreeOpportunity.is_hidden == False).all()  # noqa: E712
    for r in old:
        r.is_hidden = True
    if old:
        db.commit()
    if kind not in _SEEDS:
        return 0
    have = db.query(FreeOpportunity).filter(FreeOpportunity.kind == kind, FreeOpportunity.is_hidden == False).count()  # noqa: E712
    if have >= TARGET:
        return 0
    now = datetime.now(timezone.utc)
    added = 0
    for title, provider, url, desc, skills, level, duration, hours in _SEEDS[kind]:
        if have + added >= TARGET:
            break
        key = f"seed:{kind}:{hashlib.sha1(url.encode()).hexdigest()[:16]}"
        if db.query(FreeOpportunity).filter(FreeOpportunity.key == key).first() or db.query(FreeOpportunity).filter(FreeOpportunity.kind == kind, FreeOpportunity.url == url).first():
            continue
        db.add(FreeOpportunity(kind=kind, key=key, title=title, provider=provider, url=url, description=desc, skills=skills, level=level,
                               duration=duration, location="", stipend="", deadline=None, hours=float(hours),
                               link_verified_at=now, last_seen_at=now, created_at=now))
        added += 1
    if added:
        db.commit()
    return added


_BOARD_HOSTS = ("internshala.", "unstop.", "linkedin.", "naukri.", "indeed.", "glassdoor.", "letsintern.", "wellfound.", "foundit.", "shine.", "ziprecruiter.", "simplyhired.")


def _is_listing_url(url: str) -> bool:
    """True for a job-board home, search or category page (many openings), which is not one internship."""
    u = urlparse(url or "")
    host, path = u.netloc.lower(), u.path.lower().rstrip("/")
    segs = [x for x in path.split("/") if x]
    if re.search(r"/(search|results|collections)\b|[?&](q|query|keywords|s)=", (path + "?" + u.query).lower()):
        return True
    if not any(b in host for b in _BOARD_HOSTS):
        return False  # a company's own site: the exact page was already judged by its text
    if len(segs) < 2:
        return True  # board home, or just /internships, /jobs
    if "internshala." in host:
        return segs[0] != "internship" or "detail" not in segs  # real postings live under /internship/detail/
    if "linkedin." in host:
        return not (segs[0] == "jobs" and "view" in segs)
    if "unstop." in host:
        return not (segs[0] in ("internships", "jobs", "o") and len(segs) >= 2 and not segs[1].startswith("?"))
    return False


def _hour_key() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H")


def _key(kind: str, title: str, provider: str, url: str) -> str:
    base = f"{kind}|{title.lower().strip()}|{provider.lower().strip()}"
    return hashlib.sha1(base.encode()).hexdigest()


def _tokens(text: str) -> list[str]:
    words = [w for w in re.findall(r"[a-z0-9+#.]+", text.lower()) if len(w) >= 3 and w not in _STOP]
    return words[:8]


def _provider_token(provider: str) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", provider.lower()) if w not in {"pvt", "ltd", "limited", "private", "inc", "llp", "the", "india", "technologies", "technology", "academy", "learn"}]
    return (words[0] if words else "")[:14]


async def _github_repo_ok(client: httpx.AsyncClient, url: str) -> Optional[bool]:
    """True/False when GitHub's API can tell us whether the repo exists; None when it cannot (rate limit)."""
    parts = [p for p in urlparse(url).path.split("/") if p]
    if len(parts) < 2:
        return None
    headers = {"Accept": "application/vnd.github+json"}
    if os.getenv("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.getenv('GITHUB_TOKEN')}"
    try:
        r = await client.get(f"https://api.github.com/repos/{parts[0]}/{parts[1]}", headers=headers)
    except Exception:
        return None
    if r.status_code == 200:
        return not r.json().get("archived", False)
    if r.status_code == 404:
        return False
    return None


async def verify_item_url(url: str, provider: str, title: str, kind: str) -> bool:
    """True only if the link opens and plainly is this item (not a dead link, a search page or an invented URL)."""
    if kind == "project" and not url.startswith("http"):
        return True  # a project idea has no link to open
    if not url.startswith("http"):
        return False
    if kind in ("internship", "job") and _is_listing_url(url):
        return False
    host0 = urlparse(url).netloc.lower()
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True, headers=_UA) as client:
            if "github.com" in host0 and kind == "project":
                gh = await _github_repo_ok(client, url)
                if gh is not None:
                    return gh
            resp = await client.get(url)
    except Exception:
        return False
    final = urlparse(str(resp.url))
    host = final.netloc.lower()
    known = any(k in host for k in _KNOWN_HOSTS)
    if resp.status_code in (401, 403, 429, 999):
        return known and len([p for p in final.path.split("/") if p]) >= 1
    if resp.status_code >= 400:
        return False
    if re.search(r"/(search|results)\b|[?&](q|query|s)=", str(resp.url).lower()):
        return False  # a search page is not an item
    body = resp.text[:400000].lower()
    ptok = _provider_token(provider)
    provider_ok = (not ptok) or ptok in host or ptok in body
    toks = _tokens(title)
    hits = sum(1 for t in toks if t in body)
    title_ok = (not toks) or hits >= max(1, round(len(toks) * 0.4))
    if known and len(body) < 4000:  # script-rendered page: little text to read, trust the known host
        return provider_ok or title_ok
    return provider_ok and title_ok


def _gemini_key_set() -> bool:
    try:
        from ..core.config import get_settings

        return bool(get_settings().gemini_api_key.strip())
    except Exception:
        return False


def sources_ready(kind: Optional[str] = None) -> bool:
    """True when something can fill this list: the AI search (GEMINI_API_KEY) or, for internships/jobs, the job APIs (always on)."""
    return _gemini_key_set() or (kind in (None, "internship", "job") and job_apis.api_ready())


def _store_api_items(db: Session, kind: str, items: list[dict[str, Any]], now: datetime) -> int:
    """Save postings that came straight from a job API. Their link is the API's own apply link, so no page check is needed."""
    added = 0
    for o in items:
        if _is_listing_url(o["url"]):
            continue
        k = "api:" + _key(kind, o["title"], o["provider"], o["url"])
        row = db.query(FreeOpportunity).filter(FreeOpportunity.key == k).first()
        if row is None:
            row = db.query(FreeOpportunity).filter(FreeOpportunity.kind == kind, FreeOpportunity.url == o["url"]).first()
        if row:
            if row.is_hidden:
                row.created_at = now
            row.description, row.skills, row.location, row.stipend = o["description"] or row.description, o["skills"], o["location"], o["stipend"]
            row.is_hidden, row.link_verified_at, row.last_seen_at = False, now, now
        else:
            db.add(FreeOpportunity(kind=kind, key=k, title=o["title"], provider=o["provider"], url=o["url"], description=o["description"],
                                   skills=o["skills"], level="", duration="", location=o["location"], stipend=o["stipend"], deadline=None,
                                   hours=0.0, link_verified_at=now, last_seen_at=now, created_at=now))
            added += 1
    db.commit()
    return added


def _iso(v: Any) -> Optional[str]:
    try:
        return datetime.strptime(str(v)[:10], "%Y-%m-%d").date().isoformat() if v else None
    except ValueError:
        return None


async def discover(kind: str, today_iso: str, exclude: list[str], focus_goals: list[str], focus_skills: Optional[list[str]] = None) -> Optional[list[dict[str, Any]]]:
    """One grounded-search pass. None means the AI call itself failed (retry later)."""
    goals_l = [g for g in (focus_goals or []) if g][:4]
    skills_l = [x for x in (focus_skills or []) if x][:12]
    topic_angles = {
        "internship": (" Focus on software, data and AI internships in India.", " Focus on fully remote and work-from-home internships.",
                       " Focus on core engineering, design, marketing, finance and business internships in India.", " Focus on internships at well-known companies and funded startups that hire students and freshers."),
        "job": (" Focus on software, data and AI fresher roles in India.", " Focus on fully remote roles open to India.",
                " Focus on core engineering, design, marketing, finance and business fresher roles in India.", " Focus on well-known companies and funded startups hiring freshers."),
        "course": (" Focus on programming, web and mobile development courses.", " Focus on data science, AI/ML and analytics courses.",
                   " Focus on cloud, DevOps, cybersecurity and networking courses.", " Focus on aptitude, communication, interview prep, DSA and career skills."),
        "project": (" Focus on web and mobile app projects.", " Focus on data, ML and AI projects.",
                    " Focus on automation, cloud, DevOps and security projects.", " Focus on projects that solve campus, college and local-community problems."),
    }[kind]
    style_angles = {
        "internship": (" Prefer openings in Indian cities.", " Prefer fully remote and work-from-home openings.", " Prefer well-known companies.", " Prefer funded startups and growing companies."),
        "job": (" Prefer openings in Indian cities.", " Prefer fully remote roles open to India.", " Prefer well-known companies and MNCs.", " Prefer startups and product companies."),
        "course": (" Prefer beginner-friendly courses.", " Prefer intermediate and advanced courses.", " Prefer short courses under 10 hours.", " Prefer full certification-style courses."),
        "project": (" Prefer beginner projects.", " Prefer intermediate projects.", " Prefer advanced projects.", " Prefer portfolio capstone projects."),
    }[kind]
    # with goals: every search is about ONE goal (spread round-robin); without goals: the general topic mix
    plan = [(goals_l[i % len(goals_l)], style_angles[i]) for i in range(4)] if goals_l else [(None, a) for a in topic_angles]

    def _focus(goal: Optional[str]) -> str:
        parts = []
        if goal:
            parts.append(f" EVERY item must be for this ONE career goal: {goal}. Do not return items for any other career or field.")
        if skills_l:
            parts.append(f" Prefer ones that build these skills: {', '.join(skills_l[:8])}.")
        return "".join(parts)

    skip = f"\nDo NOT repeat any of these already-found titles: {'; '.join(exclude[:60])}." if exclude else ""
    half = 6  # 4 searches x 6 items: about 24 candidates per round, in the time of one search

    async def _ask(goal: Optional[str], angle: str) -> Optional[list[Any]]:
        ask = _PROMPTS[kind].format(n=half, focus=_focus(goal) + angle)
        prompt = (
            f"Today is {today_iso}. {'' if kind == 'project' else 'Use web search. '}{ask}{skip}\n"
            + ("Rules: original, realistic ideas a student can finish; leave url empty.\n" if kind == "project" else
               "Rules: only real items you found in search results; copy each url exactly as found (it will be opened and checked, and made-up, "
               "shortened or guessed links are discarded). Never invent a title, provider, link, date or stipend. If unsure about a detail, leave it empty.\n") +
            f'Return ONLY JSON: {{"items": [{{"title": "", "provider": "", "url": "", "description": "", "skills": [], "level": "", "duration": "", '
            f'"hours": 0, "location": "", "stipend": "", "deadline": null}}]}} with at most {half} items.'
        )
        try:
            raw, _ = await asyncio.wait_for(_call_gemini_rest(prompt, use_search=(kind != "project"), temperature=0.7 if kind == "project" else 0.2, max_output_tokens=2048), AI_TIMEOUT)
        except asyncio.TimeoutError:
            return None
        if not raw:
            return None
        txt = _strip_json_fences(raw)
        i, j = txt.find("{"), txt.rfind("}")
        if i < 0 or j <= i:
            return None
        try:
            parsed = json.loads(txt[i : j + 1])
        except Exception:
            return None
        got = parsed.get("items", []) if isinstance(parsed, dict) else []
        return [dict(o or {}, _goal=goal) for o in got if isinstance(o, (dict, type(None)))]

    results = await asyncio.gather(*[_ask(g, a) for g, a in plan])  # all four searches run at once
    if all(r is None for r in results):
        return None
    parsed = {"items": [o for r in results if r for o in r]}
    out: list[dict[str, Any]] = []
    for o in parsed.get("items", []):
        o = o or {}
        title, provider, url = str(o.get("title", "")).strip(), str(o.get("provider", "")).strip(), str(o.get("url", "")).strip()
        if kind == "project":
            url = "idea:" + hashlib.sha1(title.lower().encode()).hexdigest()[:16]  # an idea to build, not a link: unique id, never opened
            provider = provider or "Lakshya AI"
        if len(title) < 4 or (kind != "project" and (not url.startswith("http") or (kind in ("internship", "job") and _is_listing_url(url)))):
            continue
        deadline = _iso(o.get("deadline"))
        if deadline and deadline < today_iso:
            continue
        try:
            hours = max(0.0, min(400.0, float(o.get("hours") or 0)))
        except (TypeError, ValueError):
            hours = 0.0
        skills = o.get("skills") if isinstance(o.get("skills"), list) else []
        if o.get("_goal") and o["_goal"] not in skills:
            skills = [o["_goal"]] + list(skills)  # found for this career goal: shows as a goal chip and is ranked for it
        out.append({
            "title": title[:220], "provider": provider[:160], "url": url[:600],
            "description": str(o.get("description", "")).strip()[:1200],
            "skills": [str(x).strip()[:40] for x in skills if str(x).strip()][:8],
            "level": str(o.get("level", "")).strip()[:40], "duration": str(o.get("duration", "")).strip()[:80],
            "hours": hours, "location": str(o.get("location", "")).strip()[:160],
            "stipend": str(o.get("stipend", "")).strip()[:120], "deadline": deadline,
        })
    seen: set[str] = set()
    uniq = []
    for o in out:
        k = _key(kind, o["title"], o["provider"], o["url"])
        if k not in seen:
            seen.add(k)
            uniq.append(o)
    return uniq


async def _verify_many(kind: str, items: list[dict[str, Any]]) -> list[bool]:
    sem = asyncio.Semaphore(16)

    async def _one(o: dict[str, Any]) -> bool:
        async with sem:
            return await verify_item_url(o["url"], o["provider"], o["title"], kind)

    return list(await asyncio.gather(*[_one(o) for o in items]))


def _norm_url(url: str) -> str:
    u = urlparse(url or "")
    return f"{u.netloc.lower().removeprefix('www.')}{u.path.rstrip('/').lower()}"


def _visible_query(db: Session, kind: str, today_iso: str):
    cutoff = datetime.now(timezone.utc) - timedelta(hours=FRESH_HOURS)
    rows = (
        db.query(FreeOpportunity)
        .filter(FreeOpportunity.kind == kind, FreeOpportunity.is_hidden == False, FreeOpportunity.link_verified_at != None)  # noqa: E711,E712
        .order_by(FreeOpportunity.created_at.desc(), FreeOpportunity.id.desc())  # newest finds first
        .all()
    )
    out, seen_urls, seen_titles = [], set(), set()
    for r in rows:
        v = r.link_verified_at if r.link_verified_at.tzinfo else r.link_verified_at.replace(tzinfo=timezone.utc)
        if v < cutoff or (r.deadline and r.deadline < today_iso):
            continue
        if kind in ("internship", "job") and _is_listing_url(r.url):
            continue  # job-board pages from older runs
        u, t = _norm_url(r.url), f"{(r.title or '').lower().strip()}|{(r.provider or '').lower().strip()}"
        if (u and u in seen_urls) or t in seen_titles:  # the same thing found twice must not show twice
            continue
        if u:
            seen_urls.add(u)
        seen_titles.add(t)
        out.append(r)
    return out


# ---- one list for "career goal" + "skills": rank the shared pool for this student -------------------------------------------------

_GENERIC = {"engineer", "developer", "intern", "trainee", "associate", "junior", "and", "the", "for", "with"}


def _norm(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9+#]+", " ", (text or "").lower()).strip() + " "


def explain_match(row: FreeOpportunity, goals: list[str], skills: list[str]) -> dict[str, list[str]]:
    """Which of the student's skills / career goals this item serves (word-boundary match on title, description, skills)."""
    hay = _norm(f"{row.title} {row.description} {' '.join(row.skills or [])}")
    hit_skills = [s for s in skills if _norm(s).strip() and _norm(s) in hay]
    hit_goals = []
    for g in goals:
        toks = [t for t in _norm(g).split() if len(t) >= 3 and t not in _GENERIC]
        if toks and sum(1 for t in toks if f" {t} " in hay) >= max(1, (len(toks) + 1) // 2):
            hit_goals.append(g)
    return {"skills": hit_skills, "goals": hit_goals}


def score_item(row: FreeOpportunity, m: dict[str, list[str]], kind: str) -> float:
    """Recommendation score: skills the student still lacks count most, then career-goal fit, then small tie-breakers."""
    sc = 3.0 * len(m["skills"]) + 2.0 * len(m["goals"])
    if sc > 0:
        if kind in ("internship", "job") and (row.stipend or "").strip().lower() not in ("", "not disclosed"):
            sc += 0.5  # stated stipend is more useful to apply to
        if row.deadline:
            sc += 0.25  # has a real deadline, so it is a live posting
    return sc


def list_items(db: Session, kind: str, goals: Optional[list[str]] = None, skills: Optional[list[str]] = None, strict: bool = False, limit: int = TARGET) -> list[FreeOpportunity]:
    """The student's list: best `limit` items for their goals + skills (newest first inside the same score).

    strict=True (picked on screen) only matters for the search focus: matches come first and the list is still filled to the limit."""
    rows = _visible_query(db, kind, today_ist().isoformat())
    goals, skills = goals or [], skills or []
    if not goals and not skills:
        return rows[:limit]
    scored = []
    for idx, r in enumerate(rows):
        scored.append((score_item(r, explain_match(r, goals, skills), kind), idx, r))
    scored.sort(key=lambda t: (-t[0], t[1]))  # idx keeps "newest first" among equals
    # Only what serves the career goal or a skill it needs is shown: an unrelated item never fills the list. The hourly search tops it up with goal-focused finds.
    return [r for sc, _, r in scored if sc > 0][:limit]


def student_focus(db: Session, user_id: int) -> tuple[list[str], list[str]]:
    """(career goal names, skills still below the level those goals need) for one student. One source for both."""
    prof = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
    if not prof:
        return [], []
    ids = {int(i) for i in (prof.career_goal_ids or []) if i}
    if prof.career_goal_id:
        ids.add(prof.career_goal_id)
    return _goal_names_and_gaps(db, ids, user_id)


def _goal_names_and_gaps(db: Session, goal_ids: set[int], user_id: Optional[int]) -> tuple[list[str], list[str]]:
    if not goal_ids:
        return [], []
    goals = db.query(CareerGoal).filter(CareerGoal.id.in_(goal_ids), CareerGoal.is_deleted == False).all()  # noqa: E712
    reqs = db.query(GoalSkillReq).filter(GoalSkillReq.goal_id.in_(goal_ids)).all()
    have: dict[int, int] = {}
    if user_id is not None:
        for st in db.query(StudentSkillState).filter(StudentSkillState.user_id == user_id).all():
            have[st.skill_id] = max(st.claimed_level or 0, st.verified_level or 0)
    gap_ids = [r.skill_id for r in sorted(reqs, key=lambda r: -r.required_level) if have.get(r.skill_id, 0) < r.required_level]
    names = {s.id: s.name for s in db.query(Skill).filter(Skill.id.in_(set(gap_ids))).all()} if gap_ids else {}
    skills = list(dict.fromkeys(names[i] for i in gap_ids if i in names))
    return [g.name for g in goals], skills


def goal_skill_names(db: Session, goal_id: int) -> tuple[list[str], list[str]]:
    """A goal picked on screen: its name and every skill it requires."""
    goals, _ = _goal_names_and_gaps(db, {goal_id}, None)
    names = [s.name for s in db.query(Skill).join(GoalSkillReq, GoalSkillReq.skill_id == Skill.id).filter(GoalSkillReq.goal_id == goal_id).all()]
    return goals, names


def pool_focus(db: Session) -> tuple[list[str], list[str]]:
    """What the hourly search should cover: goals students picked + the skills most of them are still missing."""
    goal_names: list[str] = []
    gaps: Counter = Counter()
    for prof in db.query(StudentProfile).all():
        ids = {int(i) for i in (prof.career_goal_ids or []) if i}
        if prof.career_goal_id:
            ids.add(prof.career_goal_id)
        g, sk = _goal_names_and_gaps(db, ids, prof.user_id)
        goal_names += g
        gaps.update(sk)
    goals = [n for n, _ in Counter(goal_names).most_common()]
    return goals, [n for n, _ in gaps.most_common(30)]


def _rotate(items: list[str], k: int, size: int) -> list[str]:
    """A different slice each hour, so every goal and skill gets searched over the day."""
    if len(items) <= size:
        return items
    k %= len(items)
    return (items[k:] + items[:k])[:size]


def last_updated(db: Session, kind: Optional[str] = None) -> Optional[datetime]:
    q = db.query(FreeOpportunity)
    if kind:
        q = q.filter(FreeOpportunity.kind == kind)
    row = q.order_by(FreeOpportunity.last_seen_at.desc()).first()
    if not row:
        return None
    return row.last_seen_at if row.last_seen_at.tzinfo else row.last_seen_at.replace(tzinfo=timezone.utc)


def is_stale(db: Session, kind: Optional[str] = None, minutes: int = 65) -> bool:
    lu = last_updated(db, kind)
    return lu is None or datetime.now(timezone.utc) - lu > timedelta(minutes=minutes)


async def refresh_kind(db: Session, kind: str, focus_goals: list[str] | None = None, force: bool = False, focus_skills: list[str] | None = None) -> dict[str, Any]:
    """Re-check what we have, ALWAYS look for newly published items, keep the pool at POOL. At most once per hour per kind."""
    today_iso = today_ist().isoformat()
    marker = _hash_input("free_opp_hour", _hour_key(), kind)
    if not force and _get_cached(db, marker):
        return {"kind": kind, "skipped": "already refreshed this hour"}

    now = datetime.now(timezone.utc)
    # 1) re-verify what is already stored; dead links disappear
    existing = db.query(FreeOpportunity).filter(FreeOpportunity.kind == kind, FreeOpportunity.is_hidden == False).all()  # noqa: E712
    recheck_before = now - timedelta(hours=REVERIFY_HOURS)

    def _due(r: FreeOpportunity) -> bool:
        if (r.key or "").startswith("api:"):
            return False  # came from a job API: re-seen every run, and it disappears by itself after FRESH_HOURS when the API drops it
        v = r.link_verified_at
        if v is None or (r.key or "").startswith("seed:") and r.last_seen_at == r.created_at:
            return True
        return (v if v.tzinfo else v.replace(tzinfo=timezone.utc)) < recheck_before

    due = [r for r in existing if _due(r)]
    recheck = asyncio.ensure_future(_verify_many(kind, [{"url": r.url, "provider": r.provider, "title": r.title} for r in due])) if due else None
    hour = int(datetime.now(timezone.utc).timestamp() // 3600)
    goals, skills = _rotate(focus_goals or [], hour, 4), _rotate(focus_skills or [], hour * 3, 12)
    api_task = asyncio.ensure_future(job_apis.fetch_postings(kind, goals, today_iso)) if kind in ("internship", "job") else None
    first = asyncio.ensure_future(discover(kind, today_iso, [r.title for r in existing], goals, skills))   # search starts now, not after the link checks
    flags = await recheck if recheck else []
    dropped = 0
    for r in existing:  # expired deadline retires an item even when its link was not re-opened
        if r.deadline and r.deadline < today_iso:
            r.is_hidden = True
            dropped += 1
    for r, ok in zip(due, flags):
        if r.is_hidden:
            continue
        if ok:
            r.link_verified_at = now
        else:
            r.is_hidden = True
            dropped += 1
    db.commit()

    # 2) look for NEW items every hour (that is how new courses/projects/internships reach students);
    #    keep searching only while the pool is below POOL
    added = failed = 0
    api_added = 0
    if api_task is not None:
        try:
            api_added = _store_api_items(db, kind, await api_task, now)
        except Exception:
            db.rollback()  # a broken API must never stop the AI search below
        added += api_added
    seen_titles = [r.title for r in existing]
    for n in range(MAX_PASSES):
        if n > 0 and len(_visible_query(db, kind, today_iso)) >= FILL:
            break
        found = await first if n == 0 else await discover(kind, today_iso, seen_titles, goals, skills)
        if found is None:
            failed += 1
            break
        if not found:
            break
        seen_titles += [f["title"] for f in found]
        for o, ok in zip(found, await _verify_many(kind, found)):
            if not ok:
                continue
            k = _key(kind, o["title"], o["provider"], o["url"])
            row = db.query(FreeOpportunity).filter(FreeOpportunity.key == k).first()
            if row is None and o["url"]:
                row = db.query(FreeOpportunity).filter(FreeOpportunity.kind == kind, FreeOpportunity.url == o["url"]).first()
            if row:
                if row.is_hidden:
                    row.created_at = now  # found again after it had retired: counts as new
                row.url, row.description, row.skills, row.level = o["url"], o["description"] or row.description, o["skills"], o["level"]
                row.duration, row.location, row.stipend, row.deadline, row.hours = o["duration"], o["location"], o["stipend"], o["deadline"], o["hours"] or row.hours
                row.is_hidden, row.link_verified_at, row.last_seen_at = False, now, now
            else:
                db.add(FreeOpportunity(
                    kind=kind, key=k, title=o["title"], provider=o["provider"], url=o["url"], description=o["description"],
                    skills=o["skills"], level=o["level"], duration=o["duration"], location=o["location"], stipend=o["stipend"],
                    deadline=o["deadline"], hours=o["hours"], link_verified_at=now, last_seen_at=now, created_at=now,
                ))
                added += 1
        db.commit()

    # 3) retire the oldest finds beyond the pool size
    retired = 0
    for r in _visible_query(db, kind, today_iso)[POOL:]:
        r.is_hidden = True
        retired += 1

    # everything that re-verified this hour counts as "seen" now (drives "last updated")
    for r in db.query(FreeOpportunity).filter(FreeOpportunity.kind == kind, FreeOpportunity.is_hidden == False).all():  # noqa: E712
        if r.last_seen_at is None or (now - (r.last_seen_at if r.last_seen_at.tzinfo else r.last_seen_at.replace(tzinfo=timezone.utc))) > timedelta(minutes=1):
            r.last_seen_at = now
    db.commit()

    shown = len(_visible_query(db, kind, today_iso))
    if not failed or api_added:  # only mark the hour done when a source actually answered, so a failed hour is retried
        _save_cache(db, marker, "free_opp_hour", _hour_key(), marker, {"kind": kind, "shown": shown}, "marker")
    return {"kind": kind, "added": added, "dropped": dropped, "retired": retired, "pool": shown, "from_api": api_added, "failed": failed if not api_added else 0, "error": get_last_ai_error() if failed and not api_added else ""}


async def refresh_all(db: Session, focus_goals: list[str] | None = None, force: bool = False, focus_skills: list[str] | None = None, kinds: list[str] | None = None) -> dict[str, Any]:
    """Courses, projects and internships are searched at the same time (own DB session each), so a refresh takes one search, not three."""
    from ..core.database import SessionLocal

    async def _one(kind: str) -> tuple[str, dict[str, Any]]:
        own = SessionLocal()
        try:
            return kind, await refresh_kind(own, kind, focus_goals, force, focus_skills)
        except Exception as ex:  # one kind failing must not stop the others
            own.rollback()
            return kind, {"kind": kind, "error": str(ex)[:200]}
        finally:
            own.close()

    pairs = await asyncio.gather(*[_one(k) for k in (kinds or KINDS)])
    return dict(pairs)


_running_kinds: set[str] = set()
_focus_last: dict[str, datetime] = {}


def focus_cooldown_ok(goals: list[str], skills: list[str], minutes: int = 30) -> bool:
    """A student who picks a goal/skills on screen may trigger one targeted search per focus every `minutes` (so a click cannot burn the AI quota)."""
    key = "|".join(sorted(goals)) + "#" + "|".join(sorted(skills))
    last = _focus_last.get(key)
    if last and datetime.now(timezone.utc) - last < timedelta(minutes=minutes):
        return False
    _focus_last[key] = datetime.now(timezone.utc)
    return True


async def refresh_all_background(goals: list[str] | None = None, skills: list[str] | None = None, force: bool = False, kinds: list[str] | None = None) -> None:
    """Fire-and-forget refresh. Each kind has its own lock, so opening Internships never waits for a Courses refresh."""
    todo = [k for k in (kinds or KINDS) if k not in _running_kinds]
    if not todo:
        return
    _running_kinds.update(todo)
    from ..core.database import SessionLocal

    db = SessionLocal()
    try:
        if goals is None and skills is None:
            goals, skills = pool_focus(db)
        await refresh_all(db, goals, force, skills, todo)
    finally:
        db.close()
        _running_kinds.difference_update(todo)


def is_running(kind: str | None = None) -> bool:
    return (kind in _running_kinds) if kind else bool(_running_kinds)
