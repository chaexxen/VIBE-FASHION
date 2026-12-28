import os
from functools import wraps

from flask import (
    Blueprint,
    current_app,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from supabase import create_client
from supabase.lib.client_options import SyncClientOptions
from supabase_auth import SyncSupportedStorage

auth_bp = Blueprint("auth", __name__)


class _FlaskSessionStorage(SyncSupportedStorage):
    """Persist Supabase's short-lived PKCE verifier in the signed Flask session."""

    _prefix = "_supabase_auth_"

    def get_item(self, key: str) -> str | None:
        return session.get(f"{self._prefix}{key}")

    def set_item(self, key: str, value: str) -> None:
        session[f"{self._prefix}{key}"] = value

    def remove_item(self, key: str) -> None:
        session.pop(f"{self._prefix}{key}", None)


ERROR_MESSAGES = {
    "credentials_required": "이메일과 비밀번호를 입력해 주세요.",
    "email_not_confirmed": "이메일 인증을 완료한 후 로그인해 주세요.",
    "invalid_credentials": "이메일 또는 비밀번호가 올바르지 않습니다.",
    "login_required": "로그인 후 이용할 수 있습니다.",
    "login_failed": "로그인 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.",
    "signup_required": "이메일과 비밀번호를 입력해 주세요.",
    "password_mismatch": "비밀번호가 서로 일치하지 않습니다.",
    "signup_failed": "회원가입 중 오류가 발생했습니다. 입력 정보를 확인해 주세요.",
    "signup_rate_limited": "인증 메일 요청이 너무 잦습니다. 마지막 요청 후 1분 이상 기다린 뒤 다시 시도해 주세요.",
    "signup_database_error": "Supabase에서 사용자 저장 중 데이터베이스 오류가 발생했습니다. 잠시 후 다시 시도해도 반복되면 관리자에게 문의해 주세요.",
    "signup_existing_user": "이미 가입된 이메일입니다. 로그인하거나 비밀번호 찾기를 이용해 주세요.",
    "invalid_confirmation": "인증 링크가 올바르지 않거나 만료되었습니다.",
    "forgot_password_required": "이메일을 입력해 주세요.",
    "password_email_failed": "재설정 메일을 보내지 못했습니다. 이메일 주소를 확인해 주세요.",
    "invalid_reset_link": "비밀번호 재설정 링크가 올바르지 않거나 만료되었습니다.",
    "reset_required": "새 비밀번호를 입력해 주세요.",
    "password_reset_failed": "비밀번호를 변경하지 못했습니다. 재설정 메일을 다시 요청해 주세요.",
}

SUCCESS_MESSAGES = {
    "email_confirmed": "이메일 인증이 완료되었습니다.",
    "password_reset_sent": "비밀번호 재설정 메일을 보냈습니다. 메일함을 확인해 주세요.",
    "password_updated": "비밀번호가 변경되었습니다. 새 비밀번호로 로그인해 주세요.",
    "signup_email_sent": "인증 메일을 보냈습니다.",
}


def _supabase_client():
    supabase_url = os.environ.get("SUPABASE_URL")
    supabase_key = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
    if not supabase_url or not supabase_key:
        raise ValueError("SUPABASE_URL 및 SUPABASE_PUBLISHABLE_KEY가 필요합니다.")
    return create_client(
        supabase_url,
        supabase_key,
        options=SyncClientOptions(
            flow_type="pkce",
            persist_session=False,
            storage=_FlaskSessionStorage(),
        ),
    )


def _site_url():
    return os.getenv("SITE_URL", "http://localhost:5000").rstrip("/")


def _user_value(user, key):
    if isinstance(user, dict):
        return user.get(key)
    return getattr(user, key, None)


def _error_redirect(endpoint, code, **values):
    return redirect(url_for(endpoint, error=code, **values))


def _messages():
    return (
        ERROR_MESSAGES.get(request.args.get("error")),
        SUCCESS_MESSAGES.get(request.args.get("message")),
    )


def _signup_error_code(exc):
    status = getattr(exc, "status", None)
    message = str(exc).lower()
    if status == 429 or "too many requests" in message or "only request this after" in message:
        return "signup_rate_limited"
    if "database error saving new user" in message:
        return "signup_database_error"
    if "already registered" in message or "user already exists" in message:
        return "signup_existing_user"
    return "signup_failed"


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("auth.login", error="login_required"))
        return view(*args, **kwargs)

    return wrapped_view


@auth_bp.route("/auth/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        error, message = _messages()
        return render_template("auth/login.html", error=error, message=message)

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    if not email or not password:
        return _error_redirect("auth.login", "credentials_required")

    try:
        response = _supabase_client().auth.sign_in_with_password(
            {"email": email, "password": password}
        )
        user = getattr(response, "user", None)
        auth_session = getattr(response, "session", None)
        user_id = _user_value(user, "id") if user else None
        if not user_id or not auth_session:
            if user and not (
                _user_value(user, "email_confirmed_at")
                or _user_value(user, "confirmed_at")
            ):
                return _error_redirect("auth.login", "email_not_confirmed")
            return _error_redirect("auth.login", "invalid_credentials")

        session["user_id"] = user_id
        session["user_email"] = _user_value(user, "email")
        return redirect(url_for("auth.mypage"))
    except Exception as exc:
        if "email not confirmed" in str(exc).lower() or "email_not_confirmed" in str(exc).lower():
            return _error_redirect("auth.login", "email_not_confirmed")
        current_app.logger.exception("Supabase 로그인이 실패했습니다.")
        return _error_redirect("auth.login", "login_failed")


@auth_bp.route("/auth/signup", methods=["GET", "POST"])
def signup():
    if request.method == "GET":
        error, message = _messages()
        return render_template("auth/signup.html", error=error, message=message)

    email = request.form.get("email", "").strip()
    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")
    if not email or not password:
        return _error_redirect("auth.signup", "signup_required")
    if password != password_confirm:
        return _error_redirect("auth.signup", "password_mismatch")

    try:
        _supabase_client().auth.sign_up(
            {
                "email": email,
                "password": password,
                "options": {
                    "email_redirect_to": f"{_site_url()}/auth/confirm"
                },
            }
        )
        return redirect(
            url_for("auth.signup_complete", message="signup_email_sent")
        )
    except Exception as exc:
        current_app.logger.exception("Supabase 회원가입이 실패했습니다.")
        return _error_redirect("auth.signup", _signup_error_code(exc))


@auth_bp.get("/auth/signup-complete")
def signup_complete():
    error, message = _messages()
    return render_template(
        "auth/signup_complete.html", error=error, message=message
    )


@auth_bp.route("/auth/confirm", methods=["GET", "POST"])
def confirm_email():
    if request.method == "POST":
        payload = request.get_json(silent=True)
        access_token = (
            payload.get("access_token", "").strip()
            if isinstance(payload, dict)
            else ""
        )
        if not access_token:
            return jsonify(error="인증 정보를 확인할 수 없습니다."), 400

        try:
            response = _supabase_client().auth.get_user(jwt=access_token)
            user = getattr(response, "user", None)
            user_id = _user_value(user, "id") if user else None
            if not user_id or not (
                _user_value(user, "email_confirmed_at")
                or _user_value(user, "confirmed_at")
            ):
                return jsonify(error="이메일 인증을 확인할 수 없습니다."), 400
            session["user_id"] = user_id
            session["user_email"] = _user_value(user, "email")
            return jsonify(
                redirect_url=url_for("auth.mypage", message="email_confirmed")
            )
        except Exception:
            current_app.logger.exception("Supabase 이메일 인증 세션 확인이 실패했습니다.")
            return jsonify(error="인증 링크가 올바르지 않거나 만료되었습니다."), 400

    if request.args.get("error"):
        return _error_redirect("auth.login", "invalid_confirmation")

    code = request.args.get("code", "").strip()
    if code:
        try:
            response = _supabase_client().auth.exchange_code_for_session(
                {"auth_code": code}
            )
            user = getattr(response, "user", None)
            user_id = _user_value(user, "id") if user else None
            if not user_id:
                return _error_redirect("auth.login", "invalid_confirmation")
            session["user_id"] = user_id
            session["user_email"] = _user_value(user, "email")
            return redirect(url_for("auth.mypage", message="email_confirmed"))
        except Exception:
            current_app.logger.exception("Supabase PKCE 이메일 인증이 실패했습니다.")
            return _error_redirect("auth.login", "invalid_confirmation")

    token_hash = request.args.get("token_hash", "").strip()
    otp_type = request.args.get("type", "email")
    if not token_hash:
        return render_template("auth/confirm.html")
    if otp_type not in {"email", "signup"}:
        return _error_redirect("auth.login", "invalid_confirmation")

    try:
        response = _supabase_client().auth.verify_otp(
            {"token_hash": token_hash, "type": "email"}
        )
        user = getattr(response, "user", None)
        user_id = _user_value(user, "id") if user else None
        if not user_id:
            return _error_redirect("auth.login", "invalid_confirmation")
        session["user_id"] = user_id
        session["user_email"] = _user_value(user, "email")
        return redirect(url_for("auth.mypage", message="email_confirmed"))
    except Exception:
        current_app.logger.exception("Supabase 이메일 인증이 실패했습니다.")
        return _error_redirect("auth.login", "invalid_confirmation")


@auth_bp.route("/auth/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "GET":
        error, message = _messages()
        return render_template(
            "auth/forgot_password.html", error=error, message=message
        )

    email = request.form.get("email", "").strip()
    if not email:
        return _error_redirect("auth.forgot_password", "forgot_password_required")

    try:
        _supabase_client().auth.reset_password_for_email(
            email,
            {"redirect_to": f"{_site_url()}/auth/reset-password"},
        )
        return redirect(
            url_for(
                "auth.forgot_password",
                message="password_reset_sent",
            )
        )
    except Exception:
        current_app.logger.exception("Supabase 비밀번호 재설정 메일 발송이 실패했습니다.")
        return _error_redirect("auth.forgot_password", "password_email_failed")


@auth_bp.route("/auth/reset-password", methods=["GET", "POST"])
def reset_password():
    token_hash = (
        request.form.get("token_hash", "")
        if request.method == "POST"
        else request.args.get("token_hash", "")
    ).strip()
    if request.method == "GET":
        error, message = _messages()
        if token_hash and request.args.get("type", "recovery") != "recovery":
            error = ERROR_MESSAGES["invalid_reset_link"]
        elif not token_hash and request.args.get("error"):
            error = ERROR_MESSAGES["invalid_reset_link"]
        access_token = ""
        refresh_token = ""
        code = request.args.get("code", "").strip()
        if code and not token_hash and not error:
            try:
                response = _supabase_client().auth.exchange_code_for_session(
                    {"auth_code": code}
                )
                auth_session = getattr(response, "session", None)
                if not auth_session:
                    error = ERROR_MESSAGES["invalid_reset_link"]
                else:
                    access_token = auth_session.access_token
                    refresh_token = auth_session.refresh_token
            except Exception:
                current_app.logger.exception(
                    "Supabase PKCE 비밀번호 재설정이 실패했습니다."
                )
                error = ERROR_MESSAGES["invalid_reset_link"]
        return render_template(
            "auth/reset_password.html",
            token_hash=token_hash,
            access_token=access_token,
            refresh_token=refresh_token,
            remove_code_from_url=bool(code and access_token),
            error=error,
            message=message,
        )

    password = request.form.get("password", "")
    password_confirm = request.form.get("password_confirm", "")
    access_token = request.form.get("access_token", "").strip()
    refresh_token = request.form.get("refresh_token", "").strip()
    if not token_hash and not (access_token and refresh_token):
        return _error_redirect("auth.login", "invalid_reset_link")

    def render_form_error(code):
        if token_hash:
            return _error_redirect(
                "auth.reset_password",
                code,
                token_hash=token_hash,
                type="recovery",
            )
        return render_template(
            "auth/reset_password.html",
            token_hash="",
            access_token=access_token,
            refresh_token=refresh_token,
            error=ERROR_MESSAGES[code],
            message=None,
        )

    if not password:
        return render_form_error("reset_required")
    if password != password_confirm:
        return render_form_error("password_mismatch")

    try:
        client = _supabase_client()
        if token_hash:
            client.auth.verify_otp(
                {"token_hash": token_hash, "type": "recovery"}
            )
        elif access_token and refresh_token:
            client.auth.set_session(access_token, refresh_token)
        else:
            return _error_redirect("auth.login", "invalid_reset_link")
        client.auth.update_user({"password": password})
        return redirect(
            url_for("auth.login", message="password_updated")
        )
    except Exception:
        current_app.logger.exception("Supabase 비밀번호 변경이 실패했습니다.")
        return _error_redirect("auth.login", "password_reset_failed")


@auth_bp.get("/mypage")
@login_required
def mypage():
    error, message = _messages()
    return render_template(
        "mypage.html",
        error=error,
        message=message,
        user_email=session.get("user_email"),
    )
