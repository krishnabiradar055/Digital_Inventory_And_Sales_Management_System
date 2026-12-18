"""
database.py - Database Setup, Connection Helper, and Sample Data Seeder
----------------------------------------------------------------------
This file handles:
1. Connecting to the SQLite database (database.db).
2. Creating all required tables with proper foreign key relationships.
3. Seeding realistic sample data (admin user, categories, suppliers,
   products, customers, sales, sale items, and stock transactions)
   so the application is ready to test immediately.
"""

import os
import sqlite3
from datetime import datetime, timedelta
from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "database.db")


def get_db_connection():
    """Create and return a SQLite connection with Row factory enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db():
    """Create all database tables if they do not exist, then seed sample data."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Users table (Admin & Staff authentication)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'Admin',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # 2. Categories table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Categories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL,
            description TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # 3. Suppliers table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Suppliers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            contact_person TEXT DEFAULT '',
            phone TEXT NOT NULL,
            email TEXT DEFAULT '',
            address TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # 4. Products table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sku TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            category_id INTEGER NOT NULL,
            supplier_id INTEGER,
            purchase_price REAL NOT NULL CHECK(purchase_price >= 0),
            selling_price REAL NOT NULL CHECK(selling_price >= 0),
            quantity INTEGER NOT NULL DEFAULT 0 CHECK(quantity >= 0),
            low_stock_threshold INTEGER NOT NULL DEFAULT 10,
            image_url TEXT DEFAULT '/static/images/default-product.svg',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (category_id) REFERENCES Categories(id) ON DELETE RESTRICT,
            FOREIGN KEY (supplier_id) REFERENCES Suppliers(id) ON DELETE SET NULL
        );
    """)

    # 5. Customers table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Customers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            phone TEXT NOT NULL,
            email TEXT DEFAULT '',
            address TEXT DEFAULT '',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)

    # 6. Sales table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            invoice_number TEXT UNIQUE NOT NULL,
            customer_id INTEGER,
            user_id INTEGER,
            subtotal REAL NOT NULL DEFAULT 0,
            discount_percent REAL NOT NULL DEFAULT 0,
            discount_amount REAL NOT NULL DEFAULT 0,
            gst_percent REAL NOT NULL DEFAULT 18,
            gst_amount REAL NOT NULL DEFAULT 0,
            grand_total REAL NOT NULL DEFAULT 0,
            payment_method TEXT NOT NULL DEFAULT 'Cash',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (customer_id) REFERENCES Customers(id) ON DELETE SET NULL,
            FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
        );
    """)

    # 7. Sale_Items table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Sale_Items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_id INTEGER NOT NULL,
            product_id INTEGER,
            product_name TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            unit_price REAL NOT NULL CHECK(unit_price >= 0),
            total_price REAL NOT NULL CHECK(total_price >= 0),
            FOREIGN KEY (sale_id) REFERENCES Sales(id) ON DELETE CASCADE,
            FOREIGN KEY (product_id) REFERENCES Products(id) ON DELETE SET NULL
        );
    """)

    # 8. Stock_Transactions table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Stock_Transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL,
            transaction_type TEXT NOT NULL CHECK(transaction_type IN ('IN', 'OUT', 'SALE', 'ADJUST')),
            quantity INTEGER NOT NULL,
            reference_note TEXT DEFAULT '',
            user_id INTEGER,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES Products(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES Users(id) ON DELETE SET NULL
        );
    """)

    # 9. Settings table (single-row shop configuration)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS Settings (
            id INTEGER PRIMARY KEY CHECK(id = 1),
            shop_name TEXT NOT NULL DEFAULT 'Apex Retail & Mart',
            shop_address TEXT NOT NULL DEFAULT '42 MG Road, Tech Park, Bengaluru 560001',
            shop_phone TEXT NOT NULL DEFAULT '+91 98765 43210',
            shop_email TEXT NOT NULL DEFAULT 'billing@apexretail.in',
            gstin TEXT NOT NULL DEFAULT '29ABCDE1234F1Z5',
            default_gst_percent REAL NOT NULL DEFAULT 18.0,
            low_stock_threshold INTEGER NOT NULL DEFAULT 10,
            currency_symbol TEXT NOT NULL DEFAULT '₹'
        );
    """)

    conn.commit()
    seed_sample_data(conn)
    conn.close()


def seed_sample_data(conn):
    """Insert realistic sample data only if the database is empty."""
    cursor = conn.cursor()

    # Seed default settings
    cursor.execute("SELECT COUNT(*) FROM Settings")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
            INSERT INTO Settings (
                id, shop_name, shop_address, shop_phone, shop_email,
                gstin, default_gst_percent, low_stock_threshold, currency_symbol
            ) VALUES (
                1, 'Apex Retail & Mart', '42 MG Road, Tech Park, Bengaluru 560001',
                '+91 98765 43210', 'billing@apexretail.in',
                '29ABCDE1234F1Z5', 18.0, 10, '₹'
            );
        """)

    # Seed default Admin user if no users exist
    cursor.execute("SELECT COUNT(*) FROM Users")
    if cursor.fetchone()[0] == 0:
        cursor.execute("""
            INSERT INTO Users (username, full_name, email, password_hash, role)
            VALUES (?, ?, ?, ?, ?)
        """, (
            "admin",
            "Store Administrator",
            "admin@apexretail.in",
            generate_password_hash("admin123"),
            "Admin"
        ))

    # Skip remaining seeding if products already exist
    cursor.execute("SELECT COUNT(*) FROM Products")
    if cursor.fetchone()[0] > 0:
        conn.commit()
        return

    # Categories
    categories = [
        ("Electronics", "Gadgets, accessories, and smart devices"),
        ("Stationery", "Office supplies, notebooks, and pens"),
        ("Groceries", "Daily essentials and packaged foods"),
        ("Home & Living", "Kitchen, lighting, and home utility items"),
        ("Footwear & Fashion", "Casual wear, bags, and accessories"),
    ]
    cursor.executemany(
        "INSERT INTO Categories (name, description) VALUES (?, ?)",
        categories
    )

    # Suppliers
    suppliers = [
        ("TechNova Distributors", "Rajesh Sharma", "+91 98111 22334", "sales@technova.in", "14 Nehru Place, New Delhi"),
        ("PaperCraft Wholesale", "Anita Verma", "+91 98222 33445", "orders@papercraft.in", "88 Anna Salai, Chennai"),
        ("FreshHarvest Foods", "Vikram Patel", "+91 98333 44556", "supply@freshharvest.in", "21 SG Highway, Ahmedabad"),
        ("UrbanHome Supplies", "Meera Nair", "+91 98444 55667", "contact@urbanhome.in", "55 Indiranagar, Bengaluru"),
    ]
    cursor.executemany(
        "INSERT INTO Suppliers (name, contact_person, phone, email, address) VALUES (?, ?, ?, ?, ?)",
        suppliers
    )

    # Products (realistic retail catalog with varied stock levels including low stock)
    products = [
        ("PRD-1001", "Wireless Optical Mouse", 1, 1, 350.00, 599.00, 42, 10, "/static/images/products/mouse.jpg"),
        ("PRD-1002", "USB-C Fast Charger 25W", 1, 1, 480.00, 899.00, 28, 10, "/static/images/products/charger.jpg"),
        ("PRD-1003", "Bluetooth Earbuds Pro", 1, 1, 1100.00, 1799.00, 6, 10, "/static/images/products/earbuds.jpg"),
        ("PRD-1004", "Mechanical Keyboard RGB", 1, 1, 1650.00, 2499.00, 15, 8, "/static/images/products/keyboard.jpg"),
        ("PRD-2001", "A4 Spiral Notebook (200 Pg)", 2, 2, 45.00, 95.00, 120, 20, "/static/images/products/notebook.jpg"),
        ("PRD-2002", "Gel Pen Box (Pack of 10)", 2, 2, 60.00, 120.00, 8, 15, "/static/images/products/pens.jpg"),
        ("PRD-3001", "Organic Green Tea (100g)", 3, 3, 140.00, 249.00, 35, 10, "/static/images/products/greentea.jpg"),
        ("PRD-3002", "Premium Roast Coffee (250g)", 3, 3, 220.00, 399.00, 5, 10, "/static/images/products/coffee.jpg"),
        ("PRD-4001", "LED Desk Lamp Touch", 4, 4, 520.00, 899.00, 19, 8, "/static/images/products/desklamp.jpg"),
        ("PRD-4002", "Stainless Steel Flask 1L", 4, 4, 310.00, 599.00, 7, 10, "/static/images/products/flask.jpg"),
        ("PRD-5001", "Canvas Laptop Backpack", 5, 4, 680.00, 1299.00, 22, 8, "/static/images/products/backpack.jpg"),
        ("PRD-5002", "Classic Sports Sneakers", 5, 4, 1200.00, 1999.00, 14, 6, "/static/images/products/sneakers.jpg"),
    ]
    cursor.executemany("""
        INSERT INTO Products (
            sku, name, category_id, supplier_id, purchase_price,
            selling_price, quantity, low_stock_threshold, image_url
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, products)

    # Customers
    customers = [
        ("Walk-in Customer", "0000000000", "walkin@apexretail.in", "Counter Sale"),
        ("Aarav Mehta", "+91 99001 11223", "aarav.mehta@gmail.com", "12 Koramangala, Bengaluru"),
        ("Priya Iyer", "+91 99002 22334", "priya.iyer@outlook.com", "45 Jayanagar, Bengaluru"),
        ("Rohan Kulkarni", "+91 99003 33445", "rohan.k@yahoo.com", "78 Baner Road, Pune"),
        ("Sneha Reddy", "+91 99004 44556", "sneha.reddy@gmail.com", "9 Jubilee Hills, Hyderabad"),
    ]
    cursor.executemany(
        "INSERT INTO Customers (name, phone, email, address) VALUES (?, ?, ?, ?)",
        customers
    )

    # Initial Stock_Transactions for products
    cursor.execute("SELECT id, quantity FROM Products")
    for row in cursor.fetchall():
        cursor.execute("""
            INSERT INTO Stock_Transactions (product_id, transaction_type, quantity, reference_note, user_id)
            VALUES (?, 'IN', ?, 'Opening Stock', 1)
        """, (row["id"], row["quantity"]))

    # Sample Sales across the past 14 days for realistic charts and reports
    now = datetime.now()
    sample_sales = [
        ("INV-2026-0001", 2, [(1, "Wireless Optical Mouse", 2, 599.0), (5, "A4 Spiral Notebook (200 Pg)", 3, 95.0)], 5.0, "UPI", 12),
        ("INV-2026-0002", 3, [(3, "Bluetooth Earbuds Pro", 1, 1799.0), (2, "USB-C Fast Charger 25W", 1, 899.0)], 0.0, "Card", 9),
        ("INV-2026-0003", 4, [(4, "Mechanical Keyboard RGB", 1, 2499.0), (11, "Canvas Laptop Backpack", 1, 1299.0)], 10.0, "Card", 6),
        ("INV-2026-0004", 5, [(7, "Organic Green Tea (100g)", 2, 249.0), (8, "Premium Roast Coffee (250g)", 2, 399.0)], 0.0, "Cash", 4),
        ("INV-2026-0005", 2, [(9, "LED Desk Lamp Touch", 2, 899.0), (6, "Gel Pen Box (Pack of 10)", 3, 120.0)], 5.0, "UPI", 2),
        ("INV-2026-0006", 3, [(12, "Classic Sports Sneakers", 1, 1999.0), (10, "Stainless Steel Flask 1L", 2, 599.0)], 0.0, "Cash", 1),
        ("INV-2026-0007", 4, [(1, "Wireless Optical Mouse", 3, 599.0), (2, "USB-C Fast Charger 25W", 2, 899.0)], 5.0, "UPI", 0),
    ]

    gst_percent = 18.0
    for inv_no, cust_id, items, disc_pct, pay_method, days_ago in sample_sales:
        sale_dt = (now - timedelta(days=days_ago)).strftime("%Y-%m-%d %H:%M:%S")
        subtotal = sum(qty * price for _, _, qty, price in items)
        disc_amt = round(subtotal * (disc_pct / 100.0), 2)
        taxable = subtotal - disc_amt
        gst_amt = round(taxable * (gst_percent / 100.0), 2)
        grand_total = round(taxable + gst_amt, 2)

        cursor.execute("""
            INSERT INTO Sales (
                invoice_number, customer_id, user_id, subtotal,
                discount_percent, discount_amount, gst_percent,
                gst_amount, grand_total, payment_method, created_at
            ) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (inv_no, cust_id, subtotal, disc_pct, disc_amt, gst_percent, gst_amt, grand_total, pay_method, sale_dt))
        sale_id = cursor.lastrowid

        for prod_id, prod_name, qty, unit_price in items:
            cursor.execute("""
                INSERT INTO Sale_Items (sale_id, product_id, product_name, quantity, unit_price, total_price)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (sale_id, prod_id, prod_name, qty, unit_price, round(qty * unit_price, 2)))
            cursor.execute("""
                INSERT INTO Stock_Transactions (product_id, transaction_type, quantity, reference_note, user_id, created_at)
                VALUES (?, 'SALE', ?, ?, 1, ?)
            """, (prod_id, qty, f"Sale {inv_no}", sale_dt))

    conn.commit()


if __name__ == "__main__":
    init_db()
    print(f"Database initialized at: {DB_PATH}")
