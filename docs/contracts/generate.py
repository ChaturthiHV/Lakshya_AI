"""Rewrites the endpoint tables in docs/contracts/<module>.md from the FastAPI OpenAPI schema.

    cd backend && PYTHONPATH=. DATABASE_URL=sqlite:// python ../docs/contracts/generate.py
"""
from pathlib import Path

from app.main import app

OUT = Path(__file__).resolve().parent
MODULE = {
    "student": ["/auth", "/consent", "/profile", "/assessment", "/dashboard", "/jd", "/admin", "/jobs"],
    "academics": ["/subjects", "/attendance", "/branches", "/career-goals", "/graph", "/skill-gap", "/skills"],
    "learning": ["/resources", "/projects", "/copilot", "/courses"],
    "planning": ["/roadmap", "/checkin", "/progress", "/risk", "/reminders"],
}


def module_of(path: str):
    for m, prefixes in MODULE.items():
        if any(path == p or path.startswith(p + "/") for p in prefixes):
            return m


def table(module: str) -> str:
    rows = []
    for path, ops in sorted(app.openapi()["paths"].items()):
        if module_of(path) != module:
            continue
        for method, op in ops.items():
            params = ", ".join(p["name"] + ("" if p.get("required") else "?") for p in op.get("parameters", []))
            rb = op.get("requestBody", {}).get("content", {})
            body = rb["application/json"]["schema"].get("$ref", "").split("/")[-1] if "application/json" in rb else ("multipart file" if rb else "")
            rows.append(f"| {method.upper()} `{path}` | {params or '-'} | {body or '-'} | {next(iter(op['responses']))} |")
    return "\n".join(rows)


START, END = "| Method and path | Query parameters (`?` = optional) | JSON body | Success |\n|---|---|---|---|\n", "\n\nAll routes except"
for m in MODULE:
    f = OUT / f"{m}.md"
    text = f.read_text(encoding="utf-8")
    a, b = text.index(START) + len(START), text.index(END)
    f.write_text(text[:a] + table(m) + text[b:], encoding="utf-8")
    print("updated", f.name)
