"""Includes every `router` found in app/api/<module>/<file>.py. Nothing to register by hand."""
import importlib
import pkgutil

from fastapi import APIRouter, FastAPI

import app.api as api_pkg


def include_all_routers(app: FastAPI) -> None:
    for info in pkgutil.walk_packages(api_pkg.__path__, prefix=f"{api_pkg.__name__}."):
        if info.ispkg:
            continue
        module = importlib.import_module(info.name)
        router = getattr(module, "router", None)
        if isinstance(router, APIRouter):
            app.include_router(router)
