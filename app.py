import os
import re
import sqlite3
from datetime import datetime
import requests
from flask import Flask, render_template, request, jsonify, send_from_directory

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "pizza_orders.db")

# Настройки бота MAX
MAX_TOKEN = "f9LHodD0cOI2b6T85vi1ay5e_cRLiRHDGGJHwzfr_ZiZeEOFFQN08PoPckRN9aLCjyDJS1QYqe2IRXuTNgQH"
MAX_API_URL = "https://platform-api.max.ru"
KITCHEN_CHAT_ID = "-81845731614910"

# Меню заведения
MENU = [
    # Пицца
    {"id": 1, "category": "Пицца", "name": "Маргарита", "desc": "Томатный соус, моцарелла, свежие томаты, базилик", "price": 450, "image": "1.jpg", "variants": {"25 см": 0, "30 см": 150, "35 см": 300}},
    {"id": 2, "category": "Пицца", "name": "Пепперони", "desc": "Томатный соус, моцарелла, пикантная пепперони", "price": 520, "image": "2.jpg", "variants": {"25 см": 0, "30 см": 150, "35 см": 300}},
    {"id": 3, "category": "Пицца", "name": "Четыре сыра", "desc": "Сливочный соус, моцарелла, пармезан, чеддер, дорблю", "price": 590, "image": "3.jpg", "variants": {"25 см": 0, "30 см": 150, "35 см": 300}},
    {"id": 4, "category": "Пицца", "name": "Мясная", "desc": "Томатный соус, ветчина, бекон, пепперони, курица, сыр", "price": 640, "image": "4.jpg", "variants": {"25 см": 0, "30 см": 150, "35 см": 300}},

    # Закуски
    {"id": 5, "category": "Закуски", "name": "Картофель фри", "desc": "Хрустящий картофель из печи со специями", "price": 190, "image": "5.jpg", "variants": {"150 г": 0, "250 г": 80}},
    {"id": 6, "category": "Закуски", "name": "Куриные наггетсы", "desc": "Куриное филе в хрустящей панировке", "price": 240, "image": "6.jpg", "variants": {"6 шт.": 0, "9 шт.": 90}},
    {"id": 7, "category": "Закуски", "name": "Сырные палочки", "desc": "Тянущаяся моцарелла в золотистой корочке", "price": 270, "image": "7.jpg", "variants": {"5 шт.": 0, "8 шт.": 110}},

    # Напитки
    {"id": 8, "category": "Напитки", "name": "Клюквенный морс", "desc": "Домашний морс из свежих ягод клюквы", "price": 140, "image": "8.jpg", "variants": {"0.5 л": 0, "1 л": 90}},
    {"id": 9, "category": "Напитки", "name": "Кола", "desc": "Охлаждённый газированный напиток", "price": 130, "image": "9.jpg", "variants": {"0.5 л": 0, "1 л": 70}},
    {"id": 10, "category": "Напитки", "name": "Апельсиновый сок", "desc": "Натуральный сок с мякотью", "price": 150, "image": "10.jpg", "variants": {"0.5 л": 0, "1 л": 80}},

    # Десерты
    {"id": 11, "category": "Десерты", "name": "Чизкейк Нью-Йорк", "desc": "Классический сливочный десерт на песочной основе", "price": 230, "image": "11.jpg", "variants": {"1 порция": 0}},
    {"id": 12, "category": "Десерты", "name": "Шоколадный маффин", "desc": "Мягкий кекс с кусочками тёмного шоколада", "price": 160, "image": "12.jpg", "variants": {"1 шт.": 0}},
]


# Подключение к БД
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


# Создание таблиц при запуске приложения
def init_db():
    db = get_db()
    db.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            customer_name TEXT NOT NULL,
            phone TEXT NOT NULL,
            address TEXT NOT NULL,
            comment TEXT,
            total_price INTEGER NOT NULL,
            max_sent INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS order_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            order_id INTEGER NOT NULL,
            pizza_name TEXT NOT NULL,
            size TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            price INTEGER NOT NULL,
            FOREIGN KEY (order_id) REFERENCES orders (id)
        )
    """)
    try:
        db.execute("ALTER TABLE orders ADD COLUMN max_sent INTEGER NOT NULL DEFAULT 0")
    except sqlite3.OperationalError:
        pass
    db.commit()
    db.close()


# Формирование чека и отправка заказа в чат MAX
def send_to_max(order_id, order):
    if not KITCHEN_CHAT_ID:
        return False, "Не указан ID чата"

    items_text = "\n".join(
        f"{i}. {item['name']} ({item['variant']}) - {item['quantity']} шт."
        for i, item in enumerate(order["items"], 1)
    )
    text = (
        f"НОВЫЙ ЗАКАЗ №{order_id}\n"
        f"Время: {datetime.now().strftime('%H:%M:%S')}\n"
        f"------------------------\n"
        f"{items_text}\n"
        f"------------------------\n"
        f"Сумма: {order['total_price']} руб.\n"
        f"Клиент: {order['customer_name']}\n"
        f"Телефон: {order['phone']}\n"
        f"Адрес / столик: {order['address']}"
    )
    if order["comment"]:
        text += f"\nКомментарий повару: {order['comment']}"

    try:
        r = requests.post(
            f"{MAX_API_URL}/messages",
            headers={"Authorization": MAX_TOKEN, "Content-Type": "application/json"},
            params={"chat_id": KITCHEN_CHAT_ID.strip()},
            json={"text": text},
            timeout=10,
        )
        return r.status_code == 200, r.text
    except Exception as e:
        return False, str(e)


# Главная страница с меню
@app.route("/")
def index():
    categories = ["Пицца", "Закуски", "Напитки", "Десерты"]
    return render_template("index.html", menu=MENU, categories=categories)


# Страница корзины и оформления заказа
@app.route("/cart")
def cart_page():
    return render_template("cart.html")


# Раздача CSS из папки templates
@app.route("/static/style.css")
def stylesheet():
    return send_from_directory(os.path.join(BASE_DIR, "templates"), "style.css")


# Раздача картинок блюд из папки images
@app.route("/images/<path:filename>")
def item_image(filename):
    return send_from_directory(os.path.join(BASE_DIR, "images"), filename)


# Получение списка чатов бота (чтобы узнать chat_id)
@app.route("/chats")
def get_chats():
    r = requests.get(f"{MAX_API_URL}/chats", headers={"Authorization": MAX_TOKEN}, timeout=10)
    return jsonify(r.json()), r.status_code


# Обработка заказа: проверка, запись в БД и отправка в MAX
@app.route("/api/order", methods=["POST"])
def create_order():
    data = request.get_json() or {}
    errors = {}

    name = str(data.get("customer_name", "")).strip()
    phone = str(data.get("phone", "")).strip()
    address = str(data.get("address", "")).strip()
    comment = str(data.get("comment", "")).strip()
    raw_items = data.get("items") or []

    if not re.match(r"^[А-Яа-яЁёA-Za-z\s-]{2,50}$", name):
        errors["customer_name"] = "Имя должно содержать только буквы (от 2 до 50 символов)"
    if not re.match(r"^\+7 \(\d{3}\) \d{3}-\d{2}-\d{2}$", phone):
        errors["phone"] = "Введите телефон в формате +7 (999) 123-45-67"
    if not (5 <= len(address) <= 150) or not re.search(r"[А-Яа-яЁёA-Za-z]", address) or not re.search(r"\d", address):
        errors["address"] = "Укажите улицу и номер дома или номер столика"
    if len(comment) > 250:
        errors["comment"] = "Комментарий слишком длинный (макс. 250 символов)"
    if not raw_items:
        errors["cart"] = "Корзина пуста"

    if errors:
        return jsonify({"status": "error", "errors": errors}), 400

    # Проверка позиций и расчёт суммы на сервере
    menu_map = {p["id"]: p for p in MENU}
    items = []
    total = 0

    for item in raw_items:
        product = menu_map.get(item.get("id"))
        variant = item.get("variant")
        qty = item.get("quantity")

        if not product or variant not in product["variants"] or not isinstance(qty, int) or not (1 <= qty <= 50):
            return jsonify({"status": "error", "errors": {"cart": "Ошибка в составе заказа"}}), 400

        price = product["price"] + product["variants"][variant]
        total += price * qty
        items.append({"name": product["name"], "variant": variant, "quantity": qty, "price": price})

    # Сохранение в БД
    db = get_db()
    cur = db.cursor()
    cur.execute(
        "INSERT INTO orders (customer_name, phone, address, comment, total_price, max_sent, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)",
        (name, phone, address, comment, total, datetime.now().strftime("%d.%m.%Y %H:%M")),
    )
    order_id = cur.lastrowid

    for item in items:
        cur.execute(
            "INSERT INTO order_items (order_id, pizza_name, size, quantity, price) VALUES (?, ?, ?, ?, ?)",
            (order_id, item["name"], item["variant"], item["quantity"], item["price"]),
        )
    db.commit()

    # Отправка в MAX
    order_info = {
        "customer_name": name,
        "phone": phone,
        "address": address,
        "comment": comment,
        "items": items,
        "total_price": total,
    }
    sent_ok, details = send_to_max(order_id, order_info)

    if sent_ok:
        cur.execute("UPDATE orders SET max_sent = 1 WHERE id = ?", (order_id,))
        db.commit()
    db.close()

    return jsonify({"status": "ok", "order_id": order_id, "max_sent": sent_ok, "details": details})


# Журнал заказов
@app.route("/orders")
def orders_page():
    db = get_db()
    rows = db.execute("SELECT * FROM orders ORDER BY id DESC").fetchall()

    orders_list = []
    for row in rows:
        order = dict(row)
        items = db.execute(
            "SELECT pizza_name, size, quantity, price FROM order_items WHERE order_id = ?",
            (row["id"],),
        ).fetchall()
        order["order_items"] = [dict(i) for i in items]
        orders_list.append(order)
    db.close()

    return render_template(
        "orders.html",
        orders=orders_list,
        total_orders=len(orders_list),
        total_revenue=sum(o["total_price"] for o in orders_list),
    )


init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5000)