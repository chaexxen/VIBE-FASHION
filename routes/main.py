import os

from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for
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
    stored_product_ids = [
        cart_key[len(PRODUCT_CART_PREFIX):]
        for cart_key in cart
        if cart_key.startswith(PRODUCT_CART_PREFIX)
    ]
    products_by_id = {}
    if stored_product_ids:
        response = (
            _public_supabase_client()
            .table("products")
            .select("id,name,price,thumbnail_url,categories(name)")
            .in_("id", stored_product_ids)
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
                "price": int(product["price"]),
                "thumbnail_url": product.get("thumbnail_url"),
                "category": _category_name(product),
                "color": "",
            }
            for product in rows
        }

    items = []
    for cart_key, quantity in cart.items():
        if cart_key in legacy_products:
            product = legacy_products[cart_key]
        elif cart_key.startswith(PRODUCT_CART_PREFIX):
            product = products_by_id.get(cart_key[len(PRODUCT_CART_PREFIX):])
        else:
            product = None
        if quantity and product:
            items.append(
                {
                    **product,
                    "id": cart_key,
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
            .select("id,name,price,thumbnail_url,categories(name)")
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
            "price": f'{item["price"]:,}원',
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

    cart = session.get("cart", {})
    key = f"{PRODUCT_CART_PREFIX}{product_id}"
    cart[key] = min(cart.get(key, 0) + 1, 99)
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
