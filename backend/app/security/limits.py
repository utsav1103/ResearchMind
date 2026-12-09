"""Bounded process-local admission control; shared deployment requires shared limiter."""
from collections import OrderedDict
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request

_lock = Lock()
_windows: OrderedDict[tuple[str, str], tuple[float, int]] = OrderedDict()


def admit(request: Request, action: str) -> None:
    key = (action, request.client.host if request.client else 'unknown')
    now = monotonic()
    with _lock:
        for old in list(_windows):
            if _windows[old][0] <= now:
                del _windows[old]
        if key not in _windows and len(_windows) >= 4096:
            raise HTTPException(429, 'Try again later', headers={'Retry-After': '60'})
        deadline, count = _windows.get(key, (now + 60, 0))
        if count >= 10:
            raise HTTPException(429, 'Try again later', headers={'Retry-After': str(max(1, int(deadline-now)+1))})
        _windows[key] = (deadline, count + 1)
