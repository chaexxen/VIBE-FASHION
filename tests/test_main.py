import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, call, patch

from app import create_app


class HomeProductsTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def mock_cart_add_client(self, stock, existing_quantity=0):
        option_query = MagicMock()
        option_query.select.return_value = option_query
        option_query.eq.return_value = option_query
        option_query.limit.return_value = option_query
        option_query.execute.return_value.data = [
            {"product_id": "product-123", "stock": stock}
        ]

        cart_query = MagicMock()
        cart_query.select.return_value = cart_query
        cart_query.eq.return_value = cart_query
        cart_query.limit.return_value = cart_query
        cart_query.execute.return_value.data = (
            [{"quantity": existing_quantity}] if existing_quantity else []
        )

        supabase_client = MagicMock()
        supabase_client.table.side_effect = lambda table: {
            "product_options": option_query,
            "carts": cart_query,
        }[table]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
        return supabase_client, option_query, cart_query

    def mock_order_create_client(self, stock=5, quantity=2):
        cart_query = MagicMock()
        cart_query.select.return_value = cart_query
        cart_query.eq.return_value = cart_query
        cart_query.delete.return_value = cart_query
        cart_query.in_.return_value = cart_query
        cart_query.execute.side_effect = [
            SimpleNamespace(
                data=[
                    {
                        "id": "cart-123",
                        "product_id": "product-123",
                        "option_id": "option-123",
                        "quantity": quantity,
                        "product_options": {
                            "id": "option-123",
                            "product_id": "product-123",
                            "color": "블랙",
                            "size": "M",
                            "stock": stock,
                            "additional_price": 2500,
                            "products": {
                                "id": "product-123",
                                "name": "기본 티셔츠",
                                "price": 10000,
                                "sale_price": 8000,
                                "is_active": True,
                            },
                        },
                    }
                ]
            ),
            SimpleNamespace(
                data=[
                    {
                        "id": "cart-123",
                        "product_id": "product-123",
                        "option_id": "option-123",
                        "quantity": quantity,
                    }
                ]
            ),
            SimpleNamespace(data=[{"id": "cart-123"}]),
        ]

        orders_query = MagicMock()
        orders_query.insert.return_value = orders_query
        orders_query.update.return_value = orders_query
        orders_query.select.return_value = orders_query
        orders_query.eq.return_value = orders_query
        orders_query.limit.return_value = orders_query
        orders_query.execute.side_effect = [
            SimpleNamespace(data=[{"id": "order-123"}]),
            SimpleNamespace(
                data=[
                    {
                        "id": "order-123",
                        "profile_id": "user-123",
                        "status": "pending",
                    }
                ]
            ),
            SimpleNamespace(
                data=[
                    {
                        "id": "order-123",
                        "status": "pending",
                        "total_amount": quantity * 10500 + 3000,
                        "shipping_fee": 3000,
                    }
                ]
            ),
            SimpleNamespace(
                data=[
                    {
                        "id": "order-123",
                        "status": "paid",
                        "paid_at": "2026-01-01T00:00:00+00:00",
                    }
                ]
            ),
        ]

        order_items_query = MagicMock()
        order_items_query.insert.return_value = order_items_query
        order_items_query.update.return_value = order_items_query
        order_items_query.select.return_value = order_items_query
        order_items_query.eq.return_value = order_items_query
        order_items_query.execute.side_effect = [
            SimpleNamespace(
                data=[
                    {
                        "id": "order-item-123",
                        "order_id": "order-123",
                        "product_id": "product-123",
                        "option_id": "option-123",
                        "product_name": "기본 티셔츠",
                        "color": "블랙",
                        "size": "M",
                        "quantity": quantity,
                        "price": 10500,
                    }
                ]
            ),
            SimpleNamespace(
                data=[
                    {
                        "id": "order-item-123",
                        "order_id": "order-123",
                        "product_id": "product-123",
                        "option_id": "option-123",
                        "product_name": "기본 티셔츠",
                        "color": "블랙",
                        "size": "M",
                        "quantity": quantity,
                        "price": 10500,
                    }
                ]
            ),
            SimpleNamespace(
                data=[
                    {
                        "id": "order-item-123",
                        "price": 11500,
                    }
                ]
            ),
        ]

        options_query = MagicMock()
        options_query.update.return_value = options_query
        options_query.select.return_value = options_query
        options_query.eq.return_value = options_query
        options_query.gte.return_value = options_query
        options_query.in_.return_value = options_query
        self.current_options_data = {
            "id": "option-123",
            "product_id": "product-123",
            "color": "블랙",
            "size": "M",
            "stock": stock,
            "additional_price": 2500,
        }
        options_query.execute.side_effect = [
            SimpleNamespace(data=[self.current_options_data]),
            SimpleNamespace(data=[{"id": "option-123", "stock": stock - quantity}]),
        ]
        self.current_options_query = options_query

        products_query = MagicMock()
        products_query.select.return_value = products_query
        products_query.in_.return_value = products_query
        products_query.execute.return_value.data = [
            {
                "id": "product-123",
                "name": "기본 티셔츠",
                "price": 10000,
                "sale_price": 8000,
                "is_active": True,
            }
        ]
        self.current_products_query = products_query

        supabase_client = MagicMock()
        supabase_client.table.side_effect = lambda table: {
            "carts": cart_query,
            "orders": orders_query,
            "order_items": order_items_query,
            "product_options": options_query,
            "products": products_query,
        }[table]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
        return supabase_client, cart_query, orders_query, order_items_query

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

    @patch.dict(
        os.environ,
        {"SUPABASE_URL": "https://example.test", "SUPABASE_PUBLISHABLE_KEY": "test-key"},
    )
    @patch("routes.main.create_client")
    def test_checkout_get_renders_order_form_from_session_cart(self, create_client):
        query = create_client.return_value.table.return_value
        query.select.return_value = query
        query.in_.return_value = query
        query.eq.return_value = query
        query.execute.return_value.data = [
            {
                "id": "shirt-123",
                "name": "클래식 셔츠",
                "price": 30000,
                "sale_price": None,
                "thumbnail_url": "https://example.test/shirt.jpg",
                "categories": {"name": "셔츠"},
            }
        ]
        with self.client.session_transaction() as flask_session:
            flask_session["cart"] = {"product:shirt-123": 1}

        response = self.client.get("/checkout")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('action="/order/create"', html)
        self.assertIn("배송 정보를 입력해 주세요.", html)
        self.assertIn("클래식 셔츠", html)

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

    def test_option_cart_add_redirects_unauthenticated_user(self):
        response = self.client.post(
            "/cart/add", json={"option_id": "option-123", "quantity": 1}
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/auth/login?error=login_required")

    def test_option_cart_add_rejects_quantity_above_stock_without_writing(self):
        supabase_client, option_query, cart_query = self.mock_cart_add_client(stock=2)
        with patch("routes.auth.get_user_supabase_client", return_value=supabase_client), patch(
            "routes.main.get_user_supabase_client", return_value=supabase_client
        ):
            response = self.client.post(
                "/cart/add", json={"option_id": "option-123", "quantity": 3}
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json(),
            {"success": False, "message": "재고가 부족합니다(현재 2개)"},
        )
        option_query.select.assert_called_once_with("product_id,stock")
        self.assertNotIn(
            call("carts"),
            supabase_client.table.call_args_list,
        )
        cart_query.upsert.assert_not_called()

    def test_option_cart_add_rejects_accumulated_quantity_above_stock(self):
        supabase_client, _, cart_query = self.mock_cart_add_client(
            stock=3, existing_quantity=2
        )
        with patch("routes.auth.get_user_supabase_client", return_value=supabase_client), patch(
            "routes.main.get_user_supabase_client", return_value=supabase_client
        ):
            response = self.client.post(
                "/cart/add", json={"option_id": "option-123", "quantity": 2}
            )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            response.get_json(),
            {"success": False, "message": "재고가 부족합니다(현재 3개)"},
        )
        cart_query.upsert.assert_not_called()

    def test_option_cart_add_upserts_total_with_product_id(self):
        supabase_client, option_query, cart_query = self.mock_cart_add_client(
            stock=5, existing_quantity=2
        )
        with patch("routes.auth.get_user_supabase_client", return_value=supabase_client), patch(
            "routes.main.get_user_supabase_client", return_value=supabase_client
        ):
            response = self.client.post(
                "/cart/add", json={"option_id": "option-123", "quantity": 2}
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.get_json(),
            {"success": True, "message": "장바구니에 담겼습니다"},
        )
        option_query.eq.assert_called_once_with("id", "option-123")
        cart_query.upsert.assert_called_once_with(
            {
                "profile_id": "user-123",
                "product_id": "product-123",
                "option_id": "option-123",
                "quantity": 4,
            },
            on_conflict="profile_id,option_id",
        )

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
    @patch("routes.main.get_user_supabase_client")
    def test_database_cart_shows_out_of_stock_and_blocks_checkout(self, get_user_client):
        query = MagicMock()
        query.select.return_value = query
        query.eq.return_value = query
        query.execute.return_value.data = [
            {
                "id": "cart-123",
                "quantity": 1,
                "product_options": {
                    "color": "블랙",
                    "size": "M",
                    "stock": 0,
                    "additional_price": 0,
                    "products": {
                        "id": "tee-123",
                        "name": "기본 티셔츠",
                        "price": 50000,
                        "sale_price": None,
                        "thumbnail_url": "https://example.test/tee.jpg",
                        "categories": {"name": "상의"},
                    },
                },
            }
        ]
        get_user_client.return_value.table.return_value = query
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.get("/cart")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("품절됨", html)
        self.assertIn("색상 블랙 · 사이즈 M", html)
        self.assertIn("무료", html)
        self.assertIn("품절된 상품을 장바구니에서 삭제한 후 주문해 주세요.", html)
        self.assertIn('href="/order/checkout" hidden', html)
        self.assertIn('aria-label="수량 줄이기" disabled', html)
        self.assertIn('aria-label="수량 늘리기" disabled', html)
        self.assertIn('id="cart-delete-modal"', html)
        self.assertIn("이 상품을 장바구니에서 삭제하시겠습니까?", html)
        self.assertIn('data-cart-delete-url="/cart/cart-123"', html)
        query.select.assert_called_once_with(
            "id,quantity,product_options(color,size,stock,additional_price,"
            "products(id,name,price,sale_price,thumbnail_url,categories(name)))"
        )
        query.eq.assert_called_once_with("profile_id", "user-123")

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_cart_quantity_patch_checks_stock_and_updates_owned_item(
        self, get_user_client, get_auth_user_client
    ):
        query = MagicMock()
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.update.return_value = query
        query.execute.return_value.data = [
            {"id": "cart-123", "product_options": {"stock": 4}}
        ]
        supabase_client = MagicMock()
        supabase_client.table.return_value = query
        get_user_client.return_value = supabase_client
        get_auth_user_client.return_value = supabase_client
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.patch("/api/cart/cart-123", json={"quantity": 3})

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"success": True, "quantity": 3})
        query.update.assert_called_once_with({"quantity": 3})
        query.eq.assert_any_call("id", "cart-123")
        query.eq.assert_any_call("profile_id", "user-123")

        query.execute.return_value.data = [
            {"id": "cart-123", "product_options": {"stock": 2}}
        ]
        over_stock = self.client.patch(
            "/api/cart/cart-123", json={"quantity": 3}
        )
        self.assertEqual(over_stock.status_code, 409)
        self.assertEqual(query.update.call_count, 1)

    @patch("routes.main.get_user_supabase_client")
    def test_database_cart_charges_shipping_below_free_shipping_threshold(
        self, get_user_client
    ):
        query = MagicMock()
        query.select.return_value = query
        query.eq.return_value = query
        query.execute.return_value.data = [
            {
                "id": "cart-123",
                "quantity": 1,
                "product_options": {
                    "color": "블랙",
                    "size": "M",
                    "stock": 3,
                    "additional_price": 0,
                    "products": {
                        "id": "tee-123",
                        "name": "기본 티셔츠",
                        "price": 49999,
                        "sale_price": None,
                        "thumbnail_url": "https://example.test/tee.jpg",
                        "categories": {"name": "상의"},
                    },
                },
            }
        ]
        get_user_client.return_value.table.return_value = query
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.get("/cart")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("3,000원", html)
        self.assertIn("52,999원", html)

    @patch("routes.main.get_user_supabase_client")
    def test_authenticated_session_cart_is_persisted_before_display(self, get_user_client):
        option_query = MagicMock()
        option_query.select.return_value = option_query
        option_query.in_.return_value = option_query
        option_query.execute.return_value.data = [
            {
                "id": "option-123",
                "product_id": "tee-123",
                "color": "블랙",
                "size": "M",
                "stock": 5,
            }
        ]

        existing_cart_query = MagicMock()
        existing_cart_query.select.return_value = existing_cart_query
        existing_cart_query.eq.return_value = existing_cart_query
        existing_cart_query.in_.return_value = existing_cart_query
        existing_cart_query.execute.return_value.data = []

        upsert_query = MagicMock()
        upsert_query.upsert.return_value = upsert_query
        upsert_query.select.return_value = upsert_query
        upsert_query.execute.return_value.data = [
            {"id": "cart-123", "option_id": "option-123", "quantity": 2}
        ]

        database_cart_query = MagicMock()
        database_cart_query.select.return_value = database_cart_query
        database_cart_query.eq.return_value = database_cart_query
        database_cart_query.execute.return_value.data = [
            {
                "id": "cart-123",
                "quantity": 2,
                "product_options": {
                    "color": "블랙",
                    "size": "M",
                    "stock": 5,
                    "additional_price": 0,
                    "products": {
                        "id": "tee-123",
                        "name": "기본 티셔츠",
                        "price": 10000,
                        "sale_price": None,
                        "thumbnail_url": "https://example.test/tee.jpg",
                        "categories": {"name": "상의"},
                    },
                },
            }
        ]
        get_user_client.return_value.table.side_effect = [
            option_query,
            existing_cart_query,
            upsert_query,
            database_cart_query,
        ]
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["cart"] = {"product:tee-123|%EB%B8%94%EB%9E%99|M": 2}

        response = self.client.get("/cart")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("기본 티셔츠", html)
        self.assertIn('href="/order/checkout"', html)
        self.assertNotIn("장바구니 상품을 불러오지 못했습니다.", html)
        upsert_query.upsert.assert_called_once_with(
            [
                {
                    "profile_id": "user-123",
                    "product_id": "tee-123",
                    "option_id": "option-123",
                    "quantity": 2,
                }
            ],
            on_conflict="profile_id,option_id",
        )
        with self.client.session_transaction() as flask_session:
            self.assertNotIn("cart", flask_session)

    @patch("routes.main.get_user_supabase_client")
    def test_cart_delete_removes_owned_item(self, get_user_client):
        query = MagicMock()
        query.select.return_value = query
        query.delete.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.side_effect = [
            SimpleNamespace(data=[{"id": "cart-123"}]),
            SimpleNamespace(data=[{"id": "cart-123"}]),
        ]
        supabase_client = MagicMock()
        supabase_client.table.return_value = query
        get_user_client.return_value = supabase_client
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.delete("/cart/cart-123")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"success": True})
        query.eq.assert_any_call("id", "cart-123")
        query.eq.assert_any_call("profile_id", "user-123")
        query.select.assert_called_once_with("id")
        query.delete.assert_called_once_with()

    @patch("routes.main.get_user_supabase_client")
    def test_cart_delete_rejects_another_users_item(self, get_user_client):
        query = MagicMock()
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.return_value.data = []
        get_user_client.return_value.table.return_value = query
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.delete("/cart/another-users-cart")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            response.get_json(),
            {"success": False, "message": "장바구니 상품을 찾을 수 없습니다."},
        )
        query.delete.assert_not_called()

    def test_cart_delete_removes_item_from_the_current_session(self):
        cart_key = "product:shirt-123"
        with self.client.session_transaction() as flask_session:
            flask_session["cart"] = {cart_key: 1}

        response = self.client.delete(f"/cart/{cart_key}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"success": True})
        with self.client.session_transaction() as flask_session:
            self.assertNotIn(cart_key, flask_session["cart"])

    @patch("routes.main.get_user_supabase_client")
    def test_logged_in_user_can_delete_an_existing_session_cart_item(
        self, get_user_client
    ):
        cart_key = "product:tee-123"
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"
            flask_session["cart"] = {cart_key: 1}

        response = self.client.delete(f"/cart/{cart_key}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"success": True})
        get_user_client.assert_not_called()
        with self.client.session_transaction() as flask_session:
            self.assertNotIn(cart_key, flask_session["cart"])

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_order_create_inserts_header_then_price_snapshot_items(
        self, get_user_client, get_auth_user_client
    ):
        supabase_client, cart_query, orders_query, order_items_query = (
            self.mock_order_create_client()
        )
        get_user_client.return_value = supabase_client
        get_auth_user_client.return_value = supabase_client

        response = self.client.post(
            "/order/create",
            data={
                "name": "홍길동",
                "address": "서울시 종로구",
                "phone": "010-1234-5678",
            },
        )

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.headers["Location"], "/order/complete/order-123")
        order_payload = orders_query.insert.call_args.args[0]
        self.assertEqual(
            set(order_payload),
            {
                "profile_id",
                "order_number",
                "shipping_address",
                "recipient_name",
                "recipient_phone",
            },
        )
        self.assertEqual(order_payload["profile_id"], "user-123")
        self.assertEqual(order_payload["shipping_address"], "서울시 종로구")
        self.assertEqual(order_payload["recipient_phone"], "010-1234-5678")
        self.assertRegex(order_payload["order_number"], r"^ORD-[A-F0-9]{32}$")
        order_items_query.insert.assert_called_once_with(
            [
                {
                    "order_id": "order-123",
                    "product_id": "product-123",
                    "option_id": "option-123",
                    "product_name": "기본 티셔츠",
                    "color": "블랙",
                    "size": "M",
                    "quantity": 2,
                    "price": 10500,
                }
            ]
        )
        supabase_client.rpc.assert_not_called()
        orders_query.update.assert_not_called()
        self.current_options_query.update.assert_not_called()
        cart_query.delete.assert_not_called()
        self.assertEqual(
            supabase_client.table.call_args_list,
            [
                call("carts"),
                call("orders"),
                call("order_items"),
                call("orders"),
                call("order_items"),
                call("carts"),
                call("product_options"),
                call("products"),
            ],
        )
        self.assertEqual(cart_query.select.call_count, 2)

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_order_create_stock_race_does_not_update_order_or_clear_cart(
        self, get_user_client, get_auth_user_client
    ):
        supabase_client, cart_query, orders_query, _ = self.mock_order_create_client(
            stock=5, quantity=2
        )
        get_user_client.return_value = supabase_client
        get_auth_user_client.return_value = supabase_client
        self.current_options_data["stock"] = 1

        response = self.client.post(
            "/order/create",
            data={
                "name": "홍길동",
                "address": "서울시 종로구",
                "phone": "010-1234-5678",
            },
        )

        self.assertEqual(response.status_code, 409)
        self.assertIn("주문 수량보다 재고가 부족합니다.", response.get_data(as_text=True))
        orders_query.update.assert_not_called()
        cart_query.delete.assert_not_called()
        supabase_client.rpc.assert_not_called()

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_order_create_rejects_price_changes_since_cart_snapshot(
        self, get_user_client, get_auth_user_client
    ):
        supabase_client, _, orders_query, order_items_query = self.mock_order_create_client()
        get_user_client.return_value = supabase_client
        get_auth_user_client.return_value = supabase_client
        self.current_products_query.execute.return_value.data[0]["sale_price"] = 9000

        response = self.client.post(
            "/order/create",
            data={
                "name": "홍길동",
                "address": "서울시 종로구",
                "phone": "010-1234-5678",
            },
        )

        self.assertEqual(response.status_code, 409)
        self.assertIn("상품 정보 또는 가격이 변경되었습니다.", response.get_data(as_text=True))
        order_items_query.update.assert_not_called()
        orders_query.update.assert_not_called()
        supabase_client.rpc.assert_not_called()

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_dummy_payment_is_blocked_outside_testing(
        self, get_user_client, get_auth_user_client
    ):
        self.app.config["TESTING"] = False
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.post(
            "/order/create",
            data={
                "name": "홍길동",
                "address": "서울시 종로구",
                "phone": "010-1234-5678",
            },
        )

        self.assertEqual(response.status_code, 403)
        get_user_client.assert_not_called()

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_order_complete_displays_status_badges_for_owned_orders(
        self, get_user_client, get_auth_user_client
    ):
        order_query = MagicMock()
        order_query.select.return_value = order_query
        order_query.eq.return_value = order_query
        order_query.limit.return_value = order_query
        order = {
            "id": "order-123",
            "order_number": "ORD-123",
            "recipient_name": "홍길동",
            "shipping_address": "서울시 종로구",
            "total_amount": 24000,
            "shipping_fee": 3000,
            "status": "paid",
        }
        order_query.execute.return_value.data = [order]
        item_query = MagicMock()
        item_query.select.return_value = item_query
        item_query.eq.return_value = item_query
        item_query.execute.return_value.data = [
            {
                "id": "order-item-123",
                "quantity": 2,
                "price": 10500,
                "product_options": {
                    "color": "화이트",
                    "size": "M",
                    "products": {"name": "베이직 크롭 티셔츠"},
                },
            }
        ]
        supabase_client = MagicMock()
        supabase_client.table.side_effect = {
            "orders": order_query,
            "order_items": item_query,
        }.__getitem__
        get_user_client.return_value = supabase_client
        get_auth_user_client.return_value = supabase_client
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.get("/order/complete/order-123")

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn("주문이 완료되었어요.", html)
        self.assertIn("ORD-123", html)
        self.assertIn("서울시 종로구", html)
        self.assertIn("베이직 크롭 티셔츠", html)
        self.assertIn("화이트 / M", html)
        self.assertIn("24,000원", html)
        self.assertIn("마이페이지로", html)
        self.assertIn("쇼핑 계속하기", html)
        order_query.eq.assert_any_call("profile_id", "user-123")
        self.assertIn('class="badge text-bg-primary">결제완료</span>', html)
        payment_notice = (
            "상품 준비가 시작되면 마이페이지에서 배송 상태를 확인하실 수 있습니다"
        )
        self.assertIn(payment_notice, html)
        item_query.eq.assert_called_once_with("order_id", "order-123")

        statuses = [
            ("pending", "결제대기", "secondary"),
            ("paid", "결제완료", "primary"),
            ("preparing", "상품준비중", "primary"),
            ("shipped", "배송중", "info"),
            ("delivered", "배송완료", "success"),
            ("refund_requested", "환불신청됨", "warning"),
            ("refunded", "환불완료", "warning"),
            ("cancelled", "주문취소", "secondary"),
        ]
        for status, label, color in statuses:
            order_query.execute.return_value.data = [{**order, "status": status}]
            status_response = self.client.get("/order/complete/order-123")
            self.assertEqual(status_response.status_code, 200)
            status_html = status_response.get_data(as_text=True)
            self.assertIn(
                f'class="badge text-bg-{color}">{label}</span>', status_html
            )
            if status == "paid":
                self.assertIn(payment_notice, status_html)
            else:
                self.assertNotIn(payment_notice, status_html)

        order_query.execute.return_value.data = [
            {**order, "status": "pending", "total_amount": 0, "shipping_fee": 0}
        ]
        pending_response = self.client.get("/order/complete/order-123")
        pending_html = pending_response.get_data(as_text=True)
        self.assertEqual(pending_response.status_code, 200)
        self.assertIn("주문이 접수되었어요.", pending_html)
        self.assertIn("결제는 완료되지 않았으며", pending_html)
        self.assertIn("예상 주문 금액", pending_html)
        self.assertIn("24,000원", pending_html)

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_order_complete_hides_another_users_order(
        self, get_user_client, get_auth_user_client
    ):
        query = MagicMock()
        query.select.return_value = query
        query.eq.return_value = query
        query.limit.return_value = query
        query.execute.return_value.data = []
        supabase_client = MagicMock()
        supabase_client.table.return_value = query
        get_user_client.return_value = supabase_client
        get_auth_user_client.return_value = supabase_client
        with self.client.session_transaction() as flask_session:
            flask_session["user_id"] = "user-123"

        response = self.client.get("/order/complete/someone-elses-order")

        self.assertEqual(response.status_code, 404)
        supabase_client.table.assert_called_once_with("orders")

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_order_create_rejects_quantity_above_current_stock(
        self, get_user_client, get_auth_user_client
    ):
        supabase_client, _, _, _ = self.mock_order_create_client(stock=1, quantity=2)
        get_user_client.return_value = supabase_client
        get_auth_user_client.return_value = supabase_client

        response = self.client.post(
            "/order/create",
            data={"name": "홍길동", "address": "서울시 종로구"},
        )

        self.assertEqual(response.status_code, 409)
        self.assertNotIn(call("orders"), supabase_client.table.call_args_list)

    @patch("routes.auth.get_user_supabase_client")
    @patch("routes.main.get_user_supabase_client")
    def test_order_create_rejects_invalid_shipping_phone_before_insert(
        self, get_user_client, get_auth_user_client
    ):
        supabase_client, _, orders_query, order_items_query = (
            self.mock_order_create_client()
        )
        get_user_client.return_value = supabase_client
        get_auth_user_client.return_value = supabase_client

        response = self.client.post(
            "/order/create",
            data={
                "name": "홍길동",
                "address": "서울시 종로구",
                "phone": "01012345678",
            },
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("연락처 형식을 확인해 주세요.", response.get_data(as_text=True))
        orders_query.insert.assert_not_called()
        order_items_query.insert.assert_not_called()


if __name__ == "__main__":
    unittest.main()
