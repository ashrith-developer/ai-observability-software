from __future__ import annotations

import os
from collections.abc import Callable
from functools import wraps
from typing import Any, TypeVar

F = TypeVar("F", bound=Callable[..., Any])


def traced(name: str) -> Callable[[F], F]:
    """Use LangSmith tracing when configured, otherwise keep local execution clean."""
    if os.getenv("LANGSMITH_TRACING", "").lower() not in {"true", "1", "yes"}:
        return lambda func: func

    try:
        from langsmith import traceable
    except Exception:
        return lambda func: func

    def decorator(func: F) -> F:
        wrapped = traceable(name=name)(func)

        @wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            return wrapped(*args, **kwargs)

        return sync_wrapper  # type: ignore[return-value]

    return decorator
