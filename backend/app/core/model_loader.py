"""Imports every module under app.models so Base.metadata knows all tables (Alembic and tests use this)."""
import importlib
import pkgutil

import app.models as models_pkg


def load_models() -> None:
    for info in pkgutil.walk_packages(models_pkg.__path__, prefix=f"{models_pkg.__name__}."):
        importlib.import_module(info.name)
