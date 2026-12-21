"""Routes HTTP du module demandes."""

from fastapi import APIRouter

router = APIRouter(prefix="/demandes", tags=["demandes"])
