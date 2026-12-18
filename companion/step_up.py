# SPDX-License-Identifier: AGPL-3.0-only
"""Step-up sign-in: make a signed-in person type their password again at
Auth0 before an action that changes how they sign in (password, address).

`start` begins an ordinary authorization-code flow with `prompt=login` and
the person's address prefilled, recording in the pre-login attempt who must
come back and what the sign-in unlocks. The callback hands such an attempt
to `finish`, which runs the registered action and answers with the
interstitial the sign-in uses, carrying the new session cookie.

Security invariants:
- The action runs only when the callback resolved to the very person who
  started it (`bound_user_id`) and the token says they typed their password
  after the attempt began (`auth_time`); otherwise nothing changes and the
  failure is audited.
- What the action needs (`payload`) stays in the server-side attempt, never
  in a cookie or an address.
- Only purposes registered by server code exist; an unknown one fails.
"""
from companion import audit, auth, fleet_moves, login_page, oidc

ACCOUNT_ROUTE = "/account"
ACTION_STEP_UP = "user.step_up"
# A little slack for the provider's clock against ours, in seconds.
AUTH_TIME_LEEWAY_S = 30

_PURPOSES = {}


def register(purpose, action, failed_flash, ends_session=False):
    """Register `action(h, attempt, user_id)` for `purpose`: it returns the
    (target, label Message) the interstitial continues to, or None when the
    action failed, and then the person lands on Account with
    `failed_flash`. With `ends_session`, a successful action leaves the
    browser signed out (the action removed the account the new session
    belonged to) instead of carrying the new session cookie."""
    _PURPOSES[purpose] = (action, failed_flash, ends_session)


def _account_with(flash_key):
    return fleet_moves.with_flash(ACCOUNT_ROUTE, flash_key)


def start(h, principal, purpose, payload=""):
    """Answer a POST that asks for `purpose`: a redirect to the identity
    provider's sign-in, forced and prefilled, or back to Account with the
    purpose's failure toast when sign-in through Auth0 is not set up."""
    failed_flash = _PURPOSES[purpose][1]
    try:
        cfg = h._auth0_config()
    except oidc.Auth0ConfigError:
        cfg = None
    if cfg is None or principal is None or principal.user_id is None:
        return h.redirect(_account_with(failed_flash))
    from companion import sign_in  # the attempt table lives with the sign-in flow

    attempt_id, attempt = sign_in.ATTEMPTS.create(
        ACCOUNT_ROUTE, bound_user_id=principal.user_id, purpose=purpose, payload=payload)
    location = oidc.authorize_url(
        cfg, attempt.state, attempt.nonce, attempt.challenge,
        prompt=login_page.PROMPT_LOGIN, login_hint=principal.email or None)
    return h.redirect(location, set_cookie=auth.oidc_attempt_set_cookie_header(attempt_id))


def _fresh(attempt, claims):
    return (claims.auth_time is not None
            and claims.auth_time >= attempt.created_at - AUTH_TIME_LEEWAY_S)


def finish(h, attempt, claims, user_id, token):
    """The callback's answer for a step-up `attempt` that signed in as
    `user_id` (its new session stored for `token`)."""
    action, failed_flash, ends_session = _PURPOSES.get(attempt.purpose, (None, None, False))
    target = None
    if action is not None and user_id == attempt.bound_user_id and _fresh(attempt, claims):
        target = action(h, attempt, user_id)
    else:
        audit.record_standalone(
            h, ACTION_STEP_UP, "user", str(user_id), "denied",
            {"purpose": attempt.purpose,
             "reason": "other_person" if user_id != attempt.bound_user_id else "not_fresh"})
    signed_out = target is not None and ends_session
    if target is None:
        target = (_account_with(failed_flash) if failed_flash else ACCOUNT_ROUTE,
                  login_page.CONTINUE_TARGET_ACCOUNT)
    location, label = target
    kind = login_page.INTERSTITIAL_OUT if signed_out else login_page.INTERSTITIAL_IN
    session_cookie = (auth.logout_set_cookie_header() if signed_out
                      else auth.session_set_cookie_header(token))
    page = login_page.interstitial_page(kind, location, label, h._pre_session_theme())
    return h.send_html(200, page, set_cookies=[
        session_cookie, auth.oidc_attempt_clear_cookie_header()])
