import os
import time
from datetime import datetime
from functools import wraps

from flask import (
    Blueprint,
    current_app,
    g,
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

ORDER_STATUS_DISPLAY = {
    "pending": ("결제 대기", "secondary"),
    "paid": ("결제 완료", "primary"),
    "preparing": ("상품 준비중", "primary"),
    "shipped": ("배송중", "info"),
    "delivered": ("배송 완료", "success"),
    "cancelled": ("주문 취소", "secondary"),
    "refund_requested": ("환불 신청", "warning"),
    "refunded": ("환불 완료", "warning"),
}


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
    "login_required": "로그인 세션이 만료되었습니다. 다시 로그인해 주세요.",
    "login_failed": "로그인 중 오류가 발생했습니다. 잠시 후 다시 시도해 주세요.",
    "login_configuration_error": "서버의 Supabase 설정이 누락되었습니다. 사이트 관리자에게 문의해 주세요.",
    "login_rate_limited": "로그인 요청이 너무 많습니다. 잠시 기다렸다가 다시 시도해 주세요.",
    "callback_failed": "소셜 로그인 인증에 실패했습니다. Supabase의 해당 Provider Client ID·Secret과 Redirect URI 설정을 확인해 주세요.",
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
    "password_change_current_required": "현재 비밀번호를 입력해 주세요.",
    "password_change_current_invalid": "현재 비밀번호가 일치하지 않습니다",
    "password_change_same": "새로운 비밀번호가 현재 비밀번호와 동일합니다",
    "password_change_social": "이메일과 비밀번호로 가입한 사용자만 비밀번호를 변경할 수 있습니다.",
    "password_change_failed": "비밀번호를 변경하지 못했습니다. 잠시 후 다시 시도해 주세요.",
    "password_auth_check_failed": "로그인 방식을 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.",
}

SUCCESS_MESSAGES = {
    "logged_out": "로그아웃되었습니다. 다시 이용하려면 로그인해 주세요.",
    "email_confirmed": "이메일 인증이 완료되었습니다.",
    "password_reset_sent": "비밀번호 재설정 메일을 보냈습니다. 메일함을 확인해 주세요.",
    "password_updated": "비밀번호가 변경되었습니다. 새 비밀번호로 로그인해 주세요.",
    "signup_email_sent": "인증 메일을 보냈습니다.",
    "profile_updated": "회원 정보가 수정되었습니다.",
    "password_changed": "비밀번호가 변경되었습니다",
}


def _supabase_client():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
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


def _supabase_admin_client():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_SECRET_KEY") or os.getenv(
        "SUPABASE_SERVICE_ROLE_KEY"
    )
    if not supabase_url or not supabase_key:
        raise ValueError(
            "SUPABASE_URL 및 SUPABASE_SECRET_KEY 설정이 필요합니다."
        )
    return create_client(supabase_url, supabase_key)


def _site_url():
    return os.getenv("SITE_URL", "http://localhost:5000").rstrip("/")


def _user_value(user, key):
    if isinstance(user, dict):
        return user.get(key)
    return getattr(user, key, None)


def _session_value(auth_session, key):
    if isinstance(auth_session, dict):
        return auth_session.get(key)
    return getattr(auth_session, key, None)


def _current_user_has_email_password():
    response = _supabase_client().auth.get_user(
        session["supabase_access_token"]
    )
    user = _user_value(response, "user")
    if not user or str(_user_value(user, "id")) != str(session["user_id"]):
        raise ValueError("인증된 Supabase 사용자를 확인하지 못했습니다.")

    app_metadata = _user_value(user, "app_metadata") or {}
    providers = app_metadata.get("providers", [])
    if app_metadata.get("provider") == "email" or (
        isinstance(providers, list) and "email" in providers
    ):
        return True

    identities = _user_value(user, "identities") or []
    return any(_user_value(identity, "provider") == "email" for identity in identities)


def _save_auth_tokens(auth_session):
    access_token = _session_value(auth_session, "access_token")
    refresh_token = _session_value(auth_session, "refresh_token")
    if not access_token or not refresh_token:
        return False

    expires_at = _session_value(auth_session, "expires_at")
    if expires_at is None:
        expires_in = _session_value(auth_session, "expires_in")
        expires_at = time.time() + expires_in if expires_in else 0
    session["supabase_access_token"] = access_token
    session["supabase_refresh_token"] = refresh_token
    session["supabase_expires_at"] = expires_at
    return True


def _save_user_session(user, auth_session):
    user_id = _user_value(user, "id") if user else None
    if not user_id:
        return False
    if not _session_value(auth_session, "access_token") or not _session_value(
        auth_session, "refresh_token"
    ):
        return False

    current_app.session_interface.regenerate(session)
    session.clear()
    session["user_id"] = user_id
    session["user_email"] = _user_value(user, "email")
    return _save_auth_tokens(auth_session)


def get_user_supabase_client():
    """사용자 JWT가 포함된 요청 단위 Supabase 클라이언트를 반환합니다."""
    cached_client = getattr(g, "user_supabase_client", None)
    if cached_client is not None:
        return cached_client

    access_token = session.get("supabase_access_token")
    refresh_token = session.get("supabase_refresh_token")
    if not session.get("user_id") or not access_token or not refresh_token:
        raise ValueError("유효한 로그인 세션이 없습니다.")

    client = _supabase_client()
    expires_at = session.get("supabase_expires_at", 0)
    try:
        expires_at = float(expires_at or 0)
    except (TypeError, ValueError):
        expires_at = 0
    if expires_at <= time.time() + 60:
        response = client.auth.refresh_session(refresh_token)
        auth_session = getattr(response, "session", None)
        if not auth_session or not _save_auth_tokens(auth_session):
            raise ValueError("Supabase 세션을 갱신하지 못했습니다.")
        access_token = _session_value(auth_session, "access_token")

    client.postgrest.auth(access_token)
    g.user_supabase_client = client
    return client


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


def _login_error_code(exc):
    status = getattr(exc, "status", None)
    code = str(getattr(exc, "code", "") or "").lower()
    message = str(exc).lower()
    if "email not confirmed" in message or "email_not_confirmed" in code:
        return "email_not_confirmed"
    if code == "invalid_credentials" or "invalid login credentials" in message:
        return "invalid_credentials"
    if status == 429 or "too many requests" in message:
        return "login_rate_limited"
    if "supabase_url" in message.lower() or "supabase_publishable_key" in message.lower():
        return "login_configuration_error"
    return "login_failed"


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("auth.login", error="login_required"))
        try:
            get_user_supabase_client()
        except Exception:
            current_app.logger.warning("Supabase 로그인 세션을 갱신하지 못했습니다.")
            session.clear()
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
        if not _save_user_session(user, auth_session):
            return _error_redirect("auth.login", "login_failed")
        return redirect(url_for("auth.mypage"))
    except Exception as exc:
        current_app.logger.warning("Supabase 로그인이 실패했습니다.")
        return _error_redirect("auth.login", _login_error_code(exc))


@auth_bp.get("/auth/microsoft")
def microsoft_login():
    try:
        response = _supabase_client().auth.sign_in_with_oauth(
            {
                "provider": "azure",
                "options": {
                    "redirect_to": f"{_site_url()}/auth/callback",
                    "scopes": "email",
                },
            }
        )
        return redirect(response.url)
    except Exception:
        current_app.logger.warning("Supabase Microsoft 로그인을 시작하지 못했습니다.")
        return _error_redirect("auth.login", "login_failed")


@auth_bp.get("/auth/kakao")
def kakao_login():
    try:
        response = _supabase_client().auth.sign_in_with_oauth(
            {
                "provider": "kakao",
                "options": {
                    "redirect_to": f"{_site_url()}/auth/callback",
                },
            }
        )
        return redirect(response.url)
    except Exception:
        current_app.logger.warning("Supabase 카카오 로그인을 시작하지 못했습니다.")
        return _error_redirect("auth.login", "login_failed")


@auth_bp.get("/auth/callback")
def oauth_callback():
    code = request.args.get("code", "").strip()
    provider_error = request.args.get("error")
    if not code or provider_error:
        if provider_error:
            current_app.logger.warning("Supabase OAuth provider returned an error.")
        return _error_redirect("auth.login", "callback_failed")

    try:
        response = _supabase_client().auth.exchange_code_for_session(
            {"auth_code": code}
        )
        user = getattr(response, "user", None)
        if not _save_user_session(user, getattr(response, "session", None)):
            return _error_redirect("auth.login", "callback_failed")
        return redirect(url_for("auth.mypage"))
    except Exception:
        current_app.logger.warning("Supabase 소셜 로그인 콜백을 처리하지 못했습니다.")
        return _error_redirect("auth.login", "callback_failed")


@auth_bp.get("/auth/logout")
def logout():
    try:
        access_token = session.get("supabase_access_token")
        refresh_token = session.get("supabase_refresh_token")
        if access_token and refresh_token:
            client = _supabase_client()
            client.auth.set_session(access_token, refresh_token)
            client.auth.sign_out()
    except Exception:
        current_app.logger.warning("Supabase 로그아웃 처리 중 오류가 발생했습니다.")
    session.clear()
    return redirect(url_for("auth.login", message="logged_out"))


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
        current_app.logger.warning("Supabase 회원가입이 실패했습니다.")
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
        refresh_token = (
            payload.get("refresh_token", "").strip()
            if isinstance(payload, dict)
            else ""
        )
        if not access_token or not refresh_token:
            return jsonify(error="인증 정보를 확인할 수 없습니다."), 400

        try:
            response = _supabase_client().auth.get_user(jwt=access_token)
            user = getattr(response, "user", None)
            if not user or not (
                _user_value(user, "email_confirmed_at")
                or _user_value(user, "confirmed_at")
            ):
                return jsonify(error="이메일 인증을 확인할 수 없습니다."), 400
            if not _save_user_session(
                user,
                {
                    "access_token": access_token,
                    "refresh_token": refresh_token,
                },
            ):
                return jsonify(error="인증 정보를 확인할 수 없습니다."), 400
            return jsonify(
                redirect_url=url_for("auth.mypage", message="email_confirmed")
            )
        except Exception:
            current_app.logger.warning("Supabase 이메일 인증 세션 확인이 실패했습니다.")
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
            if not _save_user_session(user, getattr(response, "session", None)):
                return _error_redirect("auth.login", "invalid_confirmation")
            return redirect(url_for("auth.mypage", message="email_confirmed"))
        except Exception:
            current_app.logger.warning("Supabase PKCE 이메일 인증이 실패했습니다.")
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
        if not _save_user_session(user, getattr(response, "session", None)):
            return _error_redirect("auth.login", "invalid_confirmation")
        return redirect(url_for("auth.mypage", message="email_confirmed"))
    except Exception:
        current_app.logger.warning("Supabase 이메일 인증이 실패했습니다.")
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
        current_app.logger.warning("Supabase 비밀번호 재설정 메일 발송이 실패했습니다.")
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
                current_app.logger.warning("Supabase PKCE 비밀번호 재설정이 실패했습니다.")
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
        current_app.logger.warning("Supabase 비밀번호 변경이 실패했습니다.")
        return _error_redirect("auth.login", "password_reset_failed")


def _load_user_profile():
    response = (
        get_user_supabase_client()
        .table("profiles")
        .select("*")
        .eq("id", session["user_id"])
        .limit(1)
        .execute()
    )
    rows = response.data
    if not isinstance(rows, list) or not all(
        isinstance(profile, dict) for profile in rows
    ):
        raise ValueError("Supabase 프로필 응답이 예상한 목록 형식이 아닙니다.")
    return rows[0] if rows else None


def _load_user_orders(profile_id):
    client = get_user_supabase_client()
    response = (
        client.table("orders")
        .select("id,order_number,created_at,total_amount,status")
        .eq("profile_id", profile_id)
        .order("created_at", desc=True)
        .execute()
    )
    rows = response.data
    if not isinstance(rows, list) or not all(isinstance(order, dict) for order in rows):
        raise ValueError("Supabase 주문 응답이 예상한 목록 형식이 아닙니다.")
    if not rows:
        return []

    order_ids = [str(order.get("id")) for order in rows if order.get("id") is not None]
    if len(order_ids) != len(rows) or len(set(order_ids)) != len(order_ids):
        raise ValueError("Supabase 주문 식별자가 올바르지 않습니다.")
    item_response = (
        client.table("order_items")
        .select(
            "order_id,quantity,price,"
            "product_options(color,size,products(name))"
        )
        .in_("order_id", order_ids)
        .execute()
    )
    item_rows = item_response.data
    if not isinstance(item_rows, list) or not all(
        isinstance(item, dict) for item in item_rows
    ):
        raise ValueError("Supabase 주문 상품 응답이 예상한 목록 형식이 아닙니다.")

    items_by_order = {order_id: [] for order_id in order_ids}
    for item in item_rows:
        order_id = str(item.get("order_id"))
        quantity = item.get("quantity")
        unit_price = item.get("price")
        if (
            order_id not in items_by_order
            or not isinstance(quantity, int)
            or isinstance(quantity, bool)
            or quantity < 1
            or not isinstance(unit_price, (int, float))
            or isinstance(unit_price, bool)
            or unit_price < 0
            or int(unit_price) != unit_price
        ):
            raise ValueError("Supabase 주문 상품 항목이 올바르지 않습니다.")

        option = item.get("product_options")
        if isinstance(option, list):
            option = option[0] if len(option) == 1 else None
        if not isinstance(option, dict):
            option = {}
        product = option.get("products")
        if isinstance(product, list):
            product = product[0] if len(product) == 1 else None
        name = (
            product.get("name")
            if isinstance(product, dict) and isinstance(product.get("name"), str)
            else "상품 정보 없음"
        )
        color = option.get("color") if isinstance(option.get("color"), str) else ""
        size = option.get("size") if isinstance(option.get("size"), str) else ""
        items_by_order[order_id].append(
            {
                "name": name,
                "color": color,
                "size": size,
                "quantity": quantity,
                "unit_price": int(unit_price),
                "subtotal": int(unit_price) * quantity,
            }
        )

    orders = []
    for order in rows:
        order_id = str(order["id"])
        order_number = order.get("order_number")
        created_at = order.get("created_at")
        total_amount = order.get("total_amount")
        status = order.get("status")
        if (
            not isinstance(order_number, str)
            or not isinstance(created_at, str)
            or not isinstance(total_amount, (int, float))
            or isinstance(total_amount, bool)
            or total_amount < 0
            or int(total_amount) != total_amount
            or not isinstance(status, str)
        ):
            raise ValueError("Supabase 주문 요약 정보가 올바르지 않습니다.")
        parsed_date = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
        status_label, badge_color = ORDER_STATUS_DISPLAY.get(
            status, (status, "secondary")
        )
        order_items = items_by_order[order_id]
        display_total = int(total_amount)
        if status == "pending" and display_total == 0 and order_items:
            subtotal = sum(item["subtotal"] for item in order_items)
            display_total = subtotal + (0 if subtotal >= 50000 else 3000)
        orders.append(
            {
                "id": order_id,
                "order_number": order_number,
                "created_at": created_at,
                "created_at_display": parsed_date.strftime("%Y-%m-%d %H:%M %z").strip(),
                "total_amount": display_total,
                "status": status,
                "status_label": status_label,
                "badge_color": badge_color,
                "items": order_items,
            }
        )
    return orders


@auth_bp.route("/mypage", methods=["GET", "POST"])
@login_required
def mypage():
    error, message = _messages()
    password_change_available = False
    password_change_modal_open = request.args.get("error") in {
        "password_change_current_required",
        "password_change_current_invalid",
        "password_change_same",
        "password_change_failed",
        "reset_required",
        "password_mismatch",
    }
    try:
        password_change_available = _current_user_has_email_password()
    except Exception:
        current_app.logger.warning("Supabase 로그인 방식을 확인하지 못했습니다.")
        error = ERROR_MESSAGES["password_auth_check_failed"]

    profile = None
    try:
        profile = _load_user_profile()
    except Exception:
        current_app.logger.warning("Supabase 회원 정보 조회에 실패했습니다.")
        error = "회원 정보를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요."
    if profile is None and not error:
        error = "회원 프로필을 찾을 수 없습니다."

    name = ""
    phone = ""
    if profile:
        name = profile.get("name") or profile.get("full_name") or ""
        phone = profile.get("phone") or ""
    email = (
        (profile or {}).get("email")
        or session.get("user_email")
        or ""
    )

    if request.method == "POST" and not error:
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        if not name:
            error = "이름을 입력해 주세요."
        elif not profile:
            error = "회원 프로필을 찾을 수 없어 정보를 저장하지 못했습니다."
        else:
            name_column = (
                "full_name"
                if "full_name" in profile and "name" not in profile
                else "name"
            )
            try:
                response = (
                    get_user_supabase_client()
                    .table("profiles")
                    .update({name_column: name, "phone": phone})
                    .eq("id", session["user_id"])
                    .select("*")
                    .execute()
                )
                rows = response.data
                if not isinstance(rows, list) or not rows or not isinstance(
                    rows[0], dict
                ):
                    raise ValueError("Supabase에서 회원 정보를 수정하지 못했습니다.")
            except Exception:
                current_app.logger.warning("Supabase 회원 정보 수정에 실패했습니다.")
                error = "회원 정보를 수정하지 못했습니다. 입력 내용을 확인해 주세요."
            else:
                return redirect(url_for("auth.mypage", message="profile_updated"))

    orders = []
    orders_error = None
    try:
        orders = _load_user_orders(session["user_id"])
    except Exception:
        current_app.logger.exception("Supabase 주문 내역 조회에 실패했습니다.")
        orders_error = "주문 내역을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요."

    return render_template(
        "mypage.html",
        error=error,
        message=message,
        name=name,
        email=email,
        phone=phone,
        orders=orders,
        orders_error=orders_error,
        password_change_available=password_change_available,
        password_change_modal_open=password_change_modal_open,
    )


@auth_bp.post("/mypage/change-password")
@login_required
def change_password():
    try:
        if not _current_user_has_email_password():
            return _error_redirect("auth.mypage", "password_change_social")
    except Exception:
        current_app.logger.warning("Supabase 로그인 방식을 확인하지 못했습니다.")
        return _error_redirect("auth.mypage", "password_auth_check_failed")

    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    password_confirm = request.form.get("password_confirm", "")
    if not current_password:
        return _error_redirect("auth.mypage", "password_change_current_required")
    if not new_password:
        return _error_redirect("auth.mypage", "reset_required")
    if new_password != password_confirm:
        return _error_redirect("auth.mypage", "password_mismatch")
    if new_password == current_password:
        return _error_redirect("auth.mypage", "password_change_same")

    try:
        verified = _supabase_client().auth.sign_in_with_password(
            {
                "email": session.get("user_email", ""),
                "password": current_password,
            }
        )
    except Exception as exc:
        if _login_error_code(exc) == "invalid_credentials":
            return _error_redirect("auth.mypage", "password_change_current_invalid")
        current_app.logger.warning("현재 비밀번호 검증에 실패했습니다.")
        return _error_redirect("auth.mypage", "password_change_failed")

    verified_user = getattr(verified, "user", None)
    if not verified_user or str(_user_value(verified_user, "id")) != str(
        session["user_id"]
    ):
        return _error_redirect("auth.mypage", "password_change_current_invalid")

    try:
        _supabase_admin_client().auth.admin.update_user_by_id(
            session["user_id"], {"password": new_password}
        )
    except Exception:
        current_app.logger.warning("Supabase 비밀번호 변경이 실패했습니다.")
        return _error_redirect("auth.mypage", "password_change_failed")

    return redirect(url_for("auth.mypage", message="password_changed"))
