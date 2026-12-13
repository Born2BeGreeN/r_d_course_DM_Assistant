"""Authenticate and count one request before FastAPI reads the protected body."""
from dataclasses import dataclass
import hashlib
import hmac

from fastapi import Depends, HTTPException, Request, Security
from fastapi.routing import APIRoute
from fastapi.security import APIKeyHeader

from hw4.http_contracts import Grant
from hw4.model_budget import BudgetScope
from hw4.redis_controls import BudgetExceeded, ControlsUnavailable, RateLimited
from hw4.service import Principal


api_key_header = APIKeyHeader(name='X-API-Key', auto_error=False)


@dataclass(frozen=True)
class Credential:
    actor: Grant | Principal
    key_id: str


def credential_for_key(key, actor):
    # Stable across restarts. Never pass the bearer credential to Redis.
    key_id = hashlib.sha256(b'hw4:key-id:v1\0' + key.encode()).hexdigest()
    return Credential(actor, key_id)


async def authenticate(request: Request, supplied: str | None = Security(api_key_header)):
    if supplied is not None:
        for key, actor in request.app.state.settings.api_keys.items():
            if hmac.compare_digest(key.encode(), supplied.encode()):
                return credential_for_key(key, actor)
    raise HTTPException(401, 'invalid_credentials')


async def get_controls(request: Request):
    return request.app.state.controls


def limit_error(exc):
    if isinstance(exc, (RateLimited, BudgetExceeded)):
        code = 'rate_limited' if isinstance(exc, RateLimited) else 'daily_token_limit'
        return HTTPException(429, code, headers={'Retry-After': str(exc.retry_after)})
    return HTTPException(503, 'controls_unavailable')


async def admit(request: Request, credential=Depends(authenticate), controls=Depends(get_controls)):
    settings = request.app.state.settings
    try:
        await controls.rate_limit(credential.key_id, settings.request_limit, settings.window_seconds)
    except (RateLimited, ControlsUnavailable) as exc:
        raise limit_error(exc) from None
    request.state.credential = credential
    request.state.controls = controls
    request.state.budget = BudgetScope(controls, credential.key_id, settings.daily_tokens,
                                       settings.options.context)


async def actor(request: Request, _=Security(api_key_header)):
    # The header dependency also documents the security scheme on the public OpenAPI operation.
    return request.state.credential.actor


class ProtectedRoute(APIRoute):
    def get_route_handler(self):
        handle = super().get_route_handler()

        async def before_body(request: Request, _=Depends(admit)):
            return await handle(request)

        # This first handler has only header/server dependencies. The inner handler
        # keeps its normal Pydantic/OpenAPI contract, including for malformed JSON.
        return APIRoute(self.path, before_body, response_model=None,
                        dependency_overrides_provider=self.dependency_overrides_provider).get_route_handler()

