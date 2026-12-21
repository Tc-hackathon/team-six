"""Routes HTTP du module assistant."""

from fastapi import APIRouter

router = APIRouter(prefix="/assistant", tags=["assistant"])
