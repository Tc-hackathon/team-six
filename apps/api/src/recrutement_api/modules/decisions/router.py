"""Routes HTTP du module decisions."""

from fastapi import APIRouter

router = APIRouter(prefix="/decisions", tags=["decisions"])
