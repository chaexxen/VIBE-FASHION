import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app import create_app
from routes.auth import _FlaskSessionStorage, _supabase_client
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
    def test_confirmation_verifies_otp_and_saves_user_in_flask_session(self, create_client):
        create_client.return_value.auth.verify_otp.return_value = SimpleNamespace(
            user=SimpleNamespace(id="user-123", email="member@example.test")
        )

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
            json={"access_token": "confirmed-access-token"},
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
                user=SimpleNamespace(id="user-789", email="member@example.test")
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

    @patch("routes.main.create_client")
    def test_signup_link_is_shown_next_to_cart_in_header(self, create_client):
        self.mock_empty_products(create_client)
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        cart_position = html.index('class="cart-link"')
        signup_position = html.index('class="signup-link"')
        self.assertLess(cart_position, signup_position)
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
