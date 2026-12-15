from collections import deque
from functools import lru_cache
import ipaddress
import math
import threading
import time

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class SlidingWindowRateLimiter:
    """Bounded in-memory sliding-window rate limiter for single-process deployments.

    Note: In multi-worker or multi-instance deployments, buckets are per-process and reset on restart.
    """

    def __init__(
        self,
        window_seconds: int = 60,
        max_keys: int = 10_000,
        default_detail: str = "Rate limit exceeded. Please wait a moment and try again.",
    ) -> None:
        self.window_seconds = window_seconds
        self.max_keys = max(1, max_keys)
        self.default_detail = default_detail
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def tracked_key_count(self) -> int:
        with self._lock:
            return len(self._buckets)

    def clear_key(self, key: str) -> None:
        with self._lock:
            self._buckets.pop(key, None)

    def _prune_expired_locked(self, cutoff: float) -> None:
        stale_keys: list[str] = []
        for k, bucket in self._buckets.items():
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                stale_keys.append(k)
        for k in stale_keys:
            del self._buckets[k]

    def _ensure_capacity_for_new_key_locked(
        self, key: str, cutoff: float, limit_for_eviction: int | None = None
    ) -> bool:
        """Ensure a slot exists for a new key without breaking active rate-limit windows.

        Returns True if capacity is available, False if all slots hold active blocked buckets.
        """
        if key in self._buckets or len(self._buckets) < self.max_keys:
            return True

        self._prune_expired_locked(cutoff)
        if len(self._buckets) < self.max_keys:
            return True

        # Only evict buckets that have not reached the rate limit so blocked attackers cannot
        # flood synthetic keys to wipe their own active block.
        evict_candidate: str | None = None
        oldest_ts = float("inf")
        for existing_key, bucket in self._buckets.items():
            is_actively_limited = (
                limit_for_eviction is not None
                and limit_for_eviction > 0
                and len(bucket) >= limit_for_eviction
            )
            if is_actively_limited:
                continue
            last_seen = bucket[-1] if bucket else 0.0
            if last_seen < oldest_ts:
                oldest_ts = last_seen
                evict_candidate = existing_key

        if evict_candidate is not None:
            del self._buckets[evict_candidate]
            return True

        return False

    def assert_not_limited(
        self,
        key: str,
        limit: int,
        detail: str | None = None,
        window_seconds: int | None = None,
    ) -> None:
        """Raise HTTP 429 with Retry-After if `key` has already reached `limit`."""
        if limit <= 0:
            return

        effective_window = window_seconds or self.window_seconds
        now = time.monotonic()
        cutoff = now - effective_window

        with self._lock:
            bucket = self._buckets.get(key)
            if not bucket:
                return
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if not bucket:
                del self._buckets[key]
                return
            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(effective_window - (now - bucket[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail or self.default_detail,
                    headers={"Retry-After": str(retry_after)},
                )

    def record_hit(
        self,
        key: str,
        limit_for_eviction: int | None = None,
        window_seconds: int | None = None,
    ) -> None:
        """Record a timestamp for `key` within configured key bounds."""
        effective_window = window_seconds or self.window_seconds
        now = time.monotonic()
        cutoff = now - effective_window

        with self._lock:
            if not self._ensure_capacity_for_new_key_locked(key, cutoff, limit_for_eviction):
                return
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            bucket.append(now)

    def check_and_consume(
        self,
        key: str,
        limit: int,
        detail: str | None = None,
        window_seconds: int | None = None,
    ) -> None:
        """Consume one slot for `key` or raise HTTP 429 if limit is exceeded."""
        if limit <= 0:
            return

        effective_window = window_seconds or self.window_seconds
        now = time.monotonic()
        cutoff = now - effective_window

        with self._lock:
            if key not in self._buckets and not self._ensure_capacity_for_new_key_locked(
                key, cutoff, limit
            ):
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail or self.default_detail,
                    headers={"Retry-After": str(effective_window)},
                )

            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(effective_window - (now - bucket[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=detail or self.default_detail,
                    headers={"Retry-After": str(retry_after)},
                )

            bucket.append(now)


@lru_cache(maxsize=8)
def _compile_trusted_networks(
    cidrs_tuple: tuple[str, ...],
) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for raw in cidrs_tuple:
        try:
            networks.append(ipaddress.ip_network(raw, strict=False))
        except ValueError:
            continue
    return tuple(networks)


def _parse_ip(raw: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    if not raw:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return None
    # Handle bracketed IPv6 or ip:port forms safely
    if cleaned.startswith("[") and "]" in cleaned:
        cleaned = cleaned[1 : cleaned.index("]")]
    elif cleaned.count(":") == 1 and "." in cleaned:
        cleaned = cleaned.split(":", 1)[0]
    try:
        return ipaddress.ip_address(cleaned)
    except ValueError:
        return None


def _is_trusted_proxy(
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address | None,
    networks: tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...],
) -> bool:
    if ip_obj is None:
        return False
    return any(ip_obj in net for net in networks)


def extract_client_ip(request: Request) -> str:
    """Resolve client IP safely without trusting arbitrary client-supplied X-Forwarded-For.

    Only inspects X-Forwarded-For when trusted proxy handling is enabled AND the immediate
    socket peer belongs to configured TRUSTED_PROXY_CIDRS. Walks X-Forwarded-For right-to-left,
    stripping trusted proxy CIDRs and configured TRUSTED_OUTER_PROXY_HOPS so client-injected
    leftmost entries cannot spoof identity.
    """
    settings = get_settings()
    peer_host = request.client.host if request.client and request.client.host else None
    peer_ip = _parse_ip(peer_host)

    if settings.effective_trust_proxy_headers:
        trusted_nets = _compile_trusted_networks(tuple(settings.trusted_proxy_cidr_list))
        if _is_trusted_proxy(peer_ip, trusted_nets):
            forwarded = request.headers.get("x-forwarded-for")
            if forwarded:
                parsed_chain: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
                for part in forwarded.split(","):
                    ip_val = _parse_ip(part)
                    if ip_val is not None:
                        parsed_chain.append(ip_val)

                # Walk right-to-left: strip internal/trusted proxy hops first.
                while parsed_chain and _is_trusted_proxy(parsed_chain[-1], trusted_nets):
                    parsed_chain.pop()

                # Optionally peel configured outer CDN/edge hops on the right.
                outer_hops = max(0, settings.trusted_outer_proxy_hops)
                while outer_hops > 0 and len(parsed_chain) > 1:
                    parsed_chain.pop()
                    outer_hops -= 1

                if parsed_chain:
                    return str(parsed_chain[-1])

    if peer_ip is not None:
        return str(peer_ip)
    return peer_host or "unknown"


def extract_client_key(request: Request) -> str:
    """Return canonical rate-limit client key."""
    return extract_client_ip(request)


_settings = get_settings()
ai_generation_limiter = SlidingWindowRateLimiter(
    window_seconds=60,
    max_keys=_settings.rate_limiter_max_keys,
    default_detail="AI generation rate limit exceeded. Please wait a moment and try again.",
)
admin_login_limiter = SlidingWindowRateLimiter(
    window_seconds=_settings.login_rate_limit_window_seconds,
    max_keys=_settings.rate_limiter_max_keys,
    default_detail="Too many failed login attempts. Please try again later.",
)
analytics_event_limiter = SlidingWindowRateLimiter(
    window_seconds=60,
    max_keys=_settings.rate_limiter_max_keys,
    default_detail="Too many analytics requests. Please slow down.",
)
