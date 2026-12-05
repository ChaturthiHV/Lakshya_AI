"""Real job / internship APIs for the Internships and Off-campus jobs lists.

Why: Gemini search alone finds few postings and the strict link check drops most of them, so these lists stayed empty.
These APIs return real, structured postings with the exact apply link, so they need no page check.

Sources (a source with no key is simply skipped; the first six need NO key at all):
  * Remotive      remote jobs / internships, no key           https://remotive.com/api/remote-jobs
  * Arbeitnow     remote-friendly jobs, no key                https://www.arbeitnow.com/api/job-board-api
  * The Muse      internships + entry level, no key           https://www.themuse.com/api/public/jobs
  * Jobicy        remote jobs, no key                         https://jobicy.com/api/v2/remote-jobs
  * RemoteOK      remote jobs, no key                         https://remoteok.com/api
  * Himalayas     remote jobs, no key                         https://himalayas.app/jobs/api
  * Jooble        India jobs + internships   JOOBLE_API_KEY   (free: https://jooble.org/api/about)
  * JSearch       LinkedIn/Indeed/Glassdoor aggregate  RAPIDAPI_KEY  (free tier on RapidAPI: "JSearch")

Every function returns items in the same shape the feed uses:
  title, provider, url, description, skills, level, duration, hours, location, stipend, deadline
"""
from __future__ import annotations

import asyncio
import html
import os
import re
import time
from datetime import datetime, timezone
from typing import Any, Optional

import httpx

_UA = {"User-Agent": "LakshyaAI/1.0 (student opportunity feed)"}
_TIMEOUT = 8.0  # slow sources are skipped, never waited for
_CACHE_SECONDS = 55 * 60  # one real request per query per hour: respects free-tier limits (Remotive asks for <= a few per day)
_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}

_INTERN_RE = re.compile(
    r"\b(intern|interns|internship|internships|trainee|trainees|apprentice|apprenticeship|co-?op|working student|werkstudent|werkstudentin|"
    r"praktikum|praktikant|praktikantin|stage|stagiaire|graduate programme|graduate program|student (?:assistant|developer|position))\b", re.I)
_SENIOR_RE = re.compile(
    r"\b(senior|sr\.?|lead|principal|staff|head|director|manager|vp|architect|chief|expert|specialist ii|iii|iv)\b|\b([4-9]|1\d)\+?\s*(years|yrs)\b",
    re.I,
)
_SKILLS = (
    "Python", "Java", "JavaScript", "TypeScript", "React", "Node.js", "Angular", "Vue", "SQL", "MySQL", "PostgreSQL", "MongoDB",
    "C++", "C#", ".NET", "Go", "Rust", "PHP", "Django", "Flask", "FastAPI", "Spring", "AWS", "Azure", "GCP", "Docker", "Kubernetes",
    "Git", "Linux", "Machine Learning", "Deep Learning", "NLP", "Data Analysis", "Power BI", "Tableau", "Excel", "Figma", "UI/UX",
    "Android", "Kotlin", "Swift", "Flutter", "DevOps", "Cybersecurity", "Selenium", "Testing", "SEO", "Content Writing", "Marketing",
    "Sales", "Finance", "Accounting", "HR", "Communication",
)


def api_status() -> dict[str, bool]:
    """Which sources are switched on (for logs and the UI)."""
    return {
        "remotive": True, "arbeitnow": True, "themuse": True,
        "jobicy": True, "remoteok": True, "himalayas": True, "workingnomads": True,
        "jooble": bool(os.getenv("JOOBLE_API_KEY")),
        "jsearch": bool(os.getenv("RAPIDAPI_KEY")),
    }


def api_ready() -> bool:
    """The no-key sources are always on, so the lists can always be filled."""
    return True


def _clean(text: Any, n: int = 700) -> str:
    t = re.sub(r"<[^>]+>", " ", html.unescape(str(text or "")))
    t = re.sub(r"\s+", " ", t).strip()
    return (t[: n - 1].rstrip() + "…") if len(t) > n else t


def _skills_from(title: str, desc: str, tags: Optional[list[Any]] = None) -> list[str]:
    found = [str(t).strip()[:40] for t in (tags or []) if str(t).strip()][:4]
    hay = f" {title} {desc} ".lower()
    for s in _SKILLS:
        if len(found) >= 6:
            break
        if re.search(r"(?<![a-z0-9+#])" + re.escape(s.lower()) + r"(?![a-z0-9+#])", hay) and s not in found:
            found.append(s)
    return found[:6]


def _is_intern(title: str, job_type: str = "") -> bool:
    return bool(_INTERN_RE.search(title or "")) or "intern" in (job_type or "").lower()


def _fits_kind(kind: str, title: str, job_type: str = "") -> bool:
    """internship: must be an internship/trainee role. job: must NOT be an internship and must not be senior (freshers / 0-2 yrs)."""
    if kind == "internship":
        return _is_intern(title, job_type)
    return not _is_intern(title, job_type) and not _SENIOR_RE.search(title or "")


def _money(lo: Any, hi: Any, cur: str = "INR", per: str = "year") -> str:
    try:
        lo_f, hi_f = float(lo or 0), float(hi or 0)
    except (TypeError, ValueError):
        return "Not disclosed"
    if not lo_f and not hi_f:
        return "Not disclosed"
    sym = "₹" if cur.upper() == "INR" else f"{cur.upper()} "
    a, b = (lo_f or hi_f), (hi_f or lo_f)
    f = lambda v: f"{sym}{v:,.0f}"  # noqa: E731
    return f"{f(a)} per {per}" if a == b else f"{f(a)} - {f(b)} per {per}"


def _item(title: str, provider: str, url: str, desc: str, location: str, stipend: str, tags: Optional[list[Any]] = None, job_type: str = "") -> Optional[dict[str, Any]]:
    title, provider, url = (title or "").strip(), (provider or "").strip(), (url or "").strip()
    if len(title) < 4 or not provider or not url.startswith("http"):
        return None
    d = _clean(desc)
    return {
        "title": title[:220], "provider": provider[:160], "url": url[:600], "description": d,
        "skills": _skills_from(title, d, tags), "level": "", "duration": "", "hours": 0.0,
        "location": (location or "").strip()[:160], "stipend": (stipend or "Not disclosed").strip()[:120], "deadline": None,
        "_intern": _is_intern(title, job_type),
    }


async def _cached(key: str, make) -> list[dict[str, Any]]:
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < _CACHE_SECONDS:
        return hit[1]
    try:
        out = await make()
    except Exception:
        out = None  # network error / rate limit: keep serving the last good answer
    if out is None:
        return hit[1] if hit else []
    _cache[key] = (time.time(), out)
    return out


# ---- sources ------------------------------------------------------------------------------------------------------------------------

async def _remotive(client: httpx.AsyncClient, search: str) -> list[dict[str, Any]]:
    async def make():
        r = await client.get("https://remotive.com/api/remote-jobs", params={"search": search, "limit": 40})
        if r.status_code != 200:
            return None
        out = []
        for j in r.json().get("jobs", []):
            it = _item(j.get("title"), j.get("company_name"), j.get("url"), j.get("description"),
                       f"Remote ({j.get('candidate_required_location') or 'Worldwide'})", j.get("salary") or "Not disclosed", j.get("tags"), j.get("job_type") or "")
            if it:
                loc = (j.get("candidate_required_location") or "").lower()
                it["_india_ok"] = (not loc) or any(x in loc for x in ("worldwide", "anywhere", "india", "asia", "apac", "global"))
                out.append(it)
        return [o for o in out if o.pop("_india_ok", True)]
    return await _cached(f"remotive:{search}", make)


async def _arbeitnow(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    async def make():
        r = await client.get("https://www.arbeitnow.com/api/job-board-api")
        if r.status_code != 200:
            return None
        out = []
        for j in r.json().get("data", []):
            if not j.get("remote"):
                continue  # on-site jobs there are in Germany: not useful for India
            it = _item(j.get("title"), j.get("company_name"), j.get("url"), j.get("description"), "Remote", "Not disclosed", j.get("tags"), " ".join(j.get("job_types") or []))
            if it:
                out.append(it)
        return out
    return await _cached("arbeitnow", make)


async def _themuse(client: httpx.AsyncClient, level: str) -> list[dict[str, Any]]:
    async def make():
        results: list[Any] = []
        for page in (1, 2, 3):
            r = await client.get("https://www.themuse.com/api/public/jobs", params={"page": page, "level": level})
            if r.status_code != 200:
                break
            results += r.json().get("results", [])
        if not results:
            return None
        out = []
        for j in results:
            locs = [x.get("name", "") for x in j.get("locations", [])]
            if locs and not any("flexible" in x.lower() or "remote" in x.lower() or "india" in x.lower() for x in locs):
                continue
            it = _item(j.get("name"), (j.get("company") or {}).get("name"), (j.get("refs") or {}).get("landing_page"), j.get("contents"),
                       ", ".join(locs) or "Remote", "Not disclosed", [c.get("name") for c in j.get("categories", [])], level)
            if it:
                out.append(it)
        return out
    return await _cached(f"themuse:{level}", make)


_REMOTE_OK = ("worldwide", "anywhere", "india", "asia", "apac", "global", "")


def _loc_ok(loc: str) -> bool:
    l = (loc or "").lower().strip()
    return any(x in l for x in _REMOTE_OK if x) or not l


async def _jobicy(client: httpx.AsyncClient, tag: str) -> list[dict[str, Any]]:
    async def make():
        jobs: list[Any] = []
        for params in ({"count": 50, "tag": tag}, {"count": 50, "tag": tag, "geo": "india"}):
            r = await client.get("https://jobicy.com/api/v2/remote-jobs", params=params)
            if r.status_code == 200:
                jobs += r.json().get("jobs", [])
        if not jobs:
            return None
        out = []
        for j in jobs:
            geo = j.get("jobGeo") or ""
            if not _loc_ok(geo):
                continue
            lo, hi = j.get("annualSalaryMin"), j.get("annualSalaryMax")
            it = _item(j.get("jobTitle"), j.get("companyName"), j.get("url"), j.get("jobDescription") or j.get("jobExcerpt"),
                       f"Remote ({geo or 'Worldwide'})", _money(lo, hi, j.get("salaryCurrency") or "USD"),
                       j.get("jobIndustry"), " ".join(j.get("jobType") or []) if isinstance(j.get("jobType"), list) else str(j.get("jobType") or ""))
            if it:
                out.append(it)
        return out
    return await _cached(f"jobicy:{tag}", make)


async def _workingnomads(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    async def make():
        r = await client.get("https://www.workingnomads.com/api/exposed_jobs/")
        if r.status_code != 200:
            return None
        out = []
        for j in r.json():
            if not _loc_ok(j.get("location") or ""):
                continue
            it = _item(j.get("title"), j.get("company_name"), j.get("url"), j.get("description"),
                       f"Remote ({j.get('location') or 'Worldwide'})", "Not disclosed", (j.get("tags") or "").split(",") if isinstance(j.get("tags"), str) else j.get("tags"))
            if it:
                out.append(it)
        return out
    return await _cached("workingnomads", make)


async def _remoteok(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    async def make():
        r = await client.get("https://remoteok.com/api")
        if r.status_code != 200:
            return None
        out = []
        for j in r.json():
            if not isinstance(j, dict) or not j.get("position"):
                continue  # first element is a legal notice
            if not _loc_ok(j.get("location") or ""):
                continue
            it = _item(j.get("position"), j.get("company"), j.get("url") or j.get("apply_url"), j.get("description"),
                       f"Remote ({j.get('location') or 'Worldwide'})", _money(j.get("salary_min"), j.get("salary_max"), "USD"), j.get("tags"))
            if it:
                out.append(it)
        return out
    return await _cached("remoteok", make)


async def _himalayas(client: httpx.AsyncClient) -> list[dict[str, Any]]:
    async def make():
        out = []
        for offset in (0, 20, 40):
            r = await client.get("https://himalayas.app/jobs/api", params={"limit": 20, "offset": offset})
            if r.status_code != 200:
                return out or None
            for j in r.json().get("jobs", []):
                locs = j.get("locationRestrictions") or []
                if locs and not any(_loc_ok(str(x)) for x in locs):
                    continue
                it = _item(j.get("title"), j.get("companyName"), j.get("applicationLink") or j.get("guid"), j.get("description") or j.get("excerpt"),
                           "Remote (" + (", ".join(map(str, locs)) or "Worldwide") + ")",
                           _money(j.get("minSalary"), j.get("maxSalary"), j.get("currency") or "USD"), j.get("categories"), j.get("employmentType") or "")
                if it:
                    out.append(it)
        return out
    return await _cached("himalayas", make)


async def _jooble(client: httpx.AsyncClient, keywords: str) -> list[dict[str, Any]]:
    key = os.getenv("JOOBLE_API_KEY")
    if not key:
        return []

    async def make():
        r = await client.post(f"https://jooble.org/api/{key}", json={"keywords": keywords, "location": "India", "page": 1})
        if r.status_code != 200:
            return None
        out = []
        for j in r.json().get("jobs", []):
            it = _item(j.get("title"), j.get("company"), j.get("link"), j.get("snippet"), j.get("location") or "India", j.get("salary") or "Not disclosed", None, j.get("type") or "")
            if it:
                out.append(it)
        return out
    return await _cached(f"jooble:{keywords}", make)


async def _jsearch(client: httpx.AsyncClient, query: str, intern: bool) -> list[dict[str, Any]]:
    key = os.getenv("RAPIDAPI_KEY")
    if not key:
        return []

    async def make():
        params = {"query": f"{query} in India", "page": "1", "num_pages": "1", "country": "in", "date_posted": "month"}
        if intern:
            params["employment_types"] = "INTERN"
        r = await client.get("https://jsearch.p.rapidapi.com/search", params=params, headers={"X-RapidAPI-Key": key, "X-RapidAPI-Host": "jsearch.p.rapidapi.com"})
        if r.status_code != 200:
            return None
        out = []
        for j in r.json().get("data", []):
            loc = "Remote" if j.get("job_is_remote") else ", ".join(x for x in (j.get("job_city"), j.get("job_state")) if x) or "India"
            it = _item(j.get("job_title"), j.get("employer_name"), j.get("job_apply_link"), j.get("job_description"), loc,
                       _money(j.get("job_min_salary"), j.get("job_max_salary"), j.get("job_salary_currency") or "INR", (j.get("job_salary_period") or "year").lower()),
                       None, j.get("job_employment_type") or "")
            if it:
                exp = (j.get("job_required_experience") or {}).get("required_experience_in_months")
                if exp and kind_too_senior(exp):
                    continue
                out.append(it)
        return out
    return await _cached(f"jsearch:{query}:{intern}", make)


def kind_too_senior(months: Any) -> bool:
    try:
        return float(months) > 30  # more than 2.5 years asked: not for freshers
    except (TypeError, ValueError):
        return False


# ---- public entry -------------------------------------------------------------------------------------------------------------------

async def fetch_postings(kind: str, goals: list[str], today_iso: str, limit: int = 80) -> list[dict[str, Any]]:
    """Real postings for `kind` ('internship' or 'job') from every source that is switched on, best-matching the goals first."""
    if kind not in ("internship", "job"):
        return []
    base = "intern" if kind == "internship" else "fresher"
    queries = [base] + [f"{g} {base}" for g in (goals or [])[:3]]  # one query per career goal, plus the general one
    short = [re.sub(r"[^A-Za-z0-9+# ]", " ", g).strip() for g in (goals or [])[:3]]

    async with httpx.AsyncClient(timeout=_TIMEOUT, follow_redirects=True, headers=_UA) as client:
        tasks = [_arbeitnow(client), _remoteok(client), _himalayas(client), _workingnomads(client),
                 _themuse(client, "Internship" if kind == "internship" else "Entry Level")]
        for tag in (["intern", "internship"] if kind == "internship" else ["junior", "entry level"]) + short[:1]:
            tasks.append(_jobicy(client, tag))
        for q in queries[:4]:
            tasks += [_jooble(client, q), _jsearch(client, q, kind == "internship")]
        for q in (["intern", "internship", "trainee"] if kind == "internship" else ["junior", "entry level"]) + short[:2]:
            tasks.append(_remotive(client, q))
        results = await asyncio.gather(*tasks, return_exceptions=True)

    import logging
    logging.getLogger(__name__).info("job_apis %s: raw counts per source task = %s", kind, [len(r) if isinstance(r, list) else f"ERR {type(r).__name__}" for r in results])
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for res in results:
        if isinstance(res, Exception) or not res:
            continue
        for o in res:
            if not _fits_kind(kind, o["title"], "intern" if o.get("_intern") else ""):
                continue
            k = o["url"].split("?")[0].rstrip("/").lower()
            t = f"{o['title'].lower()}|{o['provider'].lower()}"
            if k in seen or t in seen:
                continue
            seen.update((k, t))
            o.pop("_intern", None)
            out.append(o)

    # goal-matching ones first, so a student's own field is on top
    def _rank(o: dict[str, Any]) -> int:
        hay = f"{o['title']} {o['description']}".lower()
        return -sum(1 for g in (goals or []) for t in re.findall(r"[a-z0-9+#]{3,}", g.lower()) if t not in {"engineer", "developer", "intern"} and t in hay)

    out.sort(key=_rank)
    return out[:limit]
