import os
import re
import uuid
from urllib.parse import quote, unquote

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, session, url_for
from supabase import create_client

from routes.auth import get_user_supabase_client, login_required

main_bp = Blueprint("main", __name__)
PRODUCT_CART_PREFIX = "product:"
ORDER_COMPLETE_STATUS_DISPLAY = {
    "pending": ("결제대기", "secondary"),
    "paid": ("결제완료", "primary"),
    "preparing": ("상품준비중", "primary"),
    "shipped": ("배송중", "info"),
    "delivered": ("배송완료", "success"),
    "refund_requested": ("환불신청됨", "warning"),
    "refunded": ("환불완료", "warning"),
    "cancelled": ("주문취소", "secondary"),
}

# 데모 상품 정보입니다. 실제 서비스에서는 데이터베이스에서 불러올 수 있습니다.
PRODUCTS = [
    {
        "id": 1,
        "name": "클래식 옥스퍼드 셔츠",
        "category": "셔츠",
        "price": 89000,
        "color": "화이트 / 블루 스트라이프",
        "image": "vibe-shirt",
        "tag": "BEST",
    },
    {
        "id": 2,
        "name": "코튼 케이블 니트",
        "category": "니트웨어",
        "price": 149000,
        "color": "크림",
        "image": "vibe-knit",
        "tag": "NEW",
    },
    {
        "id": 3,
        "name": "필드 유틸리티 재킷",
        "category": "아우터",
        "price": 229000,
        "color": "올리브",
        "image": "vibe-jacket",
        "tag": "",
    },
    {
        "id": 4,
        "name": "캠퍼스 코튼 캡",
        "category": "액세서리",
        "price": 49000,
        "color": "네이비",
        "image": "vibe-cap",
        "tag": "",
    },
]

def _public_supabase_client():
    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_PUBLISHABLE_KEY")
    if not supabase_url or not supabase_key:
        raise ValueError("SUPABASE_URL 및 SUPABASE_PUBLISHABLE_KEY가 필요합니다.")
    return create_client(supabase_url, supabase_key)


def _category_name(product):
    categories = product.get("categories") or {}
    if isinstance(categories, list):
        categories = categories[0] if categories else {}
    return categories.get("name", "") if isinstance(categories, dict) else ""


def cart_items():
    """세션 장바구니의 상품 ID를 최신 상품 정보와 연결합니다."""
    cart = session.get("cart", {})
    legacy_products = {str(product["id"]): product for product in PRODUCTS}
    stored_product_ids = set()
    options_by_cart_key = {}
    for cart_key in cart:
        if not cart_key.startswith(PRODUCT_CART_PREFIX):
            continue
        product_key, separator, variant_key = cart_key[len(PRODUCT_CART_PREFIX):].partition("|")
        stored_product_ids.add(product_key)
        if separator:
            color_key, variant_separator, size_key = variant_key.partition("|")
            if variant_separator:
                options_by_cart_key[cart_key] = (unquote(color_key), unquote(size_key))
    products_by_id = {}
    option_prices = {}
    if stored_product_ids:
        response = (
            _public_supabase_client()
            .table("products")
            .select("id,name,price,sale_price,thumbnail_url,categories(name)")
            .in_("id", list(stored_product_ids))
            .eq("is_active", True)
            .execute()
        )
        rows = response.data
        if not isinstance(rows, list) or not all(
            isinstance(product, dict) and product.get("id") is not None
            for product in rows
        ):
            raise ValueError("Supabase 장바구니 상품 응답이 예상한 형식이 아닙니다.")
        products_by_id = {
            str(product["id"]): {
                "id": product["id"],
                "name": product["name"],
                "price": int(
                    product["sale_price"]
                    if product.get("sale_price") is not None
                    else product["price"]
                ),
                "thumbnail_url": product.get("thumbnail_url"),
                "category": _category_name(product),
                "color": "",
            }
            for product in rows
        }
        variant_product_ids = {
            cart_key[len(PRODUCT_CART_PREFIX):].partition("|")[0]
            for cart_key in options_by_cart_key
        }
        if variant_product_ids:
            option_response = (
                _public_supabase_client()
                .table("product_options")
                .select("product_id,color,size,additional_price")
                .in_("product_id", list(variant_product_ids))
                .execute()
            )
            option_rows = option_response.data
            if not isinstance(option_rows, list) or not all(
                isinstance(option, dict)
                and option.get("product_id") is not None
                and isinstance(option.get("color"), str)
                and isinstance(option.get("size"), str)
                and (
                    option.get("additional_price") is None
                    or (
                        isinstance(option.get("additional_price"), int)
                        and not isinstance(option.get("additional_price"), bool)
                    )
                )
                for option in option_rows
            ):
                raise ValueError("Supabase 장바구니 옵션 응답이 예상한 형식이 아닙니다.")
            option_prices = {
                (str(option["product_id"]), option["color"], option["size"]):
                    option.get("additional_price") or 0
                for option in option_rows
            }

    items = []
    for cart_key, quantity in cart.items():
        if cart_key in legacy_products:
            product = legacy_products[cart_key]
        elif cart_key.startswith(PRODUCT_CART_PREFIX):
            product_key = cart_key[len(PRODUCT_CART_PREFIX):].partition("|")[0]
            product = products_by_id.get(product_key)
        else:
            product = None
        if quantity and product:
            color, size = options_by_cart_key.get(cart_key, ("", ""))
            if color and size and cart_key.startswith(PRODUCT_CART_PREFIX):
                product_key = cart_key[len(PRODUCT_CART_PREFIX):].partition("|")[0]
                product = {
                    **product,
                    "price": product["price"]
                    + option_prices.get((product_key, color, size), 0),
                }
            items.append(
                {
                    **product,
                    "id": cart_key,
                    "color": color or product.get("color", ""),
                    "size": size,
                    "variant": " / ".join(value for value in (color, size) if value)
                    or product.get("color", ""),
                    "thumbnail_url": product.get("thumbnail_url")
                    or f'https://picsum.photos/seed/{product.get("image", "fashion")}/360/460',
                    "quantity": quantity,
                    "stock": None,
                    "out_of_stock": False,
                    "subtotal": product["price"] * quantity,
                }
            )
    return items


def database_cart_items(client, profile_id):
    """Load a user's cart with its current option and product details."""
    response = (
        client.table("carts")
        .select(
            "id,quantity,product_options(color,size,stock,additional_price,"
            "products(id,name,price,sale_price,thumbnail_url,categories(name)))"
        )
        .eq("profile_id", profile_id)
        .execute()
    )
    rows = response.data
    if not isinstance(rows, list):
        raise ValueError("Supabase 장바구니 응답이 예상한 목록 형식이 아닙니다.")

    items = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or row.get("id") is None
            or not isinstance(row.get("quantity"), int)
            or isinstance(row.get("quantity"), bool)
            or row["quantity"] < 1
        ):
            raise ValueError("Supabase 장바구니 항목이 예상한 형식이 아닙니다.")
        option = row.get("product_options")
        if isinstance(option, list):
            option = option[0] if len(option) == 1 else None
        if not isinstance(option, dict):
            raise ValueError("Supabase 장바구니 상품 옵션을 찾을 수 없습니다.")
        product = option.get("products")
        if isinstance(product, list):
            product = product[0] if len(product) == 1 else None
        if not isinstance(product, dict):
            raise ValueError("Supabase 장바구니 상품을 찾을 수 없습니다.")

        stock = option.get("stock")
        price = product.get("sale_price")
        if price is None:
            price = product.get("price")
        additional_price = option.get("additional_price") or 0
        if (
            not isinstance(stock, int)
            or isinstance(stock, bool)
            or stock < 0
            or not isinstance(price, int)
            or isinstance(price, bool)
            or not isinstance(additional_price, int)
            or isinstance(additional_price, bool)
        ):
            raise ValueError("Supabase 장바구니 재고 또는 가격이 예상한 형식이 아닙니다.")

        unit_price = price + additional_price
        quantity = row["quantity"]
        items.append(
            {
                "id": str(row["id"]),
                "name": product.get("name", ""),
                "category": _category_name(product),
                "price": unit_price,
                "thumbnail_url": product.get("thumbnail_url")
                or "https://picsum.photos/seed/fashion/360/460",
                "color": option.get("color", ""),
                "size": option.get("size", ""),
                "variant": " / ".join(
                    value for value in (option.get("color", ""), option.get("size", "")) if value
                ),
                "quantity": quantity,
                "stock": stock,
                "out_of_stock": stock == 0,
                "subtotal": unit_price * quantity,
            }
        )
    return items


def _persist_session_cart(client, profile_id):
    session_cart = session.get("cart", {})
    if not session_cart:
        return
    if not isinstance(session_cart, dict):
        raise ValueError("세션 장바구니 형식이 올바르지 않습니다.")

    quantities_by_variant = {}
    for cart_key, quantity in session_cart.items():
        if not isinstance(cart_key, str) or not cart_key.startswith(PRODUCT_CART_PREFIX):
            raise ValueError("주문할 수 없는 세션 장바구니 항목이 있습니다.")
        variant_parts = cart_key[len(PRODUCT_CART_PREFIX):].split("|")
        if (
            len(variant_parts) != 3
            or not all(variant_parts)
            or not isinstance(quantity, int)
            or isinstance(quantity, bool)
            or not 1 <= quantity <= 99
        ):
            raise ValueError("세션 장바구니의 상품 옵션 또는 수량이 올바르지 않습니다.")
        product_id, encoded_color, encoded_size = variant_parts
        variant = (product_id, unquote(encoded_color), unquote(encoded_size))
        quantities_by_variant[variant] = quantities_by_variant.get(variant, 0) + quantity

    product_ids = list(dict.fromkeys(key[0] for key in quantities_by_variant))
    option_response = (
        client.table("product_options")
        .select("id,product_id,color,size,stock")
        .in_("product_id", product_ids)
        .execute()
    )
    option_rows = option_response.data
    if not isinstance(option_rows, list) or not all(
        isinstance(option, dict)
        and option.get("id") is not None
        and option.get("product_id") is not None
        and isinstance(option.get("color"), str)
        and isinstance(option.get("size"), str)
        and isinstance(option.get("stock"), int)
        and not isinstance(option.get("stock"), bool)
        and option["stock"] >= 0
        for option in option_rows
    ):
        raise ValueError("세션 장바구니의 상품 옵션 응답이 올바르지 않습니다.")

    options_by_variant = {}
    for option in option_rows:
        variant = (
            str(option["product_id"]),
            option["color"],
            option["size"],
        )
        if variant in options_by_variant:
            raise ValueError("상품 옵션이 중복되어 장바구니를 확인할 수 없습니다.")
        options_by_variant[variant] = option

    resolved_lines = []
    for variant, quantity in quantities_by_variant.items():
        option = options_by_variant.get(variant)
        if option is None:
            raise ValueError("세션 장바구니의 상품 옵션을 찾을 수 없습니다.")
        resolved_lines.append((option, quantity))

    option_ids = [option["id"] for option, _ in resolved_lines]
    cart_response = (
        client.table("carts")
        .select("id,option_id,quantity")
        .eq("profile_id", profile_id)
        .in_("option_id", option_ids)
        .execute()
    )
    cart_rows = cart_response.data
    if not isinstance(cart_rows, list) or not all(
        isinstance(row, dict)
        and row.get("id") is not None
        and row.get("option_id") is not None
        and isinstance(row.get("quantity"), int)
        and not isinstance(row.get("quantity"), bool)
        and row["quantity"] >= 0
        for row in cart_rows
    ):
        raise ValueError("기존 장바구니 수량 응답이 올바르지 않습니다.")

    existing_by_option = {}
    for row in cart_rows:
        option_id = str(row["option_id"])
        if option_id in existing_by_option:
            raise ValueError("동일한 상품 옵션이 장바구니에 중복되어 있습니다.")
        existing_by_option[option_id] = row["quantity"]

    upsert_rows = []
    expected_quantities = {}
    for option, quantity in resolved_lines:
        option_id = str(option["id"])
        total_quantity = existing_by_option.get(option_id, 0) + quantity
        if total_quantity > option["stock"] or total_quantity > 99:
            raise ValueError("장바구니 수량이 현재 재고를 초과합니다.")
        upsert_rows.append(
            {
                "profile_id": profile_id,
                "product_id": option["product_id"],
                "option_id": option["id"],
                "quantity": total_quantity,
            }
        )
        expected_quantities[option_id] = total_quantity

    upsert_response = (
        client.table("carts")
        .upsert(upsert_rows, on_conflict="profile_id,option_id")
        .select("id,option_id,quantity")
        .execute()
    )
    upserted_rows = upsert_response.data
    if not isinstance(upserted_rows, list) or len(upserted_rows) != len(upsert_rows):
        raise ValueError("세션 장바구니를 데이터베이스에 저장하지 못했습니다.")
    for row in upserted_rows:
        if (
            not isinstance(row, dict)
            or row.get("id") is None
            or str(row.get("option_id")) not in expected_quantities
            or row.get("quantity")
            != expected_quantities[str(row.get("option_id"))]
        ):
            raise ValueError("세션 장바구니 저장 결과가 예상한 형식이 아닙니다.")

    session.pop("cart", None)


def _request_cart_items():
    if session.get("user_id"):
        client = get_user_supabase_client()
        _persist_session_cart(client, session["user_id"])
        return database_cart_items(client, session["user_id"]), True
    return cart_items(), False


def cart_count():
    return sum(session.get("cart", {}).values())


def _cart_items_or_503():
    try:
        return cart_items()
    except Exception:
        current_app.logger.exception("Supabase 장바구니 상품 조회에 실패했습니다.")
        abort(503, description="장바구니 상품을 불러오지 못했습니다.")


@main_bp.app_context_processor
def inject_cart_count():
    return {"cart_count": cart_count()}


@main_bp.get("/")
def home():
    category = request.args.get("category", "전체")
    search = request.args.get("q", "").strip()
    try:
        response = (
            _public_supabase_client()
            .table("products")
            .select("id,name,price,sale_price,thumbnail_url,categories(name)")
            .eq("is_active", True)
            .eq("is_featured", True)
            .limit(4)
            .execute()
        )
        rows = response.data
        if not isinstance(rows, list) or not all(isinstance(item, dict) for item in rows):
            raise ValueError("Supabase 상품 응답이 예상한 목록 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("Supabase 상품 조회에 실패했습니다.")
        rows = []

    products = [
        {
            "id": item["id"],
            "name": item["name"],
            "price": item["price"],
            "sale_price": item.get("sale_price"),
            "thumbnail_url": item["thumbnail_url"],
            "category": _category_name(item),
        }
        for item in rows
    ]
    categories = ["전체"] + list(
        dict.fromkeys(item["category"] for item in products if item["category"])
    )
    if category != "전체":
        products = [item for item in products if item["category"] == category]
    if search:
        products = [
            item
            for item in products
            if search.lower() in item["name"].lower()
            or search.lower() in item["category"].lower()
        ]
    return render_template(
        "index.html",
        products=products,
        categories=categories,
        selected_category=category,
        search=search,
    )


@main_bp.get("/products/<string:product_id>")
def product_detail(product_id):
    try:
        response = (
            _public_supabase_client()
            .table("products")
            .select("id,name,price,sale_price,thumbnail_url,categories(name)")
            .eq("id", product_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        products = response.data
        if not isinstance(products, list) or not all(
            isinstance(product, dict) and product.get("id") is not None
            for product in products
        ):
            raise ValueError("Supabase 상품 응답이 예상한 목록 형식이 아닙니다.")
        product = products[0] if products else None
        if product is None:
            colors = []
        else:
            option_response = (
                _public_supabase_client()
                .table("product_options")
                .select("color")
                .eq("product_id", product_id)
                .execute()
            )
            option_rows = option_response.data
            if not isinstance(option_rows, list) or not all(
                isinstance(option, dict) for option in option_rows
            ):
                raise ValueError("Supabase 상품 색상 응답이 예상한 목록 형식이 아닙니다.")
            colors = list(
                dict.fromkeys(
                    option["color"]
                    for option in option_rows
                    if isinstance(option.get("color"), str) and option["color"]
                )
            )
    except Exception as error:
        current_app.logger.exception("Supabase 상품 상세 조회에 실패했습니다.")
        abort(503, description="상품 정보를 불러오지 못했습니다.")

    if product is None:
        abort(404)

    return render_template(
        "product_detail.html",
        product=product,
        colors=colors,
        category=_category_name(product),
    )


@main_bp.get("/api/products/<string:product_id>/sizes")
def product_sizes(product_id):
    color = request.args.get("color", "").strip()
    if not color:
        abort(400, description="색상을 선택해 주세요.")
    try:
        response = (
            _public_supabase_client()
            .table("product_options")
            .select("size,stock,additional_price")
            .eq("product_id", product_id)
            .eq("color", color)
            .order("size")
            .execute()
        )
        rows = response.data
        if not isinstance(rows, list) or not all(
            isinstance(option, dict)
            and isinstance(option.get("size"), str)
            and isinstance(option.get("stock"), int)
            and not isinstance(option.get("stock"), bool)
            and (
                option.get("additional_price") is None
                or (
                    isinstance(option.get("additional_price"), int)
                    and not isinstance(option.get("additional_price"), bool)
                )
            )
            for option in rows
        ):
            raise ValueError("Supabase 상품 사이즈 응답이 예상한 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("Supabase 상품 사이즈 조회에 실패했습니다.")
        abort(503, description="상품 사이즈를 불러오지 못했습니다.")
    return jsonify(
        [
            {
                "size": option["size"],
                "stock": max(0, option["stock"]),
                "additional_price": option.get("additional_price") or 0,
            }
            for option in rows
        ]
    )


@main_bp.post("/cart/add")
@login_required
def add_option_to_cart():
    payload = request.get_json(silent=True)
    if payload is None:
        payload = request.form
    if not hasattr(payload, "get"):
        return jsonify(success=False, message="요청 정보를 확인해 주세요."), 400

    option_id = payload.get("option_id")
    if isinstance(option_id, str):
        option_id = option_id.strip()
    if (
        isinstance(option_id, bool)
        or not isinstance(option_id, (str, int))
        or not option_id
    ):
        return jsonify(success=False, message="상품 옵션을 확인해 주세요."), 400

    raw_quantity = payload.get("quantity")
    if isinstance(raw_quantity, bool):
        quantity = 0
    else:
        try:
            quantity = int(raw_quantity)
        except (TypeError, ValueError):
            quantity = 0
        if isinstance(raw_quantity, float) and raw_quantity != quantity:
            quantity = 0
    if quantity < 1:
        return jsonify(success=False, message="수량은 1개 이상 선택해 주세요."), 400

    client = get_user_supabase_client()
    try:
        option_response = (
            client.table("product_options")
            .select("product_id,stock")
            .eq("id", option_id)
            .limit(1)
            .execute()
        )
        options = option_response.data
        if not isinstance(options, list) or not all(
            isinstance(option, dict)
            and option.get("product_id") is not None
            and isinstance(option.get("stock"), int)
            and not isinstance(option.get("stock"), bool)
            and option["stock"] >= 0
            for option in options
        ):
            raise ValueError("Supabase 상품 옵션 응답이 예상한 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("사용자 장바구니 옵션 조회에 실패했습니다.")
        return jsonify(success=False, message="상품 재고를 확인하지 못했습니다."), 503

    if not options:
        return jsonify(success=False, message="상품 옵션을 찾을 수 없습니다."), 404

    option = options[0]
    stock = option["stock"]
    if quantity > stock:
        return (
            jsonify(success=False, message=f"재고가 부족합니다(현재 {stock}개)"),
            400,
        )

    try:
        cart_response = (
            client.table("carts")
            .select("quantity")
            .eq("profile_id", session["user_id"])
            .eq("option_id", option_id)
            .limit(1)
            .execute()
        )
        cart_rows = cart_response.data
        if not isinstance(cart_rows, list) or len(cart_rows) > 1 or not all(
            isinstance(item, dict)
            and isinstance(item.get("quantity"), int)
            and not isinstance(item.get("quantity"), bool)
            and item["quantity"] >= 0
            for item in cart_rows
        ):
            raise ValueError("Supabase 장바구니 응답이 예상한 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("사용자 장바구니 수량 조회에 실패했습니다.")
        return jsonify(success=False, message="장바구니를 확인하지 못했습니다."), 503

    existing_quantity = cart_rows[0]["quantity"] if cart_rows else 0
    total_quantity = existing_quantity + quantity
    if total_quantity > stock:
        return (
            jsonify(success=False, message=f"재고가 부족합니다(현재 {stock}개)"),
            400,
        )

    try:
        client.table("carts").upsert(
            {
                "profile_id": session["user_id"],
                "product_id": option["product_id"],
                "option_id": option_id,
                "quantity": total_quantity,
            },
            on_conflict="profile_id,option_id",
        ).execute()
    except Exception:
        current_app.logger.exception("사용자 장바구니 저장에 실패했습니다.")
        return jsonify(success=False, message="장바구니에 담지 못했습니다."), 503

    return jsonify(success=True, message="장바구니에 담겼습니다")


@main_bp.post("/cart/add/<int:product_id>")
def add_to_cart(product_id):
    if not any(item["id"] == product_id for item in PRODUCTS):
        abort(404)
    cart = session.get("cart", {})
    key = str(product_id)
    cart[key] = min(cart.get(key, 0) + 1, 99)
    session["cart"] = cart
    return redirect(url_for("main.view_cart"))


@main_bp.post("/cart/add/product/<string:product_id>")
def add_product_to_cart(product_id):
    try:
        response = (
            _public_supabase_client()
            .table("products")
            .select("id")
            .eq("id", product_id)
            .eq("is_active", True)
            .limit(1)
            .execute()
        )
        rows = response.data
        if not isinstance(rows, list) or not all(
            isinstance(product, dict) and str(product.get("id")) == product_id
            for product in rows
        ):
            raise ValueError("Supabase 상품 응답이 예상한 목록 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("Supabase 장바구니 상품 확인에 실패했습니다.")
        abort(503, description="상품을 장바구니에 담지 못했습니다.")
    if not rows:
        abort(404)

    color = request.form.get("color", "").strip()
    size = request.form.get("size", "").strip()
    try:
        quantity = int(request.form.get("quantity", "1"))
    except ValueError:
        abort(400, description="수량을 확인해 주세요.")
    if quantity < 1 or quantity > 10:
        abort(400, description="수량은 1개 이상 10개 이하로 선택해 주세요.")

    if color or size:
        if not color or not size:
            abort(400, description="색상과 사이즈를 모두 선택해 주세요.")
        try:
            option_response = (
                _public_supabase_client()
                .table("product_options")
                .select("stock")
                .eq("product_id", product_id)
                .eq("color", color)
                .eq("size", size)
                .limit(1)
                .execute()
            )
            options = option_response.data
            if not isinstance(options, list) or not all(
                isinstance(option, dict)
                and isinstance(option.get("stock"), int)
                and not isinstance(option.get("stock"), bool)
                for option in options
            ):
                raise ValueError("Supabase 상품 옵션 응답이 예상한 형식이 아닙니다.")
        except Exception:
            current_app.logger.exception("Supabase 장바구니 옵션 확인에 실패했습니다.")
            abort(503, description="상품 재고를 확인하지 못했습니다.")
        if not options or options[0]["stock"] < quantity:
            abort(400, description="선택한 상품의 재고가 부족합니다.")
        stock = options[0]["stock"]
        key = (
            f"{PRODUCT_CART_PREFIX}{product_id}|"
            f"{quote(color, safe='')}|{quote(size, safe='')}"
        )
    else:
        stock = None
        key = f"{PRODUCT_CART_PREFIX}{product_id}"

    cart = session.get("cart", {})
    if stock is not None and cart.get(key, 0) + quantity > stock:
        abort(400, description="장바구니 수량이 선택한 상품의 재고를 초과합니다.")
    cart[key] = min(cart.get(key, 0) + quantity, 99)
    session["cart"] = cart
    return redirect(url_for("main.view_cart"))


@main_bp.get("/cart")
def view_cart():
    try:
        items, database_cart = _request_cart_items()
    except Exception:
        current_app.logger.exception("Supabase 장바구니 상품 조회에 실패했습니다.")
        return render_template(
            "cart.html",
            items=[],
            subtotal=0,
            shipping_fee=3000,
            total=3000,
            has_out_of_stock=False,
            database_cart=False,
            error="장바구니 상품을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.",
        ), 503
    subtotal = sum(item["price"] * item["quantity"] for item in items)
    shipping_fee = 0 if subtotal >= 50000 else 3000
    return render_template(
        "cart.html",
        items=items,
        subtotal=subtotal,
        shipping_fee=shipping_fee,
        total=subtotal + shipping_fee,
        has_out_of_stock=any(item["out_of_stock"] for item in items),
        database_cart=database_cart,
    )


@main_bp.patch("/api/cart/<string:cart_item_id>")
@login_required
def update_cart_api(cart_item_id):
    payload = request.get_json(silent=True)
    raw_quantity = payload.get("quantity") if isinstance(payload, dict) else None
    try:
        quantity = int(raw_quantity)
    except (TypeError, ValueError):
        quantity = 0
    if (
        isinstance(raw_quantity, bool)
        or quantity < 1
        or quantity > 99
        or (isinstance(raw_quantity, float) and raw_quantity != quantity)
    ):
        return jsonify(success=False, message="수량은 1개 이상 99개 이하로 선택해 주세요."), 400

    client = get_user_supabase_client()
    try:
        response = (
            client.table("carts")
            .select("id,product_options(stock)")
            .eq("id", cart_item_id)
            .eq("profile_id", session["user_id"])
            .limit(1)
            .execute()
        )
        rows = response.data
        if not isinstance(rows, list) or len(rows) > 1:
            raise ValueError("Supabase 장바구니 항목 응답이 예상한 형식이 아닙니다.")
        if not rows:
            return jsonify(success=False, message="장바구니 상품을 찾을 수 없습니다."), 404
        option = rows[0].get("product_options")
        if isinstance(option, list):
            option = option[0] if len(option) == 1 else None
        stock = option.get("stock") if isinstance(option, dict) else None
        if not isinstance(stock, int) or isinstance(stock, bool) or stock < 0:
            raise ValueError("Supabase 상품 재고 응답이 예상한 형식이 아닙니다.")
        if quantity > stock:
            return jsonify(success=False, message=f"재고는 최대 {stock}개까지 선택할 수 있습니다."), 409
        (
            client.table("carts")
            .update({"quantity": quantity})
            .eq("id", cart_item_id)
            .eq("profile_id", session["user_id"])
            .execute()
        )
    except Exception:
        current_app.logger.exception("사용자 장바구니 수량 변경에 실패했습니다.")
        return jsonify(success=False, message="수량을 변경하지 못했습니다. 잠시 후 다시 시도해 주세요."), 503
    return jsonify(success=True, quantity=quantity)


@main_bp.delete("/cart/<string:cart_id>")
def delete_cart_api(cart_id):
    cart = session.get("cart", {})
    if cart_id in cart:
        cart.pop(cart_id)
        session["cart"] = cart
        return jsonify(success=True)

    if not session.get("user_id"):
        return jsonify(success=False, message="장바구니 상품을 찾을 수 없습니다."), 404

    try:
        client = get_user_supabase_client()
        owned_item = (
            client.table("carts")
            .select("id")
            .eq("id", cart_id)
            .eq("profile_id", session["user_id"])
            .limit(1)
            .execute()
        )
        owned_rows = owned_item.data
        if not isinstance(owned_rows, list) or len(owned_rows) > 1:
            raise ValueError("Supabase 장바구니 소유권 응답이 예상한 형식이 아닙니다.")
        if not owned_rows:
            return jsonify(success=False, message="장바구니 상품을 찾을 수 없습니다."), 404

        deleted = (
            client.table("carts")
            .delete()
            .eq("id", cart_id)
            .eq("profile_id", session["user_id"])
            .execute()
        )
        deleted_rows = deleted.data
        if not isinstance(deleted_rows, list):
            raise ValueError("Supabase 장바구니 삭제 응답이 예상한 형식이 아닙니다.")
        if not deleted_rows:
            return jsonify(success=False, message="장바구니 상품을 찾을 수 없습니다."), 404
    except Exception:
        current_app.logger.exception("사용자 장바구니 상품 삭제에 실패했습니다.")
        return jsonify(success=False, message="상품을 삭제하지 못했습니다. 잠시 후 다시 시도해 주세요."), 503
    return jsonify(success=True)


@main_bp.post("/cart/update")
def update_cart():
    product_id = request.form.get("product_id", "")
    cart = session.get("cart", {})
    if product_id not in cart and not any(
        str(item["id"]) == product_id for item in PRODUCTS
    ):
        abort(404)
    action = request.form.get("action")
    if action == "remove":
        cart.pop(product_id, None)
    else:
        try:
            quantity = int(request.form.get("quantity", "1"))
        except ValueError:
            abort(400)
        if quantity < 1:
            cart.pop(product_id, None)
        else:
            cart[product_id] = min(quantity, 99)
    session["cart"] = cart
    return redirect(url_for("main.view_cart"))


@main_bp.get("/order/checkout")
@main_bp.get("/checkout")
def checkout():
    try:
        items, _ = _request_cart_items()
    except Exception:
        current_app.logger.exception("Supabase 장바구니 상품 조회에 실패했습니다.")
        abort(503, description="장바구니 상품을 불러오지 못했습니다.")
    if not items:
        return redirect(url_for("main.view_cart"))
    if any(item["out_of_stock"] for item in items):
        return redirect(url_for("main.view_cart"))
    subtotal = sum(item["price"] * item["quantity"] for item in items)
    shipping_fee = 0 if subtotal >= 50000 else 3000
    return render_template(
        "checkout.html",
        items=items,
        subtotal=subtotal,
        shipping_fee=shipping_fee,
        total=subtotal + shipping_fee,
        form_data={},
    )


@main_bp.post("/order/create")
@login_required
def create_order():
    if not current_app.testing:
        return (
            render_template(
                "order_error.html",
                error_message="더미 결제는 테스트 환경에서만 사용할 수 있습니다.",
                order_number=None,
                partial_changes=False,
            ),
            403,
        )

    client = get_user_supabase_client()
    profile_id = session["user_id"]
    try:
        _persist_session_cart(client, profile_id)
        response = (
            client.table("carts")
            .select(
                "id,product_id,option_id,quantity,"
                "product_options(id,product_id,color,size,stock,additional_price,"
                "products(id,name,price,sale_price,is_active))"
            )
            .eq("profile_id", profile_id)
            .execute()
        )
        cart_rows = response.data
        if not isinstance(cart_rows, list):
            raise ValueError("Supabase 주문 장바구니 응답이 예상한 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("주문 전 장바구니 조회에 실패했습니다.")
        abort(503, description="장바구니 상품을 확인하지 못했습니다.")

    if not cart_rows:
        return redirect(url_for("main.view_cart"))

    recipient_name = request.form.get("name", "").strip()
    shipping_address = request.form.get("address", "").strip()
    recipient_phone = request.form.get("phone", "").strip()

    order_lines = []
    display_items = []
    for row in cart_rows:
        option = row.get("product_options") if isinstance(row, dict) else None
        if isinstance(option, list):
            option = option[0] if len(option) == 1 else None
        product = option.get("products") if isinstance(option, dict) else None
        if isinstance(product, list):
            product = product[0] if len(product) == 1 else None
        if (
            not isinstance(row, dict)
            or row.get("id") is None
            or not isinstance(option, dict)
            or not isinstance(product, dict)
        ):
            current_app.logger.error("주문 장바구니 항목에 상품 옵션 또는 상품 정보가 없습니다.")
            abort(503, description="장바구니 상품 정보를 확인하지 못했습니다.")

        quantity = row.get("quantity")
        stock = option.get("stock")
        option_id = row.get("option_id")
        product_id = row.get("product_id")
        base_price = product.get("sale_price")
        if base_price is None:
            base_price = product.get("price")
        additional_price = option.get("additional_price") or 0
        if (
            not isinstance(quantity, int)
            or isinstance(quantity, bool)
            or not 1 <= quantity <= 99
            or not isinstance(stock, int)
            or isinstance(stock, bool)
            or stock < quantity
            or not option.get("id")
            or str(option.get("id")) != str(option_id)
            or str(option.get("product_id")) != str(product_id)
            or str(product.get("id")) != str(product_id)
            or product.get("is_active") is not True
            or not isinstance(base_price, int)
            or isinstance(base_price, bool)
            or not isinstance(additional_price, int)
            or isinstance(additional_price, bool)
        ):
            abort(409, description="상품 재고 또는 수량이 변경되었습니다. 장바구니를 확인해 주세요.")

        unit_price = base_price + additional_price
        order_lines.append(
            {
                "cart_id": row["id"],
                "product_id": product_id,
                "option_id": option_id,
                "product_name": product.get("name", ""),
                "color": option.get("color", ""),
                "size": option.get("size", ""),
                "quantity": quantity,
                "price": unit_price,
            }
        )
        display_items.append(
            {
                "name": product.get("name", ""),
                "price": unit_price,
                "quantity": quantity,
            }
        )

    subtotal = sum(item["price"] * item["quantity"] for item in display_items)
    shipping_fee = 0 if subtotal >= 50000 else 3000
    if (
        not recipient_name
        or len(recipient_name) > 100
        or not shipping_address
        or len(shipping_address) > 500
        or (recipient_phone and not re.fullmatch(r"010-\d{4}-\d{4}", recipient_phone))
    ):
        return (
            render_template(
                "checkout.html",
                items=display_items,
                subtotal=subtotal,
                shipping_fee=shipping_fee,
                total=subtotal + shipping_fee,
                form_data={
                    "name": recipient_name,
                    "address": shipping_address,
                    "phone": recipient_phone,
                },
                error="받는 분, 배송 주소 또는 연락처 형식을 확인해 주세요.",
            ),
            400,
        )

    order_number = f"ORD-{uuid.uuid4().hex.upper()}"
    order_data = {
        "profile_id": profile_id,
        "order_number": order_number,
        "shipping_address": shipping_address,
        "recipient_name": recipient_name,
        "recipient_phone": recipient_phone,
    }
    try:
        response = client.table("orders").insert(order_data).execute()
        order_rows = response.data
        if (
            not isinstance(order_rows, list)
            or len(order_rows) != 1
            or not isinstance(order_rows[0], dict)
            or order_rows[0].get("id") is None
        ):
            raise ValueError("Supabase 주문 생성 응답이 예상한 형식이 아닙니다.")
        order_id = order_rows[0]["id"]
    except Exception:
        current_app.logger.exception("주문 정보 저장에 실패했습니다.")
        abort(503, description="주문을 생성하지 못했습니다.")

    try:
        response = client.table("order_items").insert(
            [
                {
                    "order_id": order_id,
                    "product_id": line["product_id"],
                    "option_id": line["option_id"],
                    "product_name": line["product_name"],
                    "color": line["color"],
                    "size": line["size"],
                    "quantity": line["quantity"],
                    "price": line["price"],
                }
                for line in order_lines
            ]
        ).execute()
        inserted_items = response.data
        if not isinstance(inserted_items, list) or len(inserted_items) != len(order_lines):
            raise ValueError("Supabase 주문 상품 저장 응답이 예상한 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("주문 상품 저장에 실패했습니다.")
        return (
            render_template(
                "order_error.html",
                error_message="주문 상품을 저장하지 못했습니다.",
                order_number=order_number,
                partial_changes=True,
            ),
            503,
        )

    try:
        order_response = (
            client.table("orders")
            .select("id,profile_id,status")
            .eq("id", order_id)
            .eq("profile_id", profile_id)
            .eq("status", "pending")
            .limit(1)
            .execute()
        )
        order_rows = order_response.data
        if (
            not isinstance(order_rows, list)
            or len(order_rows) != 1
            or str(order_rows[0].get("profile_id")) != str(profile_id)
            or order_rows[0].get("status") != "pending"
        ):
            return (
                render_template(
                    "order_error.html",
                    error_message="주문 소유권 또는 대기 상태를 확인하지 못했습니다.",
                    order_number=order_number,
                    partial_changes=True,
                ),
                409,
            )

        item_response = (
            client.table("order_items")
            .select(
                "id,order_id,product_id,option_id,product_name,color,size,quantity,price"
            )
            .eq("order_id", order_id)
            .execute()
        )
        verified_order_items = item_response.data
        if (
            not isinstance(verified_order_items, list)
            or len(verified_order_items) != len(order_lines)
        ):
            raise ValueError("Supabase 주문 상세 응답이 예상한 형식이 아닙니다.")

        cart_ids = [str(line["cart_id"]) for line in order_lines]
        current_cart_response = (
            client.table("carts")
            .select("id,product_id,option_id,quantity")
            .eq("profile_id", profile_id)
            .in_("id", cart_ids)
            .execute()
        )
        current_cart_rows = current_cart_response.data
        if not isinstance(current_cart_rows, list) or len(current_cart_rows) != len(order_lines):
            return (
                render_template(
                    "order_error.html",
                    error_message="장바구니 항목이 변경되었습니다. 주문을 다시 확인해 주세요.",
                    order_number=order_number,
                    partial_changes=True,
                ),
                409,
            )
        original_lines_by_cart_id = {
            str(line["cart_id"]): line for line in order_lines
        }
        for current_cart in current_cart_rows:
            if not isinstance(current_cart, dict):
                raise ValueError("Supabase 장바구니 재검증 응답이 예상한 형식이 아닙니다.")
            original_line = original_lines_by_cart_id.get(str(current_cart.get("id")))
            if (
                original_line is None
                or str(current_cart.get("product_id")) != str(original_line["product_id"])
                or str(current_cart.get("option_id")) != str(original_line["option_id"])
                or not isinstance(current_cart.get("quantity"), int)
                or isinstance(current_cart.get("quantity"), bool)
                or current_cart.get("quantity") != original_line["quantity"]
            ):
                return (
                    render_template(
                        "order_error.html",
                        error_message="장바구니 상품 또는 수량이 변경되었습니다. 주문을 다시 확인해 주세요.",
                        order_number=order_number,
                        partial_changes=True,
                    ),
                    409,
                )

        option_ids = list(dict.fromkeys(str(line["option_id"]) for line in order_lines))
        product_ids = list(dict.fromkeys(str(line["product_id"]) for line in order_lines))
        option_response = (
            client.table("product_options")
            .select("id,product_id,color,size,stock,additional_price")
            .in_("id", option_ids)
            .execute()
        )
        current_options = option_response.data
        product_response = (
            client.table("products")
            .select("id,name,price,sale_price,is_active")
            .in_("id", product_ids)
            .execute()
        )
        current_products = product_response.data
        if (
            not isinstance(current_options, list)
            or len(current_options) != len(option_ids)
            or not isinstance(current_products, list)
            or len(current_products) != len(product_ids)
        ):
            raise ValueError("현재 상품 또는 옵션 응답이 예상한 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("주문 소유권 및 상품 재검증에 실패했습니다.")
        return (
            render_template(
                "order_error.html",
                error_message="주문 내용을 다시 확인하지 못했습니다. 장바구니를 확인해 주세요.",
                order_number=order_number,
                partial_changes=True,
            ),
            503,
        )

    order_lines_by_key = {
        (str(line["product_id"]), str(line["option_id"])): line
        for line in order_lines
    }
    order_items_by_key = {}
    for item in verified_order_items:
        if not isinstance(item, dict):
            return (
                render_template(
                    "order_error.html",
                    error_message="주문 상세 정보가 올바르지 않습니다.",
                    order_number=order_number,
                    partial_changes=True,
                ),
                503,
            )
        key = (str(item.get("product_id")), str(item.get("option_id")))
        if (
            key not in order_lines_by_key
            or key in order_items_by_key
            or str(item.get("order_id")) != str(order_id)
            or not item.get("id")
            or item.get("quantity") != order_lines_by_key[key]["quantity"]
        ):
            return (
                render_template(
                    "order_error.html",
                    error_message="주문 상품 또는 수량이 변경되었습니다.",
                    order_number=order_number,
                    partial_changes=True,
                ),
                409,
            )
        order_items_by_key[key] = item

    options_by_id = {
        str(option.get("id")): option
        for option in current_options
        if isinstance(option, dict)
    }
    products_by_id = {
        str(product.get("id")): product
        for product in current_products
        if isinstance(product, dict)
    }
    inventory_by_option = {}
    subtotal = 0
    for key, line in order_lines_by_key.items():
        item = order_items_by_key.get(key)
        option = options_by_id.get(key[1])
        product = products_by_id.get(key[0])
        if item is None or option is None or product is None:
            return (
                render_template(
                    "order_error.html",
                    error_message="현재 상품 또는 옵션을 확인할 수 없습니다.",
                    order_number=order_number,
                    partial_changes=True,
                ),
                409,
            )
        quantity = line["quantity"]
        stock = option.get("stock")
        additional_price = option.get("additional_price") or 0
        base_price = product.get("sale_price")
        if base_price is None:
            base_price = product.get("price")
        if (
            str(option.get("product_id")) != key[0]
            or product.get("is_active") is not True
            or not isinstance(stock, int)
            or isinstance(stock, bool)
            or not isinstance(base_price, int)
            or isinstance(base_price, bool)
            or not isinstance(additional_price, int)
            or isinstance(additional_price, bool)
        ):
            return (
                render_template(
                    "order_error.html",
                    error_message="상품 재고 또는 판매 상태가 변경되었습니다. 장바구니를 확인해 주세요.",
                    order_number=order_number,
                    partial_changes=True,
                ),
                409,
            )

        unit_price = base_price + additional_price
        if (
            item.get("price") != unit_price
            or item.get("product_name") != product.get("name")
            or item.get("color") != option.get("color")
            or item.get("size") != option.get("size")
        ):
            return (
                render_template(
                    "order_error.html",
                    error_message="상품 정보 또는 가격이 변경되었습니다. 장바구니를 확인해 주세요.",
                    order_number=order_number,
                    partial_changes=True,
                ),
                409,
            )
        inventory_line = inventory_by_option.setdefault(
            str(line["option_id"]),
            {
                "option_id": line["option_id"],
                "quantity": 0,
                "stock": stock,
            },
        )
        inventory_line["quantity"] += quantity
        subtotal += item["price"] * quantity

    if any(line["stock"] < line["quantity"] for line in inventory_by_option.values()):
        return (
            render_template(
                "order_error.html",
                error_message="주문 수량보다 재고가 부족합니다. 장바구니를 확인해 주세요.",
                order_number=order_number,
                partial_changes=True,
            ),
            409,
        )

    shipping_fee = 0 if subtotal >= 50000 else 3000
    total_amount = subtotal + shipping_fee

    return redirect(url_for("main.order_complete", order_id=order_id))


@main_bp.get("/order/complete/<string:order_id>")
@login_required
def order_complete(order_id):
    try:
        client = get_user_supabase_client()
        response = (
            client.table("orders")
            .select(
                "id,order_number,recipient_name,shipping_address,"
                "total_amount,shipping_fee,status"
            )
            .eq("id", order_id)
            .eq("profile_id", session["user_id"])
            .limit(1)
            .execute()
        )
        rows = response.data
        if not isinstance(rows, list) or len(rows) > 1:
            raise ValueError("Supabase 완료 주문 응답이 예상한 형식이 아닙니다.")
    except Exception:
        current_app.logger.exception("주문 완료 정보를 불러오지 못했습니다.")
        abort(503, description="주문 정보를 확인하지 못했습니다.")
    if not rows:
        abort(404)

    order = rows[0]
    total_amount = order.get("total_amount")
    shipping_fee = order.get("shipping_fee")
    status = order.get("status")
    if (
        not isinstance(order.get("order_number"), str)
        or not isinstance(order.get("shipping_address"), str)
        or not isinstance(status, str)
        or status not in ORDER_COMPLETE_STATUS_DISPLAY
        or not isinstance(total_amount, (int, float))
        or isinstance(total_amount, bool)
        or total_amount < 0
        or int(total_amount) != total_amount
        or not isinstance(shipping_fee, (int, float))
        or isinstance(shipping_fee, bool)
        or shipping_fee < 0
        or int(shipping_fee) != shipping_fee
    ):
        current_app.logger.error(
            "완료 주문의 상태, 배송지 또는 금액 데이터가 올바르지 않습니다."
        )
        abort(503, description="주문 상세 정보를 확인하지 못했습니다.")

    status_label, badge_color = ORDER_COMPLETE_STATUS_DISPLAY[status]

    try:
        item_response = (
            client.table("order_items")
            .select(
                "id,quantity,price,"
                "product_options(color,size,products(name))"
            )
            .eq("order_id", order_id)
            .execute()
        )
        item_rows = item_response.data
        if not isinstance(item_rows, list) or not item_rows:
            raise ValueError("Supabase 주문 상품 응답이 예상한 목록 형식이 아닙니다.")

        items = []
        for item in item_rows:
            if (
                not isinstance(item, dict)
                or not isinstance(item.get("quantity"), int)
                or isinstance(item.get("quantity"), bool)
                or item["quantity"] < 1
                or not isinstance(item.get("price"), (int, float))
                or isinstance(item.get("price"), bool)
                or item["price"] < 0
                or int(item["price"]) != item["price"]
            ):
                raise ValueError("Supabase 주문 상품 항목이 예상한 형식이 아닙니다.")

            option = item.get("product_options")
            if isinstance(option, list):
                option = option[0] if len(option) == 1 else None
            if not isinstance(option, dict):
                option = {}
            product = option.get("products")
            if isinstance(product, list):
                product = product[0] if len(product) == 1 else None
            product_name = (
                product.get("name")
                if isinstance(product, dict) and isinstance(product.get("name"), str)
                else "상품 정보 없음"
            )
            color = option.get("color") if isinstance(option.get("color"), str) else ""
            size = option.get("size") if isinstance(option.get("size"), str) else ""
            unit_price = int(item["price"])
            items.append(
                {
                    "name": product_name,
                    "variant": " / ".join(value for value in (color, size) if value),
                    "quantity": item["quantity"],
                    "unit_price": unit_price,
                    "subtotal": unit_price * item["quantity"],
                }
            )
    except Exception:
        current_app.logger.exception("주문 완료 상품 목록을 불러오지 못했습니다.")
        abort(503, description="주문 상품을 확인하지 못했습니다.")

    if status == "pending" and total_amount == 0 and shipping_fee == 0:
        subtotal = sum(item["subtotal"] for item in items)
        shipping_fee = 0 if subtotal >= 50000 else 3000
        total_amount = subtotal + shipping_fee

    return render_template(
        "order_complete.html",
        name=order.get("recipient_name", ""),
        order_number=order["order_number"],
        shipping_address=order["shipping_address"],
        status=status,
        status_label=status_label,
        badge_color=badge_color,
        items=items,
        shipping_fee=int(shipping_fee),
        total_amount=int(total_amount),
    )
