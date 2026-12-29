const menuToggle = document.querySelector(".menu-toggle");
const mainNav = document.querySelector(".main-nav");

if (menuToggle && mainNav) {
  menuToggle.addEventListener("click", () => {
    const isOpen = menuToggle.getAttribute("aria-expanded") === "true";
    menuToggle.setAttribute("aria-expanded", String(!isOpen));
    mainNav.classList.toggle("is-open", !isOpen);
  });
}

document.querySelectorAll(".wish-button").forEach((button) => {
  button.addEventListener("click", () => {
    const saved = button.classList.toggle("is-saved");
    button.textContent = saved ? "♥" : "♡";
    button.setAttribute("aria-pressed", String(saved));
  });
});

const newsletterForm = document.querySelector(".newsletter-form");
const newsletterStatus = document.querySelector(".newsletter-status");

if (newsletterForm && newsletterStatus) {
  newsletterForm.addEventListener("submit", (event) => {
    event.preventDefault();
    newsletterStatus.textContent = "데모 화면에서는 구독 신청이 저장되지 않습니다.";
  });
}

const checkoutForm = document.querySelector(".checkout-form");
const phoneInput = checkoutForm?.querySelector("#phone");

if (checkoutForm && phoneInput) {
  checkoutForm.addEventListener("submit", (event) => {
    const phone = phoneInput.value.trim();
    const phonePattern = /^010-\d{4}-\d{4}$/;
    if (phone && !phonePattern.test(phone)) {
      event.preventDefault();
      alert("휴대폰 번호 형식을 확인해주세요 (010-0000-0000)");
      phoneInput.focus();
    }
  });
}

document.querySelectorAll("[data-cart-api-method]").forEach((form) => {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const buttons = form.querySelectorAll("button");
    const errorMessage = document.querySelector("#cart-action-error");
    buttons.forEach((button) => {
      button.disabled = true;
    });
    if (errorMessage) {
      errorMessage.hidden = true;
      errorMessage.textContent = "";
    }

    try {
      const requestOptions = {
        method: form.dataset.cartApiMethod,
        headers: { Accept: "application/json" },
      };
      if (requestOptions.method === "PATCH") {
        requestOptions.headers["Content-Type"] = "application/json";
        requestOptions.body = JSON.stringify({
          quantity: Number(form.querySelector('[name="quantity"]').value),
        });
      }
      const response = await fetch(form.dataset.cartApiUrl, requestOptions);
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.message || "장바구니를 변경하지 못했습니다.");
      }
      window.location.reload();
    } catch (error) {
      if (errorMessage) {
        errorMessage.textContent =
          error.message || "요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.";
        errorMessage.hidden = false;
      }
      buttons.forEach((button) => {
        button.disabled = false;
      });
    }
  });
});

const deleteModalElement = document.querySelector("#cart-delete-modal");
const deleteModal = deleteModalElement
  ? bootstrap.Modal.getOrCreateInstance(deleteModalElement)
  : null;
const deleteConfirmButton = document.querySelector("#cart-delete-confirm");
const deleteErrorMessage = document.querySelector("#cart-delete-error");
let pendingCartDelete = null;

document.querySelectorAll("[data-cart-delete-trigger]").forEach((button) => {
  button.addEventListener("click", () => {
    pendingCartDelete = {
      button,
      item: button.closest(".cart-item"),
      url: button.dataset.cartDeleteUrl,
    };
    if (deleteErrorMessage) {
      deleteErrorMessage.hidden = true;
      deleteErrorMessage.textContent = "";
    }
    deleteModal?.show();
  });
});

if (deleteConfirmButton && deleteModal) {
  deleteConfirmButton.addEventListener("click", async () => {
    if (!pendingCartDelete) {
      return;
    }
    deleteConfirmButton.disabled = true;
    try {
      const response = await fetch(pendingCartDelete.url, {
        method: "DELETE",
        headers: { Accept: "application/json" },
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.message || "상품을 삭제하지 못했습니다.");
      }

      pendingCartDelete.item.remove();
      updateCartAfterDelete();
      pendingCartDelete = null;
      deleteModal.hide();
    } catch (error) {
      if (deleteErrorMessage) {
        deleteErrorMessage.textContent =
          error.message || "상품을 삭제하지 못했습니다. 잠시 후 다시 시도해 주세요.";
        deleteErrorMessage.hidden = false;
      }
    } finally {
      deleteConfirmButton.disabled = false;
    }
  });
}

function updateCartAfterDelete() {
  const items = [...document.querySelectorAll(".cart-item")];
  const subtotal = items.reduce(
    (sum, item) => sum + Number(item.dataset.subtotal),
    0,
  );
  const shipping = subtotal >= 50000 ? 0 : 3000;
  const formatWon = (amount) => `${amount.toLocaleString("ko-KR")}원`;
  const outOfStock = items.some((item) => item.querySelector(".stock-badge"));

  document.querySelector("#cart-subtotal").textContent = formatWon(subtotal);
  document.querySelector("#cart-shipping").textContent =
    shipping === 0 ? "무료" : formatWon(shipping);
  document.querySelector("#cart-total").textContent =
    formatWon(subtotal + shipping);
  document.querySelector("#cart-shipping-note").textContent =
    subtotal >= 50000
      ? "무료 배송 혜택이 적용되었어요."
      : `${(50000 - subtotal).toLocaleString("ko-KR")}원 더 담으면 무료 배송`;
  document.querySelector("#cart-checkout-disabled").hidden = !outOfStock;
  document.querySelector("#cart-checkout-link").hidden = outOfStock;
  document.querySelector("#cart-stock-notice").hidden = !outOfStock;

  const remainingQuantity = items.reduce(
    (sum, item) => sum + Number(item.dataset.quantity),
    0,
  );
  const cartCount = document.querySelector(".cart-count");
  if (cartCount) {
    cartCount.textContent = String(remainingQuantity);
    document
      .querySelector(".cart-link")
      ?.setAttribute("aria-label", `장바구니, ${remainingQuantity}개 상품`);
  }

  if (items.length === 0) {
    document.querySelector("#cart-layout").hidden = true;
    document.querySelector("#cart-empty-state").hidden = false;
  }
}
