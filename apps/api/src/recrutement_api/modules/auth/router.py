"""Routes HTTP du module auth."""

from fastapi import APIRouter

router = APIRouter(prefix="/auth", tags=["auth"])
