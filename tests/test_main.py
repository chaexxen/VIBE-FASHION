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
             "sale_price": 15000, "categories": {"name": "상의"}},
            {"id": "bag-456", "name": "가방", "price": 30000, "thumbnail_url": "https://example.test/bag.jpg",
             "categories": {"name": "가방"}},
        ]

        response = self.client.get("/", query_string={"category": "상의", "q": "티셔츠"})
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("티셔츠", html)
        self.assertIn("19,900원", html)
        self.assertIn("15,000원", html)
        self.assertIn("https://example.test/shirt.jpg", html)
        self.assertNotIn("https://example.test/bag.jpg", html)
        self.assertIn('action="/cart/add/product/shirt-123"', html)
        self.assertIn('aria-label="티셔츠 장바구니에 담기"', html)
        create_client.return_value.table.assert_called_once_with("products")
        query.eq.assert_any_call("is_active", True)
        query.eq.assert_any_call("is_featured", True)
        query.limit.assert_called_once_with(4)

    @patch.dict(os.environ, {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"})
    @patch("routes.main.create_client")
    def test_product_detail_displays_sale_price_and_distinct_colors(self, create_client):
        product_query = MagicMock()
        option_query = MagicMock()
        product_query.select.return_value = product_query
        product_query.eq.return_value = product_query
        product_query.limit.return_value = product_query
        product_query.execute.return_value.data = [
            {
                "id": "tee-123",
                "name": "기본 티셔츠",
                "price": 29900,
                "sale_price": 0,
                "thumbnail_url": "https://example.test/tee.jpg",
                "description": "편안한 티셔츠",
                "categories": {"name": "상의"},
            }
        ]
        option_query.select.return_value = option_query
        option_query.eq.return_value = option_query
        option_query.execute.return_value.data = [
            {"color": "블랙"},
            {"color": "블랙"},
            {"color": "화이트"},
        ]
        create_client.return_value.table.side_effect = [product_query, option_query]

        response = self.client.get("/products/tee-123")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("29,900원", html)
        self.assertIn("0원", html)
        self.assertEqual(html.count('value="블랙"'), 1)
        self.assertIn('id="product-color"', html)
        self.assertIn('id="product-size"', html)
        self.assertIn("fetch(url)", html)
        self.assertIn('data-sizes-url="/api/products/tee-123/sizes"', html)
        self.assertIn("basePrice + additionalPrice", html)

    @patch.dict(os.environ, {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"})
    @patch("routes.main.create_client")
    def test_product_sizes_returns_stock_per_size(self, create_client):
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.eq.return_value = query
        query.order.return_value = query
        query.execute.return_value.data = [
            {"size": "S", "stock": 0, "additional_price": 0},
            {"size": "M", "stock": 4, "additional_price": 2500},
        ]

        response = self.client.get("/api/products/tee-123/sizes?color=블랙")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            [
                {"size": "S", "stock": 0, "additional_price": 0},
                {"size": "M", "stock": 4, "additional_price": 2500},
            ],
        )
        query.select.assert_called_once_with("size,stock,additional_price")
        query.eq.assert_any_call("product_id", "tee-123")
        query.eq.assert_any_call("color", "블랙")

    @patch.dict(os.environ, {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"})
    @patch("routes.main.create_client")
    def test_cart_price_includes_variant_additional_price(self, create_client):
        product_query = MagicMock()
        product_query.select.return_value = product_query
        product_query.in_.return_value = product_query
        product_query.eq.return_value = product_query
        product_query.execute.return_value.data = [
            {
                "id": "tee-123",
                "name": "기본 티셔츠",
                "price": 10000,
                "sale_price": 8000,
                "thumbnail_url": "https://example.test/tee.jpg",
                "categories": {"name": "상의"},
            }
        ]
        option_query = MagicMock()
        option_query.select.return_value = option_query
        option_query.in_.return_value = option_query
        option_query.execute.return_value.data = [
            {
                "product_id": "tee-123",
                "color": "블랙",
                "size": "M",
                "additional_price": 500,
            }
        ]
        create_client.return_value.table.side_effect = [product_query, option_query]
        with self.client.session_transaction() as flask_session:
            flask_session["cart"] = {"product:tee-123|%EB%B8%94%EB%9E%99|M": 2}

        response = self.client.get("/cart")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("8,500원", html)
        self.assertIn("17,000원", html)
        self.assertIn("블랙 / M", html)

    @patch.dict(os.environ, {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"})
    @patch("routes.main.create_client")
    def test_detail_add_to_cart_validates_stock_and_keeps_variant(self, create_client):
        product_query = MagicMock()
        option_query = MagicMock()
        product_query.select.return_value = product_query
        product_query.eq.return_value = product_query
        product_query.limit.return_value = product_query
        product_query.execute.return_value.data = [{"id": "tee-123"}]
        option_query.select.return_value = option_query
        option_query.eq.return_value = option_query
        option_query.limit.return_value = option_query
        option_query.execute.return_value.data = [{"stock": 3}]
        create_client.return_value.table.side_effect = [
            product_query,
            option_query,
            product_query,
            option_query,
        ]

        response = self.client.post(
            "/cart/add/product/tee-123",
            data={"color": "블랙", "size": "M", "quantity": "2"},
        )
        over_stock = self.client.post(
            "/cart/add/product/tee-123",
            data={"color": "블랙", "size": "M", "quantity": "2"},
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(over_stock.status_code, 400)
        with self.client.session_transaction() as flask_session:
            self.assertEqual(flask_session["cart"]["product:tee-123|%EB%B8%94%EB%9E%99|M"], 2)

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
