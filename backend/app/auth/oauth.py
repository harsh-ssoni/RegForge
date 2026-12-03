import secrets
from urllib.parse import urlencode, quote, unquote, urlsplit
import httpx
from sqlalchemy.orm import Session
from fastapi import APIRouter,HTTPException,Request,Depends
from fastapi.responses import RedirectResponse,JSONResponse
from app.core.config import settings
from app.supabase_db.session import get_db

from app.services.user_service import get_user_by_github_id,create_user,update_user
from app.services.service_session import create_session

router = APIRouter(
    prefix="/api/auth/github",
    tags=["GitHub Authentication"]
)

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_URL = "https://api.github.com/user"

RETURN_TO_COOKIE = "oauth_return_to"


def _allowed_return_origins() -> set[str]:
    """Origins the callback may send the browser back to after sign-in.

    The web dashboard (FRONTEND_URL) is always allowed. Other clients, such
    as the Flutter app running in a browser, are listed in
    OAUTH_ALLOWED_RETURN_ORIGINS. Anything else is ignored, so this can't be
    used as an open redirect.
    """
    origins = {_origin(settings.FRONTEND_URL)}
    origins.update(
        _origin(o) for o in settings.OAUTH_ALLOWED_RETURN_ORIGINS.split(",") if o.strip()
    )
    origins.discard(None)
    return origins


def _origin(url: str) -> str | None:
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}"


def _safe_return_to(url: str | None) -> str | None:
    if not url:
        return None
    origin = _origin(url)
    if origin is None or origin not in _allowed_return_origins():
        return None
    parts = urlsplit(url)
    # Keep the path, drop query/fragment: only a landing page is needed.
    return f"{origin}{parts.path or '/'}"


REDIRECT_URI_COOKIE = "oauth_redirect_uri"


def _allowed_redirect_uris() -> list[str]:
    """OAuth callback URLs registered on the GitHub OAuth App.

    GITHUB_OAUTH_REDIRECT_URI is the default; GITHUB_OAUTH_REDIRECT_URIS
    (comma separated) adds more, e.g. localhost for the web dashboard plus an
    ngrok address for the phone. Every entry must also be registered on GitHub.
    """
    uris = [settings.GITHUB_OAUTH_REDIRECT_URI.strip()]
    uris += [u.strip() for u in settings.GITHUB_OAUTH_REDIRECT_URIS.split(",") if u.strip()]
    return list(dict.fromkeys(u for u in uris if u))


def _redirect_uri_for(request: Request) -> str:
    """Pick the callback on the same host the sign-in started on.

    The OAuth state cookie is set on that host, so GitHub must send the
    browser back to it. Matching is by host only (scheme can be rewritten by
    a tunnel such as ngrok); unknown hosts fall back to the default.
    """
    host = (request.headers.get("x-forwarded-host") or request.headers.get("host") or "").lower()
    for uri in _allowed_redirect_uris():
        if urlsplit(uri).netloc.lower() == host:
            return uri
    return settings.GITHUB_OAUTH_REDIRECT_URI


@router.get("/login")
async def github_login(request: Request, redirect_to: str | None = None):
    state = secrets.token_urlsafe(32)
    return_to = _safe_return_to(redirect_to)
    redirect_uri = _redirect_uri_for(request)

    params = {
        "client_id":settings.GITHUB_OAUTH_CLIENT_ID,
        "redirect_uri":redirect_uri,
        "scope":"read:user user:email",
        "state":state,
    }

    authorization_url = (
        f"{GITHUB_AUTHORIZE_URL}?{urlencode(params)}"
    )

    response = RedirectResponse(authorization_url)

    response.set_cookie(
        key="github_oauth_state",
        value=state,
        httponly=True,
        secure=settings.ENVIRONMENT =="production",
        samesite="lax",
        max_age=600,
        path="/api/auth/github",
    )

    # GitHub requires the token exchange to repeat the exact redirect_uri.
    response.set_cookie(
        key=REDIRECT_URI_COOKIE,
        value=quote(redirect_uri, safe=""),
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
        max_age=600,
        path="/api/auth/github",
    )

    if return_to:
        response.set_cookie(
            key=RETURN_TO_COOKIE,
            # URL-encoded so the value is a plain cookie token (no quoting).
            value=quote(return_to, safe=""),
            httponly=True,
            secure=settings.ENVIRONMENT == "production",
            samesite="lax",
            max_age=600,
            path="/api/auth/github",
        )
    else:
        response.delete_cookie(key=RETURN_TO_COOKIE, path="/api/auth/github")

    return response

@router.get("/callback")
async def github_callback(
    request:Request,
    code:str,
    state:str,
    db:Session = Depends(get_db)
):
    stored_state = request.cookies.get("github_oauth_state")
    if (
        not stored_state
        or not secrets.compare_digest(stored_state,state)
    ):
        raise HTTPException(
            status_code = 400,
            detail="Invalid OAuth state."
        )

    # Same callback URL as the login step chose (re-validated against the
    # allowlist so a tampered cookie can't inject an arbitrary URL).
    chosen = unquote(request.cookies.get(REDIRECT_URI_COOKIE, ""))
    redirect_uri = chosen if chosen in _allowed_redirect_uris() else _redirect_uri_for(request)

    async with httpx.AsyncClient(timeout=15.0) as client:

        token_response = await client.post(
            GITHUB_TOKEN_URL,
            headers={"Accept":"application/json"},
            data={
                "client_id":settings.GITHUB_OAUTH_CLIENT_ID,
                "client_secret":settings.GITHUB_OAUTH_CLIENT_SECRET,
                "code":code,
                "redirect_uri":redirect_uri,
            },
        )

        if token_response.status_code !=200:
            raise HTTPException(
                status_code=502,
                detail="GitHub token exchange failed."
            )

        token_data = token_response.json()

        if token_data.get("error"):
            raise HTTPException(
                status_code=400,
                detail="GitHub Authentication Failed."
            )

        access_token = token_data.get("access_token")

        if not access_token:
            raise HTTPException(
                status_code = 400,
                detail = "GitHub did not return an access token."
            )

        user_response = await client.get(
            GITHUB_USER_URL,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Accept":"application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

        if user_response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail="Unable to retrieve GitHub profile."
            )

        github_user = user_response.json()

        user = get_user_by_github_id(db,github_user["id"])

        if user :
            user = update_user(
                db,
                user,
                github_user
            )

        else:
            user = create_user(
                db,github_user
            )

        session_id = create_session(
            db,
            user.id
        )


        # response = JSONResponse(
        #     content={
        #         "message":"GitHub authentication successful",
        #         "authenticated":True,
        #         "github_user":{
        #             "id":github_user.get("id"),
        #             "login":github_user.get("login"),
        #             "name":github_user.get("name"),
        #             "avatar_url":github_user.get("avatar_url"),
        #             "profile_url":github_user.get("html_url"),
        #         }
        #     }
        # )
        username = quote(github_user["login"],safe="")
        # Return to the client that started the login (re-validated here),
        # e.g. the Flutter app in a browser; default to the web dashboard.
        return_to = _safe_return_to(unquote(request.cookies.get(RETURN_TO_COOKIE, "")))
        response = RedirectResponse(
            url = return_to or f"{settings.FRONTEND_URL.rstrip('/')}/{username}",
            status_code=302,
        )
        response.delete_cookie(key=RETURN_TO_COOKIE, path="/api/auth/github")
        

        response.set_cookie(
            key="regforge_session",
            value=session_id,
            httponly=True,
            secure=settings.ENVIRONMENT == "production",
            samesite="lax",
            max_age=60 * 60 * 24 * 7,
            path="/"
        )


        response.delete_cookie(
            key="github_oauth_state",
            path="/api/auth/github",
        )
        response.delete_cookie(key=REDIRECT_URI_COOKIE, path="/api/auth/github")

        response.headers["Cache-Control"]="no-store"

        return response