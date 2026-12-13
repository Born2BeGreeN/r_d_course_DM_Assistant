"""Bounded route names and the operator-only aggregate view."""
import re

from fastapi import Depends, HTTPException, Request, Response

from hw4.gateway import authenticate, credential_for_key
from hw4.http_contracts import Grant
from hw4.redis_controls import ControlsUnavailable


_ROUTES = {'/v1/ask': 'ask', '/v1/ask/stream': 'stream', '/chat': 'chat',
           '/healthz': 'health', '/metrics': 'metrics', '/jobs': 'job_submit',
           '/v1/approvals': 'approvals'}


def route_name(path):
    if path in _ROUTES:
        return _ROUTES[path]
    if re.fullmatch(r'/jobs/[^/]+', path):
        return 'job_status'
    decision = re.fullmatch(r'/v1/approvals/[^/]+/(confirm|cancel)', path)
    return decision[1] if decision else 'other'


def install_metrics(app):
    # Authenticate independently of Redis, including when its admission scripts are down.
    @app.get('/metrics')
    async def metrics(request: Request, response: Response, credential=Depends(authenticate)):
        if not isinstance(credential.actor, Grant) or not credential.actor.can_observe:
            raise HTTPException(403, 'scope_denied')
        state = request.app.state
        config = state.settings
        view = state.observability.snapshot()
        keys = [credential_for_key(key, grant).key_id for key, grant in config.api_keys.items()]
        sessions = state.sessions
        pressure = view['saturation']
        pressure.update(agent_turns_active=len(sessions.active), agent_turn_capacity=sessions.capacity,
                        model_attempts_active=sessions.model.active, model_attempt_capacity=sessions.capacity,
                        search_outstanding=len(sessions.search.pool.pending), search_capacity=config.search_capacity,
                        job_worker_capacity=1, queue_limit=config.job_queue_capacity,
                        rate_window_capacity=len(keys)*config.request_limit,
                        token_day_capacity=len(keys)*config.daily_tokens)
        try:
            pressure['rate_window_attempts'], pressure['day_tokens_used_or_held'] = await state.controls.consumption(
                keys, config.window_seconds)
        except ControlsUnavailable:
            pressure.update(rate_window_attempts=None, day_tokens_used_or_held=None)
        try:
            pressure['queue_depth'] = await state.jobs.store.queue_depth()
        except ControlsUnavailable:
            pressure['queue_depth'] = None
        response.headers['Cache-Control'] = 'private, no-store'
        return view
