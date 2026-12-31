"""Run CPython's own asyncio tests against any event loop implementation."""

from ._cases import make_test_cases

__all__ = ("make_test_cases",)
