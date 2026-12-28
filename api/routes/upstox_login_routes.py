from anyio import from_thread
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from utils.upstox_login_manager import UpstoxLoginManager
from services.index_data_service import IndexFeedConnectionManager
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session
from config.upstox_login_config import settings
from database.dependencies import get_db
from schemas.upstox_login_schemas import (
    ForgotPasswordRequest,
    SignupRequest,
    UpstoxLoginRequest,
)
from services.upstox_login_service import (
    UpstoxLoginService
)

router = APIRouter(
    prefix="/api/upstox",
    tags=["Upstox Signup & Login"]
)


@router.post("/signup")
def signup(
    payload: SignupRequest,
    db: Session = Depends(get_db)
):
    return UpstoxLoginService.signup(
        db=db,
        payload=payload
    )




@router.post("/authorize")
def authorize(
    payload: UpstoxLoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db)
):
    # The callback may be on a different host from the dashboard.
    proof = UpstoxLoginManager.generate_state()
    result = UpstoxLoginService.generate_login_url(
        db=db,
        upstox_user_id=payload.upstox_user_id,
        password=payload.password,
        state=IndexFeedConnectionManager.proof_digest(proof),
    )
    if result.get("success"):
        response.delete_cookie("index_login", path="/api/upstox/index-data")
        response.set_cookie(
            "index_login", proof, path="/api/upstox",
            httponly=True, secure=request.url.scheme == "https", samesite="lax",
        )
        response.headers["Cache-Control"] = "no-store"
    return result


def _callback_response(result: dict) -> JSONResponse:
    """Return a safe, meaningful HTTP response for OAuth completion."""
    message = result.get("message", "Unable to complete Upstox authentication")
    status_code = 400
    if message == "Authorization code has already been used":
        status_code = 409
    elif message == "Unable to complete Upstox authentication":
        status_code = 502

    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "message": message,
        },
    )


def _token_response(result: dict) -> dict:
    if not result.get("success"):
        return {
            "success": False,
            "message": result.get("message", "Unable to retrieve token status"),
        }

    allowed_fields = {
        "success",
        "message",
        "upstox_user_id",
        "upstox_user_name",
        "upstox_email",
        "access_token",
        "token_created_at",
        "token_expiry_at",
    }
    return {
        key: value
        for key, value in result.items()
        if key in allowed_fields
    }


@router.get("/login/callback", include_in_schema=False)
def login_callback(request: Request, code: str, state: str, db: Session = Depends(get_db)):
    session = {}
    result = UpstoxLoginService.auth_callback(
        db=db,
        code=code,
        state=state,
        on_login=lambda user, token: session.update(user=user, token=token),
    )
    if not result.get("success"):
        return _callback_response(result)
    response = RedirectResponse(
        url=settings.UPSTOX_POST_LOGIN_REDIRECT_URI,
        status_code=303,
    )
    manager = IndexFeedConnectionManager
    user, token = session["user"], session["token"]
    response.delete_cookie("index_session", path="/api/upstox/index-data")
    response.set_cookie("index_session", manager.session_key(user, token),
                        path="/api/upstox", httponly=True,
                        secure=request.url.scheme == "https", samesite="lax")
    from_thread.run_sync(manager.start, user, token, state.strip())
    return response


def _require_token_owner(request: Request, response: Response, upstox_user_id: str,
                         db: Session = Depends(get_db)):
    response.headers["Cache-Control"] = "no-store"
    try:
        owner, _ = IndexFeedConnectionManager.authenticated_user(
            db, upstox_user_id, request.cookies.get("index_session", ""),
            request.cookies.get("index_login", ""),
        )
        if owner != upstox_user_id:
            raise ValueError("user_mismatch")
    except ValueError:
        raise HTTPException(status_code=401, detail="Please login first.") from None


@router.post("/get-token/{upstox_user_id}", dependencies=[Depends(_require_token_owner)])
def get_token(
    upstox_user_id: str,
    db: Session = Depends(get_db)
):
    result = UpstoxLoginService.get_token(
        db=db,
        upstox_user_id=upstox_user_id
    )
    return _token_response(result)


@router.get("/request-token/{upstox_user_id}", dependencies=[Depends(_require_token_owner)])
def request_token(
    upstox_user_id: str,
    db: Session = Depends(get_db)
):
    result = UpstoxLoginService.request_token(
        db=db,
        upstox_user_id=upstox_user_id
    )
    return _token_response(result)
    
    
@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    db: Session = Depends(get_db)
):
    return UpstoxLoginService.forgot_password(
        db=db,
        upstox_user_id=payload.upstox_user_id,
        email=payload.email,
        new_password=payload.new_password
    )


@router.delete(
    "/logout/{upstox_user_id}"
)
def logout(
    upstox_user_id: str,
    db: Session = Depends(get_db)
):

    result = UpstoxLoginService.logout(db=db, upstox_user_id=upstox_user_id)
    if result.get("success"):
        from_thread.run_sync(IndexFeedConnectionManager.logout, upstox_user_id)
    return result
