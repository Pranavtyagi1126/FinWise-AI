"""Importing the models package registers every mapped class in one place,
so string-based relationships always resolve regardless of import order."""
from app.models import user  # noqa: F401
from app.models import financial  # noqa: F401
