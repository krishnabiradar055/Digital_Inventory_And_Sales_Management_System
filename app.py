"""
app.py - Main Flask Application for Digital Inventory & Sales Management System
------------------------------------------------------------------------------
This file contains:
- Flask configuration and session management
- Authentication routes (Login, Register, Logout)
- Dashboard route with live KPIs and Chart.js data
- Product Management (CRUD + Search + Filter + Image Upload)
- Inventory / Stock Management (Stock-In, Stock-Out, Low Stock Alerts, History)
- Sales Management / POS (Interactive Cart, Discount, GST, Atomic Stock Update)
- Billing & Invoice (Invoice List + Printable Invoice Detail)
- Supplier Management (CRUD + Purchase/Stock-In History)
- Customer Management (CRUD + Purchase History)
- Reports & Analytics (Daily/Weekly/Monthly, Best Sellers, Stock, CSV Export)
- Settings (Shop Details, GST %, Low Stock Threshold, Password Update)
"""

import csv
import io
import os
import uuid
from datetime import datetime
from functools import wraps

from flask import (
    Flask,
    Response,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from database import get_db_connection, init_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-inventory-secret-key-2026")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "images", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif", "webp", "svg"}
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024  # 4 MB max upload

# Initialize database & sample data on startup
init_db()


# ---------------------------------------------------------------------------
# Helpers & Decorators
# ---------------------------------------------------------------------------
def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_product_image(file_storage):
    """Save uploaded product image safely and return its static URL."""
    if not file_storage or not file_storage.filename:
        return None
    if not allowed_file(file_storage.filename):
        return None
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    unique_name = f"{uuid.uuid4().hex[:12]}_{secure_filename(file_storage.filename)}"
    if not unique_name.lower().endswith(f".{ext}"):
        unique_name = f"{unique_name}.{ext}"
    save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
    file_storage.save(save_path)
    return f"/static/images/uploads/{unique_name}"


def login_required(f):
    """Protect routes so only authenticated users can access them."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


@app.context_processor
def inject_globals():
    """Inject shop settings and low-stock count into every template."""
    conn = get_db_connection()
    settings = conn.execute("SELECT * FROM Settings WHERE id = 1").fetchone()
    low_stock_count = conn.execute(
        "SELECT COUNT(*) FROM Products WHERE quantity <= low_stock_threshold"
    ).fetchone()[0]
    conn.close()
    return {
        "shop_settings": settings,
        "global_low_stock_count": low_stock_count,
    }


def generate_invoice_number(conn):
    """Generate sequential invoice number like INV-2026-0008."""
    year = datetime.now().year
    row = conn.execute("SELECT MAX(id) AS max_id FROM Sales").fetchone()
    next_num = (row["max_id"] or 0) + 1
    return f"INV-{year}-{next_num:04d}"


# ---------------------------------------------------------------------------
# A. Authentication Routes (Login, Register, Logout)
# ---------------------------------------------------------------------------
@app.route("/")
def index():
    if "user_id" in session:
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        if not username or not password:
            flash("Both username and password are required.", "danger")
            return render_template("login.html")

        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM Users WHERE username = ?", (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["full_name"] = user["full_name"]
            session["role"] = user["role"]
            flash(f"Welcome back, {user['full_name']}!", "success")
            return redirect(url_for("dashboard"))
        else:
            flash("Invalid username or password. Please try again.", "danger")

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if not all([full_name, username, email, password, confirm_password]):
            flash("All fields are required.", "danger")
            return render_template("register.html")

        if len(username) < 3:
            flash("Username must be at least 3 characters long.", "danger")
            return render_template("register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("register.html")

        conn = get_db_connection()
        existing = conn.execute(
            "SELECT id FROM Users WHERE username = ? OR email = ?",
            (username, email),
        ).fetchone()

        if existing:
            conn.close()
            flash("Username or email is already registered.", "danger")
            return render_template("register.html")

        conn.execute("""
            INSERT INTO Users (username, full_name, email, password_hash, role)
            VALUES (?, ?, ?, ?, 'Staff')
        """, (username, full_name, email, generate_password_hash(password)))
        conn.commit()
        conn.close()

        flash("Registration successful! You can now log in.", "success")
        return redirect(url_for("login"))

    return render_template("register.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# B. Dashboard
# ---------------------------------------------------------------------------
@app.route("/dashboard")
@login_required
def dashboard():
    conn = get_db_connection()

    total_products = conn.execute("SELECT COUNT(*) FROM Products").fetchone()[0]
    total_stock = conn.execute("SELECT COALESCE(SUM(quantity), 0) FROM Products").fetchone()[0]
    total_sales = conn.execute("SELECT COUNT(*) FROM Sales").fetchone()[0]
    total_revenue = conn.execute("SELECT COALESCE(SUM(grand_total), 0) FROM Sales").fetchone()[0]

    low_stock_products = conn.execute("""
        SELECT p.*, c.name AS category_name
        FROM Products p
        LEFT JOIN Categories c ON p.category_id = c.id
        WHERE p.quantity <= p.low_stock_threshold
        ORDER BY p.quantity ASC
        LIMIT 8
    """).fetchall()

    recent_sales = conn.execute("""
        SELECT s.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name
        FROM Sales s
        LEFT JOIN Customers c ON s.customer_id = c.id
        ORDER BY s.created_at DESC
        LIMIT 6
    """).fetchall()

    # Last 7 days sales overview
    daily_rows = conn.execute("""
        SELECT DATE(created_at) AS sale_day,
               COUNT(*) AS order_count,
               COALESCE(SUM(grand_total), 0) AS revenue
        FROM Sales
        WHERE DATE(created_at) >= DATE('now', '-6 days')
        GROUP BY DATE(created_at)
        ORDER BY sale_day ASC
    """).fetchall()

    # Monthly revenue (last 6 months)
    monthly_rows = conn.execute("""
        SELECT STRFTIME('%Y-%m', created_at) AS month_key,
               COALESCE(SUM(grand_total), 0) AS revenue
        FROM Sales
        GROUP BY month_key
        ORDER BY month_key ASC
        LIMIT 6
    """).fetchall()

    conn.close()

    daily_labels = [row["sale_day"] for row in daily_rows]
    daily_revenue = [round(row["revenue"], 2) for row in daily_rows]
    monthly_labels = [row["month_key"] for row in monthly_rows]
    monthly_revenue = [round(row["revenue"], 2) for row in monthly_rows]

    return render_template(
        "dashboard.html",
        total_products=total_products,
        total_stock=total_stock,
        total_sales=total_sales,
        total_revenue=total_revenue,
        low_stock_products=low_stock_products,
        recent_sales=recent_sales,
        daily_labels=daily_labels,
        daily_revenue=daily_revenue,
        monthly_labels=monthly_labels,
        monthly_revenue=monthly_revenue,
    )


# ---------------------------------------------------------------------------
# C. Product Management
# ---------------------------------------------------------------------------
@app.route("/products")
@login_required
def products():
    search = request.args.get("search", "").strip()
    category_id = request.args.get("category_id", "").strip()

    conn = get_db_connection()
    query = """
        SELECT p.*, c.name AS category_name, s.name AS supplier_name
        FROM Products p
        LEFT JOIN Categories c ON p.category_id = c.id
        LEFT JOIN Suppliers s ON p.supplier_id = s.id
        WHERE 1=1
    """
    params = []

    if search:
        query += " AND (p.name LIKE ? OR p.sku LIKE ? OR c.name LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])

    if category_id:
        query += " AND p.category_id = ?"
        params.append(category_id)

    query += " ORDER BY p.id DESC"
    product_list = conn.execute(query, params).fetchall()
    categories = conn.execute("SELECT * FROM Categories ORDER BY name").fetchall()
    suppliers = conn.execute("SELECT * FROM Suppliers ORDER BY name").fetchall()
    conn.close()

    return render_template(
        "products.html",
        products=product_list,
        categories=categories,
        suppliers=suppliers,
        search=search,
        selected_category=category_id,
    )


@app.route("/products/add", methods=["POST"])
@login_required
def add_product():
    sku = request.form.get("sku", "").strip().upper()
    name = request.form.get("name", "").strip()
    category_id = request.form.get("category_id", "").strip()
    supplier_id = request.form.get("supplier_id", "").strip() or None
    purchase_price = request.form.get("purchase_price", "0").strip()
    selling_price = request.form.get("selling_price", "0").strip()
    quantity = request.form.get("quantity", "0").strip()
    low_stock_threshold = request.form.get("low_stock_threshold", "10").strip()
    image_url = request.form.get("image_url", "").strip() or "/static/images/default-product.svg"

    uploaded_url = save_product_image(request.files.get("image_file"))
    if uploaded_url:
        image_url = uploaded_url

    if not sku or not name or not category_id:
        flash("Product ID (SKU), Name, and Category are required.", "danger")
        return redirect(url_for("products"))

    try:
        p_price = float(purchase_price)
        s_price = float(selling_price)
        qty = int(quantity)
        threshold = int(low_stock_threshold)
        if p_price < 0 or s_price < 0 or qty < 0 or threshold < 0:
            raise ValueError("Negative values not allowed.")
    except ValueError:
        flash("Please enter valid non-negative numbers for prices and quantities.", "danger")
        return redirect(url_for("products"))

    conn = get_db_connection()
    try:
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO Products (
                sku, name, category_id, supplier_id, purchase_price,
                selling_price, quantity, low_stock_threshold, image_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (sku, name, category_id, supplier_id, p_price, s_price, qty, threshold, image_url))
        new_id = cursor.lastrowid

        if qty > 0:
            cursor.execute("""
                INSERT INTO Stock_Transactions (product_id, transaction_type, quantity, reference_note, user_id)
                VALUES (?, 'IN', ?, 'Initial Product Stock', ?)
            """, (new_id, qty, session["user_id"]))

        conn.commit()
        flash(f"Product '{name}' added successfully!", "success")
    except Exception as exc:
        conn.rollback()
        flash(f"Could not add product (check if Product ID '{sku}' already exists): {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for("products"))


@app.route("/products/edit/<int:product_id>", methods=["POST"])
@login_required
def edit_product(product_id):
    sku = request.form.get("sku", "").strip().upper()
    name = request.form.get("name", "").strip()
    category_id = request.form.get("category_id", "").strip()
    supplier_id = request.form.get("supplier_id", "").strip() or None
    purchase_price = request.form.get("purchase_price", "0").strip()
    selling_price = request.form.get("selling_price", "0").strip()
    low_stock_threshold = request.form.get("low_stock_threshold", "10").strip()
    image_url = request.form.get("image_url", "").strip()

    uploaded_url = save_product_image(request.files.get("image_file"))
    if uploaded_url:
        image_url = uploaded_url

    if not sku or not name or not category_id:
        flash("Product ID (SKU), Name, and Category are required.", "danger")
        return redirect(url_for("products"))

    try:
        p_price = float(purchase_price)
        s_price = float(selling_price)
        threshold = int(low_stock_threshold)
        if p_price < 0 or s_price < 0 or threshold < 0:
            raise ValueError("Negative values not allowed.")
    except ValueError:
        flash("Please enter valid non-negative numbers.", "danger")
        return redirect(url_for("products"))

    conn = get_db_connection()
    try:
        existing = conn.execute("SELECT image_url FROM Products WHERE id = ?", (product_id,)).fetchone()
        if not existing:
            flash("Product not found.", "danger")
            return redirect(url_for("products"))

        final_image = image_url if image_url else existing["image_url"]
        conn.execute("""
            UPDATE Products
            SET sku = ?, name = ?, category_id = ?, supplier_id = ?,
                purchase_price = ?, selling_price = ?, low_stock_threshold = ?,
                image_url = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ?
        """, (sku, name, category_id, supplier_id, p_price, s_price, threshold, final_image, product_id))
        conn.commit()
        flash(f"Product '{name}' updated successfully!", "success")
    except Exception as exc:
        conn.rollback()
        flash(f"Could not update product: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for("products"))


@app.route("/products/delete/<int:product_id>", methods=["POST"])
@login_required
def delete_product(product_id):
    conn = get_db_connection()
    try:
        product = conn.execute("SELECT name FROM Products WHERE id = ?", (product_id,)).fetchone()
        if not product:
            flash("Product not found.", "danger")
        else:
            conn.execute("DELETE FROM Products WHERE id = ?", (product_id,))
            conn.commit()
            flash(f"Product '{product['name']}' deleted.", "info")
    except Exception as exc:
        conn.rollback()
        flash(f"Could not delete product: {exc}", "danger")
    finally:
        conn.close()
    return redirect(url_for("products"))


# ---------------------------------------------------------------------------
# D. Inventory / Stock Management
# ---------------------------------------------------------------------------
@app.route("/inventory")
@login_required
def inventory():
    filter_type = request.args.get("filter", "all")
    conn = get_db_connection()

    query = """
        SELECT p.*, c.name AS category_name, s.name AS supplier_name
        FROM Products p
        LEFT JOIN Categories c ON p.category_id = c.id
        LEFT JOIN Suppliers s ON p.supplier_id = s.id
    """
    if filter_type == "low":
        query += " WHERE p.quantity <= p.low_stock_threshold AND p.quantity > 0"
    elif filter_type == "out":
        query += " WHERE p.quantity = 0"
    query += " ORDER BY p.quantity ASC, p.name ASC"

    items = conn.execute(query).fetchall()
    low_stock_items = conn.execute("""
        SELECT * FROM Products WHERE quantity <= low_stock_threshold ORDER BY quantity ASC
    """).fetchall()

    transactions = conn.execute("""
        SELECT st.*, p.name AS product_name, p.sku, u.username
        FROM Stock_Transactions st
        JOIN Products p ON st.product_id = p.id
        LEFT JOIN Users u ON st.user_id = u.id
        ORDER BY st.created_at DESC
        LIMIT 30
    """).fetchall()
    conn.close()

    return render_template(
        "inventory.html",
        items=items,
        low_stock_items=low_stock_items,
        transactions=transactions,
        filter_type=filter_type,
    )


@app.route("/inventory/adjust", methods=["POST"])
@login_required
def adjust_stock():
    product_id = request.form.get("product_id", "").strip()
    tx_type = request.form.get("transaction_type", "").strip().upper()
    qty_str = request.form.get("quantity", "0").strip()
    note = request.form.get("reference_note", "").strip()

    if tx_type not in ("IN", "OUT"):
        flash("Invalid stock transaction type.", "danger")
        return redirect(url_for("inventory"))

    try:
        qty = int(qty_str)
        if qty <= 0:
            raise ValueError("Quantity must be positive.")
    except ValueError:
        flash("Please enter a valid positive quantity.", "danger")
        return redirect(url_for("inventory"))

    conn = get_db_connection()
    product = conn.execute("SELECT * FROM Products WHERE id = ?", (product_id,)).fetchone()
    if not product:
        conn.close()
        flash("Product not found.", "danger")
        return redirect(url_for("inventory"))

    if tx_type == "OUT" and qty > product["quantity"]:
        conn.close()
        flash(f"Cannot remove {qty} units of '{product['name']}'. Only {product['quantity']} in stock.", "danger")
        return redirect(url_for("inventory"))

    new_qty = product["quantity"] + qty if tx_type == "IN" else product["quantity"] - qty
    conn.execute(
        "UPDATE Products SET quantity = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
        (new_qty, product_id),
    )
    conn.execute("""
        INSERT INTO Stock_Transactions (product_id, transaction_type, quantity, reference_note, user_id)
        VALUES (?, ?, ?, ?, ?)
    """, (product_id, tx_type, qty, note or f"Manual Stock {tx_type}", session["user_id"]))
    conn.commit()
    conn.close()

    flash(f"Stock {tx_type} recorded for '{product['name']}'. New quantity: {new_qty}.", "success")
    return redirect(url_for("inventory"))


# ---------------------------------------------------------------------------
# E. Sales Management (POS)
# ---------------------------------------------------------------------------
@app.route("/sales")
@login_required
def sales():
    conn = get_db_connection()
    products_list = conn.execute("""
        SELECT p.*, c.name AS category_name
        FROM Products p
        LEFT JOIN Categories c ON p.category_id = c.id
        ORDER BY p.name ASC
    """).fetchall()
    categories = conn.execute("SELECT * FROM Categories ORDER BY name").fetchall()
    customers = conn.execute("SELECT * FROM Customers ORDER BY id ASC").fetchall()
    recent_sales = conn.execute("""
        SELECT s.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name
        FROM Sales s
        LEFT JOIN Customers c ON s.customer_id = c.id
        ORDER BY s.created_at DESC
        LIMIT 15
    """).fetchall()
    conn.close()

    return render_template(
        "sales.html",
        products=products_list,
        categories=categories,
        customers=customers,
        recent_sales=recent_sales,
    )


@app.route("/api/sales/checkout", methods=["POST"])
@login_required
def api_checkout():
    """Process POS sale, validate stock, deduct inventory, and return invoice URL."""
    data = request.get_json(silent=True)
    if not data:
        return jsonify({"success": False, "message": "Invalid request payload."}), 400

    items = data.get("items", [])
    customer_id = data.get("customer_id") or 1
    discount_percent = float(data.get("discount_percent") or 0)
    gst_percent = float(data.get("gst_percent") or 0)
    payment_method = str(data.get("payment_method") or "Cash").strip()

    if not items:
        return jsonify({"success": False, "message": "Cart is empty. Add at least one product."}), 400
    if discount_percent < 0 or discount_percent > 100:
        return jsonify({"success": False, "message": "Discount must be between 0% and 100%."}), 400
    if gst_percent < 0 or gst_percent > 50:
        return jsonify({"success": False, "message": "GST must be between 0% and 50%."}), 400

    conn = get_db_connection()
    try:
        subtotal = 0.0
        validated_items = []

        # Validate every item against current DB stock
        for item in items:
            prod_id = int(item["product_id"])
            qty = int(item["quantity"])
            if qty <= 0:
                conn.close()
                return jsonify({"success": False, "message": "Quantity must be at least 1."}), 400

            product = conn.execute("SELECT * FROM Products WHERE id = ?", (prod_id,)).fetchone()
            if not product:
                conn.close()
                return jsonify({"success": False, "message": f"Product ID {prod_id} not found."}), 404

            if qty > product["quantity"]:
                conn.close()
                return jsonify({
                    "success": False,
                    "message": f"Insufficient stock for '{product['name']}'. Available: {product['quantity']}."
                }), 400

            line_total = round(product["selling_price"] * qty, 2)
            subtotal += line_total
            validated_items.append({
                "product_id": product["id"],
                "product_name": product["name"],
                "quantity": qty,
                "unit_price": product["selling_price"],
                "total_price": line_total,
                "new_qty": product["quantity"] - qty,
            })

        subtotal = round(subtotal, 2)
        discount_amount = round(subtotal * (discount_percent / 100.0), 2)
        taxable_amount = subtotal - discount_amount
        gst_amount = round(taxable_amount * (gst_percent / 100.0), 2)
        grand_total = round(taxable_amount + gst_amount, 2)

        invoice_number = generate_invoice_number(conn)

        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO Sales (
                invoice_number, customer_id, user_id, subtotal,
                discount_percent, discount_amount, gst_percent,
                gst_amount, grand_total, payment_method
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            invoice_number, customer_id, session["user_id"], subtotal,
            discount_percent, discount_amount, gst_percent,
            gst_amount, grand_total, payment_method
        ))
        sale_id = cursor.lastrowid

        for v in validated_items:
            cursor.execute("""
                INSERT INTO Sale_Items (sale_id, product_id, product_name, quantity, unit_price, total_price)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (sale_id, v["product_id"], v["product_name"], v["quantity"], v["unit_price"], v["total_price"]))

            cursor.execute("""
                UPDATE Products SET quantity = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?
            """, (v["new_qty"], v["product_id"]))

            cursor.execute("""
                INSERT INTO Stock_Transactions (product_id, transaction_type, quantity, reference_note, user_id)
                VALUES (?, 'SALE', ?, ?, ?)
            """, (v["product_id"], v["quantity"], f"Sale {invoice_number}", session["user_id"]))

        conn.commit()
        return jsonify({
            "success": True,
            "message": f"Sale {invoice_number} completed!",
            "sale_id": sale_id,
            "invoice_number": invoice_number,
            "invoice_url": url_for("invoice_detail", sale_id=sale_id),
        })
    except Exception as exc:
        conn.rollback()
        return jsonify({"success": False, "message": f"Checkout error: {exc}"}), 500
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# F. Billing & Invoices
# ---------------------------------------------------------------------------
@app.route("/invoices")
@login_required
def invoices():
    search = request.args.get("search", "").strip()
    conn = get_db_connection()
    query = """
        SELECT s.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name,
               c.phone AS customer_phone
        FROM Sales s
        LEFT JOIN Customers c ON s.customer_id = c.id
        WHERE 1=1
    """
    params = []
    if search:
        query += " AND (s.invoice_number LIKE ? OR c.name LIKE ? OR s.payment_method LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])
    query += " ORDER BY s.created_at DESC"

    invoice_list = conn.execute(query, params).fetchall()
    conn.close()
    return render_template("invoices.html", invoices=invoice_list, search=search)


@app.route("/invoices/<int:sale_id>")
@login_required
def invoice_detail(sale_id):
    conn = get_db_connection()
    sale = conn.execute("""
        SELECT s.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name,
               COALESCE(c.phone, '') AS customer_phone,
               COALESCE(c.email, '') AS customer_email,
               COALESCE(c.address, '') AS customer_address,
               COALESCE(u.full_name, 'Admin') AS cashier_name
        FROM Sales s
        LEFT JOIN Customers c ON s.customer_id = c.id
        LEFT JOIN Users u ON s.user_id = u.id
        WHERE s.id = ?
    """, (sale_id,)).fetchone()

    if not sale:
        conn.close()
        flash("Invoice not found.", "danger")
        return redirect(url_for("invoices"))

    items = conn.execute(
        "SELECT * FROM Sale_Items WHERE sale_id = ?", (sale_id,)
    ).fetchall()
    conn.close()
    return render_template("invoice_detail.html", sale=sale, items=items)


# ---------------------------------------------------------------------------
# G. Supplier Management
# ---------------------------------------------------------------------------
@app.route("/suppliers")
@login_required
def suppliers():
    conn = get_db_connection()
    supplier_list = conn.execute("""
        SELECT s.*, COUNT(p.id) AS product_count
        FROM Suppliers s
        LEFT JOIN Products p ON p.supplier_id = s.id
        GROUP BY s.id
        ORDER BY s.id DESC
    """).fetchall()
    conn.close()
    return render_template("suppliers.html", suppliers=supplier_list)


@app.route("/suppliers/add", methods=["POST"])
@login_required
def add_supplier():
    name = request.form.get("name", "").strip()
    contact_person = request.form.get("contact_person", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()

    if not name or not phone:
        flash("Supplier Name and Phone Number are required.", "danger")
        return redirect(url_for("suppliers"))

    conn = get_db_connection()
    conn.execute("""
        INSERT INTO Suppliers (name, contact_person, phone, email, address)
        VALUES (?, ?, ?, ?, ?)
    """, (name, contact_person, phone, email, address))
    conn.commit()
    conn.close()
    flash(f"Supplier '{name}' added successfully!", "success")
    return redirect(url_for("suppliers"))


@app.route("/suppliers/edit/<int:supplier_id>", methods=["POST"])
@login_required
def edit_supplier(supplier_id):
    name = request.form.get("name", "").strip()
    contact_person = request.form.get("contact_person", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()

    if not name or not phone:
        flash("Supplier Name and Phone Number are required.", "danger")
        return redirect(url_for("suppliers"))

    conn = get_db_connection()
    conn.execute("""
        UPDATE Suppliers
        SET name = ?, contact_person = ?, phone = ?, email = ?, address = ?
        WHERE id = ?
    """, (name, contact_person, phone, email, address, supplier_id))
    conn.commit()
    conn.close()
    flash(f"Supplier '{name}' updated!", "success")
    return redirect(url_for("suppliers"))


@app.route("/suppliers/delete/<int:supplier_id>", methods=["POST"])
@login_required
def delete_supplier(supplier_id):
    conn = get_db_connection()
    conn.execute("DELETE FROM Suppliers WHERE id = ?", (supplier_id,))
    conn.commit()
    conn.close()
    flash("Supplier deleted.", "info")
    return redirect(url_for("suppliers"))


@app.route("/api/suppliers/<int:supplier_id>/history")
@login_required
def supplier_history(supplier_id):
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT p.sku, p.name AS product_name, st.quantity, st.reference_note, st.created_at
        FROM Stock_Transactions st
        JOIN Products p ON st.product_id = p.id
        WHERE p.supplier_id = ? AND st.transaction_type = 'IN'
        ORDER BY st.created_at DESC
        LIMIT 25
    """, (supplier_id,)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ---------------------------------------------------------------------------
# H. Customer Management
# ---------------------------------------------------------------------------
@app.route("/customers")
@login_required
def customers():
    conn = get_db_connection()
    customer_list = conn.execute("""
        SELECT c.*,
               COUNT(s.id) AS total_orders,
               COALESCE(SUM(s.grand_total), 0) AS total_spent
        FROM Customers c
        LEFT JOIN Sales s ON s.customer_id = c.id
        GROUP BY c.id
        ORDER BY c.id DESC
    """).fetchall()
    conn.close()
    return render_template("customers.html", customers=customer_list)


@app.route("/customers/add", methods=["POST"])
@login_required
def add_customer():
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()

    if not name or not phone:
        flash("Customer Name and Phone Number are required.", "danger")
        return redirect(url_for("customers"))

    conn = get_db_connection()
    conn.execute("""
        INSERT INTO Customers (name, phone, email, address)
        VALUES (?, ?, ?, ?)
    """, (name, phone, email, address))
    conn.commit()
    conn.close()
    flash(f"Customer '{name}' added successfully!", "success")
    return redirect(url_for("customers"))


@app.route("/customers/edit/<int:customer_id>", methods=["POST"])
@login_required
def edit_customer(customer_id):
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    email = request.form.get("email", "").strip()
    address = request.form.get("address", "").strip()

    if not name or not phone:
        flash("Customer Name and Phone Number are required.", "danger")
        return redirect(url_for("customers"))

    conn = get_db_connection()
    conn.execute("""
        UPDATE Customers
        SET name = ?, phone = ?, email = ?, address = ?
        WHERE id = ?
    """, (name, phone, email, address, customer_id))
    conn.commit()
    conn.close()
    flash(f"Customer '{name}' updated!", "success")
    return redirect(url_for("customers"))


@app.route("/customers/delete/<int:customer_id>", methods=["POST"])
@login_required
def delete_customer(customer_id):
    if customer_id == 1:
        flash("Cannot delete the default Walk-in Customer.", "warning")
        return redirect(url_for("customers"))
    conn = get_db_connection()
    conn.execute("DELETE FROM Customers WHERE id = ?", (customer_id,))
    conn.commit()
    conn.close()
    flash("Customer deleted.", "info")
    return redirect(url_for("customers"))


@app.route("/api/customers/<int:customer_id>/history")
@login_required
def customer_history(customer_id):
    conn = get_db_connection()
    rows = conn.execute("""
        SELECT id, invoice_number, grand_total, payment_method, created_at
        FROM Sales
        WHERE customer_id = ?
        ORDER BY created_at DESC
    """, (customer_id,)).fetchall()
    conn.close()
    return jsonify([dict(r) for r in rows])


# ---------------------------------------------------------------------------
# I. Reports & Analytics + CSV Export
# ---------------------------------------------------------------------------
@app.route("/reports")
@login_required
def reports():
    period = request.args.get("period", "monthly")
    conn = get_db_connection()

    if period == "daily":
        date_filter = "DATE(s.created_at) = DATE('now')"
    elif period == "weekly":
        date_filter = "DATE(s.created_at) >= DATE('now', '-7 days')"
    else:
        date_filter = "DATE(s.created_at) >= DATE('now', '-30 days')"

    summary = conn.execute(f"""
        SELECT COUNT(*) AS order_count,
               COALESCE(SUM(s.grand_total), 0) AS total_revenue,
               COALESCE(SUM(s.gst_amount), 0) AS total_gst,
               COALESCE(SUM(s.discount_amount), 0) AS total_discount
        FROM Sales s
        WHERE {date_filter}
    """).fetchone()

    sales_rows = conn.execute(f"""
        SELECT s.*, COALESCE(c.name, 'Walk-in Customer') AS customer_name
        FROM Sales s
        LEFT JOIN Customers c ON s.customer_id = c.id
        WHERE {date_filter}
        ORDER BY s.created_at DESC
    """).fetchall()

    best_sellers = conn.execute("""
        SELECT si.product_name,
               SUM(si.quantity) AS units_sold,
               SUM(si.total_price) AS revenue
        FROM Sale_Items si
        GROUP BY si.product_name
        ORDER BY units_sold DESC
        LIMIT 8
    """).fetchall()

    stock_report = conn.execute("""
        SELECT p.*, c.name AS category_name
        FROM Products p
        LEFT JOIN Categories c ON p.category_id = c.id
        ORDER BY p.quantity ASC
    """).fetchall()

    low_stock_report = conn.execute("""
        SELECT p.*, c.name AS category_name
        FROM Products p
        LEFT JOIN Categories c ON p.category_id = c.id
        WHERE p.quantity <= p.low_stock_threshold
        ORDER BY p.quantity ASC
    """).fetchall()

    conn.close()

    return render_template(
        "reports.html",
        period=period,
        summary=summary,
        sales_rows=sales_rows,
        best_sellers=best_sellers,
        stock_report=stock_report,
        low_stock_report=low_stock_report,
    )


@app.route("/reports/export/<report_type>")
@login_required
def export_csv(report_type):
    conn = get_db_connection()
    output = io.StringIO()
    writer = csv.writer(output)

    if report_type == "sales":
        writer.writerow(["Invoice No", "Customer", "Subtotal", "Discount", "GST", "Grand Total", "Payment Method", "Date"])
        rows = conn.execute("""
            SELECT s.invoice_number, COALESCE(c.name, 'Walk-in Customer'),
                   s.subtotal, s.discount_amount, s.gst_amount, s.grand_total,
                   s.payment_method, s.created_at
            FROM Sales s
            LEFT JOIN Customers c ON s.customer_id = c.id
            ORDER BY s.created_at DESC
        """).fetchall()
        for r in rows:
            writer.writerow(list(r))
        filename = "sales_report.csv"

    elif report_type == "low_stock":
        writer.writerow(["SKU", "Product Name", "Category", "Available Qty", "Threshold", "Selling Price"])
        rows = conn.execute("""
            SELECT p.sku, p.name, c.name, p.quantity, p.low_stock_threshold, p.selling_price
            FROM Products p
            LEFT JOIN Categories c ON p.category_id = c.id
            WHERE p.quantity <= p.low_stock_threshold
            ORDER BY p.quantity ASC
        """).fetchall()
        for r in rows:
            writer.writerow(list(r))
        filename = "low_stock_report.csv"

    else:
        writer.writerow(["SKU", "Product Name", "Category", "Purchase Price", "Selling Price", "Available Qty"])
        rows = conn.execute("""
            SELECT p.sku, p.name, c.name, p.purchase_price, p.selling_price, p.quantity
            FROM Products p
            LEFT JOIN Categories c ON p.category_id = c.id
            ORDER BY p.name ASC
        """).fetchall()
        for r in rows:
            writer.writerow(list(r))
        filename = "stock_report.csv"

    conn.close()
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ---------------------------------------------------------------------------
# J. Settings
# ---------------------------------------------------------------------------
@app.route("/settings", methods=["GET", "POST"])
@login_required
def settings():
    conn = get_db_connection()

    if request.method == "POST":
        action = request.form.get("action", "shop")

        if action == "shop":
            shop_name = request.form.get("shop_name", "").strip()
            shop_address = request.form.get("shop_address", "").strip()
            shop_phone = request.form.get("shop_phone", "").strip()
            shop_email = request.form.get("shop_email", "").strip()
            gstin = request.form.get("gstin", "").strip()
            default_gst = float(request.form.get("default_gst_percent") or 18)
            low_thresh = int(request.form.get("low_stock_threshold") or 10)
            currency = request.form.get("currency_symbol", "₹").strip() or "₹"

            conn.execute("""
                UPDATE Settings
                SET shop_name = ?, shop_address = ?, shop_phone = ?, shop_email = ?,
                    gstin = ?, default_gst_percent = ?, low_stock_threshold = ?, currency_symbol = ?
                WHERE id = 1
            """, (shop_name, shop_address, shop_phone, shop_email, gstin, default_gst, low_thresh, currency))
            conn.commit()
            flash("Shop settings updated successfully!", "success")

        elif action == "password":
            current_pw = request.form.get("current_password", "")
            new_pw = request.form.get("new_password", "")
            confirm_pw = request.form.get("confirm_password", "")

            user = conn.execute("SELECT * FROM Users WHERE id = ?", (session["user_id"],)).fetchone()
            if not check_password_hash(user["password_hash"], current_pw):
                flash("Current password is incorrect.", "danger")
            elif len(new_pw) < 6 or new_pw != confirm_pw:
                flash("New password must be at least 6 characters and match confirmation.", "danger")
            else:
                conn.execute(
                    "UPDATE Users SET password_hash = ? WHERE id = ?",
                    (generate_password_hash(new_pw), session["user_id"]),
                )
                conn.commit()
                flash("Password changed successfully!", "success")

    current_settings = conn.execute("SELECT * FROM Settings WHERE id = 1").fetchone()
    user_info = conn.execute("SELECT * FROM Users WHERE id = ?", (session["user_id"],)).fetchone()
    conn.close()

    return render_template("settings.html", current_settings=current_settings, user_info=user_info)


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
