"""Rewrites the endpoint tables in docs/contracts/<module>.md from the FastAPI OpenAPI schema.

    python docs/contracts/generate.py
"""
import sys
from pathlib import Path

# Ensure backend directory is in sys.path so 'import app.main' works from anywhere
ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.main import app

OUT = Path(__file__).resolve().parent
MODULE = {
    "student": ["/auth", "/consent", "/profile", "/assessment", "/dashboard", "/jd", "/admin", "/jobs", "/colleges"],
    "academics": ["/subjects", "/attendance", "/branches", "/career-goals", "/graph", "/skill-gap", "/skills"],
    "learning": ["/resources", "/projects", "/copilot", "/courses"],
    "planning": ["/roadmap", "/checkin", "/progress", "/risk", "/reminders", "/calendar"],
}

HTTP_METHODS = {"get", "post", "put", "delete", "patch", "options", "head"}


def module_of(path: str):
    for m, prefixes in MODULE.items():
        if any(path == p or path.startswith(p + "/") for p in prefixes):
            return m


def table(module: str) -> str:
    rows = []
    openapi = app.openapi()
    for path, ops in sorted(openapi.get("paths", {}).items()):
        if module_of(path) != module:
            continue
        for method, op in sorted(ops.items()):
            if method.lower() not in HTTP_METHODS or not isinstance(op, dict):
                continue
            params = ", ".join(
                p["name"] + ("" if p.get("required") else "?")
                for p in op.get("parameters", [])
                if isinstance(p, dict)
            )
            rb = (op.get("requestBody") or {}).get("content", {})
            if "application/json" in rb:
                body = rb["application/json"].get("schema", {}).get("$ref", "").split("/")[-1]
            elif rb:
                body = "multipart file"
            else:
                body = ""
            responses = op.get("responses", {})
            success_code = next(iter(responses)) if responses else "200"
            rows.append(f"| {method.upper()} `{path}` | {params or '-'} | {body or '-'} | {success_code} |")
    return "\n".join(rows)


START = "| Method and path | Query parameters (`?` = optional) | JSON body | Success |\n|---|---|---|---|\n"
END = "\n\nAll routes except"

for m in MODULE:
    f = OUT / f"{m}.md"
    text = f.read_text(encoding="utf-8").replace("\r\n", "\n")
    if START not in text or END not in text:
        print(f"Skipping {f.name}: delimiters not found")
        continue
    a = text.index(START) + len(START)
    b = text.index(END)
    new_text = text[:a] + table(m) + text[b:]
    f.write_text(new_text, encoding="utf-8")
    print("updated", f.name)
