import os
from urllib.parse import quote, unquote

from flask import Blueprint, abort, current_app, jsonify, redirect, render_template, request, session, url_for
from supabase import create_client

main_bp = Blueprint("main", __name__)
PRODUCT_CART_PREFIX = "product:"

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
                    "color": " / ".join(value for value in (color, size) if value)
                    or product.get("color", ""),
                    "thumbnail_url": product.get("thumbnail_url")
                    or f'https://picsum.photos/seed/{product.get("image", "fashion")}/360/460',
                    "quantity": quantity,
                }
            )
    return items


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
        items = cart_items()
    except Exception:
        current_app.logger.exception("Supabase 장바구니 상품 조회에 실패했습니다.")
        return render_template(
            "cart.html",
            items=[],
            subtotal=0,
            error="장바구니 상품을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.",
        ), 503
    subtotal = sum(item["price"] * item["quantity"] for item in items)
    return render_template("cart.html", items=items, subtotal=subtotal)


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


@main_bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    items = _cart_items_or_503()
    if not items:
        return redirect(url_for("main.view_cart"))
    subtotal = sum(item["price"] * item["quantity"] for item in items)
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        address = request.form.get("address", "").strip()
        if not name or not address:
            return render_template(
                "checkout.html",
                items=items,
                subtotal=subtotal,
                error="이름과 배송지를 모두 입력해 주세요.",
            ), 400
        session.pop("cart", None)
        return render_template("order_complete.html", name=name)
    return render_template("checkout.html", items=items, subtotal=subtotal)
