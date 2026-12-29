import os
import time
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app import create_app
from routes.auth import (
    _FlaskSessionStorage,
    _supabase_client,
    get_user_supabase_client,
)
from supabase_auth.errors import AuthApiError


class AuthRoutesTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def mock_empty_products(self, create_client):
        query = MagicMock()
        create_client.return_value.table.return_value = query
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.return_value.data = []

    def auth_session(self, access_token="access-token", refresh_token="refresh-token"):
        return SimpleNamespace(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_at=time.time() + 3600,
        )

    @patch.dict(
        os.environ,
        {
            "SUPABASE_URL": "https://example.test",
            "SUPABASE_PUBLISHABLE_KEY": "test-key",
            "SITE_URL": "https://shop.example.test",
        },
    )
    @patch("routes.auth.create_client")
    def test_signup_sends_confirmation_redirect_and_shows_completion(self, create_client):
        response = self.client.post(
            "/auth/signup",
            data={
                "email": "member@example.test",
                "password": "secret",
                "password_confirm": "secret",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"],
            "/auth/signup-complete?message=signup_email_sent",
        )
        create_client.return_value.auth.sign_up.assert_called_once_with(
            {
                "email": "member@example.test",
                "password": "secret",
                "options": {
                    "email_redirect_to": "https://shop.example.test/auth/confirm"
                },
            }
        )
        completion = self.client.get(response.headers["Location"])
        self.assertIn("인증 메일을 보냈습니다", completion.get_data(as_text=True))

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_signup_rate_limit_shows_wait_message_instead_of_generic_error(
        self, create_client
    ):
        create_client.return_value.auth.sign_up.side_effect = AuthApiError(
            "For security purposes, you can only request this after 17 seconds.",
            429,
            None,
        )

        response = self.client.post(
            "/auth/signup",
            data={
                "email": "member@example.test",
                "password": "secret",
                "password_confirm": "secret",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/signup?error=signup_rate_limited"
        )
        page = self.client.get(response.headers["Location"])
        self.assertIn("마지막 요청 후 1분 이상 기다린 뒤", page.get_data(as_text=True))

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_signup_database_error_is_not_reported_as_success(self, create_client):
        create_client.return_value.auth.sign_up.side_effect = AuthApiError(
            "Database error saving new user", 500, None
        )

        response = self.client.post(
            "/auth/signup",
            data={
                "email": "member@example.test",
                "password": "secret",
                "password_confirm": "secret",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/signup?error=signup_database_error"
        )
        page = self.client.get(response.headers["Location"])
        self.assertIn("데이터베이스 오류가 발생했습니다", page.get_data(as_text=True))
        self.assertNotIn("/auth/signup-complete", response.headers["Location"])

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_unconfirmed_login_uses_email_not_confirmed_error_code(self, create_client):
        create_client.return_value.auth.sign_in_with_password.side_effect = Exception(
            "Email not confirmed"
        )

        response = self.client.post(
            "/auth/login", data={"email": "member@example.test", "password": "secret"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/login?error=email_not_confirmed"
        )

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_invalid_login_credentials_show_specific_message(self, create_client):
        create_client.return_value.auth.sign_in_with_password.side_effect = AuthApiError(
            "Invalid login credentials", 400, "invalid_credentials"
        )

        response = self.client.post(
            "/auth/login", data={"email": "member@example.test", "password": "wrong"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/login?error=invalid_credentials"
        )
        page = self.client.get(response.headers["Location"])
        self.assertIn("이메일 또는 비밀번호가 올바르지 않습니다", page.get_data(as_text=True))

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_login_stores_tokens_server_side_and_sets_secure_session_cookie(
        self, create_client
    ):
        create_client.return_value.auth.sign_in_with_password.return_value = (
            SimpleNamespace(
                user=SimpleNamespace(id="user-123", email="member@example.test"),
                session=self.auth_session("private-access", "private-refresh"),
            )
        )
        self.app.config["SESSION_COOKIE_SECURE"] = True

        response = self.client.post(
            "/auth/login",
            data={"email": "member@example.test", "password": "secret"},
        )

        self.assertEqual(response.status_code, 302)
        cookie = response.headers["Set-Cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=Lax", cookie)
        self.assertIn("Secure", cookie)
        self.assertNotIn("private-access", cookie)
        self.assertNotIn("private-refresh", cookie)
        with self.client.session_transaction() as flask_session:
            self.assertEqual(flask_session["supabase_access_token"], "private-access")
            self.assertEqual(flask_session["supabase_refresh_token"], "private-refresh")

    @patch.dict(os.environ, {"SUPABASE_URL": "", "SUPABASE_PUBLISHABLE_KEY": ""})
    def test_missing_azure_supabase_settings_show_configuration_message(self):
        response = self.client.post(
            "/auth/login",
            data={"email": "member@example.test", "password": "secret"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"],
            "/auth/login?error=login_configuration_error",
        )

    def test_flask_secret_key_environment_name_is_supported(self):
        with patch.dict(
            os.environ, {"SECRET_KEY": "", "FLASK_SECRET_KEY": "stable-test-secret"}
        ):
            app = create_app()

        self.assertEqual(app.config["SECRET_KEY"], "stable-test-secret")

    def test_testing_mode_requires_explicit_environment_flag(self):
        with patch.dict(os.environ, {"FLASK_TESTING": "1"}):
            enabled_app = create_app()
        with patch.dict(os.environ, {"FLASK_TESTING": ""}):
            disabled_app = create_app()

        self.assertTrue(enabled_app.config["TESTING"])
        self.assertFalse(disabled_app.config["TESTING"])

    def test_https_site_enables_secure_session_cookie(self):
        with patch.dict(os.environ, {"SITE_URL": "https://shop.example.test"}):
            app = create_app()

        self.assertTrue(app.config["SESSION_COOKIE_SECURE"])
        self.assertTrue(app.config["SESSION_COOKIE_HTTPONLY"])
        self.assertEqual(app.config["SESSION_COOKIE_SAMESITE"], "Lax")

    @patch.dict(
        os.environ,
        {
            "SUPABASE_URL": "https://example.test",
            "SUPABASE_PUBLISHABLE_KEY": "test-key",
            "SITE_URL": "https://shop.example.test/",
        },
    )
    @patch("routes.auth.create_client")
    def test_microsoft_route_redirects_to_supabase_azure_oauth_url(
        self, create_client
    ):
        create_client.return_value.auth.sign_in_with_oauth.return_value = (
            SimpleNamespace(url="https://example.test/auth/v1/authorize?provider=azure")
        )

        response = self.client.get("/auth/microsoft")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"],
            "https://example.test/auth/v1/authorize?provider=azure",
        )
        create_client.return_value.auth.sign_in_with_oauth.assert_called_once_with(
            {
                "provider": "azure",
                "options": {
                    "redirect_to": "https://shop.example.test/auth/callback",
                    "scopes": "email",
                },
            }
        )

    @patch.dict(
        os.environ,
        {
            "SUPABASE_URL": "https://example.test",
            "SUPABASE_PUBLISHABLE_KEY": "test-key",
            "SITE_URL": "https://shop.example.test/",
        },
    )
    @patch("routes.auth.create_client")
    def test_kakao_route_redirects_to_supabase_kakao_oauth_url(self, create_client):
        create_client.return_value.auth.sign_in_with_oauth.return_value = (
            SimpleNamespace(url="https://example.test/auth/v1/authorize?provider=kakao")
        )

        response = self.client.get("/auth/kakao")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"],
            "https://example.test/auth/v1/authorize?provider=kakao",
        )
        create_client.return_value.auth.sign_in_with_oauth.assert_called_once_with(
            {
                "provider": "kakao",
                "options": {
                    "redirect_to": "https://shop.example.test/auth/callback",
                },
            }
        )

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_oauth_callback_exchanges_code_and_saves_user_session(self, create_client):
        create_client.return_value.auth.exchange_code_for_session.return_value = (
            SimpleNamespace(
                user=SimpleNamespace(id="oauth-user", email="member@example.test"),
                session=self.auth_session(),
            )
        )

        response = self.client.get("/auth/callback?code=oauth-auth-code")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/mypage")
        create_client.return_value.auth.exchange_code_for_session.assert_called_once_with(
            {"auth_code": "oauth-auth-code"}
        )
        with self.client.session_transaction() as flask_session:
            self.assertEqual(flask_session["user_id"], "oauth-user")
            self.assertEqual(flask_session["user_email"], "member@example.test")

    def test_oauth_callback_without_code_redirects_to_callback_error(self):
        response = self.client.get("/auth/callback")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/auth/login?error=callback_failed")

    def test_oauth_callback_provider_error_redirects_and_discards_error_fragment(self):
        response = self.client.get(
            "/auth/callback?error=server_error&error_code=unexpected_failure"
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/login?error=callback_failed"
        )
        login_page = self.client.get(response.headers["Location"])
        self.assertIn(
            "Supabase의 해당 Provider Client ID·Secret과 Redirect URI 설정",
            login_page.get_data(as_text=True),
        )

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_logout_signs_out_clears_flask_session_and_redirects_home(
        self, create_client
    ):
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "oauth-user"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = "access-token"
            flask_session["supabase_refresh_token"] = "refresh-token"
            flask_session["cart"] = {"1": 2}

        response = self.client.get("/auth/logout")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/login?message=logged_out"
        )
        create_client.return_value.auth.set_session.assert_called_once_with(
            "access-token", "refresh-token"
        )
        create_client.return_value.auth.sign_out.assert_called_once_with()
        with self.client.session_transaction() as flask_session:
            self.assertNotIn("user_id", flask_session)
            self.assertNotIn("user_email", flask_session)
            self.assertNotIn("cart", flask_session)

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_confirmation_verifies_otp_and_saves_user_in_flask_session(self, create_client):
        create_client.return_value.auth.verify_otp.return_value = SimpleNamespace(
            user=SimpleNamespace(id="user-123", email="member@example.test"),
            session=self.auth_session(),
        )
        profile_query = create_client.return_value.table.return_value
        profile_query.select.return_value = profile_query
        profile_query.eq.return_value = profile_query
        profile_query.limit.return_value = profile_query
        profile_query.execute.return_value.data = [
            {"id": "user-123", "name": "회원", "email": "member@example.test"}
        ]

        response = self.client.get(
            "/auth/confirm?token_hash=valid-token&type=signup"
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/mypage?message=email_confirmed"
        )
        create_client.return_value.auth.verify_otp.assert_called_once_with(
            {"token_hash": "valid-token", "type": "email"}
        )
        with self.client.session_transaction() as flask_session:
            self.assertEqual(flask_session["user_id"], "user-123")

        mypage = self.client.get(response.headers["Location"])
        self.assertEqual(mypage.status_code, 200)
        self.assertIn("이메일 인증이 완료되었습니다.", mypage.get_data(as_text=True))

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_confirmation_url_fragment_token_creates_flask_session(self, create_client):
        create_client.return_value.auth.get_user.return_value = SimpleNamespace(
            user=SimpleNamespace(
                id="user-456",
                email="member@example.test",
                email_confirmed_at="2026-12-28T00:00:00Z",
            )
        )

        response = self.client.post(
            "/auth/confirm",
            json={
                "access_token": "confirmed-access-token",
                "refresh_token": "confirmed-refresh-token",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {"redirect_url": "/mypage?message=email_confirmed"},
        )
        create_client.return_value.auth.get_user.assert_called_once_with(
            jwt="confirmed-access-token"
        )
        with self.client.session_transaction() as flask_session:
            self.assertEqual(flask_session["user_id"], "user-456")
            self.assertEqual(
                flask_session["supabase_refresh_token"], "confirmed-refresh-token"
            )

    def test_confirmation_without_query_token_renders_fragment_handler(self):
        response = self.client.get("/auth/confirm")

        self.assertEqual(response.status_code, 200)
        self.assertIn("window.location.hash", response.get_data(as_text=True))

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_confirmation_url_pkce_code_exchanges_stored_verifier(self, create_client):
        def exchange_code(params):
            self.assertEqual(params, {"auth_code": "auth-code"})
            options = create_client.call_args.kwargs["options"]
            self.assertEqual(
                options.storage.get_item("supabase.auth.token-code-verifier"),
                "stored-verifier",
            )
            return SimpleNamespace(
                user=SimpleNamespace(id="user-789", email="member@example.test"),
                session=self.auth_session(),
            )

        create_client.return_value.auth.exchange_code_for_session.side_effect = (
            exchange_code
        )
        with self.client.session_transaction() as flask_session:
            flask_session[
                f"{_FlaskSessionStorage._prefix}supabase.auth.token-code-verifier"
            ] = "stored-verifier"

        response = self.client.get("/auth/confirm?code=auth-code")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/mypage?message=email_confirmed"
        )
        auth = create_client.return_value.auth
        auth.exchange_code_for_session.assert_called_once_with(
            {"auth_code": "auth-code"}
        )

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_supabase_auth_uses_pkce_and_persists_verifier_in_flask_session(
        self, create_client
    ):
        with self.app.test_request_context():
            _supabase_client()
        options = create_client.call_args.kwargs["options"]
        self.assertEqual(options.flow_type, "pkce")
        self.assertFalse(options.persist_session)
        with self.app.test_request_context():
            options.storage.set_item("pkce-test-key", "pkce-test-value")
            self.assertEqual(
                _FlaskSessionStorage().get_item("pkce-test-key"),
                "pkce-test-value",
            )

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_reset_password_verifies_recovery_token_and_updates_password(self, create_client):
        form = self.client.get(
            "/auth/reset-password?token_hash=recovery-token&type=recovery"
        )
        self.assertEqual(form.status_code, 200)
        self.assertIn('name="token_hash" value="recovery-token"', form.get_data(as_text=True))

        response = self.client.post(
            "/auth/reset-password",
            data={
                "token_hash": "recovery-token",
                "password": "new-secret",
                "password_confirm": "new-secret",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/login?message=password_updated"
        )
        auth = create_client.return_value.auth
        auth.verify_otp.assert_called_once_with(
            {"token_hash": "recovery-token", "type": "recovery"}
        )
        auth.update_user.assert_called_once_with({"password": "new-secret"})

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_reset_confirmation_url_pkce_code_loads_recovery_session(
        self, create_client
    ):
        create_client.return_value.auth.exchange_code_for_session.return_value = (
            SimpleNamespace(
                session=SimpleNamespace(
                    access_token="recovery-access-token",
                    refresh_token="recovery-refresh-token",
                )
            )
        )
        with self.client.session_transaction() as flask_session:
            flask_session[
                f"{_FlaskSessionStorage._prefix}supabase.auth.token-code-verifier"
            ] = "recovery-verifier/PASSWORD_RECOVERY"

        response = self.client.get("/auth/reset-password?code=recovery-code")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('name="access_token" value="recovery-access-token"', html)
        self.assertIn('name="refresh_token" value="recovery-refresh-token"', html)
        create_client.return_value.auth.exchange_code_for_session.assert_called_once_with(
            {"auth_code": "recovery-code"}
        )

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_reset_password_accepts_confirmation_url_recovery_session(self, create_client):
        response = self.client.post(
            "/auth/reset-password",
            data={
                "access_token": "recovery-access-token",
                "refresh_token": "recovery-refresh-token",
                "password": "new-secret",
                "password_confirm": "new-secret",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/login?message=password_updated"
        )
        auth = create_client.return_value.auth
        auth.set_session.assert_called_once_with(
            "recovery-access-token", "recovery-refresh-token"
        )
        auth.update_user.assert_called_once_with({"password": "new-secret"})

    def test_mypage_requires_a_flask_session_user_id(self):
        response = self.client.get("/mypage")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/login?error=login_required"
        )

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_expired_session_refresh_updates_server_tokens_and_jwt_header(
        self, create_client
    ):
        refreshed = self.auth_session("new-access-token", "new-refresh-token")
        create_client.return_value.auth.refresh_session.return_value = SimpleNamespace(
            session=refreshed
        )

        with self.app.test_request_context("/mypage"):
            from flask import session as flask_session

            flask_session["user_id"] = "user-123"
            flask_session["supabase_access_token"] = "old-access-token"
            flask_session["supabase_refresh_token"] = "old-refresh-token"
            flask_session["supabase_expires_at"] = 0

            client = get_user_supabase_client()

            self.assertEqual(
                flask_session["supabase_access_token"], "new-access-token"
            )
            self.assertEqual(
                flask_session["supabase_refresh_token"], "new-refresh-token"
            )

        create_client.return_value.auth.refresh_session.assert_called_once_with(
            "old-refresh-token"
        )
        client.postgrest.auth.assert_called_once_with("new-access-token")

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_each_user_request_gets_an_isolated_jwt_client(self, create_client):
        first_client = MagicMock()
        second_client = MagicMock()
        create_client.side_effect = [first_client, second_client]
        expiry = time.time() + 3600

        for user_id, access_token in (
            ("user-1", "user-one-access"),
            ("user-2", "user-two-access"),
        ):
            with self.app.test_request_context("/mypage"):
                from flask import session as flask_session

                flask_session["user_id"] = user_id
                flask_session["supabase_access_token"] = access_token
                flask_session["supabase_refresh_token"] = "refresh-token"
                flask_session["supabase_expires_at"] = expiry
                get_user_supabase_client()

        self.assertEqual(create_client.call_count, 2)
        first_client.postgrest.auth.assert_called_once_with("user-one-access")
        second_client.postgrest.auth.assert_called_once_with("user-two-access")

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_refresh_failure_clears_session_and_requires_login(self, create_client):
        create_client.return_value.auth.refresh_session.side_effect = RuntimeError(
            "refresh failed"
        )
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = "expired-access-token"
            flask_session["supabase_refresh_token"] = "invalid-refresh-token"
            flask_session["supabase_expires_at"] = 0

        response = self.client.get("/mypage")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"], "/auth/login?error=login_required"
        )
        login_page = self.client.get(response.headers["Location"])
        self.assertIn("다시 로그인해 주세요", login_page.get_data(as_text=True))
        with self.client.session_transaction() as flask_session:
            self.assertNotIn("user_id", flask_session)
            self.assertNotIn("supabase_refresh_token", flask_session)

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_mypage_shows_profile_and_password_form_for_email_user(self, create_client):
        auth_session = self.auth_session()
        create_client.return_value.auth.get_user.return_value.user = SimpleNamespace(
            id="user-123",
            app_metadata={"provider": "email", "providers": ["email"]},
            identities=[],
        )
        profile = {
            "id": "user-123",
            "full_name": "회원 이름",
            "email": "profile@example.test",
            "phone": "010-1234-5678",
        }
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.order.return_value = query
        query.execute.side_effect = [
            SimpleNamespace(data=[profile]),
            SimpleNamespace(data=[]),
        ]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = auth_session.access_token
            flask_session["supabase_refresh_token"] = auth_session.refresh_token
            flask_session["supabase_expires_at"] = auth_session.expires_at

        response = self.client.get("/mypage")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        for tab in ("내 정보", "주문 내역", "환불 내역"):
            self.assertIn(tab, html)
        self.assertEqual(html.count('role="tab"'), 3)
        self.assertNotIn("회원 정보 수정", html)
        self.assertIn('data-bs-toggle="tab"', html)
        self.assertIn('id="profile-pane"', html)
        self.assertNotIn('id="edit-profile-pane"', html)
        self.assertIn("<dd class=\"col-sm-9\">회원 이름</dd>", html)
        self.assertIn("<dd class=\"col-sm-9\">profile@example.test</dd>", html)
        self.assertIn("<dd class=\"col-sm-9 mb-0\">010-1234-5678</dd>", html)
        self.assertIn('data-bs-target="#change-password-modal"', html)
        self.assertIn('value="회원 이름"', html)
        self.assertIn('value="profile@example.test"', html)
        self.assertIn('value="010-1234-5678"', html)
        self.assertIn("비밀번호 변경", html)
        self.assertIn('name="current_password"', html)
        self.assertIn('name="new_password"', html)
        self.assertIn('name="password_confirm"', html)
        self.assertIn('action="/mypage/change-password"', html)
        self.assertIn("class=\"form-control\"", html)
        self.assertIn("아직 주문 내역이 없습니다.", html)
        self.assertIn("아직 환불 내역이 없습니다.", html)
        self.assertNotIn("실습이 진행되며", html)
        self.assertEqual(
            [call.args[0] for call in create_client.return_value.table.call_args_list],
            ["profiles", "orders"],
        )
        query.select.assert_any_call("*")
        query.select.assert_any_call("id,order_number,created_at,total_amount,status")
        query.eq.assert_any_call("id", "user-123")
        query.eq.assert_any_call("profile_id", "user-123")

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_mypage_hides_password_form_for_social_only_user(self, create_client):
        auth_session = self.auth_session()
        create_client.return_value.auth.get_user.return_value.user = SimpleNamespace(
            id="user-123",
            app_metadata={"provider": "azure", "providers": ["azure"]},
            identities=[SimpleNamespace(provider="azure")],
        )
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.order.return_value = query
        query.execute.side_effect = [
            SimpleNamespace(
                data=[
                    {
                        "id": "user-123",
                        "full_name": "회원 이름",
                        "email": "member@example.test",
                    }
                ]
            ),
            SimpleNamespace(data=[]),
        ]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = auth_session.access_token
            flask_session["supabase_refresh_token"] = auth_session.refresh_token
            flask_session["supabase_expires_at"] = auth_session.expires_at

        response = self.client.get("/mypage")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertNotIn("비밀번호 변경", html)
        self.assertNotIn('name="current_password"', html)

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_mypage_shows_order_details_and_refund_only_for_delivered_orders(
        self, create_client
    ):
        auth_session = self.auth_session()
        create_client.return_value.auth.get_user.return_value.user = SimpleNamespace(
            id="user-123",
            app_metadata={"provider": "email", "providers": ["email"]},
            identities=[],
        )
        profile = {
            "id": "user-123",
            "full_name": "회원 이름",
            "email": "member@example.test",
        }
        orders = [
            {
                "id": "order-delivered",
                "order_number": "ORDER-NEW",
                "created_at": "2025-03-01T10:30:00+00:00",
                "total_amount": 53000,
                "status": "delivered",
            },
            {
                "id": "order-paid",
                "order_number": "ORDER-PAID",
                "created_at": "2025-02-28T15:00:00+00:00",
                "total_amount": 18000,
                "status": "paid",
            },
            {
                "id": "order-preparing",
                "order_number": "ORDER-PREPARING",
                "created_at": "2025-02-28T14:00:00+00:00",
                "total_amount": 18000,
                "status": "preparing",
            },
            {
                "id": "order-shipped",
                "order_number": "ORDER-SHIPPED",
                "created_at": "2025-02-28T13:30:00+00:00",
                "total_amount": 12000,
                "status": "shipped",
            },
            {
                "id": "order-cancelled",
                "order_number": "ORDER-CANCELLED",
                "created_at": "2025-02-28T13:00:00+00:00",
                "total_amount": 12000,
                "status": "cancelled",
            },
            {
                "id": "order-refund-requested",
                "order_number": "ORDER-REFUND-REQUESTED",
                "created_at": "2025-02-28T12:00:00+00:00",
                "total_amount": 12000,
                "status": "refund_requested",
            },
            {
                "id": "order-refunded",
                "order_number": "ORDER-REFUNDED",
                "created_at": "2025-02-28T11:00:00+00:00",
                "total_amount": 12000,
                "status": "refunded",
            },
        ]
        items = [
            {
                "order_id": "order-delivered",
                "quantity": 2,
                "price": 25000,
                "product_options": {
                    "color": "블랙",
                    "size": "M",
                    "products": {"name": "테스트 셔츠"},
                },
            }
        ]
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.order.return_value = query
        query.in_.return_value = query
        query.execute.side_effect = [
            SimpleNamespace(data=[profile]),
            SimpleNamespace(data=orders),
            SimpleNamespace(data=items),
        ]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = auth_session.access_token
            flask_session["supabase_refresh_token"] = auth_session.refresh_token
            flask_session["supabase_expires_at"] = auth_session.expires_at

        response = self.client.get("/mypage")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertLess(html.index("ORDER-NEW"), html.index("ORDER-PAID"))
        self.assertLess(html.index("ORDER-PAID"), html.index("ORDER-PREPARING"))
        self.assertIn("결제 완료", html)
        self.assertIn("배송중", html)
        self.assertIn("테스트 셔츠", html)
        self.assertIn("색상: 블랙", html)
        self.assertIn("사이즈: M", html)
        self.assertIn("2개 × 25,000원", html)
        self.assertIn("50,000원", html)
        self.assertIn('class="badge text-bg-success">배송 완료</span>', html)
        self.assertIn('class="badge text-bg-primary">결제 완료</span>', html)
        self.assertIn('class="badge text-bg-primary">상품 준비중</span>', html)
        self.assertIn('class="badge text-bg-info">배송중</span>', html)
        self.assertIn('class="badge text-bg-secondary">주문 취소</span>', html)
        self.assertIn('class="badge text-bg-warning">환불 신청</span>', html)
        self.assertIn('class="badge text-bg-warning">환불 완료</span>', html)
        self.assertEqual(html.count('class="btn btn-sm btn-outline-warning"'), 1)
        query.order.assert_called_once_with("created_at", desc=True)
        query.in_.assert_called_once_with(
            "order_id",
            [
                "order-delivered",
                "order-paid",
                "order-preparing",
                "order-shipped",
                "order-cancelled",
                "order-refund-requested",
                "order-refunded",
            ],
        )

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_mypage_updates_name_and_phone_with_user_client(self, create_client):
        auth_session = self.auth_session()
        create_client.return_value.auth.get_user.return_value.user = SimpleNamespace(
            id="user-123",
            app_metadata={"provider": "email", "providers": ["email"]},
            identities=[],
        )
        old_profile = {
            "id": "user-123",
            "full_name": "기존 이름",
            "email": "member@example.test",
            "phone": "",
        }
        updated_profile = {
            **old_profile,
            "full_name": "새 이름",
            "phone": "010-9876-5432",
        }
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.update.return_value = query
        query.execute.side_effect = [
            SimpleNamespace(data=[old_profile]),
            SimpleNamespace(data=[updated_profile]),
            SimpleNamespace(data=[updated_profile]),
            SimpleNamespace(data=[]),
        ]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = auth_session.access_token
            flask_session["supabase_refresh_token"] = auth_session.refresh_token
            flask_session["supabase_expires_at"] = auth_session.expires_at

        response = self.client.post(
            "/mypage", data={"name": "새 이름", "phone": "010-9876-5432"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"],
            "/mypage?message=profile_updated",
        )
        query.update.assert_called_once_with(
            {"full_name": "새 이름", "phone": "010-9876-5432"}
        )
        query.eq.assert_any_call("id", "user-123")
        page = self.client.get(response.headers["Location"])
        self.assertIn('value="새 이름"', page.get_data(as_text=True))

    @patch.dict(
        os.environ,
        {
            "SUPABASE_URL": "https://example.test",
            "SUPABASE_PUBLISHABLE_KEY": "test-key",
            "SUPABASE_SECRET_KEY": "server-only-test-key",
        },
    )
    @patch("routes.auth.create_client")
    def test_change_password_verifies_current_password_and_updates_user_by_id(
        self, create_client
    ):
        auth_session = self.auth_session()
        auth = create_client.return_value.auth
        auth.get_user.return_value.user = SimpleNamespace(
            id="user-123",
            app_metadata={"provider": "email", "providers": ["email"]},
            identities=[],
        )
        auth.sign_in_with_password.return_value.user = SimpleNamespace(id="user-123")
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = auth_session.access_token
            flask_session["supabase_refresh_token"] = auth_session.refresh_token
            flask_session["supabase_expires_at"] = auth_session.expires_at

        response = self.client.post(
            "/mypage/change-password",
            data={
                "current_password": "old-secret",
                "new_password": "new-secret",
                "password_confirm": "new-secret",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/mypage?message=password_changed")
        auth.sign_in_with_password.assert_called_once_with(
            {"email": "member@example.test", "password": "old-secret"}
        )
        auth.admin.update_user_by_id.assert_called_once_with(
            "user-123", {"password": "new-secret"}
        )
        page = self.client.get(response.headers["Location"])
        self.assertIn("비밀번호가 변경되었습니다", page.get_data(as_text=True))

    @patch.dict(
        os.environ,
        {
            "SUPABASE_URL": "https://example.test",
            "SUPABASE_PUBLISHABLE_KEY": "test-key",
            "SUPABASE_SECRET_KEY": "server-only-test-key",
        },
    )
    @patch("routes.auth.create_client")
    def test_change_password_shows_current_password_error(self, create_client):
        auth_session = self.auth_session()
        auth = create_client.return_value.auth
        auth.get_user.return_value.user = SimpleNamespace(
            id="user-123", app_metadata={"provider": "email"}
        )
        auth.sign_in_with_password.side_effect = AuthApiError(
            "Invalid login credentials", 400, "invalid_credentials"
        )
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.return_value.data = [
            {"id": "user-123", "full_name": "회원 이름", "email": "member@example.test"}
        ]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = auth_session.access_token
            flask_session["supabase_refresh_token"] = auth_session.refresh_token
            flask_session["supabase_expires_at"] = auth_session.expires_at

        response = self.client.post(
            "/mypage/change-password",
            data={
                "current_password": "wrong-secret",
                "new_password": "new-secret",
                "password_confirm": "new-secret",
            },
        )

        self.assertEqual(
            response.headers["Location"],
            "/mypage?error=password_change_current_invalid",
        )
        auth.admin.update_user_by_id.assert_not_called()
        page = self.client.get(response.headers["Location"])
        self.assertIn("현재 비밀번호가 일치하지 않습니다", page.get_data(as_text=True))

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_change_password_stops_when_reauthentication_returns_no_user(
        self, create_client
    ):
        auth_session = self.auth_session()
        auth = create_client.return_value.auth
        auth.get_user.return_value.user = SimpleNamespace(
            id="user-123", app_metadata={"provider": "email"}
        )
        auth.sign_in_with_password.return_value.user = None
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = auth_session.access_token
            flask_session["supabase_refresh_token"] = auth_session.refresh_token
            flask_session["supabase_expires_at"] = auth_session.expires_at

        response = self.client.post(
            "/mypage/change-password",
            data={
                "current_password": "wrong-secret",
                "new_password": "new-secret",
                "password_confirm": "new-secret",
            },
        )

        self.assertEqual(
            response.headers["Location"],
            "/mypage?error=password_change_current_invalid",
        )
        auth.admin.update_user_by_id.assert_not_called()

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.auth.create_client")
    def test_change_password_rejects_same_password_before_authentication(
        self, create_client
    ):
        auth_session = self.auth_session()
        auth = create_client.return_value.auth
        auth.get_user.return_value.user = SimpleNamespace(
            id="user-123", app_metadata={"provider": "email"}
        )
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.return_value.data = [
            {"id": "user-123", "full_name": "회원 이름", "email": "member@example.test"}
        ]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["user_email"] = "member@example.test"
            flask_session["supabase_access_token"] = auth_session.access_token
            flask_session["supabase_refresh_token"] = auth_session.refresh_token
            flask_session["supabase_expires_at"] = auth_session.expires_at

        response = self.client.post(
            "/mypage/change-password",
            data={
                "current_password": "same-secret",
                "new_password": "same-secret",
                "password_confirm": "same-secret",
            },
        )

        self.assertEqual(
            response.headers["Location"], "/mypage?error=password_change_same"
        )
        auth.sign_in_with_password.assert_not_called()
        auth.admin.update_user_by_id.assert_not_called()
        page = self.client.get(response.headers["Location"])
        self.assertIn(
            "새로운 비밀번호가 현재 비밀번호와 동일합니다",
            page.get_data(as_text=True),
        )

    def test_login_page_has_microsoft_oauth_link(self):
        response = self.client.get("/auth/login")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('href="/auth/microsoft">Microsoft 계정으로 로그인</a>', html)
        self.assertIn('href="/auth/kakao"', html)
        self.assertIn("bi bi-chat-fill", html)
        self.assertIn("background-color: #FEE500; border-color: #FEE500; color: #000;", html)
        self.assertIn("카카오로 로그인", html)
        self.assertIn("history.replaceState", html)

    def test_signup_page_has_microsoft_oauth_link(self):
        response = self.client.get("/auth/signup")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('href="/auth/microsoft">Microsoft로 가입 또는 로그인</a>', html)
        self.assertIn('href="/auth/kakao"', html)
        self.assertIn("bi bi-chat-fill", html)
        self.assertIn("카카오로 가입 또는 로그인", html)

    @patch("routes.main.create_client")
    def test_signup_link_is_shown_next_to_cart_in_header(self, create_client):
        self.mock_empty_products(create_client)
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        cart_position = html.index('class="cart-link"')
        signup_position = html.index('class="signup-link"')
        self.assertLess(cart_position, signup_position)
        self.assertIn('href="/auth/login">로그인</a>', html)
        self.assertIn('href="/auth/signup">회원가입</a>', html)

    @patch("routes.main.create_client")
    def test_signed_in_header_shows_mypage_instead_of_signup(self, create_client):
        self.mock_empty_products(create_client)
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('href="/mypage">마이페이지</a>', html)
        self.assertIn('href="/auth/logout">로그아웃</a>', html)
        self.assertNotIn('href="/auth/signup">회원가입</a>', html)

    @patch.dict(
        os.environ,
        {
            "SUPABASE_URL": "https://example.test",
            "SUPABASE_PUBLISHABLE_KEY": "test-key",
            "SITE_URL": "https://shop.example.test/",
        },
    )
    @patch("routes.auth.create_client")
    def test_forgot_password_sends_reset_link_to_configured_site(self, create_client):
        response = self.client.post(
            "/auth/forgot-password", data={"email": "member@example.test"}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(
            response.headers["Location"],
            "/auth/forgot-password?message=password_reset_sent",
        )
        create_client.return_value.auth.reset_password_for_email.assert_called_once_with(
            "member@example.test",
            {"redirect_to": "https://shop.example.test/auth/reset-password"},
        )


if __name__ == "__main__":
    unittest.main()
