"""Routes HTTP du module audit."""

from fastapi import APIRouter

router = APIRouter(prefix="/audit", tags=["audit"])
