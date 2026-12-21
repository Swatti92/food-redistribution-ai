"""Combines the role routers into one router for app/api.py and starts the background sweeper.

    from app.routers.portal import router as portal_router
    app.include_router(portal_router)

Modules: account (sign in / sign up), donor, ngo, admin, alerts. Shared SQL is in shared.py.
"""
import os

from fastapi import APIRouter

from app.matching import start_sweeper
from app.routers import account, admin, alerts, donor, ngo

router = APIRouter()
for module in (account, donor, ngo, admin, alerts):
    router.include_router(module.router)

_fails = account._fails  # login lockout state (the tests clear it between runs)

if os.getenv("DISABLE_SWEEPER") != "1":
    start_sweeper()
