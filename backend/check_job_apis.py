"""Run:  cd backend && python check_job_apis.py
Shows how many internships / jobs each free source returns from YOUR machine/server."""
import asyncio, httpx
from app.services import job_apis as j

async def main():
    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers=j._UA) as c:
        srcs = {
            "arbeitnow": j._arbeitnow(c), "remoteok": j._remoteok(c), "himalayas": j._himalayas(c),
            "workingnomads": j._workingnomads(c), "themuse(Internship)": j._themuse(c, "Internship"),
            "jobicy(intern)": j._jobicy(c, "intern"), "remotive(intern)": j._remotive(c, "intern"),
        }
        res = await asyncio.gather(*srcs.values(), return_exceptions=True)
    for name, r in zip(srcs, res):
        if isinstance(r, Exception):
            print(f"{name:22} ERROR {r!r}")
        else:
            print(f"{name:22} raw={len(r):4}  internships={sum(1 for o in r if j._fits_kind('internship', o['title'], 'intern' if o.get('_intern') else ''))}")
    final = await j.fetch_postings("internship", [], "")
    print("\nFINAL internships after filter/dedupe:", len(final))
    for o in final[:5]:
        print(" -", o["title"], "|", o["provider"], "|", o["url"])

asyncio.run(main())
