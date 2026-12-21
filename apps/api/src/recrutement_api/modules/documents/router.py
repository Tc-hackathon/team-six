"""Routes HTTP du module documents."""

from fastapi import APIRouter

router = APIRouter(prefix="/documents", tags=["documents"])
