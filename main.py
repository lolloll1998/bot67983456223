import logging
import sqlite3
import datetime
import json
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, ContextTypes, filters

# Logging setup
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# === YOUR DATA ===
BOT_TOKEN = "8366585450:AAGoY_-J7SQh7pMtlEYeQvXwVmXFUChrgdY"
ADMIN_USER_ID = 7991318409

# === DATABASE SETUP ===
def init_database():
    conn = sqlite3.connect('poebot.db')
    c = conn.cursor()
    
    # Products - ADDED SECOND IMAGE FIELD
    c.execute('''CREATE TABLE IF NOT EXISTS products
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  name TEXT NOT NULL,
                  price REAL NOT NULL,
                  description TEXT,
                  image_id TEXT,
                  image_id2 TEXT,  -- ADDED SECOND IMAGE
                  quantity INTEGER DEFAULT 1,
                  active BOOLEAN DEFAULT 1,
                  map_coordinates TEXT,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Content (about us, contact, rules etc)
    c.execute('''CREATE TABLE IF NOT EXISTS content
                 (key TEXT PRIMARY KEY,
                  title TEXT NOT NULL,
                  content TEXT NOT NULL,
                  active BOOLEAN DEFAULT 1)''')
    
    # Payment settings
    c.execute('''CREATE TABLE IF NOT EXISTS payment_settings
                 (crypto_type TEXT PRIMARY KEY,
                  address TEXT NOT NULL,
                  blockchain TEXT NOT NULL,
                  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Discount codes
    c.execute('''CREATE TABLE IF NOT EXISTS discount_codes
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  code TEXT UNIQUE NOT NULL,
                  discount_percent INTEGER NOT NULL,
                  expires DATE,
                  active BOOLEAN DEFAULT 1,
                  used_count INTEGER DEFAULT 0,
                  max_uses INTEGER DEFAULT -1,
                  is_general BOOLEAN DEFAULT 1,
                  client_id INTEGER,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Orders
    c.execute('''CREATE TABLE IF NOT EXISTS orders
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  order_id TEXT UNIQUE NOT NULL,
                  client_id INTEGER NOT NULL,
                  product_id INTEGER NOT NULL,
                  status TEXT DEFAULT 'pending',
                  discount_code TEXT,
                  final_price REAL,
                  payment_source_address TEXT,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Shopping cart
    c.execute('''CREATE TABLE IF NOT EXISTS cart
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER NOT NULL,
                  product_id INTEGER NOT NULL,
                  quantity INTEGER DEFAULT 1,
                  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
    
    # Add default content (English)
    default_content = [
        ('about_us', 'ℹ️ About Us', 'We are a reliable store offering quality products.', 1),
        ('contact', '📞 Contact', '📧 Email: info@store.com\n📱 Phone: +1 234 567 890\n📍 Address: Example St 1, City', 1),
        ('website', '🌐 Website', 'https://www.ourstore.com', 1),
        ('rules', '📝 Rules', '1. Products shipped within 24h\n2. Returns within 14 days\n3. Customer service: Mon-Fri 9-18', 1),
        ('faq', '🔍 FAQ', 'Q: How fast do you ship?\nA: 1-2 business days\n\nQ: Do you ship internationally?\nA: Yes, worldwide', 1),
        ('success_message', '🎉 Thank you for your purchase!', 'Enjoy your product! We hope it brings you joy! ❤️', 1),
        ('welcome_message', '👋 Welcome', 'Hello! I am your store bot. Choose from the options below:', 1)
    ]
    
    c.executemany('''INSERT OR IGNORE INTO content (key, title, content, active)
                     VALUES (?, ?, ?, ?)''', default_content)
    
    # Check if payment settings already exist before inserting defaults
    existing_payments = c.execute('SELECT COUNT(*) FROM payment_settings').fetchone()[0]
    if existing_payments == 0:
        # Add default payment settings only if table is empty
        default_payments = [
            ('btc', 'bc1qxy2kgdygjrsqtzq2n0yrf2493p83kkfjhx0wlh', 'Bitcoin'),
            ('eth', '0x71C7656EC7ab88b098defB751B7401B5f6d8976F', 'Ethereum')
        ]
        
        c.executemany('''INSERT INTO payment_settings (crypto_type, address, blockchain)
                         VALUES (?, ?, ?)''', default_payments)
    
    conn.commit()
    conn.close()

# === ADMIN CHECK ===
def is_admin(user_id):
    return user_id == ADMIN_USER_ID

# === DATABASE FUNCTIONS ===
def get_db_connection():
    conn = sqlite3.connect('poebot.db')
    conn.row_factory = sqlite3.Row
    return conn

# === MAIN FUNCTIONS ===
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    
    # Load welcome message from database
    conn = get_db_connection()
    welcome_content = conn.execute('SELECT * FROM content WHERE key = ?', ('welcome_message',)).fetchone()
    conn.close()
    
    welcome_text = welcome_content['content'] if welcome_content else "Hello! 👋 I am your store bot.\n\nChoose from the options below:"
    
    keyboard = [
        [InlineKeyboardButton("🛍️ Browse Products", callback_data="view_products")],
        [InlineKeyboardButton("🛒 My Cart", callback_data="view_cart")],
        [InlineKeyboardButton("ℹ️ About Us", callback_data="about_us")],
        [InlineKeyboardButton("📞 Contact", callback_data="contact")],
        [InlineKeyboardButton("🌐 Website", callback_data="website")],
        [InlineKeyboardButton("📝 Rules", callback_data="rules")],
        [InlineKeyboardButton("🔍 FAQ", callback_data="faq")]
    ]
    
    if is_admin(user_id):
        keyboard.append([InlineKeyboardButton("🛠️ Admin Panel", callback_data="admin_panel")])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.message:
        await update.message.reply_text(welcome_text, reply_markup=reply_markup)
    else:
        await update.callback_query.edit_message_text(welcome_text, reply_markup=reply_markup)

# === PRODUCTS AND PURCHASE ===
async def show_products(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    conn = get_db_connection()
    products = conn.execute('SELECT * FROM products WHERE active = 1 AND quantity > 0').fetchall()
    conn.close()
    
    keyboard = []
    for product in products:
        button_text = f"{product['name']} - {product['price']}€"
        if product['quantity'] > 1:
            button_text += f" ({product['quantity']} pcs)"
        keyboard.append([InlineKeyboardButton(button_text, callback_data=f"product_{product['id']}")])
    
    if not keyboard:
        keyboard.append([InlineKeyboardButton("📦 Products out of stock", callback_data="empty")])
    
    keyboard.append([InlineKeyboardButton("🛒 View Cart", callback_data="view_cart")])
    keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="back_to_main")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text("🛍️ Our Products:", reply_markup=reply_markup)

async def show_product_detail(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.split("_")[1]
    
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    conn.close()
    
    if not product:
        await query.edit_message_text("❌ Product not found!")
        return
    
    context.user_data['selected_product'] = dict(product)
    context.user_data['selected_product_id'] = product_id
    
    keyboard = [
        [InlineKeyboardButton("💰 Buy Now", callback_data=f"buy_now_{product_id}")],
        [InlineKeyboardButton("🛒 Add to Cart", callback_data=f"add_to_cart_{product_id}")],
        [InlineKeyboardButton("🔙 Back to Products", callback_data="view_products")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    quantity_text = f"📦 Available: {product['quantity']} pcs\n\n" if product['quantity'] > 1 else ""
    
    message = f"🛍️ {product['name']}\n\n📝 {product['description']}\n💰 Price: {product['price']}€\n{quantity_text}"
    
    # SHOW ONLY TEXT - NO IMAGE (image sent only after payment)
    await query.edit_message_text(message, reply_markup=reply_markup)

# === SHOPPING CART SYSTEM ===
async def add_to_cart(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.split("_")[3]
    user_id = update.effective_user.id
    
    conn = get_db_connection()
    
    # Check if product is already in cart
    existing = conn.execute('SELECT * FROM cart WHERE user_id = ? AND product_id = ?', 
                           (user_id, product_id)).fetchone()
    
    if existing:
        conn.execute('UPDATE cart SET quantity = quantity + 1 WHERE user_id = ? AND product_id = ?', 
                    (user_id, product_id))
    else:
        conn.execute('INSERT INTO cart (user_id, product_id) VALUES (?, ?)', 
                    (user_id, product_id))
    
    conn.commit()
    conn.close()
    
    # FIXED: Removed show_alert for better user experience
    await query.answer("✅ Product added to cart!")

async def view_cart(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    
    conn = get_db_connection()
    cart_items = conn.execute('''SELECT cart.*, products.name, products.price, products.image_id 
                              FROM cart JOIN products ON cart.product_id = products.id 
                              WHERE cart.user_id = ?''', (user_id,)).fetchall()
    conn.close()
    
    if not cart_items:
        keyboard = [
            [InlineKeyboardButton("🛍️ Browse Products", callback_data="view_products")],
            [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text("🛒 Your cart is empty!", reply_markup=reply_markup)
        return
    
    total = 0
    message = "🛒 Your Cart:\n\n"
    
    for item in cart_items:
        item_total = item['price'] * item['quantity']
        total += item_total
        message += f"🛍️ {item['name']}\n"
        message += f"   💰 {item['price']}€ × {item['quantity']} = {item_total}€\n\n"
    
    message += f"💵 Total: {total}€"
    
    keyboard = [
        [InlineKeyboardButton("💰 Checkout All", callback_data="checkout_cart")],
        [InlineKeyboardButton("🗑️ Clear Cart", callback_data="clear_cart")],
        [InlineKeyboardButton("🛍️ Continue Shopping", callback_data="view_products")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ]
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await query.edit_message_text(message, reply_markup=reply_markup)

async def clear_cart(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    
    conn = get_db_connection()
    conn.execute('DELETE FROM cart WHERE user_id = ?', (user_id,))
    conn.commit()
    conn.close()
    
    keyboard = [
        [InlineKeyboardButton("🛍️ Browse Products", callback_data="view_products")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text("🗑️ Cart cleared!", reply_markup=reply_markup)

async def checkout_cart(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    user_id = update.effective_user.id
    
    conn = get_db_connection()
    cart_items = conn.execute('''SELECT cart.*, products.name, products.price, products.image_id 
                              FROM cart JOIN products ON cart.product_id = products.id 
                              WHERE cart.user_id = ?''', (user_id,)).fetchall()
    conn.close()
    
    if not cart_items:
        await query.edit_message_text("❌ Cart is empty!")
        return
    
    # Save cart contents
    context.user_data['cart_items'] = [dict(item) for item in cart_items]
    
    total = sum(item['price'] * item['quantity'] for item in cart_items)
    context.user_data['cart_total'] = total
    
    # NEW: Ask for discount code before payment
    await ask_discount_code(update, context, from_cart=True)

# === NEW: DISCOUNT CODE SYSTEM ===
async def ask_discount_code(update: Update, context: ContextTypes.DEFAULT_TYPE, from_cart=False) -> None:
    query = update.callback_query
    await query.answer()
    
    if from_cart:
        total = context.user_data.get('cart_total', 0)
        message = f"💰 Cart Total: {total}€\n\n"
    else:
        product = context.user_data.get('selected_product', {})
        message = f"🛍️ {product['name']}\n💰 Price: {product['price']}€\n\n"
    
    message += "Do you have a discount code? Enter it below or press 'No Code' to continue:"
    
    keyboard = [
        [InlineKeyboardButton("🚫 No Code", callback_data="no_discount_code")],
        [InlineKeyboardButton("🔙 Back", callback_data="view_cart" if from_cart else f"product_{context.user_data['selected_product_id']}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(message, reply_markup=reply_markup)
    context.user_data['waiting_discount_code'] = True
    context.user_data['discount_from_cart'] = from_cart

async def handle_discount_code_input(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Kliendi poolne discount code sisestus"""
    if context.user_data.get('waiting_discount_code'):
        discount_code = update.message.text.upper()
        from_cart = context.user_data.get('discount_from_cart', False)
        
        conn = get_db_connection()
        code_data = conn.execute('''SELECT * FROM discount_codes 
                                 WHERE code = ? AND active = 1 
                                 AND (expires IS NULL OR expires > DATE('now'))
                                 AND (max_uses = -1 OR used_count < max_uses)''', 
                                 (discount_code,)).fetchone()
        conn.close()
        
        if code_data:
            # Valid discount code
            discount_percent = code_data['discount_percent']
            
            if from_cart:
                original_total = context.user_data.get('cart_total', 0)
                discount_amount = original_total * (discount_percent / 100)
                discounted_total = original_total - discount_amount
                context.user_data['discounted_total'] = discounted_total
                context.user_data['discount_code'] = discount_code
                
                message = (f"🎫 Discount Applied!\n"
                          f"💰 Original: {original_total}€\n"
                          f"📊 Discount: {discount_percent}%\n"
                          f"💵 New Total: {discounted_total}€")
            else:
                product = context.user_data.get('selected_product', {})
                original_price = product['price']
                discount_amount = original_price * (discount_percent / 100)
                discounted_price = original_price - discount_amount
                context.user_data['discounted_price'] = discounted_price
                context.user_data['discount_code'] = discount_code
                
                message = (f"🎫 Discount Applied!\n"
                          f"💰 Original: {original_price}€\n"
                          f"📊 Discount: {discount_percent}%\n"
                          f"💵 New Price: {discounted_price}€")
            
            keyboard = [[InlineKeyboardButton("✅ Continue to Payment", callback_data="proceed_to_payment")]]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(message, reply_markup=reply_markup)
            
        else:
            # Invalid discount code
            await update.message.reply_text("❌ Invalid or expired discount code. Please try again or press 'No Code':")
            return
        
        context.user_data['waiting_discount_code'] = False

async def no_discount_code(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    context.user_data['waiting_discount_code'] = False
    context.user_data['discount_code'] = None
    
    from_cart = context.user_data.get('discount_from_cart', False)
    await show_payment_options(update, context, from_cart=from_cart)

async def proceed_to_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    from_cart = context.user_data.get('discount_from_cart', False)
    await show_payment_options(update, context, from_cart=from_cart)

# === PAYMENT SYSTEM ===
async def buy_now(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.split("_")[2]
    
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    conn.close()
    
    context.user_data['selected_product'] = dict(product)
    context.user_data['selected_product_id'] = product_id
    
    # NEW: Ask for discount code first
    await ask_discount_code(update, context, from_cart=False)

async def show_payment_options(update: Update, context: ContextTypes.DEFAULT_TYPE, from_cart=False) -> None:
    query = update.callback_query
    await query.answer()
    
    conn = get_db_connection()
    payments = conn.execute('SELECT * FROM payment_settings').fetchall()
    conn.close()
    
    keyboard = []
    for payment in payments:
        name = {
            'btc': '₿ Bitcoin',
            'eth': 'Ξ Ethereum',
            'sol': '◎ Solana',
            'ltc': '💎 Litecoin',
            'usdt': '💵 USDT'
        }.get(payment['crypto_type'], payment['crypto_type'].upper())
        
        keyboard.append([InlineKeyboardButton(name, callback_data=f"payment_{payment['crypto_type']}")])
    
    if from_cart:
        # Use discounted total if available
        total = context.user_data.get('discounted_total') or context.user_data.get('cart_total', 0)
        discount_code = context.user_data.get('discount_code')
        discount_text = f"\n🎫 Discount: {discount_code}" if discount_code else ""
        
        await query.edit_message_text(
            f"💰 Total: {total}€{discount_text}\n\n"
            f"Choose payment method:",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    else:
        product = context.user_data.get('selected_product', {})
        # Use discounted price if available
        price = context.user_data.get('discounted_price') or product['price']
        discount_code = context.user_data.get('discount_code')
        discount_text = f"\n🎫 Discount: {discount_code}" if discount_code else ""
        
        await query.edit_message_text(
            f"💳 Choose payment method:\n\n"
            f"🛍️ {product['name']}\n"
            f"💰 Price: {price}€{discount_text}",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

async def show_payment_details(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    crypto_type = query.data.replace("payment_", "")
    
    # Check if cart or single product
    from_cart = 'cart_items' in context.user_data
    
    if from_cart:
        cart_items = context.user_data['cart_items']
        # Use discounted total if available
        total = context.user_data.get('discounted_total') or context.user_data.get('cart_total', 0)
        products_text = "\n".join([f"• {item['name']} x {item['quantity']}" for item in cart_items])
        message = f"🛍️ Order Contents:\n{products_text}\n💰 Total: {total}€"
    else:
        product = context.user_data.get('selected_product', {})
        # Use discounted price if available
        price = context.user_data.get('discounted_price') or product['price']
        message = f"🛍️ Product: {product['name']}\n💰 Price: {price}€"
    
    # Add discount info if available
    discount_code = context.user_data.get('discount_code')
    if discount_code:
        message += f"\n🎫 Discount Code: {discount_code}"
    
    conn = get_db_connection()
    payment = conn.execute('SELECT * FROM payment_settings WHERE crypto_type = ?', (crypto_type,)).fetchone()
    conn.close()
    
    if not payment:
        await query.edit_message_text("❌ Selected payment method not available!")
        return
    
    # Save payment info
    context.user_data['payment_method'] = crypto_type
    context.user_data['payment_address'] = payment['address']
    
    await query.edit_message_text(
        f"💳 **PAYMENT DETAILS**\n\n"
        f"{message}\n"
        f"⛓️ Blockchain: {payment['blockchain']}\n\n"
        f"📧 **SEND PAYMENT TO ADDRESS:**\n"
        f"`{payment['address']}`\n\n"
        f"⚠️ **IMPORTANT:**\n"
        f"• Send exactly {total if from_cart else price}€ worth of {crypto_type.upper()}\n"
        f"• Copy address exactly\n\n"
        f"After payment, click the button below:",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("✅ PAYMENT MADE", callback_data="confirm_payment")
        ], [
            InlineKeyboardButton("🔙 Back to Payment Methods", callback_data="show_payment_options")
        ]])
    )

async def confirm_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "🔍 **PAYMENT CONFIRMATION**\n\n"
        "Please enter the payment source address (where you sent from):\n\n"
        "⚠️ **IMPORTANT:** This helps us identify your payment and link it to your order!\n\n"
        "Example: `1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa`",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back", callback_data="show_payment_options")
        ]])
    )
    context.user_data['waiting_payment_source'] = True

# === PAYMENT APPROVAL BY ADMIN ===
async def admin_approve_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    order_id = query.data.replace("approve_", "")
    
    # Confirmation prompt
    keyboard = [
        [
            InlineKeyboardButton("✅ YES, confirm payment", callback_data=f"confirm_approve_{order_id}"),
            InlineKeyboardButton("❌ NO, cancel", callback_data=f"cancel_approve_{order_id}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"🔍 **CONFIRMATION**\n\n"
        f"Are you sure you want to approve this payment?\n\n"
        f"🆔 Order ID: {order_id}",
        reply_markup=reply_markup
    )

async def confirm_approve_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    order_id = query.data.replace("confirm_approve_", "")
    
    conn = get_db_connection()
    
    # Find order (or orders for cart)
    if '_' in order_id:
        # Cart order - all orders with same prefix
        base_order_id = order_id.split('_')[0]
        orders = conn.execute('SELECT * FROM orders WHERE order_id LIKE ?', (f"{base_order_id}%",)).fetchall()
    else:
        # Single order
        orders = conn.execute('SELECT * FROM orders WHERE order_id = ?', (order_id,)).fetchall()
    
    if not orders:
        await query.edit_message_text("❌ Order not found!")
        return
    
    # Update all orders status
    for order in orders:
        conn.execute('UPDATE orders SET status = ? WHERE order_id = ?', ('completed', order['order_id']))
        
        # Reduce product quantity
        product = conn.execute('SELECT * FROM products WHERE id = ?', (order['product_id'],)).fetchone()
        new_quantity = product['quantity'] - 1
        
        if new_quantity <= 0:
            conn.execute('UPDATE products SET quantity = 0, active = 0 WHERE id = ?', (product['id'],))
        else:
            conn.execute('UPDATE products SET quantity = ? WHERE id = ?', (new_quantity, product['id']))
    
    conn.commit()
    
    # Send images and message to client (IMAGES SENT ONLY HERE) - PARANDATUD
    client_id = orders[0]['client_id']
    
    try:
        success_content = conn.execute('SELECT * FROM content WHERE key = ?', ('success_message',)).fetchone()
        
        for order in orders:
            product = conn.execute('SELECT * FROM products WHERE id = ?', (order['product_id'],)).fetchone()
            
            if product:
                caption = f"🛍️ {product['name']}\n📝 {product['description']}\n\n{success_content['content']}"
                
                # Add map coordinates if available
                if product['map_coordinates']:
                    caption += f"\n\n📍 Location: {product['map_coordinates']}"
                
                # PARANDATUD: SEND BOTH IMAGES IF AVAILABLE - LISATUD NULL KONTROLL
                images_sent = 0
                
                # Kontrolli esimene pilt
                if product['image_id'] and product['image_id'].strip() and product['image_id'] != 'None':
                    try:
                        await context.bot.send_photo(
                            chat_id=client_id,
                            photo=product['image_id'],
                            caption=caption if images_sent == 0 else None
                        )
                        images_sent += 1
                    except Exception as e:
                        logger.error(f"Error sending first image: {e}")
                        # Jätka ilma pildita
                
                # Kontrolli teine pilt
                if product['image_id2'] and product['image_id2'].strip() and product['image_id2'] != 'None':
                    try:
                        await context.bot.send_photo(
                            chat_id=client_id,
                            photo=product['image_id2'],
                            caption=caption if images_sent == 0 else None
                        )
                        images_sent += 1
                    except Exception as e:
                        logger.error(f"Error sending second image: {e}")
                        # Jätka ilma pildita
                
                # If no images were sent, send text message
                if images_sent == 0:
                    await context.bot.send_message(
                        chat_id=client_id,
                        text=caption
                    )
        
    except Exception as e:
        logger.error(f"Error notifying client: {e}")
        # Saada vähemalt tekst sõnum
        try:
            await context.bot.send_message(
                chat_id=client_id,
                text=f"✅ Your payment has been confirmed! Order ID: {order_id}"
            )
        except Exception as e2:
            logger.error(f"Error sending fallback message: {e2}")
    
    conn.close()
    
    # Notify admin
    await query.edit_message_text(
        f"✅ PAYMENT APPROVED!\n\n"
        f"🆔 Order ID: {order_id}\n"
        f"👤 Products and message sent to client\n"
        f"⏰ Approved: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}"
    )

async def cancel_approve_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text("❌ Payment approval cancelled.")

async def admin_reject_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    order_id = query.data.replace("reject_", "")
    
    # Confirmation prompt
    keyboard = [
        [
            InlineKeyboardButton("✅ YES, reject payment", callback_data=f"confirm_reject_{order_id}"),
            InlineKeyboardButton("❌ NO, cancel", callback_data=f"cancel_reject_{order_id}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"🔍 **CONFIRMATION**\n\n"
        f"Are you sure you want to reject this payment?\n\n"
        f"🆔 Order ID: {order_id}",
        reply_markup=reply_markup
    )

async def confirm_reject_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    order_id = query.data.replace("confirm_reject_", "")
    
    conn = get_db_connection()
    conn.execute('UPDATE orders SET status = ? WHERE order_id = ?', ('rejected', order_id))
    conn.commit()
    conn.close()
    
    await query.edit_message_text(
        f"❌ PAYMENT REJECTED!\n\n"
        f"🆔 Order ID: {order_id}\n"
        f"⏰ Rejected: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}\n"
        f"Client will be notified that payment was not visible."
    )

async def cancel_reject_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text("❌ Payment rejection cancelled.")

# === ADMIN PANEL ===
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("❌ No access!") if update.message else await update.callback_query.answer("❌ No access!")
        return
    
    query = update.callback_query
    if query:
        await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("📦 Product Management", callback_data="admin_products")],
        [InlineKeyboardButton("📝 Content Management", callback_data="admin_content")],
        [InlineKeyboardButton("💳 Payment Settings", callback_data="admin_payments")],
        [InlineKeyboardButton("🎫 Discount Codes", callback_data="admin_discounts")],
        [InlineKeyboardButton("📊 Statistics", callback_data="admin_stats")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.message:
        await update.message.reply_text("🛠️ Admin Panel:", reply_markup=reply_markup)
    else:
        await query.edit_message_text("🛠️ Admin Panel:", reply_markup=reply_markup)

# === PRODUCT MANAGEMENT ===
async def admin_products(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    conn = get_db_connection()
    products = conn.execute('SELECT * FROM products ORDER BY id').fetchall()
    conn.close()
    
    keyboard = []
    for product in products:
        status = "✅" if product['active'] else "❌"
        button_text = f"{status} {product['name']} - {product['price']}€"
        keyboard.append([InlineKeyboardButton(button_text, callback_data=f"admin_edit_product_{product['id']}")])
    
    keyboard.extend([
        [InlineKeyboardButton("➕ Add New Product", callback_data="admin_add_product")],
        [InlineKeyboardButton("🔙 Back to Admin Panel", callback_data="admin_panel")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "📦 Product Management:\n\n"
        "Click on product to edit its settings:",
        reply_markup=reply_markup
    )

async def admin_edit_product(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("admin_edit_product_", "")
    
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    conn.close()
    
    if not product:
        await query.edit_message_text("❌ Product not found!")
        return
    
    status = "✅ Active" if product['active'] else "❌ Inactive"
    images_info = f"🖼️ Images: {1 if product['image_id'] else 0}{' + 1' if product['image_id2'] else ''}"
    
    message = (
        f"📦 Product: {product['name']}\n"
        f"💰 Price: {product['price']}€\n"
        f"📝 Description: {product['description']}\n"
        f"📦 Quantity: {product['quantity']}\n"
        f"📍 Coordinates: {product['map_coordinates'] or 'Not set'}\n"
        f"🎯 Status: {status}\n"
        f"{images_info}"
    )
    
    keyboard = [
        [InlineKeyboardButton("✏️ Edit Name", callback_data=f"edit_name_{product_id}")],
        [InlineKeyboardButton("💰 Edit Price", callback_data=f"edit_price_{product_id}")],
        [InlineKeyboardButton("📝 Edit Description", callback_data=f"edit_desc_{product_id}")],
        [InlineKeyboardButton("📦 Edit Quantity", callback_data=f"edit_quantity_{product_id}")],
        [InlineKeyboardButton("📍 Edit Coordinates", callback_data=f"edit_coords_{product_id}")],
        [InlineKeyboardButton("🖼️ Add/Replace Image 1", callback_data=f"edit_image1_{product_id}")],
        [InlineKeyboardButton("🖼️ Add/Replace Image 2", callback_data=f"edit_image2_{product_id}")],
        [InlineKeyboardButton("🔄 Toggle Active", callback_data=f"toggle_active_{product_id}")],
        [InlineKeyboardButton("🗑️ Delete Product", callback_data=f"delete_product_{product_id}")],
        [InlineKeyboardButton("🔙 Back to Products", callback_data="admin_products")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(message, reply_markup=reply_markup)

# === PRODUCT EDITING FUNCTIONS ===
async def edit_product_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("edit_name_", "")
    context.user_data['editing_product_id'] = product_id
    context.user_data['editing_field'] = 'name'
    
    await query.edit_message_text(
        "Enter new product name:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back", callback_data=f"admin_edit_product_{product_id}")
        ]])
    )

async def edit_product_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("edit_price_", "")
    context.user_data['editing_product_id'] = product_id
    context.user_data['editing_field'] = 'price'
    
    await query.edit_message_text(
        "Enter new product price (example: 25.00):",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back", callback_data=f"admin_edit_product_{product_id}")
        ]])
    )

async def edit_product_description(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("edit_desc_", "")
    context.user_data['editing_product_id'] = product_id
    context.user_data['editing_field'] = 'description'
    
    await query.edit_message_text(
        "Enter new product description:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back", callback_data=f"admin_edit_product_{product_id}")
        ]])
    )

async def edit_product_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("edit_quantity_", "")
    context.user_data['editing_product_id'] = product_id
    context.user_data['editing_field'] = 'quantity'
    
    await query.edit_message_text(
        "Enter new product quantity:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back", callback_data=f"admin_edit_product_{product_id}")
        ]])
    )

async def edit_product_coordinates(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("edit_coords_", "")
    context.user_data['editing_product_id'] = product_id
    context.user_data['editing_field'] = 'coordinates'
    
    await query.edit_message_text(
        "Enter new map coordinates (or 'none' to remove):",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back", callback_data=f"admin_edit_product_{product_id}")
        ]])
    )

async def edit_product_image1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("edit_image1_", "")
    context.user_data['editing_product_id'] = product_id
    context.user_data['editing_field'] = 'image1'
    
    await query.edit_message_text(
        "Send new image for product (first image):",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back", callback_data=f"admin_edit_product_{product_id}")
        ]])
    )

async def edit_product_image2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("edit_image2_", "")
    context.user_data['editing_product_id'] = product_id
    context.user_data['editing_field'] = 'image2'
    
    await query.edit_message_text(
        "Send new image for product (second image):",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back", callback_data=f"admin_edit_product_{product_id}")
        ]])
    )

async def toggle_product_active(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("toggle_active_", "")
    
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    new_status = 0 if product['active'] else 1
    
    conn.execute('UPDATE products SET active = ? WHERE id = ?', (new_status, product_id))
    conn.commit()
    conn.close()
    
    status_text = "activated" if new_status else "deactivated"
    await query.answer(f"Product {status_text}!")
    await admin_edit_product(update, context)

# NEW: PRODUCT DELETION FUNCTIONALITY
async def delete_product(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("delete_product_", "")
    
    conn = get_db_connection()
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    conn.close()
    
    if not product:
        await query.edit_message_text("❌ Product not found!")
        return
    
    keyboard = [
        [
            InlineKeyboardButton("✅ YES, delete", callback_data=f"confirm_delete_{product_id}"),
            InlineKeyboardButton("❌ NO, cancel", callback_data=f"admin_edit_product_{product_id}")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"🗑️ **DELETE CONFIRMATION**\n\n"
        f"Are you sure you want to delete this product?\n\n"
        f"📦 {product['name']}\n"
        f"💰 {product['price']}€\n\n"
        f"⚠️ **This action cannot be undone!**",
        reply_markup=reply_markup
    )

async def confirm_delete_product(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    product_id = query.data.replace("confirm_delete_", "")
    
    conn = get_db_connection()
    
    # Get product name for confirmation message
    product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
    
    # Delete the product
    conn.execute('DELETE FROM products WHERE id = ?', (product_id,))
    conn.commit()
    conn.close()
    
    await query.edit_message_text(
        f"🗑️ Product deleted!\n\n"
        f"📦 {product['name']}\n"
        f"💰 {product['price']}€\n\n"
        f"Product has been permanently removed from the database."
    )

async def admin_add_product_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "Enter product name:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
        ]])
    )
    context.user_data['admin_mode'] = 'adding_product_name'

# === PRODUCT ADDING PROCESS - UPDATED FOR SECOND IMAGE ===
async def handle_product_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_product_name':
        product_name = update.message.text
        context.user_data['new_product'] = {'name': product_name}
        context.user_data['admin_mode'] = 'adding_product_price'
        
        await update.message.reply_text(
            f"✅ Name: {product_name}\n\n"
            f"Enter product price (example: 25.00):",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
            ]])
        )

async def handle_product_price(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_product_price':
        try:
            price = float(update.message.text)
            context.user_data['new_product']['price'] = price
            context.user_data['admin_mode'] = 'adding_product_description'
            
            await update.message.reply_text(
                f"✅ Price: {price}€\n\n"
                f"Enter product description:",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
                ]])
            )
        except ValueError:
            await update.message.reply_text("❌ Invalid price! Enter a number (example: 25.00):")

async def handle_product_description(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_product_description':
        description = update.message.text
        context.user_data['new_product']['description'] = description
        context.user_data['admin_mode'] = 'adding_product_quantity'
        
        await update.message.reply_text(
            f"✅ Description: {description}\n\n"
            f"Enter product quantity (example: 5):",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
            ]])
        )

# PARANDATUD: Product quantity handler
async def handle_product_quantity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_product_quantity':
        try:
            quantity = int(update.message.text)
            product_data = context.user_data['new_product']
            
            # Save product to database
            conn = get_db_connection()
            conn.execute('''INSERT INTO products (name, price, description, quantity, active)
                         VALUES (?, ?, ?, ?, ?)''',
                         (product_data['name'], product_data['price'], 
                          product_data['description'], quantity, 1))
            product_id = conn.lastrowid
            conn.commit()
            conn.close()
            
            context.user_data['current_product_id'] = product_id
            context.user_data['admin_mode'] = 'adding_product_image1'
            
            await update.message.reply_text(
                f"✅ Quantity: {quantity}\n\n"
                f"🎉 Product added!\n\n"
                f"Now send the first product image:",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
                ]])
            )
            
        except ValueError:
            await update.message.reply_text("❌ Invalid quantity! Enter a whole number (example: 5):")

# === KÕIGEPEALT DEFINEERI PILTIDE FUNKTSIOONID ===

async def handle_product_image1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Esimese pildi lisamine tootele"""
    if context.user_data.get('admin_mode') == 'adding_product_image1' and update.message.photo:
        product_id = context.user_data.get('current_product_id')
        photo_id = update.message.photo[-1].file_id
        
        conn = get_db_connection()
        conn.execute('UPDATE products SET image_id = ? WHERE id = ?', (photo_id, product_id))
        conn.commit()
        conn.close()
        
        await update.message.reply_text(
            "✅ First image saved!\n\n"
            "Would you like to add a second image?\n"
            "Send 'yes' to add second image or 'no' to skip:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
            ]])
        )
        context.user_data['admin_mode'] = 'adding_product_image2_choice'

async def handle_product_image2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Teise pildi lisamine tootele"""
    if context.user_data.get('admin_mode') == 'adding_product_image2' and update.message.photo:
        product_id = context.user_data.get('current_product_id')
        photo_id = update.message.photo[-1].file_id
        
        conn = get_db_connection()
        conn.execute('UPDATE products SET image_id2 = ? WHERE id = ?', (photo_id, product_id))
        conn.commit()
        conn.close()
        
        await update.message.reply_text(
            "✅ Second image saved!\n\n"
            "Now you can add map coordinates (optional).\n"
            "Enter coordinates in format:\n"
            "`59.4370, 24.7536`\n\n"
            "Or send 'skip' to skip.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
            ]])
        )
        context.user_data['admin_mode'] = 'adding_product_coordinates'

async def handle_edit_image1(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Esimese pildi muutmise handler"""
    if update.message.photo:
        product_id = context.user_data.get('editing_product_id')
        photo_id = update.message.photo[-1].file_id
        
        conn = get_db_connection()
        conn.execute('UPDATE products SET image_id = ? WHERE id = ?', (photo_id, product_id))
        conn.commit()
        conn.close()
        
        await update.message.reply_text("✅ First image updated!")
        # Clear editing state
        if 'editing_product_id' in context.user_data:
            del context.user_data['editing_product_id']
        if 'editing_field' in context.user_data:
            del context.user_data['editing_field']

async def handle_edit_image2(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Teise pildi muutmise handler"""
    if update.message.photo:
        product_id = context.user_data.get('editing_product_id')
        photo_id = update.message.photo[-1].file_id
        
        conn = get_db_connection()
        conn.execute('UPDATE products SET image_id2 = ? WHERE id = ?', (photo_id, product_id))
        conn.commit()
        conn.close()
        
        await update.message.reply_text("✅ Second image updated!")
        # Clear editing state
        if 'editing_product_id' in context.user_data:
            del context.user_data['editing_product_id']
        if 'editing_field' in context.user_data:
            del context.user_data['editing_field']

async def handle_image2_choice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Teise pildi küsimise handler"""
    if context.user_data.get('admin_mode') == 'adding_product_image2_choice':
        text = update.message.text.lower()
        
        if text in ['yes', 'y', 'jah', 'ja']:
            context.user_data['admin_mode'] = 'adding_product_image2'
            await update.message.reply_text(
                "Please send the second product image:",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
                ]])
            )
        elif text in ['no', 'n', 'ei']:
            context.user_data['admin_mode'] = 'adding_product_coordinates'
            await update.message.reply_text(
                "No second image added.\n\n"
                "Now you can add map coordinates (optional).\n"
                "Enter coordinates in format:\n"
                "`59.4370, 24.7536`\n\n"
                "Or send 'skip' to skip.",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Back to Product Management", callback_data="admin_products")
                ]])
            )
        else:
            await update.message.reply_text("Please send 'yes' to add second image or 'no' to skip:")

# === NÜÜD DEFINEERI PILDIHANDLER, MIS KASUTAB ÜLEVALOLEVAID FUNKTSIOONE ===

async def handle_product_image(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Ühendatud pildihandler kõikidele piltidele"""
    if not update.message.photo:
        return
        
    admin_mode = context.user_data.get('admin_mode')
    editing_field = context.user_data.get('editing_field')
    
    # Toote lisamise protsess
    if admin_mode == 'adding_product_image1':
        await handle_product_image1(update, context)
    elif admin_mode == 'adding_product_image2':
        await handle_product_image2(update, context)
    # Olemasoleva toote muutmine
    elif editing_field == 'image1':
        await handle_edit_image1(update, context)
    elif editing_field == 'image2':
        await handle_edit_image2(update, context)

async def handle_product_coordinates(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_product_coordinates':
        coordinates = update.message.text
        
        if coordinates.lower() != 'skip':
            product_id = context.user_data.get('current_product_id')
            
            conn = get_db_connection()
            conn.execute('UPDATE products SET map_coordinates = ? WHERE id = ?', (coordinates, product_id))
            conn.commit()
            conn.close()
            
            message = f"📍 Coordinates saved: {coordinates}"
        else:
            message = "📍 No coordinates added."
        
        # Get final product info
        product_id = context.user_data.get('current_product_id')
        conn = get_db_connection()
        product = conn.execute('SELECT * FROM products WHERE id = ?', (product_id,)).fetchone()
        conn.close()
        
        images_count = sum(1 for img in [product['image_id'], product['image_id2']] if img)
        
        await update.message.reply_text(
            f"🎉 Product added completely!\n{message}\n\n"
            f"📦 {product['name']}\n"
            f"💰 {product['price']}€\n"
            f"🖼️ {images_count} image(s) attached\n\n"
            f"Product is now available to clients.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("📦 To Product Management", callback_data="admin_products"),
                InlineKeyboardButton("🛠️ To Admin Panel", callback_data="admin_panel")
            ]])
        )
        
        # Reset state
        context.user_data['admin_mode'] = None
        context.user_data['current_product_id'] = None
        context.user_data['new_product'] = None

# === PRODUCT FIELD EDITING HANDLER - PARANDATUD ===
async def handle_product_field_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Toote väljade muutmise handler"""
    if 'editing_product_id' in context.user_data and 'editing_field' in context.user_data:
        product_id = context.user_data['editing_product_id']
        field = context.user_data['editing_field']
        new_value = update.message.text
        
        conn = get_db_connection()
        
        try:
            if field == 'name':
                conn.execute('UPDATE products SET name = ? WHERE id = ?', (new_value, product_id))
                message = "✅ Product name updated!"
            elif field == 'price':
                try:
                    price = float(new_value)
                    conn.execute('UPDATE products SET price = ? WHERE id = ?', (price, product_id))
                    message = "✅ Product price updated!"
                except ValueError:
                    await update.message.reply_text("❌ Invalid price! Enter a number:")
                    return
            elif field == 'description':
                conn.execute('UPDATE products SET description = ? WHERE id = ?', (new_value, product_id))
                message = "✅ Product description updated!"
            elif field == 'quantity':
                try:
                    quantity = int(new_value)
                    conn.execute('UPDATE products SET quantity = ? WHERE id = ?', (quantity, product_id))
                    message = "✅ Product quantity updated!"
                except ValueError:
                    await update.message.reply_text("❌ Invalid quantity! Enter a whole number:")
                    return
            elif field == 'coordinates':
                if new_value.lower() == 'none':
                    conn.execute('UPDATE products SET map_coordinates = NULL WHERE id = ?', (product_id,))
                    message = "✅ Coordinates removed!"
                else:
                    conn.execute('UPDATE products SET map_coordinates = ? WHERE id = ?', (new_value, product_id))
                    message = "✅ Coordinates updated!"
            
            conn.commit()
            await update.message.reply_text(message)
            
        except Exception as e:
            logger.error(f"Error updating product field: {e}")
            await update.message.reply_text("❌ Error updating product!")
        finally:
            conn.close()
        
        # Clear editing state
        if 'editing_product_id' in context.user_data:
            del context.user_data['editing_product_id']
        if 'editing_field' in context.user_data:
            del context.user_data['editing_field']

# === PAYMENT SETTINGS ===
async def admin_payments(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    conn = get_db_connection()
    payments = conn.execute('SELECT * FROM payment_settings').fetchall()
    conn.close()
    
    message = "💳 Payment Settings:\n\n"
    keyboard = []
    
    for payment in payments:
        name = {
            'btc': '₿ Bitcoin',
            'eth': 'Ξ Ethereum', 
            'sol': '◎ Solana',
            'ltc': '💎 Litecoin',
            'usdt': '💵 USDT'
        }.get(payment['crypto_type'], payment['crypto_type'].upper())
        
        message += f"{name}:\n`{payment['address']}`\n\n"
        keyboard.append([
            InlineKeyboardButton(f"✏️ Edit {name}", callback_data=f"edit_payment_{payment['crypto_type']}"),
            InlineKeyboardButton(f"🗑️ Remove {name}", callback_data=f"remove_payment_{payment['crypto_type']}")
        ])
    
    keyboard.append([InlineKeyboardButton("➕ Add New Crypto", callback_data="add_new_crypto")])
    keyboard.append([InlineKeyboardButton("🔙 Back to Admin Panel", callback_data="admin_panel")])
    keyboard.append([InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(message, reply_markup=reply_markup, parse_mode="Markdown")

async def edit_payment_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    crypto_type = query.data.replace("edit_payment_", "")
    
    conn = get_db_connection()
    payment = conn.execute('SELECT * FROM payment_settings WHERE crypto_type = ?', (crypto_type,)).fetchone()
    conn.close()
    
    context.user_data['editing_payment'] = crypto_type
    
    name = {
        'btc': 'Bitcoin',
        'eth': 'Ethereum',
        'sol': 'Solana', 
        'ltc': 'Litecoin',
        'usdt': 'USDT'
    }.get(crypto_type, crypto_type.upper())
    
    await query.edit_message_text(
        f"✏️ Edit {name} address:\n\n"
        f"Current address:\n`{payment['address']}`\n\n"
        f"Enter new address:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back to Payment Settings", callback_data="admin_payments")
        ]])
    )

async def remove_payment_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    crypto_type = query.data.replace("remove_payment_", "")
    
    name = {
        'btc': 'Bitcoin',
        'eth': 'Ethereum',
        'sol': 'Solana', 
        'ltc': 'Litecoin',
        'usdt': 'USDT'
    }.get(crypto_type, crypto_type.upper())
    
    keyboard = [
        [
            InlineKeyboardButton("✅ YES, remove", callback_data=f"confirm_remove_{crypto_type}"),
            InlineKeyboardButton("❌ NO, cancel", callback_data="admin_payments")
        ]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"🔍 **CONFIRMATION**\n\n"
        f"Are you sure you want to remove {name} as payment method?\n\n"
        f"⚠️ This action cannot be undone!",
        reply_markup=reply_markup
    )

async def confirm_remove_payment(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    crypto_type = query.data.replace("confirm_remove_", "")
    
    name = {
        'btc': 'Bitcoin',
        'eth': 'Ethereum',
        'sol': 'Solana', 
        'ltc': 'Litecoin',
        'usdt': 'USDT'
    }.get(crypto_type, crypto_type.upper())
    
    conn = get_db_connection()
    conn.execute('DELETE FROM payment_settings WHERE crypto_type = ?', (crypto_type,))
    conn.commit()
    conn.close()
    
    await query.edit_message_text(
        f"🗑️ {name} removed from payment methods!\n\n"
        f"This payment method is no longer available to clients."
    )

async def add_new_crypto(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "➕ Add new cryptocurrency:\n\n"
        "Enter currency code (btc, eth, sol, ltc, usdt):",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back to Payment Settings", callback_data="admin_payments")
        ]])
    )
    context.user_data['admin_mode'] = 'adding_crypto_type'

# === CRYPTO ADDING PROCESS ===
async def handle_crypto_type(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_crypto_type':
        crypto_type = update.message.text.lower()
        context.user_data['new_crypto'] = {'type': crypto_type}
        context.user_data['admin_mode'] = 'adding_crypto_address'
        
        await update.message.reply_text(
            f"✅ Crypto: {crypto_type.upper()}\n\n"
            f"Enter address:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back to Payment Settings", callback_data="admin_payments")
            ]])
        )

async def handle_crypto_address(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_crypto_address':
        address = update.message.text
        context.user_data['new_crypto']['address'] = address
        context.user_data['admin_mode'] = 'adding_crypto_blockchain'
        
        await update.message.reply_text(
            f"✅ Address: {address}\n\n"
            f"Enter blockchain (example: Bitcoin, Ethereum):",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back to Payment Settings", callback_data="admin_payments")
            ]])
        )

async def handle_crypto_blockchain(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_crypto_blockchain':
        blockchain = update.message.text
        crypto_data = context.user_data['new_crypto']
        
        conn = get_db_connection()
        conn.execute('INSERT OR REPLACE INTO payment_settings (crypto_type, address, blockchain) VALUES (?, ?, ?)',
                    (crypto_data['type'], crypto_data['address'], blockchain))
        conn.commit()
        conn.close()
        
        await update.message.reply_text(f"✅ {crypto_data['type'].upper()} added to payment methods!")
        context.user_data['admin_mode'] = None
        context.user_data['new_crypto'] = None

async def handle_payment_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if 'editing_payment' in context.user_data:
        crypto_type = context.user_data['editing_payment']
        new_address = update.message.text
        
        conn = get_db_connection()
        conn.execute('UPDATE payment_settings SET address = ?, updated_at = CURRENT_TIMESTAMP WHERE crypto_type = ?', 
                    (new_address, crypto_type))
        conn.commit()
        conn.close()
        
        await update.message.reply_text(f"✅ {crypto_type.upper()} address updated!")
        del context.user_data['editing_payment']

# === STATISTICS ===
async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    conn = get_db_connection()
    
    # Product statistics
    products_count = conn.execute('SELECT COUNT(*) FROM products').fetchone()[0]
    active_products = conn.execute('SELECT COUNT(*) FROM products WHERE active = 1 AND quantity > 0').fetchone()[0]
    
    # Order statistics
    total_orders = conn.execute('SELECT COUNT(*) FROM orders').fetchone()[0]
    completed_orders = conn.execute('SELECT COUNT(*) FROM orders WHERE status = "completed"').fetchone()[0]
    pending_orders = conn.execute('SELECT COUNT(*) FROM orders WHERE status = "pending"').fetchone()[0]
    
    # Discount code statistics
    total_codes = conn.execute('SELECT COUNT(*) FROM discount_codes').fetchone()[0]
    active_codes = conn.execute('SELECT COUNT(*) FROM discount_codes WHERE active = 1').fetchone()[0]
    
    # Cart statistics
    cart_items = conn.execute('SELECT COUNT(*) FROM cart').fetchone()[0]
    
    conn.close()
    
    message = (
        f"📊 STORE STATISTICS\n\n"
        f"🛍️ PRODUCTS:\n"
        f"• All products: {products_count}\n"
        f"• Active products: {active_products}\n\n"
        f"📦 ORDERS:\n"
        f"• All orders: {total_orders}\n"
        f"• Completed: {completed_orders}\n"
        f"• Pending: {pending_orders}\n\n"
        f"🛒 CARTS:\n"
        f"• Products in carts: {cart_items}\n\n"
        f"🎫 DISCOUNT CODES:\n"
        f"• All codes: {total_codes}\n"
        f"• Active: {active_codes}"
    )
    
    keyboard = [
        [InlineKeyboardButton("🔙 Back to Admin Panel", callback_data="admin_panel")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(message, reply_markup=reply_markup)

# === CONTENT MANAGEMENT ===
async def admin_content(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("👋 Welcome Message", callback_data="admin_edit_welcome_message")],
        [InlineKeyboardButton("ℹ️ About Us", callback_data="admin_edit_about_us")],
        [InlineKeyboardButton("📞 Contact", callback_data="admin_edit_contact")],
        [InlineKeyboardButton("🌐 Website", callback_data="admin_edit_website")],
        [InlineKeyboardButton("📝 Rules", callback_data="admin_edit_rules")],
        [InlineKeyboardButton("🔍 FAQ", callback_data="admin_edit_faq")],
        [InlineKeyboardButton("🎉 Success Message", callback_data="admin_edit_success_message")],
        [InlineKeyboardButton("🔙 Back to Admin Panel", callback_data="admin_panel")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        "📝 Content Management:\n\n"
        "Select page to edit content:",
        reply_markup=reply_markup
    )

async def admin_edit_content_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    content_key = query.data.replace("admin_edit_", "")
    
    conn = get_db_connection()
    content = conn.execute('SELECT * FROM content WHERE key = ?', (content_key,)).fetchone()
    conn.close()
    
    context.user_data['editing_content'] = content_key
    
    await query.edit_message_text(
        f"✏️ Edit '{content['title']}':\n\n"
        f"Current content:\n{content['content']}\n\n"
        f"Enter new content:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back to Content Management", callback_data="admin_content")
        ]])
    )

# FIXED: Added separate handler for success message
async def admin_edit_success_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    content_key = "success_message"
    
    conn = get_db_connection()
    content = conn.execute('SELECT * FROM content WHERE key = ?', (content_key,)).fetchone()
    conn.close()
    
    context.user_data['editing_content'] = content_key
    
    await query.edit_message_text(
        f"✏️ Edit '{content['title']}':\n\n"
        f"Current content:\n{content['content']}\n\n"
        f"Enter new content:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back to Content Management", callback_data="admin_content")
        ]])
    )

async def handle_content_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if 'editing_content' in context.user_data:
        content_key = context.user_data['editing_content']
        new_content = update.message.text
        
        conn = get_db_connection()
        conn.execute('UPDATE content SET content = ? WHERE key = ?', (new_content, content_key))
        conn.commit()
        conn.close()
        
        await update.message.reply_text("✅ Content updated!")
        del context.user_data['editing_content']

# === DISCOUNT CODE MANAGEMENT ===
async def admin_discounts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("👤 Add Client-Specific", callback_data="add_client_discount")],
        [InlineKeyboardButton("🌍 Add General Discount", callback_data="add_general_discount")],
        [InlineKeyboardButton("📋 View All Codes", callback_data="view_all_discounts")],
        [InlineKeyboardButton("🔙 Back to Admin Panel", callback_data="admin_panel")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text("🎫 Discount Code Management:", reply_markup=reply_markup)

async def admin_add_client_discount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "Enter client ID:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back to Discount Management", callback_data="admin_discounts")
        ]])
    )
    context.user_data['admin_mode'] = 'adding_client_discount_id'

# === DISCOUNT CODE ADDING PROCESS ===
async def handle_client_discount_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_client_discount_id':
        try:
            client_id = int(update.message.text)
            context.user_data['new_discount'] = {'client_id': client_id, 'is_general': False}
            context.user_data['admin_mode'] = 'adding_discount_code'
            
            await update.message.reply_text(
                f"✅ Client ID: {client_id}\n\n"
                f"Enter discount code:",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Back to Discount Management", callback_data="admin_discounts")
                ]])
            )
        except ValueError:
            await update.message.reply_text("❌ Invalid ID! Enter a number:")

async def admin_add_general_discount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "Enter discount code:",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Back to Discount Management", callback_data="admin_discounts")
        ]])
    )
    context.user_data['admin_mode'] = 'adding_discount_code'
    context.user_data['new_discount'] = {'is_general': True}

async def handle_discount_code_input_admin(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Admini poolne discount code sisestus"""
    if context.user_data.get('admin_mode') == 'adding_discount_code':
        code = update.message.text.upper()
        context.user_data['new_discount']['code'] = code
        context.user_data['admin_mode'] = 'adding_discount_percent'
        
        await update.message.reply_text(
            f"✅ Code: {code}\n\n"
            f"Enter discount percentage (example: 10):",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back to Discount Management", callback_data="admin_discounts")
            ]])
        )

async def handle_discount_percent(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_discount_percent':
        try:
            percent = int(update.message.text)
            context.user_data['new_discount']['percent'] = percent
            context.user_data['admin_mode'] = 'adding_discount_expiry'
            
            await update.message.reply_text(
                f"✅ Discount: {percent}%\n\n"
                f"Enter expiry date (YYYY-MM-DD):",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Back to Discount Management", callback_data="admin_discounts")
                ]])
            )
        except ValueError:
            await update.message.reply_text("❌ Invalid percentage! Enter a number:")

# FIXED: Handle discount expiry - now properly processes client-specific codes
async def handle_discount_expiry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_discount_expiry':
        expiry = update.message.text
        discount_data = context.user_data['new_discount']
        
        if discount_data['is_general']:
            context.user_data['admin_mode'] = 'adding_discount_max_uses'
            
            await update.message.reply_text(
                f"✅ Valid until: {expiry}\n\n"
                f"Enter maximum uses (-1 for unlimited):",
                reply_markup=InlineKeyboardMarkup([[
                    InlineKeyboardButton("🔙 Back to Discount Management", callback_data="admin_discounts")
                ]])
            )
        else:
            # Save client-specific discount code
            conn = get_db_connection()
            conn.execute('''INSERT INTO discount_codes (code, discount_percent, expires, is_general, client_id)
                         VALUES (?, ?, ?, ?, ?)''',
                         (discount_data['code'], discount_data['percent'], expiry, 0, discount_data['client_id']))
            conn.commit()
            conn.close()
            
            await update.message.reply_text(
                f"✅ Client-specific discount code added!\n"
                f"👤 Client ID: {discount_data['client_id']}\n"
                f"🎫 Code: {discount_data['code']}\n"
                f"📊 Discount: {discount_data['percent']}%\n"
                f"📅 Valid until: {expiry}"
            )
            
            # Reset state
            context.user_data['admin_mode'] = None
            context.user_data['new_discount'] = None

async def handle_discount_max_uses(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('admin_mode') == 'adding_discount_max_uses':
        try:
            max_uses = int(update.message.text)
            discount_data = context.user_data['new_discount']
            
            # Save general discount code
            conn = get_db_connection()
            conn.execute('''INSERT INTO discount_codes (code, discount_percent, expires, is_general, max_uses)
                         VALUES (?, ?, ?, ?, ?)''',
                         (discount_data['code'], discount_data['percent'], discount_data.get('expiry'), 1, max_uses))
            conn.commit()
            conn.close()
            
            uses_text = "unlimited" if max_uses == -1 else f"{max_uses} uses"
            await update.message.reply_text(
                f"✅ General discount code added!\n"
                f"🎫 Code: {discount_data['code']}\n"
                f"📊 Discount: {discount_data['percent']}%\n"
                f"📅 Valid until: {discount_data.get('expiry', 'Not set')}\n"
                f"🔢 Max: {uses_text}"
            )
            
            context.user_data['admin_mode'] = None
            context.user_data['new_discount'] = None
            
        except ValueError:
            await update.message.reply_text("❌ Invalid number! Enter a number:")

async def view_all_discounts(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    
    conn = get_db_connection()
    discounts = conn.execute('''SELECT * FROM discount_codes ORDER BY is_general, created_at DESC''').fetchall()
    conn.close()
    
    if not discounts:
        await query.edit_message_text("❌ No discount codes added yet.")
        return
    
    message = "📋 All Discount Codes:\n\n"
    
    for discount in discounts:
        if discount['is_general']:
            message += f"🌍 **General code:** {discount['code']}\n"
        else:
            message += f"👤 **Client code:** {discount['code']}\n"
        
        message += f"📊 Discount: {discount['discount_percent']}%\n"
        message += f"📅 Valid until: {discount['expires']}\n"
        
        if discount['is_general']:
            uses = f"{discount['used_count']}/{'∞' if discount['max_uses'] == -1 else discount['max_uses']}"
            message += f"🔢 Uses: {uses}\n"
        
        status = "✅ ACTIVE" if discount['active'] else "❌ INACTIVE"
        message += f"🎯 Status: {status}\n\n"
    
    keyboard = [
        [InlineKeyboardButton("🔙 Back to Discount Management", callback_data="admin_discounts")],
        [InlineKeyboardButton("🔙 Main Menu", callback_data="back_to_main")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(message, reply_markup=reply_markup, parse_mode="Markdown")

# === CLIENT PAGES ===
async def show_content(update: Update, context: ContextTypes.DEFAULT_TYPE, content_key: str) -> None:
    query = update.callback_query
    await query.answer()
    
    conn = get_db_connection()
    content = conn.execute('SELECT * FROM content WHERE key = ? AND active = 1', (content_key,)).fetchone()
    conn.close()
    
    if not content:
        await query.edit_message_text("❌ This page is currently unavailable.")
        return
    
    keyboard = [[InlineKeyboardButton("🔙 Back", callback_data="back_to_main")]]
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    await query.edit_message_text(
        f"{content['title']}\n\n{content['content']}",
        reply_markup=reply_markup
    )

async def about_us(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_content(update, context, "about_us")

async def contact(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_content(update, context, "contact")

async def website(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_content(update, context, "website")

async def rules(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_content(update, context, "rules")

async def faq(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await show_content(update, context, "faq")

# === BACK TO MAIN MENU ===
async def back_to_main(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await start(update, context)

# === PAYMENT SOURCE ADDRESS REQUEST ===
async def handle_payment_source(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if context.user_data.get('waiting_payment_source'):
        payment_source = update.message.text
        
        # Save payment source address
        context.user_data['payment_source'] = payment_source
        context.user_data['waiting_payment_source'] = False
        
        # Continue with payment confirmation
        await process_payment_confirmation(update, context)

async def process_payment_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    payment_source = context.user_data.get('payment_source', 'Not specified')
    discount_code = context.user_data.get('discount_code')
    
    # Check if cart or single product
    from_cart = 'cart_items' in context.user_data
    
    if from_cart:
        # Cart payment
        cart_items = context.user_data['cart_items']
        # Use discounted total if available
        total = context.user_data.get('discounted_total') or context.user_data.get('cart_total', 0)
        
        # Create orders for each product
        order_ids = []
        for item in cart_items:
            order_id = f"ORD{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}_{item['id']}"
            order_ids.append(order_id)
            
            conn = get_db_connection()
            conn.execute('''INSERT INTO orders (order_id, client_id, product_id, status, final_price, payment_source_address, discount_code)
                         VALUES (?, ?, ?, ?, ?, ?, ?)''',
                         (order_id, user.id, item['id'], 'pending', total, payment_source, discount_code))
            conn.commit()
            conn.close()
        
        # Clear cart
        conn = get_db_connection()
        conn.execute('DELETE FROM cart WHERE user_id = ?', (user.id,))
        conn.commit()
        conn.close()
        
        order_id_text = ", ".join(order_ids)
        
        discount_text = f"\n🎫 Discount Code: {discount_code}" if discount_code else ""
        
        await update.message.reply_text(
            f"✅ Notified admin of your payment!\n"
            f"🆔 Order IDs: {order_id_text}\n"
            f"💰 Total: {total}€{discount_text}\n"
            f"📧 Payment source address: {payment_source}\n\n"
            f"Admin will check your transaction and send products after confirmation."
        )
        
        # SEND MESSAGE TO ADMIN
        user_info = f"{user.first_name} {user.last_name or ''} (@{user.username or 'none'})"
        products_text = "\n".join([f"• {item['name']} x {item['quantity']}" for item in cart_items])
        
        admin_message = (
            f"🔄 CART PAYMENT AWAITING CONFIRMATION!\n\n"
            f"👤 Client: {user_info}\n"
            f"🆔 User ID: {user.id}\n"
            f"🛍️ Products:\n{products_text}\n"
            f"💰 Total: {total}€\n"
            f"🆔 Order IDs: {order_id_text}\n"
            f"⛓️ Crypto: {context.user_data.get('payment_method', '').upper()}\n"
            f"📧 Payment source address: {payment_source}\n"
        )
        
        if discount_code:
            admin_message += f"🎫 Discount Code: {discount_code}\n"
            
        admin_message += f"⏰ Time: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n"
        admin_message += f"Is payment visible in your wallet?"
        
    else:
        # Single product payment
        product = context.user_data.get('selected_product', {})
        # Use discounted price if available
        price = context.user_data.get('discounted_price') or product['price']
        discount_code = context.user_data.get('discount_code')
        
        # Create order ID
        order_id = f"ORD{datetime.datetime.now().strftime('%Y%m%d%H%M%S')}"
        
        # Save order
        conn = get_db_connection()
        conn.execute('''INSERT INTO orders (order_id, client_id, product_id, status, final_price, payment_source_address, discount_code)
                     VALUES (?, ?, ?, ?, ?, ?, ?)''',
                     (order_id, user.id, product['id'], 'pending', price, payment_source, discount_code))
        conn.commit()
        conn.close()
        
        discount_text = f"\n🎫 Discount Code: {discount_code}" if discount_code else ""
        
        await update.message.reply_text(
            f"✅ Notified admin of your payment!\n"
            f"🆔 Your Order ID: {order_id}\n"
            f"💰 Price: {price}€{discount_text}\n"
            f"📧 Payment source address: {payment_source}\n\n"
            f"Admin will check your transaction and send product after confirmation."
        )
        
        # SEND MESSAGE TO ADMIN
        user_info = f"{user.first_name} {user.last_name or ''} (@{user.username or 'none'})"
        
        admin_message = (
            f"🔄 PAYMENT AWAITING CONFIRMATION!\n\n"
            f"👤 Client: {user_info}\n"
            f"🆔 User ID: {user.id}\n"
            f"🛍️ Product: {product['name']}\n"
            f"💰 Price: {price}€\n"
            f"🆔 Order ID: {order_id}\n"
            f"⛓️ Crypto: {context.user_data.get('payment_method', '').upper()}\n"
            f"📧 Payment source address: {payment_source}\n"
        )
        
        if discount_code:
            admin_message += f"🎫 Discount Code: {discount_code}\n"
            
        admin_message += f"⏰ Time: {datetime.datetime.now().strftime('%d.%m.%Y %H:%M')}\n\n"
        admin_message += f"Is payment visible in your wallet?"
    
    admin_keyboard = [
        [
            InlineKeyboardButton("✅ Confirm Payment", callback_data=f"approve_{order_id}"),
            InlineKeyboardButton("❌ Reject", callback_data=f"reject_{order_id}")
        ]
    ]
    admin_reply_markup = InlineKeyboardMarkup(admin_keyboard)
    
    await context.bot.send_message(
        chat_id=ADMIN_USER_ID,
        text=admin_message,
        reply_markup=admin_reply_markup
    )
    
    # Clear user data
    context.user_data.clear()

# === UNIFIED TEXT HANDLER - PARANDATUD ===
async def handle_all_messages(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    text = update.message.text
    
    # Check for discount code waiting (KLIENDI POOLNE)
    if context.user_data.get('waiting_discount_code'):
        await handle_discount_code_input(update, context)
        return
    
    # Check for payment source address waiting
    if context.user_data.get('waiting_payment_source'):
        await handle_payment_source(update, context)
        return
    
    # PARANDATUD: KONTROLLI ENNE ADMIN MODE'ID - PRODUCT FIELD EDITING
    if 'editing_product_id' in context.user_data and 'editing_field' in context.user_data:
        await handle_product_field_edit(update, context)
        return
    
    # Check admin modes
    admin_mode = context.user_data.get('admin_mode')
    
    if admin_mode == 'adding_product_name':
        await handle_product_name(update, context)
    elif admin_mode == 'adding_product_price':
        await handle_product_price(update, context)
    elif admin_mode == 'adding_product_description':
        await handle_product_description(update, context)
    elif admin_mode == 'adding_product_quantity':
        await handle_product_quantity(update, context)
    elif admin_mode == 'adding_product_image2_choice':  # PARANDATUD: LISATUD
        await handle_image2_choice(update, context)
    elif admin_mode == 'adding_product_coordinates':
        await handle_product_coordinates(update, context)
    elif admin_mode == 'adding_crypto_type':
        await handle_crypto_type(update, context)
    elif admin_mode == 'adding_crypto_address':
        await handle_crypto_address(update, context)
    elif admin_mode == 'adding_crypto_blockchain':
        await handle_crypto_blockchain(update, context)
    elif admin_mode == 'adding_client_discount_id':
        await handle_client_discount_id(update, context)
    elif admin_mode == 'adding_discount_code':
        await handle_discount_code_input_admin(update, context)
    elif admin_mode == 'adding_discount_percent':
        await handle_discount_percent(update, context)
    elif admin_mode == 'adding_discount_expiry':
        await handle_discount_expiry(update, context)
    elif admin_mode == 'adding_discount_max_uses':
        await handle_discount_max_uses(update, context)
    
    # Check content editing mode
    elif 'editing_content' in context.user_data:
        await handle_content_edit(update, context)
    
    # Check payment address editing mode
    elif 'editing_payment' in context.user_data:
        await handle_payment_edit(update, context)

# === MAIN FUNCTION - LISATUD PUUDUVAD CALLBACK HANDLERID ===
def main() -> None:
    # Initialize database
    init_database()
    
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("admin", admin_panel))
    application.add_handler(CommandHandler("skip", handle_product_coordinates))
    
    # Callback handlers - KÕIK NUPUD KORRALIKULT REGISTREERITUD
    application.add_handler(CallbackQueryHandler(show_products, pattern="^view_products$"))
    application.add_handler(CallbackQueryHandler(show_product_detail, pattern="^product_"))
    application.add_handler(CallbackQueryHandler(add_to_cart, pattern="^add_to_cart_"))
    application.add_handler(CallbackQueryHandler(buy_now, pattern="^buy_now_"))
    application.add_handler(CallbackQueryHandler(view_cart, pattern="^view_cart$"))
    application.add_handler(CallbackQueryHandler(clear_cart, pattern="^clear_cart$"))
    application.add_handler(CallbackQueryHandler(checkout_cart, pattern="^checkout_cart$"))
    application.add_handler(CallbackQueryHandler(show_payment_options, pattern="^show_payment_options$"))
    application.add_handler(CallbackQueryHandler(show_payment_details, pattern="^payment_"))
    application.add_handler(CallbackQueryHandler(confirm_payment, pattern="^confirm_payment$"))
    
    # Admin payment handlers
    application.add_handler(CallbackQueryHandler(admin_approve_payment, pattern="^approve_"))
    application.add_handler(CallbackQueryHandler(admin_reject_payment, pattern="^reject_"))
    application.add_handler(CallbackQueryHandler(confirm_approve_payment, pattern="^confirm_approve_"))
    application.add_handler(CallbackQueryHandler(cancel_approve_payment, pattern="^cancel_approve_"))
    application.add_handler(CallbackQueryHandler(confirm_reject_payment, pattern="^confirm_reject_"))
    application.add_handler(CallbackQueryHandler(cancel_reject_payment, pattern="^cancel_reject_"))
    
    # Payment settings handlers
    application.add_handler(CallbackQueryHandler(admin_payments, pattern="^admin_payments$"))
    application.add_handler(CallbackQueryHandler(remove_payment_start, pattern="^remove_payment_"))
    application.add_handler(CallbackQueryHandler(confirm_remove_payment, pattern="^confirm_remove_"))
    application.add_handler(CallbackQueryHandler(edit_payment_start, pattern="^edit_payment_"))
    application.add_handler(CallbackQueryHandler(add_new_crypto, pattern="^add_new_crypto$"))
    
    # Discount code handlers
    application.add_handler(CallbackQueryHandler(no_discount_code, pattern="^no_discount_code$"))
    application.add_handler(CallbackQueryHandler(proceed_to_payment, pattern="^proceed_to_payment$"))
    
    # Product management handlers
    application.add_handler(CallbackQueryHandler(admin_products, pattern="^admin_products$"))
    application.add_handler(CallbackQueryHandler(admin_edit_product, pattern="^admin_edit_product_"))
    application.add_handler(CallbackQueryHandler(admin_add_product_start, pattern="^admin_add_product$"))
    application.add_handler(CallbackQueryHandler(delete_product, pattern="^delete_product_"))
    application.add_handler(CallbackQueryHandler(confirm_delete_product, pattern="^confirm_delete_"))
    
    # PARANDATUD: LISATUD KÕIK PUUDUVAD PRODUCT EDITING HANDLERID
    application.add_handler(CallbackQueryHandler(edit_product_name, pattern="^edit_name_"))
    application.add_handler(CallbackQueryHandler(edit_product_price, pattern="^edit_price_"))
    application.add_handler(CallbackQueryHandler(edit_product_description, pattern="^edit_desc_"))
    application.add_handler(CallbackQueryHandler(edit_product_quantity, pattern="^edit_quantity_"))
    application.add_handler(CallbackQueryHandler(edit_product_coordinates, pattern="^edit_coords_"))
    application.add_handler(CallbackQueryHandler(edit_product_image1, pattern="^edit_image1_"))
    application.add_handler(CallbackQueryHandler(edit_product_image2, pattern="^edit_image2_"))
    application.add_handler(CallbackQueryHandler(toggle_product_active, pattern="^toggle_active_"))
    
    # Content pages handlers
    application.add_handler(CallbackQueryHandler(about_us, pattern="^about_us$"))
    application.add_handler(CallbackQueryHandler(contact, pattern="^contact$"))
    application.add_handler(CallbackQueryHandler(website, pattern="^website$"))
    application.add_handler(CallbackQueryHandler(rules, pattern="^rules$"))
    application.add_handler(CallbackQueryHandler(faq, pattern="^faq$"))
    
    # Admin panel handlers
    application.add_handler(CallbackQueryHandler(admin_panel, pattern="^admin_panel$"))
    application.add_handler(CallbackQueryHandler(admin_content, pattern="^admin_content$"))
    application.add_handler(CallbackQueryHandler(admin_discounts, pattern="^admin_discounts$"))
    application.add_handler(CallbackQueryHandler(admin_stats, pattern="^admin_stats$"))
    
    # Content management handlers
    application.add_handler(CallbackQueryHandler(admin_edit_content_start, pattern="^admin_edit_welcome_message$"))
    application.add_handler(CallbackQueryHandler(admin_edit_content_start, pattern="^admin_edit_about_us$"))
    application.add_handler(CallbackQueryHandler(admin_edit_content_start, pattern="^admin_edit_contact$"))
    application.add_handler(CallbackQueryHandler(admin_edit_content_start, pattern="^admin_edit_website$"))
    application.add_handler(CallbackQueryHandler(admin_edit_content_start, pattern="^admin_edit_rules$"))
    application.add_handler(CallbackQueryHandler(admin_edit_content_start, pattern="^admin_edit_faq$"))
    application.add_handler(CallbackQueryHandler(admin_edit_success_message, pattern="^admin_edit_success_message$"))
    
    # Discount management handlers
    application.add_handler(CallbackQueryHandler(admin_add_client_discount, pattern="^add_client_discount$"))
    application.add_handler(CallbackQueryHandler(admin_add_general_discount, pattern="^add_general_discount$"))
    application.add_handler(CallbackQueryHandler(view_all_discounts, pattern="^view_all_discounts$"))
    
    # Back handler
    application.add_handler(CallbackQueryHandler(back_to_main, pattern="^back_to_main$"))
    
    # Unified text handler - PEAB OLEMA VIIMANE
    application.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND, 
        handle_all_messages
    ))
    
    # FIXED: Üksainus pildihandler kõigi piltide jaoks
    application.add_handler(MessageHandler(filters.PHOTO, handle_product_image))
    
    # Start bot
    print("🚀 Bot starting...")
    application.run_polling()
    print("✅ Bot is running!")

if __name__ == "__main__":
    main()