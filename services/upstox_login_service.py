import hashlib
import logging
import re
import requests
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode, urlsplit
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from models.signup_user import User
from config.upstox_login_config import settings

from models.upstox_user_login import (
    UpstoxUserLogin,
    AccessToken,
)

from utils.upstox_login_manager import (
    UpstoxLoginManager
)
logger = logging.getLogger(__name__)
IST = timezone(timedelta(hours=5, minutes=30))

def _now_ist_naive():
    return datetime.now(IST).replace(tzinfo=None)

def _as_ist_naive(value):
    if value.tzinfo is not None:
        return value.astimezone(IST).replace(tzinfo=None)
    return value


class UpstoxLoginService:

    @staticmethod
    def _configured_redirect_uri():
        """Return the exact URI registered with the Upstox Developer App."""
        redirect_uri = settings.UPSTOX_REDIRECT_URI.strip()

        if not redirect_uri:
            return None, "Redirect URI is missing"

        redirect_parts = urlsplit(redirect_uri)
        if (
            redirect_parts.scheme not in {"http", "https"}
            or not redirect_parts.netloc
        ):
            return None, "Redirect URI must be a valid HTTP or HTTPS URL"

        return redirect_uri, None

    @staticmethod
    def _state_digest(state: str) -> str:
        """Avoid persisting a usable OAuth state value in the database."""
        return hashlib.sha256(state.encode("utf-8")).hexdigest()

    @staticmethod
    def _state_is_expired(login_record: UpstoxUserLogin) -> bool:
        issued_at = login_record.updated_at
        if issued_at is None:
            return True

        max_age_seconds = settings.UPSTOX_OAUTH_STATE_TTL_SECONDS
        return _now_ist_naive() > (
            _as_ist_naive(issued_at)
            + timedelta(seconds=max_age_seconds)
        )

    # User Signup

    @staticmethod
    def signup(db: Session, payload):

        if (
            not payload.first_name.strip()
            or not payload.last_name.strip()
            or not payload.email.strip()
            or not payload.password.strip()
            or not payload.upstox_user_id.strip()
        ):
            return {
                "message": "Check the credentials carefully"
            }

        email = payload.email.strip().lower()

        email_pattern = (
            r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"
        )

        if not re.match(email_pattern, email):
            return {
                "message": "Check the credentials carefully"
            }

        upstox_user_id = payload.upstox_user_id.strip()

        existing_user = (
            db.query(User)
            .filter(User.email == email)
            .first()
        )

        if existing_user:
            if (
                existing_user.first_name.strip().lower()
                == payload.first_name.strip().lower()
                and existing_user.last_name.strip().lower()
                == payload.last_name.strip().lower()
                and existing_user.password == payload.password
            ):
                return {
                    "message": "User already exists",
                    "upstox_user_id": existing_user.upstox_user_id
                }

            return {
                "message": "Email already registered",
                "upstox_user_id": existing_user.upstox_user_id
            }

        existing_upstox_user = (
            db.query(User)
            .filter(User.upstox_user_id == upstox_user_id)
            .first()
        )

        if existing_upstox_user:
            return {
                "message": "Upstox User ID already registered",
                "upstox_user_id": existing_upstox_user.upstox_user_id
            }

        try:
            upstox_api_key = payload.upstox_api_key.strip()
            upstox_api_secret = payload.upstox_api_secret.strip()

            if not upstox_api_key or not upstox_api_secret:
                return {
                    "message": (
                        "Upstox API Key and API Secret are required"
                    )
                }

            new_user = User(
                upstox_user_id=upstox_user_id,
                first_name=payload.first_name.strip(),
                last_name=payload.last_name.strip(),
                email=email,
                upstox_api_key=upstox_api_key,
                upstox_api_secret=upstox_api_secret,
                password=payload.password.strip()
            )

            db.add(new_user)

            db.commit()
            db.refresh(new_user)

            return {
                "message": "Signup successful",
                "upstox_user_id": new_user.upstox_user_id
            }

        except IntegrityError:
            db.rollback()

            existing_upstox_user = (
                db.query(User)
                .filter(User.upstox_user_id == upstox_user_id)
                .first()
            )
            if existing_upstox_user:
                return {
                    "message": "Upstox User ID already registered",
                    "upstox_user_id": existing_upstox_user.upstox_user_id
                }

            existing_email_user = (
                db.query(User)
                .filter(User.email == email)
                .first()
            )
            if existing_email_user:
                return {
                    "message": "Email already registered",
                    "upstox_user_id": existing_email_user.upstox_user_id
                }

            logger.exception("Signup failed due to a database constraint")
            return {"message": "Unable to complete signup"}

        except Exception:
            db.rollback()
            logger.exception("Signup failed")

            return {
                "message": "Unable to complete signup"
            }

    
    # forgot_password

    @staticmethod
    def forgot_password(
        db: Session,
        upstox_user_id: str,
        email: str,
        new_password: str
    ):
        upstox_user_id = upstox_user_id.strip()
        email = email.strip().lower()
        new_password = new_password.strip()

        if not upstox_user_id or not email or not new_password:
            return {
                "success": False,
                "message": (
                    "Upstox User ID, email, and new password are required"
                )
            }

        try:
            user = (
                db.query(User)
                .filter(
                    User.upstox_user_id == upstox_user_id,
                    User.email == email
                )
                .first()
            )

            if not user:
                return {
                    "success": False,
                    "message": "Upstox User ID or email does not match"
                }

            user.password = new_password
            db.commit()

            return {
                "success": True,
                "message": "Password updated successfully",
                "upstox_user_id": user.upstox_user_id
            }

        except Exception:
            db.rollback()
            logger.exception(
                "Forgot password failed for upstox_user_id=%s",
                upstox_user_id
            )

            return {
                "success": False,
                "message": "Unable to update password"
            }


    # Login / Authorization
 
    @staticmethod
    def generate_login_url(
        db: Session,
        upstox_user_id: str,
        password: str,
        state: str | None = None,
    ):
        try:
            upstox_user_id = upstox_user_id.strip()
            password = password.strip()

            user = (
                db.query(User)
                .filter(
                    User.upstox_user_id == upstox_user_id
                )
                .first()
            )

            if not user:
                return {
                    "success": False,
                    "message": "User not found"
                }

            if user.password != password:
                return {
                    "success": False,
                    "message": "Invalid password"
                }

            # API KEY FROM USERS TABLE
            upstox_api_key = (
                user.upstox_api_key.strip()
                if user.upstox_api_key else ""
            )

            if not upstox_api_key:
                return {
                    "success": False,
                    "message": "Upstox API Key is missing"
                }

            api_key_pattern = (
                r"^[0-9a-fA-F]{8}-"
                r"[0-9a-fA-F]{4}-"
                r"[0-9a-fA-F]{4}-"
                r"[0-9a-fA-F]{4}-"
                r"[0-9a-fA-F]{12}$"
            )
            if not re.fullmatch(api_key_pattern, upstox_api_key):
                return {
                    "success": False,
                    "message": (
                        "Stored Upstox API Key is invalid. Use the API Key "
                        "from your Upstox Developer App."
                    )
                }

            # This may be a frontend route. It must exactly match the URI
            # registered with the Upstox Developer App.
            redirect_uri, redirect_uri_error = (
                UpstoxLoginService._configured_redirect_uri()
            )
            if redirect_uri_error:
                return {
                    "success": False,
                    "message": redirect_uri_error
                }

            # GENERATE STATE
            state = state or UpstoxLoginManager.generate_state()

            # SAVE LOGIN RECORD
            token = (
                db.query(UpstoxUserLogin)
                .filter(
                    UpstoxUserLogin.upstox_user_id == upstox_user_id
                )
                .with_for_update()
                .first()
            )

            if token:
                token.upstox_user_id = upstox_user_id
                token.state = UpstoxLoginService._state_digest(state)
                token.code = None
            else:
                token = UpstoxUserLogin(
                    upstox_user_id=upstox_user_id,
                    state=UpstoxLoginService._state_digest(state),
                    code=None
                )
                db.add(token)

            db.commit()
            db.refresh(token)

            # GENERATE AUTHORIZATION URL
            params = {
                "client_id": upstox_api_key,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "state": state
            }

            login_url = (
                f"{settings.UPSTOX_AUTHORIZE_URL}?"
                f"{urlencode(params)}"
            )

            return {
                "success": True,
                "message": "Login URL generated successfully",
                "upstox_user_id": upstox_user_id,
                "state": state,
                "login_url": login_url
            }

        except Exception:
            db.rollback()

            logger.exception(
                "Failed to generate Upstox login URL"
            )

            return {
                "success": False,
                "message": "Unable to generate login URL"
            }


    # AUTH CALLBACK

    @staticmethod
    def auth_callback(
        db: Session,
        code: str,
        state: str,
        on_login=None,
    ):
        try:

            # VALIDATE INPUT

            code = code.strip() if code else ""
            state = state.strip() if state else ""

            if not code or not state:
                return {
                    "success": False,
                    "message": "Authorization code or state is missing"
                }

            if len(code) > 255 or len(state) > 255:
                return {
                    "success": False,
                    "message": "Authorization code or state is invalid"
                }

            # The raw state only travels between the frontend and Upstox.
            # The database stores a SHA-256 digest, so it cannot be reused if
            # a database record is exposed.
            state_digest = UpstoxLoginService._state_digest(state)

            # GET LOGIN RECORD USING STATE

            token = (
                db.query(UpstoxUserLogin)
                .filter(
                    UpstoxUserLogin.state == state_digest
                )
                .with_for_update()
                .first()
            )

            if token is None:
                logger.warning(
                    "Callback state not found"
                )

                return {
                    "success": False,
                    "message": "Authorization state is invalid or expired"
                }

            if UpstoxLoginService._state_is_expired(token):
                token.state = None
                token.code = None
                db.commit()

                return {
                    "success": False,
                    "message": "Authorization state is invalid or expired"
                }

            if token.code is not None:
                return {
                    "success": False,
                    "message": "Authorization code has already been used"
                }

            # SAVE AUTHORIZATION CODE

            token.code = code

            db.commit()
            db.refresh(token)

            # Exchange the single-use code now. The saved code blocks a second
            # callback attempt even if the first token exchange fails.
            token_result = UpstoxLoginService.get_token(
                db=db,
                upstox_user_id=token.upstox_user_id,
                force_exchange=True,
            )

            if not token_result.get("success"):
                logger.warning(
                    "Upstox token exchange failed for callback state"
                )
                return {
                    "success": False,
                    "message": "Unable to complete Upstox authentication"
                }

            # The token is safely stored. Clear the transient state and code,
            # which makes a subsequent callback for this state invalid.
            token.state = None
            token.code = None
            db.commit()

            if on_login:
                on_login(token_result["upstox_user_id"], token_result["access_token"])

            return {
                "success": True,
                "message": "Upstox login successful"
            }

        except Exception:

            db.rollback()

            logger.exception(
                "Failed to save callback data"
            )

            return {
                "success": False,
                "message": "Failed to save authorization data"
            }


    # GET ACCESS TOKEN

    @staticmethod
    def get_token(
        db: Session,
        upstox_user_id: str,
        force_exchange: bool = False,
    ):

        try:

            # VALIDATE INPUT

            upstox_user_id = upstox_user_id.strip()

            if not upstox_user_id:
                return {
                    "success": False,
                    "message": "Upstox User ID is required"
                }

            # GET LOGIN RECORD USING UPSTOX USER ID

            token = (
                db.query(UpstoxUserLogin)
                .filter(
                    UpstoxUserLogin.upstox_user_id == upstox_user_id
                )
                .order_by(
                    UpstoxUserLogin.updated_at.desc()
                )
                .with_for_update()
                .first()
            )

            if not token:
                return {
                    "success": False,
                    "message": (
                        "Upstox User ID not found. Access token is unavailable. "
                        "Please sign up first with the correct credentials."
                    )
                }

            # RETURN EXISTING ACCESS TOKEN

            access_token_row = (
                db.query(AccessToken)
                .filter(
                    AccessToken.upstox_user_id == upstox_user_id
                )
                .first()
            )

            if (
                not force_exchange
                and access_token_row
                and access_token_row.access_token
                and access_token_row.token_expiry_at
                and _now_ist_naive()
                < _as_ist_naive(access_token_row.token_expiry_at)
            ):
                return {
                    "success": True,
                    "upstox_user_id": access_token_row.upstox_user_id,
                    "upstox_user_name": access_token_row.upstox_user_name,
                    "upstox_email": access_token_row.upstox_email,
                    "access_token": access_token_row.access_token,
                    "token_created_at": access_token_row.token_created_at,
                    "token_expiry_at": access_token_row.token_expiry_at
                }

            # CHECK AUTHORIZATION CODE

            if not token.code or token.code.strip() == "":
                return {
                    "success": False,
                    "message": "Login first"
                }

            auth_code = token.code

            # GET API KEY AND SECRET FROM USERS TABLE

            user = (
                db.query(User)
                .filter(
                    User.upstox_user_id == upstox_user_id
                )
                .first()
            )

            if not user:
                return {
                    "success": False,
                    "message": "User not found"
                }

            upstox_api_key = (
                user.upstox_api_key.strip()
                if user.upstox_api_key else ""
            )

            upstox_api_secret = (
                user.upstox_api_secret.strip()
                if user.upstox_api_secret else ""
            )

            if not upstox_api_key or not upstox_api_secret:
                return {
                    "success": False,
                    "message": "Upstox API key or API secret is missing"
                }

            # Use the exact same URI that was sent in the authorization URL.
            redirect_uri, redirect_uri_error = (
                UpstoxLoginService._configured_redirect_uri()
            )
            if redirect_uri_error:
                return {
                    "success": False,
                    "message": redirect_uri_error
                }

            # REQUEST ACCESS TOKEN FROM UPSTOX

            try:

                response = requests.post(
                    settings.UPSTOX_TOKEN_URL,

                    headers={
                        "accept": "application/json",
                        "Content-Type": "application/x-www-form-urlencoded"
                    },

                    data={
                        "code": auth_code,
                        "client_id": upstox_api_key,
                        "client_secret": upstox_api_secret,
                        "redirect_uri": redirect_uri,
                        "grant_type": "authorization_code"
                    },

                    timeout=30
                )

                data = response.json()

            except requests.RequestException as e:

                return {
                    "success": False,
                    "message": "Failed to connect to Upstox",
                    "error": str(e)
                }

            except ValueError:

                return {
                    "success": False,
                    "message": "Invalid response received from Upstox"
                }

            if not isinstance(data, dict):
                return {
                    "success": False,
                    "message": "Invalid response received from Upstox"
                }

            # CHECK UPSTOX RESPONSE

            if response.status_code != 200:
                return {
                    "success": False,
                    "message": "Upstox token request failed",
                    "upstox_response": data
                }

            access_token = data.get("access_token")

            if not access_token:
                return {
                    "success": False,
                    "message": "Access token not received from Upstox",
                    "upstox_response": data
                }

            actual_upstox_user_id = data.get("user_id")
            if not isinstance(actual_upstox_user_id, str):
                return {
                    "success": False,
                    "message": "Upstox did not return the authenticated user ID",
                }

            actual_upstox_user_id = actual_upstox_user_id.strip()
            if not actual_upstox_user_id:
                return {
                    "success": False,
                    "message": "Upstox did not return the authenticated user ID",
                }

            if actual_upstox_user_id != upstox_user_id:
                return {
                    "success": False,
                    "message": (
                        "The Upstox account ID does not match the ID "
                        "registered in this account. Correct the registered "
                        "ID and authorize again."
                    ),
                    "expected_upstox_user_id": upstox_user_id,
                    "actual_upstox_user_id": actual_upstox_user_id,
                }

            # TOKEN CREATION AND EXPIRY TIME

            created_at = _now_ist_naive()

            expiry_at = created_at.replace(
                hour=3,
                minute=30,
                second=0,
                microsecond=0
            )

            if created_at >= expiry_at:
                expiry_at = expiry_at + timedelta(days=1)

            # SAVE TOKEN DETAILS IN DATABASE

            try:

                if access_token_row:
                    access_token_row.upstox_user_name = data.get("user_name")
                    access_token_row.upstox_email = data.get("email")
                    access_token_row.access_token = access_token
                    access_token_row.token_created_at = created_at
                    access_token_row.token_expiry_at = expiry_at
                else:
                    access_token_row = AccessToken(
                        upstox_user_id=actual_upstox_user_id,
                        upstox_user_name=data.get("user_name"),
                        upstox_email=data.get("email"),
                        access_token=access_token,
                        token_created_at=created_at,
                        token_expiry_at=expiry_at
                    )
                    db.add(access_token_row)

                db.commit()

                db.refresh(access_token_row)

            except Exception as e:

                db.rollback()

                return {
                    "success": False,
                    "message": "Failed to save token details in database",
                    "error": str(e)
                }

            # RETURN SAVED TOKEN DETAILS

            return {
                "success": True,
                "message": "Token generated and saved successfully",
                "upstox_user_id": access_token_row.upstox_user_id,
                "upstox_user_name": access_token_row.upstox_user_name,
                "upstox_email": access_token_row.upstox_email,
                "access_token": access_token_row.access_token,
                "token_created_at": access_token_row.token_created_at,
                "token_expiry_at": access_token_row.token_expiry_at
            }

        except Exception:

            db.rollback()

            logger.exception(
                "Failed to generate Upstox access token"
            )

            return {
                "success": False,
                "message": "Unable to generate access token"
            }
            
            
#  Request_token
   
    @staticmethod
    def request_token(
        db: Session,
        upstox_user_id: str
    ):

        upstox_user_id = upstox_user_id.strip()
        if not upstox_user_id:
            return {
                "success": False,
                "message": "Upstox User ID is required"
            }

        access_token_row = (
            db.query(AccessToken)
            .filter(
                AccessToken.upstox_user_id == upstox_user_id
            )
            .first()
        )

        if not access_token_row:
            return {
                "success": False,
                "message": "Access token not found"
            }

        expiry_at = access_token_row.token_expiry_at
        if (
            not expiry_at
            or _now_ist_naive() >= _as_ist_naive(expiry_at)
        ):
            return {
                "success": False,
                "message": "Access token expired. Login again."
            }

        return {
            "success": True,
            "upstox_user_id":
                access_token_row.upstox_user_id,
            "upstox_user_name":
                access_token_row.upstox_user_name,
            "upstox_email":
                access_token_row.upstox_email,
            "access_token":
                access_token_row.access_token,
            "token_created_at":
                access_token_row.token_created_at,
            "token_expiry_at":
                access_token_row.token_expiry_at
        }
        
        
    # Logout

    @staticmethod
    def logout(
        db: Session,
        upstox_user_id: str
    ):
        try:
            # STEP 1: Check karo ki user exist karta hai
            user = (
                db.query(User)
                .filter(User.upstox_user_id == upstox_user_id)
                .first()
            )

            if not user:
                return {
                    "success": False,
                    "local_logout": False,
                    "upstox_logout": False,
                    "message": "Invalid user ID. User not found."
                }

            # STEP 2: Isi user ka access token nikalo
            access_token_row = (
                db.query(AccessToken)
                .filter(AccessToken.upstox_user_id == upstox_user_id)
                .first()
            )

            # Token nhi hai toh logout mat karo
            if (
                not access_token_row
                or not access_token_row.access_token
                or not access_token_row.access_token.strip()
            ):
                return {
                    "success": False,
                    "local_logout": False,
                    "upstox_logout": False,
                    "message": (
                        "No access token found for this user. "
                        "Nothing was changed."
                    )
                }

            access_token = access_token_row.access_token.strip()

            # STEP 3: Pehle Upstox se logout karvao
            try:
                response = requests.delete(
                    settings.UPSTOX_LOGOUT_URL,
                    headers={
                        "Accept": "application/json",
                        "Authorization": f"Bearer {access_token}"
                    },
                    timeout=10
                )

                try:
                    data = response.json()
                except ValueError:
                    data = {
                        "message": response.text
                    }

            except requests.RequestException:
                # Network error: local token ko mat delete karo
                return {
                    "success": False,
                    "local_logout": False,
                    "upstox_logout": False,
                    "message": (
                        "Could not contact Upstox. "
                        "Local login remains unchanged."
                    )
                }

            # STEP 4: Upstox ka actual response verify karo
            upstox_logout_success = (
                response.status_code == 200
                and isinstance(data, dict)
                and data.get("status") == "success"
                and data.get("data") is True
            )

            # Upstox logout fail hua toh yahin ruk jao
            if not upstox_logout_success:
                return {
                    "success": False,
                    "local_logout": False,
                    "upstox_logout": False,
                    "message": (
                        "Upstox logout failed. "
                        "Local token was not deleted."
                    ),
                    "response": data
                }

            # STEP 5: Upstox success ke baad local row nikalo
            login_row = (
                db.query(UpstoxUserLogin)
                .filter(
                    UpstoxUserLogin.upstox_user_id == upstox_user_id
                )
                .first()
            )

            # STEP 6: Sirf isi user ka token delete karo
            db.delete(access_token_row)

            # Purana authorization code/state clear karo
            if login_row:
                login_row.code = None
                login_row.state = None

            # STEP 7: Changes database mein save karo
            db.commit()

            return {
                "success": True,
                "local_logout": True,
                "upstox_logout": True,
                "message": "Logout successful"
            }

        except Exception:
            db.rollback()

            return {
                "success": False,
                "local_logout": False,
                "upstox_logout": False,
                "message": (
                    "Logout failed. "
                    "Local database changes were rolled back."
                )
            }
