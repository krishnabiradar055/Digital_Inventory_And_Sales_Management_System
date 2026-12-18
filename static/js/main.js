/**
 * main.js - Client-side interactivity for StockFlow
 * 1. Mobile sidebar toggle
 * 2. Bootstrap form validation
 * 3. POS Cart, Discount/GST live calculation, and Checkout API call
 * 4. Supplier & Customer Purchase History modal loaders
 */

document.addEventListener("DOMContentLoaded", function () {
    // 1. Mobile Sidebar Toggle
    const sidebar = document.getElementById("appSidebar");
    const openBtn = document.getElementById("openSidebarBtn");
    const closeBtn = document.getElementById("closeSidebarBtn");

    if (openBtn && sidebar) {
        openBtn.addEventListener("click", () => sidebar.classList.add("show"));
    }
    if (closeBtn && sidebar) {
        closeBtn.addEventListener("click", () => sidebar.classList.remove("show"));
    }

    // 2. Bootstrap 5 Form Validation
    const forms = document.querySelectorAll(".needs-validation");
    forms.forEach((form) => {
        form.addEventListener("submit", function (event) {
            if (!form.checkValidity()) {
                event.preventDefault();
                event.stopPropagation();
            }
            form.classList.add("was-validated");
        });
    });

    // 3. POS (Sales Management) Logic
    initPosModule();

    // 4. Customer & Supplier History Modals
    initHistoryModals();
});

function initPosModule() {
    const productGrid = document.getElementById("posProductGrid");
    if (!productGrid) return;

    const currency = window.POS_CURRENCY || "₹";
    let cart = [];

    const searchInput = document.getElementById("posSearchInput");
    const catButtons = document.querySelectorAll(".pos-cat-btn");
    const cartContainer = document.getElementById("posCartItems");
    const emptyCartMsg = document.getElementById("emptyCartMsg");
    const discountInput = document.getElementById("posDiscountInput");
    const gstInput = document.getElementById("posGstInput");
    const subtotalEl = document.getElementById("posSubtotal");
    const discountAmtEl = document.getElementById("posDiscountAmt");
    const gstAmtEl = document.getElementById("posGstAmt");
    const grandTotalEl = document.getElementById("posGrandTotal");
    const clearCartBtn = document.getElementById("clearCartBtn");
    const placeOrderBtn = document.getElementById("placeOrderBtn");
    const alertBox = document.getElementById("posAlertBox");

    let activeCategory = "all";

    function filterProducts() {
        const term = (searchInput.value || "").trim().toLowerCase();
        document.querySelectorAll(".pos-product-item").forEach((card) => {
            const name = card.dataset.name || "";
            const sku = card.dataset.sku || "";
            const cat = card.dataset.category || "";
            const matchesSearch = name.includes(term) || sku.includes(term);
            const matchesCat = activeCategory === "all" || cat === activeCategory;
            card.style.display = matchesSearch && matchesCat ? "" : "none";
        });
    }

    if (searchInput) {
        searchInput.addEventListener("input", filterProducts);
    }

    catButtons.forEach((btn) => {
        btn.addEventListener("click", () => {
            catButtons.forEach((b) => {
                b.classList.remove("btn-primary", "active");
                b.classList.add("btn-outline-secondary");
            });
            btn.classList.remove("btn-outline-secondary");
            btn.classList.add("btn-primary", "active");
            activeCategory = btn.dataset.category;
            filterProducts();
        });
    });

    function showPosAlert(message, type) {
        alertBox.className = `alert alert-${type} py-2 small`;
        alertBox.textContent = message;
        alertBox.classList.remove("d-none");
    }

    function hidePosAlert() {
        alertBox.classList.add("d-none");
    }

    function updateTotals() {
        const subtotal = cart.reduce((sum, item) => sum + item.price * item.quantity, 0);
        const discPct = Math.max(0, Math.min(100, parseFloat(discountInput.value) || 0));
        const gstPct = Math.max(0, Math.min(50, parseFloat(gstInput.value) || 0));

        const discAmt = subtotal * (discPct / 100);
        const taxable = subtotal - discAmt;
        const gstAmt = taxable * (gstPct / 100);
        const grandTotal = taxable + gstAmt;

        subtotalEl.textContent = `${currency}${subtotal.toFixed(2)}`;
        discountAmtEl.textContent = `-${currency}${discAmt.toFixed(2)}`;
        gstAmtEl.textContent = `${currency}${gstAmt.toFixed(2)}`;
        grandTotalEl.textContent = `${currency}${grandTotal.toFixed(2)}`;
    }

    function renderCart() {
        cartContainer.innerHTML = "";
        if (cart.length === 0) {
            cartContainer.appendChild(emptyCartMsg);
            emptyCartMsg.style.display = "block";
            updateTotals();
            return;
        }

        cart.forEach((item, index) => {
            const row = document.createElement("div");
            row.className = "pos-cart-item";
            row.innerHTML = `
                <div class="d-flex justify-content-between align-items-start mb-1">
                    <div class="fw-semibold small text-truncate pe-2" style="max-width: 190px;">${item.name}</div>
                    <button type="button" class="btn btn-link text-danger p-0 remove-item-btn" data-index="${index}" title="Remove">
                        <i class="bi bi-trash"></i>
                    </button>
                </div>
                <div class="d-flex justify-content-between align-items-center">
                    <div class="input-group input-group-sm" style="width: 105px;">
                        <button class="btn btn-outline-secondary qty-dec-btn" type="button" data-index="${index}">-</button>
                        <input type="text" class="form-control text-center bg-white" value="${item.quantity}" readonly>
                        <button class="btn btn-outline-secondary qty-inc-btn" type="button" data-index="${index}">+</button>
                    </div>
                    <span class="fw-bold small text-primary">${currency}${(item.price * item.quantity).toFixed(2)}</span>
                </div>
            `;
            cartContainer.appendChild(row);
        });

        cartContainer.querySelectorAll(".qty-dec-btn").forEach((btn) => {
            btn.addEventListener("click", () => {
                const idx = parseInt(btn.dataset.index, 10);
                if (cart[idx].quantity > 1) {
                    cart[idx].quantity -= 1;
                } else {
                    cart.splice(idx, 1);
                }
                renderCart();
            });
        });

        cartContainer.querySelectorAll(".qty-inc-btn").forEach((btn) => {
            btn.addEventListener("click", () => {
                const idx = parseInt(btn.dataset.index, 10);
                if (cart[idx].quantity < cart[idx].maxStock) {
                    cart[idx].quantity += 1;
                    hidePosAlert();
                } else {
                    showPosAlert(`Only ${cart[idx].maxStock} unit(s) available for ${cart[idx].name}.`, "warning");
                }
                renderCart();
            });
        });

        cartContainer.querySelectorAll(".remove-item-btn").forEach((btn) => {
            btn.addEventListener("click", () => {
                const idx = parseInt(btn.dataset.index, 10);
                cart.splice(idx, 1);
                renderCart();
            });
        });

        updateTotals();
    }

    document.querySelectorAll(".pos-add-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
            hidePosAlert();
            const id = parseInt(btn.dataset.id, 10);
            const name = btn.dataset.name;
            const price = parseFloat(btn.dataset.price);
            const maxStock = parseInt(btn.dataset.stock, 10);

            if (maxStock <= 0) {
                showPosAlert(`${name} is out of stock.`, "danger");
                return;
            }

            const existing = cart.find((i) => i.product_id === id);
            if (existing) {
                if (existing.quantity < maxStock) {
                    existing.quantity += 1;
                } else {
                    showPosAlert(`Cannot exceed available stock (${maxStock}) for ${name}.`, "warning");
                    return;
                }
            } else {
                cart.push({ product_id: id, name, price, quantity: 1, maxStock });
            }
            renderCart();
        });
    });

    discountInput.addEventListener("input", updateTotals);
    gstInput.addEventListener("input", updateTotals);

    clearCartBtn.addEventListener("click", () => {
        cart = [];
        hidePosAlert();
        renderCart();
    });

    placeOrderBtn.addEventListener("click", async () => {
        if (cart.length === 0) {
            showPosAlert("Please add at least one product to the cart.", "danger");
            return;
        }

        const payRadio = document.querySelector('input[name="payMethod"]:checked');
        const payload = {
            customer_id: parseInt(document.getElementById("posCustomerSelect").value, 10),
            discount_percent: parseFloat(discountInput.value) || 0,
            gst_percent: parseFloat(gstInput.value) || 0,
            payment_method: payRadio ? payRadio.value : "Cash",
            items: cart.map((i) => ({ product_id: i.product_id, quantity: i.quantity })),
        };

        placeOrderBtn.disabled = true;
        placeOrderBtn.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Processing...';

        try {
            const resp = await fetch("/api/sales/checkout", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify(payload),
            });
            const result = await resp.json();
            if (result.success) {
                window.location.href = result.invoice_url;
            } else {
                showPosAlert(result.message || "Checkout failed.", "danger");
                placeOrderBtn.disabled = false;
                placeOrderBtn.innerHTML = '<i class="bi bi-receipt-cutoff me-1"></i> Place Order & Generate Bill';
            }
        } catch (err) {
            showPosAlert("Network error while processing order.", "danger");
            placeOrderBtn.disabled = false;
            placeOrderBtn.innerHTML = '<i class="bi bi-receipt-cutoff me-1"></i> Place Order & Generate Bill';
        }
    });
}

function initHistoryModals() {
    document.querySelectorAll(".view-customer-history").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const id = btn.dataset.id;
            const name = btn.dataset.name;
            document.getElementById("customerHistoryTitle").textContent = `Purchase History - ${name}`;
            const tbody = document.getElementById("customerHistoryBody");
            tbody.innerHTML = '<tr><td colspan="5" class="text-center py-3">Loading...</td></tr>';
            const modal = new bootstrap.Modal(document.getElementById("customerHistoryModal"));
            modal.show();

            const resp = await fetch(`/api/customers/${id}/history`);
            const rows = await resp.json();
            if (!rows.length) {
                tbody.innerHTML = '<tr><td colspan="5" class="text-center text-muted py-3">No purchases found.</td></tr>';
                return;
            }
            tbody.innerHTML = rows.map((r) => `
                <tr>
                    <td class="fw-semibold">${r.invoice_number}</td>
                    <td class="small text-muted">${r.created_at}</td>
                    <td><span class="badge bg-light text-dark border">${r.payment_method}</span></td>
                    <td class="text-end fw-semibold">${Number(r.grand_total).toFixed(2)}</td>
                    <td class="text-end"><a href="/invoices/${r.id}" class="btn btn-xs btn-outline-primary">View</a></td>
                </tr>
            `).join("");
        });
    });

    document.querySelectorAll(".view-supplier-history").forEach((btn) => {
        btn.addEventListener("click", async () => {
            const id = btn.dataset.id;
            const name = btn.dataset.name;
            document.getElementById("supplierHistoryTitle").textContent = `Stock-In History - ${name}`;
            const tbody = document.getElementById("supplierHistoryBody");
            tbody.innerHTML = '<tr><td colspan="5" class="text-center py-3">Loading...</td></tr>';
            const modal = new bootstrap.Modal(document.getElementById("supplierHistoryModal"));
            modal.show();

            const resp = await fetch(`/api/suppliers/${id}/history`);
            const rows = await resp.json();
            if (!rows.length) {
                tbody.innerHTML = '<tr><td colspan="5" class="text-center text-muted py-3">No stock-in records found.</td></tr>';
                return;
            }
            tbody.innerHTML = rows.map((r) => `
                <tr>
                    <td class="small text-muted">${r.created_at}</td>
                    <td class="small">${r.sku}</td>
                    <td class="small fw-semibold">${r.product_name}</td>
                    <td class="text-center fw-bold text-success">+${r.quantity}</td>
                    <td class="small">${r.reference_note || '-'}</td>
                </tr>
            `).join("");
        });
    });
}
