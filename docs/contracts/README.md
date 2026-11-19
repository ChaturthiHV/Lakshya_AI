# Contracts

One file per module: the HTTP endpoints it serves and the Python functions other modules may call.
Regenerate the endpoint tables after changing a route:

```bash
cd backend
PYTHONPATH=. DATABASE_URL=sqlite:// python ../docs/contracts/generate.py
```
