"""Async API client for gridX energy management."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from .const import (
    API_COSTS_KPI_URL,
    API_EV_CONFIGURATION_URL,
    API_EV_PROFILES_URL,
    API_GATEWAY_APPLIANCES_URL,
    API_GATEWAY_FIRMWARE_URL,
    API_GATEWAYS_URL,
    API_HISTORICAL_URL,
    API_LIVE_URL,
    API_TARIFF_PRICES_URL,
    API_TARIFF_URL,
    API_V2_ACCEPT,
    AUTH0_AUDIENCE,
    AUTH0_GRANT_TYPE,
    AUTH0_SCOPE,
    AUTH0_TOKEN_URL,
    AUTH_COOLDOWN_SECONDS,
    CONNECTION_RETRIES,
    CONNECTION_RETRY_DELAY,
    DEFAULT_PROVIDER,
    PROVIDERS,
    Provider,
)
from .models import GridxSystemData, parse_live_data

_LOGGER = logging.getLogger(__name__)


class GridxError(Exception):
    """Base exception for gridX API errors."""


class GridxAuthenticationError(GridxError):
    """Authentication failed (bad credentials, expired, 401/403)."""


class GridxConnectionError(GridxError):
    """Connection failed (timeout, DNS, refused)."""


class GridxApiError(GridxError):
    """Unexpected API error (5xx, bad response)."""


class GridxNotFoundError(GridxApiError):
    """The requested resource does not exist (404)."""


# Transient connection-layer errors that warrant a brief retry.
# Excludes ClientResponseError (HTTP-level, the server replied) and
# ClientPayloadError (mid-stream corruption — not helped by retry).
_TRANSIENT_EXCEPTIONS: tuple[type[BaseException], ...] = (
    TimeoutError,
    aiohttp.ClientConnectionError,
)


async def _retry_transient(
    coro_factory: Callable[[], Awaitable[Any]],
    op_name: str = "request",
) -> Any:
    """Run an async HTTP coroutine, retrying on transient connection errors.

    Only TimeoutError and aiohttp.ClientConnectionError trigger a retry
    (DNS timeout, connection refused, read timeout). HTTP-level errors
    (4xx, 5xx via raise_for_status) and Gridx*Error subclasses bubble out
    immediately. Delay between attempts doubles each time (1s, 2s, 4s, ...).

    Auth0 hostnames have CNAME chains (gridx.eu.auth0.com →
    pivot.prod.auth0edge.com → cdn.cloudflare.net) with 2s TTLs on
    intermediate hops, making DNS lookups more brittle than for single
    A-record hosts. Brief retries with exponential backoff absorb that.
    """
    delay = CONNECTION_RETRY_DELAY
    last_err: BaseException | None = None
    for attempt in range(CONNECTION_RETRIES + 1):
        try:
            return await coro_factory()
        except _TRANSIENT_EXCEPTIONS as err:
            last_err = err
            if attempt < CONNECTION_RETRIES:
                _LOGGER.debug(
                    "gridX %s attempt %d/%d failed (%s) — retrying in %.1fs",
                    op_name,
                    attempt + 1,
                    CONNECTION_RETRIES + 1,
                    err,
                    delay,
                )
                await asyncio.sleep(delay)
                delay *= 2
                continue
            # Exhausted retries — re-raise original type for outer handlers
            raise
    # Unreachable, but keeps type-checker happy
    assert last_err is not None
    raise last_err


def _resolve_provider(provider: Provider | str | None) -> Provider:
    """Resolve a Provider, a key, or None into a Provider object.

    Unknown keys fall back to the default with a warning so a stale
    config entry can't break startup outright.
    """
    if isinstance(provider, Provider):
        return provider
    key = provider or DEFAULT_PROVIDER
    if key not in PROVIDERS:
        _LOGGER.warning(
            "Unknown gridX provider %r, falling back to %s", key, DEFAULT_PROVIDER
        )
        key = DEFAULT_PROVIDER
    return PROVIDERS[key]


class GridxApi:
    """Async client for the gridX API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        email: str,
        password: str,
        provider: Provider | str | None = None,
    ) -> None:
        """Initialize the API client.

        ``provider`` may be a Provider, a key into PROVIDERS, or None
        (defaults to E.ON Home Manager for backward compatibility).
        """
        self._session = session
        self._email = email
        self._password = password
        self._provider = _resolve_provider(provider)
        self._token: dict[str, Any] | None = None
        self._last_auth_attempt: float = 0  # monotonic timestamp

    async def authenticate(self) -> None:
        """Authenticate with Auth0 and store the token."""
        now = time.monotonic()
        if (
            self._token is not None
            and now - self._last_auth_attempt < AUTH_COOLDOWN_SECONDS
        ):
            # Cooldown: skip hitting Auth0 again
            return

        self._last_auth_attempt = now

        payload = {
            "grant_type": AUTH0_GRANT_TYPE,
            "username": self._email,
            "password": self._password,
            "client_id": self._provider.client_id,
            "audience": AUTH0_AUDIENCE,
            "realm": self._provider.realm,
            "scope": AUTH0_SCOPE,
        }

        async def _do_request() -> dict[str, Any]:
            async with self._session.post(AUTH0_TOKEN_URL, json=payload) as resp:
                if resp.status in (401, 403):
                    raise GridxAuthenticationError(
                        f"Authentication failed: HTTP {resp.status}"
                    )
                resp.raise_for_status()
                return await resp.json()

        try:
            data = await _retry_transient(_do_request, op_name="auth")
        except aiohttp.ClientResponseError as err:
            if err.status in (401, 403):
                raise GridxAuthenticationError(
                    f"Authentication failed: HTTP {err.status}"
                ) from err
            raise GridxApiError(f"Auth API error: {err}") from err
        except (TimeoutError, aiohttp.ClientError) as err:
            raise GridxConnectionError(f"Connection error during auth: {err}") from err

        expires_in = data.get("expires_in", 3600)
        self._token = {
            "access_token": data.get("access_token"),
            "id_token": data.get("id_token"),
            "refresh_token": data.get("refresh_token"),
            "expires_at": time.monotonic() + expires_in,
        }

    async def _refresh_token(self) -> None:
        """Refresh the access token using the stored refresh token."""
        if not self._token or not self._token.get("refresh_token"):
            raise GridxAuthenticationError("No refresh token available")

        payload = {
            "grant_type": "refresh_token",
            "refresh_token": self._token["refresh_token"],
            "client_id": self._provider.client_id,
        }

        # NOTE: refresh-token grants are NOT wrapped with _retry_transient.
        # Auth0 rotates refresh tokens by default; if the server consumed
        # the token but our TCP read timed out, replaying the same refresh
        # token on retry can trigger refresh-token-reuse detection and
        # invalidate the entire token family. Instead, on transient failure
        # we let GridxConnectionError bubble up — _ensure_token() catches it
        # and falls back to a full password re-auth (which IS retried,
        # because it's idempotent).
        try:
            async with self._session.post(AUTH0_TOKEN_URL, json=payload) as resp:
                if resp.status in (401, 403):
                    raise GridxAuthenticationError(
                        f"Token refresh failed: HTTP {resp.status}"
                    )
                resp.raise_for_status()
                data = await resp.json()
        except aiohttp.ClientResponseError as err:
            if err.status in (401, 403):
                raise GridxAuthenticationError(
                    f"Token refresh failed: HTTP {err.status}"
                ) from err
            raise GridxApiError(f"Token refresh API error: {err}") from err
        except (TimeoutError, aiohttp.ClientError) as err:
            raise GridxConnectionError(
                f"Connection error during token refresh: {err}"
            ) from err

        expires_in = data.get("expires_in", 3600)
        self._token = {
            "access_token": data.get("access_token"),
            "id_token": data.get("id_token"),
            "refresh_token": data.get(
                "refresh_token", self._token.get("refresh_token")
            ),
            "expires_at": time.monotonic() + expires_in,
        }

    async def _ensure_token(self) -> None:
        """Ensure we have a valid, non-expired token."""
        if self._token is None:
            await self.authenticate()
            return

        # If token expires within 60 seconds, try to refresh
        if self._token["expires_at"] - time.monotonic() < 60:
            try:
                await self._refresh_token()
            except GridxError:
                # Fall back to full re-auth (bypass cooldown by resetting timestamp)
                self._last_auth_attempt = 0
                await self.authenticate()

    async def _request(
        self,
        method: str,
        url: str,
        *,
        json: Any = None,
        accept: str | None = None,
        _retried: bool = False,
    ) -> Any:
        """Perform an authenticated request and return the JSON body.

        Only used for idempotent calls (GET, and PATCH with a fixed body), so
        transient connection errors are retried.
        """
        await self._ensure_token()

        # The access token is what the API audience is issued for; the ID token
        # is only kept as a fallback for token responses without one.
        token = self._token.get("access_token") or self._token["id_token"]
        headers = {"Authorization": f"Bearer {token}"}
        if accept is not None:
            headers["accept"] = accept

        async def _do_request() -> Any:
            async with self._session.request(
                method, url, headers=headers, json=json
            ) as resp:
                if resp.status in (401, 403):
                    # Surface as ClientResponseError so the outer except can
                    # decide whether to refresh the token and retry once.
                    resp.raise_for_status()
                if resp.status >= 500:
                    raise GridxApiError(f"Server error: HTTP {resp.status}")
                resp.raise_for_status()
                # v2 endpoints answer with a vendor media type
                return await resp.json(content_type=None)

        try:
            return await _retry_transient(_do_request, op_name=method)
        except GridxError:
            raise
        except aiohttp.ClientResponseError as err:
            if err.status in (401, 403):
                if not _retried:
                    self._token = None
                    return await self._request(
                        method, url, json=json, accept=accept, _retried=True
                    )
                raise GridxAuthenticationError(
                    f"API request unauthorized: HTTP {err.status}"
                ) from err
            if err.status >= 500:
                raise GridxApiError(f"Server error: HTTP {err.status}") from err
            if err.status == 404:
                raise GridxNotFoundError(f"Not found: {err}") from err
            raise GridxApiError(f"API error: {err}") from err
        except (TimeoutError, aiohttp.ClientError) as err:
            raise GridxConnectionError(f"Connection error: {err}") from err

    async def _get(self, url: str, *, accept: str | None = None) -> Any:
        """Perform an authenticated GET request."""
        return await self._request("GET", url, accept=accept)

    async def _patch(self, url: str, data: dict[str, Any]) -> Any:
        """Perform an authenticated PATCH request with a JSON body."""
        return await self._request("PATCH", url, json=data, accept=API_V2_ACCEPT)

    async def async_get_gateways(self) -> list[str]:
        """Return list of system IDs from the gateways endpoint."""
        data = await self._get(API_GATEWAYS_URL)
        try:
            return [str(entry["system"]["id"]) for entry in data]
        except (KeyError, TypeError, ValueError) as err:
            raise GridxApiError("Unexpected gateways payload") from err

    async def async_get_gateway_ids(self) -> dict[str, str]:
        """Return a mapping of system ID to gateway ID."""
        data = await self._get(API_GATEWAYS_URL)
        try:
            return {str(entry["system"]["id"]): str(entry["id"]) for entry in data}
        except (KeyError, TypeError, ValueError) as err:
            raise GridxApiError("Unexpected gateways payload") from err

    async def async_get_ev_configuration(
        self, gateway_id: str, appliance_id: str
    ) -> dict[str, Any]:
        """Return the EV configuration of a charging station."""
        url = API_EV_CONFIGURATION_URL.format(gateway_id, appliance_id)
        data = await self._get(url, accept=API_V2_ACCEPT)
        if not isinstance(data, dict):
            raise GridxApiError("Unexpected EV configuration payload")
        return data

    async def async_patch_ev_configuration(
        self, gateway_id: str, appliance_id: str, data: dict[str, Any]
    ) -> dict[str, Any]:
        """Update the EV configuration and return the full new configuration."""
        url = API_EV_CONFIGURATION_URL.format(gateway_id, appliance_id)
        result = await self._patch(url, data)
        if not isinstance(result, dict):
            raise GridxApiError("Unexpected EV configuration payload")
        return result

    async def async_get_ev_profiles(self, system_id: str) -> list[dict[str, Any]]:
        """Return the EV profiles of a system."""
        data = await self._get(API_EV_PROFILES_URL.format(system_id))
        if not isinstance(data, list):
            raise GridxApiError("Unexpected EV profiles payload")
        return [profile for profile in data if isinstance(profile, dict)]

    async def async_get_live_data(self, system_id: str) -> GridxSystemData:
        """Return parsed live data for the given system ID."""
        url = API_LIVE_URL.format(system_id)
        data = await self._get(url)
        try:
            return parse_live_data(data)
        except (AttributeError, TypeError, ValueError) as err:
            raise GridxApiError("Unexpected live data payload") from err

    async def async_get_historical_data(
        self,
        system_id: str,
        start: str,
        end: str,
        resolution: str = "1d",
    ) -> dict[str, Any]:
        """Return raw historical data for the given system ID."""
        url = (
            f"{API_HISTORICAL_URL.format(system_id)}"
            f"?interval={start}/{end}&resolution={resolution}"
        )
        data = await self._get(url)
        if not isinstance(data, dict):
            raise GridxApiError("Unexpected historical data payload")
        return data

    async def async_get_tariff_prices(
        self, system_id: str, start: str, end: str
    ) -> dict[str, Any]:
        """Return the tariff end prices of a system for the given interval."""
        url = f"{API_TARIFF_PRICES_URL.format(system_id)}?interval={start}/{end}"
        data = await self._get(url)
        if not isinstance(data, dict) or not isinstance(data.get("periods"), list):
            raise GridxApiError("Unexpected tariff prices payload")
        return data

    async def async_get_tariff(self, system_id: str) -> dict[str, Any]:
        """Return the tariff configuration of a system."""
        data = await self._get(API_TARIFF_URL.format(system_id))
        if not isinstance(data, dict):
            raise GridxApiError("Unexpected tariff payload")
        return data

    async def async_get_costs_kpi(
        self, system_id: str, start: str, end: str
    ) -> dict[str, Any]:
        """Return the daily cost KPIs of a system for the given interval.

        gridX only returns completed days, bucketed by UTC day, and only when
        the interval starts on a day boundary.
        """
        url = f"{API_COSTS_KPI_URL.format(system_id)}?interval={start}/{end}"
        data = await self._get(url)
        if not isinstance(data, dict) or not isinstance(data.get("periods"), list):
            raise GridxApiError("Unexpected costs KPI payload")
        return data

    async def async_get_gateway_appliances(
        self, gateway_id: str
    ) -> list[dict[str, Any]]:
        """Return the appliances registered on a gateway."""
        data = await self._get(API_GATEWAY_APPLIANCES_URL.format(gateway_id))
        if not isinstance(data, list):
            raise GridxApiError("Unexpected gateway appliances payload")
        return [appliance for appliance in data if isinstance(appliance, dict)]

    async def async_get_gateway_firmware(self, gateway_id: str) -> dict[str, str]:
        """Return the gateway firmware versions keyed by component name."""
        data = await self._get(API_GATEWAY_FIRMWARE_URL.format(gateway_id))
        components = data.get("components") if isinstance(data, dict) else None
        if not isinstance(components, list):
            raise GridxApiError("Unexpected gateway firmware payload")
        return {
            str(component["name"]): str(component["version"])
            for component in components
            if isinstance(component, dict)
            and component.get("name")
            and component.get("version")
        }
