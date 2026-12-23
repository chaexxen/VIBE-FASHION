import os

from flask import Blueprint, abort, current_app, redirect, render_template, request, session, url_for
from supabase import create_client

main_bp = Blueprint("main", __name__)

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

def cart_items():
    """세션에 저장된 상품 ID를 상품 정보와 연결합니다."""
    cart = session.get("cart", {})
    items = []
    for product in PRODUCTS:
        quantity = cart.get(str(product["id"]), 0)
        if quantity:
            items.append({**product, "quantity": quantity})
    return items


def cart_count():
    return sum(item["quantity"] for item in cart_items())


@main_bp.app_context_processor
def inject_cart_count():
    return {"cart_count": cart_count()}


@main_bp.get("/")
def home():
    category = request.args.get("category", "전체")
    search = request.args.get("q", "").strip()
    try:
        supabase_url = os.environ.get("SUPABASE_URL")
        supabase_key = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
        if not supabase_url or not supabase_key:
            raise ValueError("SUPABASE_URL 및 SUPABASE_PUBLISHABLE_KEY가 필요합니다.")
        response = (
            create_client(supabase_url, supabase_key)
            .table("products")
            .select("name,price,thumbnail_url,categories(name)")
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
            "name": item["name"],
            "price": f'{item["price"]:,}원',
            "thumbnail_url": item["thumbnail_url"],
            "category": (item.get("categories") or {}).get("name", ""),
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
    return redirect(request.referrer or url_for("main.home"))


@main_bp.get("/cart")
def view_cart():
    items = cart_items()
    subtotal = sum(item["price"] * item["quantity"] for item in items)
    return render_template("cart.html", items=items, subtotal=subtotal)


@main_bp.post("/cart/update")
def update_cart():
    product_id = request.form.get("product_id", "")
    if not any(str(item["id"]) == product_id for item in PRODUCTS):
        abort(404)
    cart = session.get("cart", {})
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
    items = cart_items()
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
