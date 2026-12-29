import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from app import create_app


class HomeProductsTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    @patch.dict(os.environ, {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"})
    @patch("routes.main.create_client")
    def test_featured_products_are_rendered_and_filtered(self, create_client):
        query = MagicMock()
        create_client.return_value.table.return_value = query
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.return_value.data = [
            {"id": "shirt-123", "name": "티셔츠", "price": 19900, "thumbnail_url": "https://example.test/shirt.jpg",
             "categories": {"name": "상의"}},
            {"id": "bag-456", "name": "가방", "price": 30000, "thumbnail_url": "https://example.test/bag.jpg",
             "categories": {"name": "가방"}},
        ]

        response = self.client.get("/", query_string={"category": "상의", "q": "티셔츠"})
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("티셔츠", html)
        self.assertIn("19,900원", html)
        self.assertIn("https://example.test/shirt.jpg", html)
        self.assertNotIn("https://example.test/bag.jpg", html)
        self.assertIn('action="/cart/add/product/shirt-123"', html)
        self.assertIn('aria-label="티셔츠 장바구니에 담기"', html)
        create_client.return_value.table.assert_called_once_with("products")
        query.eq.assert_any_call("is_active", True)
        query.eq.assert_any_call("is_featured", True)
        query.limit.assert_called_once_with(4)

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.main.create_client")
    def test_featured_product_can_be_added_and_shown_in_cart(self, create_client):
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.in_.return_value = query
        query.execute.side_effect = [
            SimpleNamespace(data=[{"id": "shirt-123"}]),
            SimpleNamespace(
                data=[
                    {
                        "id": "shirt-123",
                        "name": "티셔츠",
                        "price": 19900,
                        "thumbnail_url": "https://example.test/shirt.jpg",
                        "categories": {"name": "상의"},
                    }
                ]
            ),
        ]

        added = self.client.post("/cart/add/product/shirt-123")
        cart_page = self.client.get(added.headers["Location"])

        self.assertEqual(added.status_code, 302)
        self.assertEqual(added.headers["Location"], "/cart")
        self.assertEqual(cart_page.status_code, 200)
        html = cart_page.get_data(as_text=True)
        self.assertIn("티셔츠", html)
        self.assertIn("상의", html)
        self.assertIn("19,900원", html)
        self.assertIn("https://example.test/shirt.jpg", html)
        with self.client.session_transaction() as flask_session:
            self.assertEqual(flask_session["cart"]["product:shirt-123"], 1)

    @patch.dict(os.environ, {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"})
    @patch("routes.main.create_client", side_effect=RuntimeError("connection failed"))
    def test_connection_failure_logs_and_renders_empty_list(self, create_client):
        with self.assertLogs(self.app.logger, level="ERROR") as logs:
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("찾으시는 상품이 없어요", response.get_data(as_text=True))
        self.assertIn("Supabase 상품 조회에 실패했습니다.", logs.output[0])

    @patch.dict(os.environ, {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"})
    @patch("routes.main.create_client")
    def test_query_failure_logs_and_renders_empty_list(self, create_client):
        query = create_client.return_value.table.return_value.select.return_value.eq.return_value.eq.return_value.limit.return_value
        query.execute.side_effect = RuntimeError("query failed")
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("찾으시는 상품이 없어요", response.get_data(as_text=True))

    @patch.dict(os.environ, {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"})
    @patch("routes.main.create_client")
    def test_unexpected_response_logs_and_renders_empty_list(self, create_client):
        query = create_client.return_value.table.return_value.select.return_value.eq.return_value.eq.return_value.limit.return_value
        for data in ("<html>dashboard</html>", {"name": "not a list"}, ["not a product"]):
            with self.subTest(data=data), self.assertLogs(self.app.logger, level="ERROR"):
                query.execute.return_value.data = data
                response = self.client.get("/")
                self.assertEqual(response.status_code, 200)
                self.assertIn("찾으시는 상품이 없어요", response.get_data(as_text=True))

    @patch.dict(os.environ, {"SUPABASE_URL": "", "SUPABASE_PUBLISHABLE_KEY": ""})
    @patch("routes.main.create_client")
    def test_missing_configuration_logs_and_renders_empty_list(self, create_client):
        with self.assertLogs(self.app.logger, level="ERROR"):
            response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("찾으시는 상품이 없어요", response.get_data(as_text=True))
        create_client.assert_not_called()


if __name__ == "__main__":
    unittest.main()
