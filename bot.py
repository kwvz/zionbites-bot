import logging
import asyncio
import requests
import uuid
import json
import re
import telegram
import sqlite3
import threading
import traceback
from datetime import datetime
from telegram.helpers import escape_markdown
from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Bot
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, ContextTypes, MessageHandler, filters
from telegram.helpers import escape_markdown
from telegram import BotCommand, BotCommandScopeChat
from dotenv import load_dotenv
import os
import time

# ===== TIMEZONE CONFIGURATION =====
# Set to West Africa Time (UTC+1)
try:
    os.environ['TZ'] = 'Africa/Lagos'
    time.tzset()
    print(f"✅ Timezone set to: {time.tzname}")
except AttributeError:
    # This handles Windows where time.tzset() is not available
    print(f"⚠️ Windows detected: time.tzset() skipped. System time will be used.")
# ===== END TIMEZONE CONFIGURATION =====
import signal
import sys
import traceback
import threading
from http.server import HTTPServer, BaseHTTPRequestHandler
from pathlib import Path
# ===== FIX DATETIME IMPORT =====
from datetime import datetime
# Load environment variables
load_dotenv()

# Setup logging
# Setup logging for Render
if os.environ.get('RENDER'):
    # On Render, log to stdout (captured automatically)
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[logging.StreamHandler()]
    )
else:
    # Local development
    logging.basicConfig(
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        level=logging.INFO
    )
logger = logging.getLogger(__name__)

# ==== CONFIGURATION ====
TELEGRAM_TOKEN = os.environ.get('TELEGRAM_TOKEN')
BOT_USERNAME = "@Zionbites_bot"

# Admin IDs for commands
ADMIN_IDS_STR = os.environ.get('ADMIN_IDS', '[]')
try:
    ADMIN_IDS = json.loads(ADMIN_IDS_STR)
    ADMIN_IDS = [int(admin_id) for admin_id in ADMIN_IDS]
except (json.JSONDecodeError, ValueError) as e:
    ADMIN_IDS = []
    logger.error(f"Could not parse ADMIN_IDS: {e}")

# Notification Admins - separate list
NOTIFICATION_ADMINS_STR = os.environ.get('NOTIFICATION_ADMINS', '[]')
try:
    NOTIFICATION_ADMINS = json.loads(NOTIFICATION_ADMINS_STR)
    NOTIFICATION_ADMINS = [int(admin_id) for admin_id in NOTIFICATION_ADMINS]
except (json.JSONDecodeError, ValueError) as e:
    NOTIFICATION_ADMINS = []
    logger.error(f"Could not parse NOTIFICATION_ADMINS: {e}")
GROUPS_NO_REPLY = [-1003206857681]    

# NOTIFICATION_ADMINS = ADMIN_IDS.copy()

# Separate configuration for group notifications
NOTIFICATION_GROUPS_STR = os.environ.get('NOTIFICATION_GROUPS', '[]')
try:
    NOTIFICATION_GROUPS = json.loads(NOTIFICATION_GROUPS_STR)
    NOTIFICATION_GROUPS = [int(group_id) for group_id in NOTIFICATION_GROUPS]
except (json.JSONDecodeError, ValueError) as e:
    NOTIFICATION_GROUPS = []
    logger.error(f"Could not parse NOTIFICATION_GROUPS: {e}")

logger.info(f"Notification Group IDs loaded: {NOTIFICATION_GROUPS}")

logger.info(f"Command Admin IDs loaded: {ADMIN_IDS}")
logger.info(f"Notification Admin IDs loaded: {NOTIFICATION_ADMINS}")
# ==== OWNER CONFIGURATION ====
OWNER_IDS_STR = os.environ.get('OWNER_IDS', '[]')
try:
    OWNER_IDS = json.loads(OWNER_IDS_STR)
    # Ensure it's a list of integers
    OWNER_IDS = [int(owner_id) for owner_id in OWNER_IDS]
    logger.info(f"👑 Owner IDs loaded: {OWNER_IDS}")
except (json.JSONDecodeError, ValueError) as e:
    OWNER_IDS = []
    logger.error(f"❌ Could not parse OWNER_IDS: {e}")

# ==== FLUTTERWAVE PRODUCTION KEYS ====
FLUTTERWAVE_SECRET_KEY = os.environ.get('FLUTTERWAVE_SECRET_KEY')
FLUTTERWAVE_PUBLIC_KEY = os.environ.get('FLUTTERWAVE_PUBLIC_KEY')
# ===== OTHER CONFIG =====
ALLOWED_DOMAIN = "@lmu.edu.ng"
DELIVERY_FEE = 5  # ₦500 delivery fee

# ==== ORDER CONTROL SYSTEM ====
# Global variable to control if orders are allowed
ORDERS_PAUSED = False
PAUSE_MESSAGE = "⏸️ *Ordering is temporarily paused*\n\nWe're currently not accepting new orders. Please check back later!\n\nYou can still:\n• View menu\n• Check your orders\n• Contact support"

# Function to check if orders are allowed
def is_ordering_allowed():
    """Check if users can place new orders."""
    return not ORDERS_PAUSED

# Database lock for thread safety
db_lock = threading.Lock()

def md(text: str) -> str:
    return escape_markdown(str(text), version=2)

# Delivery statuses
DELIVERY_STATUSES = {
    'preparing': '🛒 Preparing your order',
    'in_delivery': '🚚 In delivery',
    'delivered': '✅ Delivered',
    'cancelled': '❌ Cancelled'
}
import pytz
from datetime import datetime, timezone

WAT = pytz.timezone('Africa/Lagos')

def get_wat_now():
    """Get current datetime in West Africa Time."""
    return datetime.now(WAT)

def format_wat(dt_string):
    """Format datetime string to WAT timezone."""
    if not dt_string:
        return "Unknown"
    try:
        # Parse as UTC first
        dt_utc = datetime.strptime(dt_string, '%Y-%m-%d %H:%M:%S')
        dt_utc = pytz.utc.localize(dt_utc)
        # Convert to WAT
        dt_wat = dt_utc.astimezone(WAT)
        return dt_wat.strftime('%Y-%m-%d %I:%M %p')
    except:
        return dt_string
# ===== LOCATION CONFIGURATION =====
# Halls
MALE_HALLS = ["Daniel", "Dorcas", "Abraham", "Joseph", "Isaac"]
FEMALE_HALLS = ["Deborah", "Sarah", "Abigail"]

# Room Configuration for Hostels
BLOCKS = ["A", "B", "C", "D", "E", "F", "G"]
FLOORS = ["100", "200", "300", "400"]
ROOM_NUMBERS = ["1", "2", "3", "4", "5", "6", "7", "8"]

# Campus Locations (Non-Residential)
CAMPUS_LOCATIONS = {
    'lecture_theatre_1': {'name': '📚 Lecture Theatre 1', 'code': 'LT1'},
    'lecture_theatre_2': {'name': '📚 Lecture Theatre 2', 'code': 'LT2'},
    'chapel': {'name': '⛪ Chapel', 'code': 'CHAPEL'},
    'old_college': {'name': '🏛️ Old College', 'code': 'OLD_COLLEGE'},
    # Add more as needed
}

# ===== MENU MANAGEMENT =====
class MenuManager:
    def __init__(self, menu_file='menu.json'):
        self.menu_file = menu_file
        self.menu_items = self.load_menu()
    
    def load_menu(self):
        """Load menu from JSON file."""
        if os.path.exists(self.menu_file):
            try:
                with open(self.menu_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    menu_items = data.get('menu_items', {})
                    logger.info(f"Loaded {len(menu_items)} menu items from {self.menu_file}")
                    return menu_items
            except Exception as e:
                logger.error(f"Error loading menu: {e}")
                return self.get_default_menu()
        else:
            logger.warning(f"Menu file not found, creating default menu")
            default_menu = self.get_default_menu()
            self.save_menu(default_menu)
            return default_menu
    
    def get_default_menu(self):
        """Get default menu."""
        return {
            'goat_soup': {'name': 'Goat Meat Pepper Soup', 'price': 3000, 'code': 'goat_soup'},
            'chef_sandwich': {'name': "Chef's Sandwich (Deluxe)", 'price': 3000, 'code': 'chef_sandwich'},
            'small_chops': {'name': 'Small Chops', 'price': 2000, 'code': 'small_chops'},
            'suya': {'name': 'Suya', 'price': 700, 'code': 'suya'},
            'sweet_potato': {'name': 'Sweet Potato & Sauce', 'price': 1800, 'code': 'sweet_potato'},
            'catfish_soup': {'name': 'Catfish Pepper Soup', 'price': 2500, 'code': 'catfish_soup'},
            'shawarma': {'name': 'Shawarma', 'price': 2100, 'code': 'shawarma'},
            'yamarita': {'name': 'Yamarita', 'price': 1800, 'code': 'yamarita'}
        }
    
    def save_menu(self, menu_items=None):
        """Save menu to JSON file."""
        if menu_items is None:
            menu_items = self.menu_items
            
        try:
            data = {
                'menu_items': menu_items,
                'last_updated': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),  # FIXED: datetime.now() not datetime.datetime.now()
                'version': 1
            }
            with open(self.menu_file, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=2, ensure_ascii=False)
            self.menu_items = menu_items
            logger.info(f"Menu saved to {self.menu_file}")
            return True
        except Exception as e:
            logger.error(f"Error saving menu: {e}")
            return False
    
    def get_menu(self):
        """Get current menu."""
        return self.menu_items
    
    def update_item(self, item_code, name, price):
        """Update or add menu item."""
        self.menu_items[item_code] = {
            'name': name,
            'price': price,
            'code': item_code
        }
        return self.save_menu()
    
    def delete_item(self, item_code):
        """Remove menu item."""
        if item_code in self.menu_items:
            del self.menu_items[item_code]
            return self.save_menu()
        return False
    
    def reload_menu(self):
        """Reload menu from file."""
        self.menu_items = self.load_menu()
        return self.menu_items

menu_manager = MenuManager()

# Initialize FOOD_ITEMS from menu manager (will be updated globally when needed)
FOOD_ITEMS = menu_manager.get_menu()

# ===== SQLITE DATABASE =====
# Update DB_FILE path for Render persistent storage
# Update DB_FILE path for Render
if os.environ.get('RENDER'):
    # On Render, use the project directory (no special permissions needed)
    DB_FILE = "zionbites.db"
    print(f"✅ Using project directory for database: {DB_FILE}")
else:
    # Local development
    DB_FILE = "zionbites.db"
    print(f"✅ Using local database: {DB_FILE}")

# ===== UPDATED init_database function =====
def init_database():
    """Initialize SQLite database with required tables."""
    try:
        conn = sqlite3.connect(DB_FILE, timeout=10.0)
        cursor = conn.cursor()
        
        # Check if table exists
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='orders'")
        table_exists = cursor.fetchone()
        
        if table_exists:
            # Check if table has the right structure
            cursor.execute("PRAGMA table_info(orders)")
            columns = cursor.fetchall()
            column_names = [col[1] for col in columns]
            
            # Check for new columns and add them if missing
            new_columns = [
                ('delivery_type', 'TEXT DEFAULT "hostel"'),
                ('delivery_location', 'TEXT'),
            ]
            
            for column_name, column_type in new_columns:
                if column_name not in column_names:
                    logger.info(f"Adding missing column: {column_name}")
                    cursor.execute(f'ALTER TABLE orders ADD COLUMN {column_name} {column_type}')
            
            # Also check for telegram_user_id column
            if 'telegram_user_id' not in column_names:
                logger.warning("Table has wrong structure, dropping and recreating...")
                cursor.execute("DROP TABLE orders")
                conn.commit()
                table_exists = False
        
        if not table_exists:
            logger.info("Creating new orders table...")
            # Create orders table with new location fields
            cursor.execute('''
            CREATE TABLE orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT UNIQUE NOT NULL,
                timestamp TEXT NOT NULL,
                telegram_user_id INTEGER NOT NULL,
                telegram_username TEXT,
                customer_email TEXT NOT NULL,
                food_items TEXT NOT NULL,
                food_prices TEXT NOT NULL,
                total_food_amount REAL NOT NULL,
                delivery_fee REAL NOT NULL DEFAULT 500,
                total_amount REAL NOT NULL,
                delivery_type TEXT DEFAULT 'hostel', -- 'hostel' or 'campus_location'
                delivery_hall TEXT, -- For hostels only
                delivery_location TEXT, -- For campus locations only
                delivery_block TEXT, -- For hostels only
                delivery_floor TEXT, -- For hostels only
                delivery_room TEXT, -- For hostels only
                room_code TEXT NOT NULL,
                payment_reference TEXT,
                payment_status TEXT DEFAULT 'pending',
                payment_amount REAL DEFAULT 0,
                payment_method TEXT,
                delivery_status TEXT DEFAULT 'preparing',
                order_status TEXT DEFAULT 'confirmed',
                delivery_start_time TEXT,
                delivery_end_time TEXT,
                customer_feedback TEXT,
                notes TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            ''')
            logger.info("Created orders table with new location fields")
        
        # Enable WAL mode for better concurrency
        cursor.execute('PRAGMA journal_mode=WAL')
        cursor.execute('PRAGMA synchronous=NORMAL')
        
        # Create indexes for faster queries
        logger.info("Creating indexes...")
        try:
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_order_id ON orders(order_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_user_id ON orders(telegram_user_id)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_status ON orders(delivery_status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_timestamp ON orders(timestamp)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_email ON orders(customer_email)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_payment_status ON orders(payment_status)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_delivery_type ON orders(delivery_type)')
            logger.info("Created indexes")
        except sqlite3.Error as e:
            logger.warning(f"Index creation warning: {e}")
        
        conn.commit()
        conn.close()
        logger.info(f"Database initialized: {DB_FILE}")
        
    except sqlite3.Error as e:
        logger.error(f"Database initialization error: {e}")
        raise

# ===== UPDATED DATABASE MIGRATION FUNCTION =====
def migrate_database():
    """Migrate database to add new columns if they don't exist and fix constraints."""
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        
        # Check which columns exist
        cursor.execute("PRAGMA table_info(orders)")
        columns = cursor.fetchall()
        column_names = [col[1] for col in columns]
        
        # List of columns to add
        columns_to_add = [
            ('delivery_type', 'TEXT DEFAULT "hostel"'),
            ('delivery_location', 'TEXT')
        ]
        
        # Add missing columns
        for column_name, column_type in columns_to_add:
            if column_name not in column_names:
                logger.info(f"Adding column {column_name} to orders table...")
                try:
                    cursor.execute(f'ALTER TABLE orders ADD COLUMN {column_name} {column_type}')
                    logger.info(f"Added column {column_name}")
                except sqlite3.Error as e:
                    logger.error(f"Failed to add column {column_name}: {e}")
        
        # Check if we need to update existing rows (set delivery_type for old orders)
        cursor.execute("SELECT COUNT(*) FROM orders WHERE delivery_type IS NULL")
        null_count = cursor.fetchone()[0]
        
        if null_count > 0:
            logger.info(f"Updating {null_count} existing orders with delivery_type='hostel'")
            cursor.execute("UPDATE orders SET delivery_type = 'hostel' WHERE delivery_type IS NULL")
        
        # Check if delivery_hall has NOT NULL constraint (we need to remove it)
        # In SQLite, we can't directly remove NOT NULL constraint, we need to recreate table
        # Instead, we'll handle this in the save_order function by providing default values
        
        conn.commit()
        conn.close()
        logger.info("Database migration completed successfully")
        
    except Exception as e:
        logger.error(f"Database migration error: {e}")

def get_db_connection():
    """Get a database connection with proper timeout and settings."""
    try:
        # Ensure the database file exists in current directory
        if not os.path.exists(DB_FILE):
            print(f"Creating new database file: {DB_FILE}")
        
        conn = sqlite3.connect(DB_FILE, timeout=10.0)
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA journal_mode=WAL')
        return conn
    except sqlite3.Error as e:
        logger.error(f"Error creating database connection: {e}")
        logger.error(f"DB_FILE path: {DB_FILE}")
        logger.error(f"Current directory: {os.getcwd()}")
        # Try one more time with a simpler path
        try:
            conn = sqlite3.connect("zionbites.db", timeout=10.0)
            conn.row_factory = sqlite3.Row
            return conn
        except Exception as e2:
            logger.error(f"Final database error: {e2}")
            raise
    
# ===== HELPER FUNCTIONS =====
def generate_order_id():
    """Generate consistent order ID."""
    date_str = datetime.now().strftime('%Y%m%d')  # ← CORRECTED
    random_part = uuid.uuid4().hex[:6].upper()
    return f"ZION-{date_str}-{random_part}"

def generate_room_code(block, floor, room):
    """Generate room code like B102, D208, etc."""
    floor_digit = floor[0] if floor else ''
    room_padded = room.zfill(2) if len(room) == 1 else room
    return f"{block}{floor_digit}{room_padded}".upper()

def calculate_order_summary(selected_items):
    """Calculate order total with delivery fee."""
    if not selected_items:
        return 0, 0, 0
    
    food_total = sum(item['price'] for item in selected_items)
    total_amount = food_total + DELIVERY_FEE
    
    return food_total, DELIVERY_FEE, total_amount

def format_cart_summary(selected_items):
    """Format cart summary for display."""
    if not selected_items:
        return "🛒 *Your cart is empty*\n\nTap 'Add Items' to start shopping!"
    
    summary = "🛒 *Your Order Cart*\n\n"
    
    for i, item in enumerate(selected_items, 1):
        summary += f"{i}. *{item['name']}* - ₦{item['price']:,}\n"
    
    food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
    
    summary += f"\n📊 *Order Summary:*\n"
    summary += f"• Food Total: ₦{food_total:,}\n"
    summary += f"• Delivery Fee: ₦{delivery_fee:,}\n"
    summary += f"• *Total Amount: ₦{total_amount:,}*\n"
    
    return summary

# ===== UPDATED save_order function =====
def save_order(order_data):
    """Save an order to the database with proper locking and NULL handling."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Prepare data with defaults for NULL values
            prepared_data = {
                'order_id': order_data.get('order_id'),
                'timestamp': order_data.get('timestamp'),
                'telegram_user_id': order_data.get('telegram_user_id'),
                'telegram_username': order_data.get('telegram_username'),
                'customer_email': order_data.get('customer_email'),
                'food_items': order_data.get('food_items'),
                'food_prices': order_data.get('food_prices'),
                'total_food_amount': order_data.get('total_food_amount'),
                'delivery_fee': order_data.get('delivery_fee', DELIVERY_FEE),
                'total_amount': order_data.get('total_amount'),
                'delivery_type': order_data.get('delivery_type', 'hostel'),
                'delivery_hall': order_data.get('delivery_hall', ''),  # Default empty string instead of None
                'delivery_location': order_data.get('delivery_location', ''),
                'delivery_block': order_data.get('delivery_block', ''),
                'delivery_floor': order_data.get('delivery_floor', ''),
                'delivery_room': order_data.get('delivery_room', ''),
                'room_code': order_data.get('room_code', ''),
                'payment_reference': order_data.get('payment_reference'),
                'payment_status': order_data.get('payment_status', 'pending'),
                'payment_amount': order_data.get('payment_amount', 0),
                'payment_method': order_data.get('payment_method', ''),
                'delivery_status': order_data.get('delivery_status', 'preparing'),
                'order_status': order_data.get('order_status', 'confirmed'),
                'delivery_start_time': order_data.get('delivery_start_time', ''),
                'delivery_end_time': order_data.get('delivery_end_time', ''),
                'customer_feedback': order_data.get('customer_feedback', ''),
                'notes': order_data.get('notes', '')
            }
            
            cursor.execute('SELECT order_id FROM orders WHERE order_id = ?', 
                          (prepared_data.get('order_id'),))
            if cursor.fetchone():
                logger.info(f"Order {prepared_data.get('order_id')} already exists, updating instead")
                cursor.execute('''
                UPDATE orders SET
                    timestamp = ?, telegram_user_id = ?, telegram_username = ?,
                    customer_email = ?, food_items = ?, food_prices = ?,
                    total_food_amount = ?, delivery_fee = ?, total_amount = ?,
                    delivery_type = ?, delivery_hall = ?, delivery_location = ?,
                    delivery_block = ?, delivery_floor = ?, delivery_room = ?,
                    room_code = ?, payment_reference = ?, payment_status = ?,
                    payment_amount = ?, payment_method = ?, delivery_status = ?,
                    order_status = ?, delivery_start_time = ?, delivery_end_time = ?,
                    customer_feedback = ?, notes = ?
                WHERE order_id = ?
                ''', (
                    prepared_data.get('timestamp'), prepared_data.get('telegram_user_id'),
                    prepared_data.get('telegram_username'), prepared_data.get('customer_email'),
                    prepared_data.get('food_items'), prepared_data.get('food_prices'),
                    prepared_data.get('total_food_amount'), prepared_data.get('delivery_fee', DELIVERY_FEE),
                    prepared_data.get('total_amount'), prepared_data.get('delivery_type', 'hostel'),
                    prepared_data.get('delivery_hall'), prepared_data.get('delivery_location'),
                    prepared_data.get('delivery_block'), prepared_data.get('delivery_floor'),
                    prepared_data.get('delivery_room'), prepared_data.get('room_code'),
                    prepared_data.get('payment_reference'), prepared_data.get('payment_status', 'pending'),
                    prepared_data.get('payment_amount', 0), prepared_data.get('payment_method'),
                    prepared_data.get('delivery_status', 'preparing'),
                    prepared_data.get('order_status', 'confirmed'),
                    prepared_data.get('delivery_start_time'), prepared_data.get('delivery_end_time'),
                    prepared_data.get('customer_feedback'), prepared_data.get('notes'),
                    prepared_data.get('order_id')
                ))
                logger.info(f"Order updated in database: {prepared_data.get('order_id')}")
            else:
                cursor.execute('''
                INSERT INTO orders (
                    order_id, timestamp, telegram_user_id, telegram_username, customer_email,
                    food_items, food_prices, total_food_amount, delivery_fee, total_amount,
                    delivery_type, delivery_hall, delivery_location, delivery_block, delivery_floor,
                    delivery_room, room_code, payment_reference, payment_status, payment_amount,
                    payment_method, delivery_status, order_status, delivery_start_time,
                    delivery_end_time, customer_feedback, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    prepared_data.get('order_id'), prepared_data.get('timestamp'),
                    prepared_data.get('telegram_user_id'), prepared_data.get('telegram_username'),
                    prepared_data.get('customer_email'), prepared_data.get('food_items'),
                    prepared_data.get('food_prices'), prepared_data.get('total_food_amount'),
                    prepared_data.get('delivery_fee', DELIVERY_FEE), prepared_data.get('total_amount'),
                    prepared_data.get('delivery_type', 'hostel'), prepared_data.get('delivery_hall'),
                    prepared_data.get('delivery_location'), prepared_data.get('delivery_block'),
                    prepared_data.get('delivery_floor'), prepared_data.get('delivery_room'),
                    prepared_data.get('room_code'), prepared_data.get('payment_reference'),
                    prepared_data.get('payment_status', 'pending'), prepared_data.get('payment_amount', 0),
                    prepared_data.get('payment_method'), prepared_data.get('delivery_status', 'preparing'),
                    prepared_data.get('order_status', 'confirmed'),
                    prepared_data.get('delivery_start_time'), prepared_data.get('delivery_end_time'),
                    prepared_data.get('customer_feedback'), prepared_data.get('notes')
                ))
                logger.info(f"Order saved to database: {prepared_data.get('order_id')}")
            
            conn.commit()
            conn.close()
            return True
            
    except sqlite3.Error as e:
        logger.error(f"Database error saving order: {e}")
        # Log more details about the error
        logger.error(f"Order data being saved: {prepared_data}")
        return False
    except Exception as e:
        logger.error(f"Error saving order: {e}")
        return False
    
def get_order_by_id(order_id):
    """Get an order by ID."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM orders WHERE order_id = ?', (order_id,))
            order = cursor.fetchone()
            conn.close()
            
            if order:
                return dict(order)
            return None
            
    except sqlite3.Error as e:
        logger.error(f"Database error fetching order: {e}")
        return None

def search_order(search_term):
    """Search for order with flexible matching."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            cursor.execute('SELECT * FROM orders WHERE order_id = ?', (search_term,))
            order = cursor.fetchone()
            
            if order:
                conn.close()
                return dict(order)
            
            cursor.execute('SELECT * FROM orders WHERE order_id LIKE ?', (f'%{search_term}%',))
            order = cursor.fetchone()
            
            if order:
                conn.close()
                return dict(order)
            
            cursor.execute('SELECT * FROM orders WHERE payment_reference = ?', (search_term,))
            order = cursor.fetchone()
            
            conn.close()
            
            if order:
                return dict(order)
            return None
            
    except sqlite3.Error as e:
        logger.error(f"Database error searching order: {e}")
        return None

# ===== MODIFIED get_orders_by_user function =====
def get_orders_by_user(user_id):
    """Get orders for a specific user - ONLY COMPLETED PAYMENTS."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Only get orders with completed payments
            cursor.execute('''
            SELECT * FROM orders 
            WHERE telegram_user_id = ? 
            AND payment_status = 'completed'
            ORDER BY timestamp DESC
            ''', (int(user_id),))
            
            orders = [dict(row) for row in cursor.fetchall()]
            conn.close()
            
            logger.info(f"Found {len(orders)} completed orders for user {user_id}")
            return orders
            
    except sqlite3.Error as e:
        logger.error(f"Database error fetching user orders: {e}")
        return []
    except Exception as e:
        logger.error(f"Error in get_orders_by_user: {e}")
        return []

# ===== NEW function to get pending/failed payments =====
def get_pending_payments_by_user(user_id):
    """Get pending/failed payments for a user."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            # Get orders with pending or failed payments
            cursor.execute('''
            SELECT * FROM orders 
            WHERE telegram_user_id = ? 
            AND payment_status IN ('pending', 'failed')
            ORDER BY timestamp DESC
            ''', (int(user_id),))
            
            orders = [dict(row) for row in cursor.fetchall()]
            conn.close()
            
            logger.info(f"Found {len(orders)} pending/failed payments for user {user_id}")
            return orders
            
    except sqlite3.Error as e:
        logger.error(f"Database error fetching pending payments: {e}")
        return []

def get_all_orders():
    """Get all orders."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM orders ORDER BY timestamp DESC')
            orders = [dict(row) for row in cursor.fetchall()]
            conn.close()
            return orders
            
    except sqlite3.Error as e:
        logger.error(f"Database error fetching all orders: {e}")
        return []

def get_active_orders():
    """Get active orders (FIXED: Only PAID orders that are not delivered/cancelled)."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            # ✅ FIX: Added AND payment_status = 'completed'
            # This ensures unpaid 'pending_payment' orders don't show up in the kitchen/delivery list
            cursor.execute('''
            SELECT * FROM orders 
            WHERE delivery_status NOT IN ('delivered', 'cancelled')
            AND payment_status = 'completed'
            ORDER BY timestamp DESC
            ''')
            orders = [dict(row) for row in cursor.fetchall()]
            conn.close()
            return orders
            
    except sqlite3.Error as e:
        logger.error(f"Database error fetching active orders: {e}")
        return []
    
# ===== FIXED update_order_status function with payment_reference added =====
def update_order_status(order_id, field, new_value):
    """Update a specific field for an order."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            allowed_fields = [
                'delivery_status', 'payment_status', 'order_status',
                'delivery_start_time', 'delivery_end_time', 'customer_feedback',
                'notes', 'payment_amount', 'payment_method', 'payment_reference'  # ADDED THIS LINE
            ]
            
            if field not in allowed_fields:
                logger.error(f"Invalid field: {field}")
                return False
            
            query = f'UPDATE orders SET {field} = ? WHERE order_id = ?'
            cursor.execute(query, (new_value, order_id))
            conn.commit()
            rows_affected = cursor.rowcount
            conn.close()
            
            if rows_affected > 0:
                logger.info(f"Updated {field} for order {order_id}: {new_value}")
                return True
            else:
                logger.error(f"Order {order_id} not found for update")
                return False
                
    except sqlite3.Error as e:
        logger.error(f"Database error updating order: {e}")
        return False

def get_todays_orders():
    """Get today's orders."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            today = datetime.now().strftime('%Y-%m-%d')
            cursor.execute('''
            SELECT * FROM orders 
            WHERE DATE(timestamp) = DATE(?)
            ORDER BY timestamp DESC
            ''', (today,))
            orders = [dict(row) for row in cursor.fetchall()]
            conn.close()
            return orders
            
    except sqlite3.Error as e:
        logger.error(f"Database error fetching today's orders: {e}")
        return []

def get_orders_count():
    """Get total number of orders."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) as count FROM orders')
            result = cursor.fetchone()
            conn.close()
            return result['count'] if result else 0
            
    except sqlite3.Error as e:
        logger.error(f"Database error counting orders: {e}")
        return 0

def get_total_revenue():
    """Get total revenue from all orders."""
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT SUM(total_amount) as revenue FROM orders WHERE payment_status = "completed"')
            result = cursor.fetchone()
            conn.close()
            return result['revenue'] if result and result['revenue'] else 0
            
    except sqlite3.Error as e:
        logger.error(f"Database error calculating revenue: {e}")
        return 0

# ===== DELIVERY TRACKING FUNCTIONS =====
async def update_delivery_status(context: ContextTypes.DEFAULT_TYPE, order_id, new_status, notes=""):
    """Update delivery status and notify customer."""
    order = get_order_by_id(order_id)
    
    if not order:
        logger.error(f"Order {order_id} not found for status update")
        return False
    
    success = update_order_status(order_id, 'delivery_status', new_status)
    
    if success:
        if new_status == 'in_delivery' and not order.get('delivery_start_time'):
            update_order_status(order_id, 'delivery_start_time', 
                              datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        
        if new_status == 'delivered' and not order.get('delivery_end_time'):
            update_order_status(order_id, 'delivery_end_time', 
                              datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
        
        user_id = order.get('telegram_user_id')
        if user_id:
            try:
                message = generate_delivery_status_message(order, new_status, notes)
                await context.bot.send_message(
                    chat_id=user_id,
                    text=message,
                    parse_mode='Markdown'
                )
                logger.info(f"Sent status update to user {user_id} for order {order_id}")
            except Exception as e:
                logger.error(f"Error notifying user {user_id}: {e}")
        
        return True
    else:
        return False

def generate_delivery_status_message(order, new_status, notes=""):
    """Generate message for delivery status update."""
    status_display = DELIVERY_STATUSES.get(new_status, new_status)
    order_id = order.get('order_id', 'Unknown')
    food_items = order.get('food_items', 'Unknown')
    
    # Determine location display based on delivery type
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        hall = order.get('delivery_hall', 'Unknown')
        room = order.get('room_code', 'Unknown')
        location_display = f"{hall} Hall, Room {room}"
    else:
        location = order.get('delivery_location', 'Unknown')
        location_display = location
    
    message = f"📦 *Order Update: {order_id}*\n\n"
    message += f"📍 *Location:* {location_display}\n"
    message += f"🍽️ *Items:* {food_items}\n\n"
    message += f"🔄 *Status:* {status_display}\n"
    
    if notes:
        message += f"📝 *Note:* {notes}\n"
    
    if new_status == 'delivered':
        message += f"\n⏰ *Delivered at:* {datetime.now().strftime('%I:%M %p')}\n\n"
        message += "🌟 *How was your experience?*\n"
        message += "We'd love to hear your feedback!\n\n"
        message += "Tap '📝 My Orders' below to leave a review!"
    
    return message

# ===== LOCATION SELECTION HANDLERS =====
async def select_location_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show location type selection (Level 1)."""
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("🏢 Hostel", callback_data='hostel_type')],
        [InlineKeyboardButton("🎓 Other Campus Locations", callback_data='campus_locations')],
        [InlineKeyboardButton("⬅️ Back to Cart", callback_data='view_cart')]
    ]
    
    await query.edit_message_text(
        f"📍 *Select delivery location type:*\n\n"
        f"🏢 *Hostel:* For residential hall deliveries\n"
        f"🎓 *Other Campus Locations:* For academic buildings & other locations",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def select_hostel_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show hostel type selection (Level 2A)."""
    query = update.callback_query
    await query.answer()
    
    # Clear any previous location data
    context.user_data['delivery_type'] = 'hostel'
    if 'selected_location' in context.user_data:
        del context.user_data['selected_location']
    
    keyboard = [
        [InlineKeyboardButton("♂️ Male Halls", callback_data='male_halls')],
        [InlineKeyboardButton("♀️ Female Halls", callback_data='female_halls')],
        [InlineKeyboardButton("⬅️ Back", callback_data='back_location_type')]
    ]
    
    await query.edit_message_text(
        "🏢 *Select Hostel Type:*\n\n"
        "Choose your residential hall type:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def select_campus_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show campus location selection (Level 2B)."""
    query = update.callback_query
    await query.answer()
    
    # Set delivery type
    context.user_data['delivery_type'] = 'campus_location'
    # Clear any hostel-specific data
    for key in ['selected_hall', 'selected_block', 'selected_floor', 'selected_room', 'room_code']:
        if key in context.user_data:
            del context.user_data[key]
    
    keyboard = []
    for loc_key, loc_info in CAMPUS_LOCATIONS.items():
        keyboard.append([
            InlineKeyboardButton(
                f"{loc_info['name']}",
                callback_data=f'campus_loc_{loc_key}'
            )
        ])
    
    keyboard.append([
        InlineKeyboardButton("⬅️ Back", callback_data='back_location_type'),
        InlineKeyboardButton("❓ Custom Location", callback_data='custom_location')
    ])
    
    await query.edit_message_text(
        "🎓 *Select Campus Location:*\n\n"
        "Choose your delivery location:\n\n"
        "*Note:* No room number needed for these locations.",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def confirm_campus_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Confirm campus location and ask for email."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('campus_loc_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    loc_key = callback_data[11:]  # Remove 'campus_loc_'
    location_info = CAMPUS_LOCATIONS.get(loc_key)
    
    if not location_info:
        await query.edit_message_text("❌ Location not found.")
        return
    
    # Save location info
    context.user_data['selected_location'] = location_info['name']
    context.user_data['location_code'] = location_info['code']
    context.user_data['room_code'] = f"{location_info['code']}_MAIN"  # Simple room code
    
    selected_items = context.user_data.get('selected_items', [])
    cart_summary = format_cart_summary(selected_items)
    
    food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
    
    context.user_data['waiting_for_email'] = True
    
    await query.edit_message_text(
        f"📍 *Campus Location Set!*\n\n"
        f"🏛️ *Location:* {location_info['name']}\n"
        f"📍 *Location Code:* `{location_info['code']}`\n\n"
        f"{cart_summary}\n\n"
        f"📧 *Enter your {ALLOWED_DOMAIN} email:*\n\n"
        "Type your email below:",
        parse_mode='Markdown'
    )

async def handle_custom_location(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle custom location input."""
    query = update.callback_query
    await query.answer()
    
    # Ask user to type custom location
    context.user_data['waiting_for_custom_location'] = True
    
    keyboard = [[InlineKeyboardButton("⬅️ Cancel", callback_data='campus_locations')]]
    
    await query.edit_message_text(
        "📍 *Custom Location*\n\n"
        "Please type your custom delivery location:\n\n"
        "Examples:\n"
        "• Library\n"
        "• Sports Complex\n"
        "• Admin Building\n\n"
        "Type your location below:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

def prepare_order_notification(order_data):
    """Prepare notification text with PROPER Markdown escaping (V1)."""
    # Helper function to safely escape text
    def safe_text(text, max_length=50):
        if not text:
            return "N/A"
        text = str(text)
        # FIX: Changed version=2 to version=1 to match parse_mode='Markdown'
        text = escape_markdown(text, version=1)
        if len(text) > max_length:
            return text[:max_length] + "..."
        return text
    
    # Get order details with PROPER escaping
    order_id = safe_text(order_data.get('order_id'))
    customer_name = safe_text(order_data.get('telegram_username', order_data.get('telegram_user_id', 'N/A')))
    email = safe_text(order_data.get('customer_email'))
    
    # Determine location display
    delivery_type = order_data.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        hall = safe_text(order_data.get('delivery_hall', 'Unknown'))
        room = safe_text(order_data.get('room_code', 'Unknown'))
        location = f"{hall} Hall, Room {room}"
    else:
        location = safe_text(order_data.get('delivery_location', 'Unknown Location'))
    
    # Food items
    food_items = safe_text(order_data.get('food_items', 'No items'), max_length=80)
    
    # Amount
    try:
        amount = float(order_data.get('total_amount', 0) or 0)
        amount_str = f"₦{amount:,.2f}"
    except:
        amount_str = "₦0.00"
    
    timestamp = safe_text(order_data.get('timestamp', 'N/A'))
    payment_status = safe_text(order_data.get('payment_status', 'pending')).upper()
    
    # Create notification
    notification = f"🆕 *NEW ORDER ALERT!*\n\n"
    notification += f"📋 *Order ID:* `{order_id}`\n"
    notification += f"👤 *Customer:* {customer_name}\n"
    notification += f"📧 *Email:* {email}\n"
    notification += f"📍 *Location:* {location}\n"
    notification += f"🏠 *Type:* {'Hostel' if delivery_type == 'hostel' else 'Campus Location'}\n\n"
    notification += f"🍽️ *Items:* {food_items}\n\n"
    notification += f"💰 *Amount:* {amount_str}\n"
    notification += f"💳 *Payment Status:* {payment_status}\n"
    notification += f"⏰ *Order Time:* {timestamp}\n\n"
    notification += f"To view: `/order_status {order_id.replace('`', '')}`"
    
    return notification

def prepare_order_notification_plain(order_data):
    """Same as above but ensures no markdown characters."""
    notification = prepare_order_notification(order_data)
    # Remove any potential markdown characters
    notification = notification.replace('*', '').replace('_', '').replace('`', '')
    return notification


async def send_order_notification(context: ContextTypes.DEFAULT_TYPE, order_data):
    """Send notification to all notification admins and groups."""
    # For groups: plain text (no markdown)
    group_notification = prepare_order_notification_plain(order_data)
    # For admins: can use formatted text
    admin_notification = prepare_order_notification(order_data)
    
    success_count = 0
    total_recipients = 0
    
    # List of groups where bot was kicked (add them here)
    KICKED_GROUPS = [-1003206857681]  # Add the kicked group ID
    
    # Send to individual notification admins (can use markdown)
    if NOTIFICATION_ADMINS:
        for admin_id in NOTIFICATION_ADMINS:
            total_recipients += 1
            try:
                await context.bot.send_message(
                    chat_id=admin_id,
                    text=admin_notification,
                    parse_mode='Markdown'
                )
                success_count += 1
                logger.info(f"Notification sent to admin {admin_id}")
            except Exception as e:
                logger.error(f"Failed to send to admin {admin_id}: {e}")
    
    # Send to notification groups (PLAIN TEXT for bot compatibility)
    if NOTIFICATION_GROUPS:
        for group_id in NOTIFICATION_GROUPS:
            # Skip kicked groups
            if group_id in KICKED_GROUPS:
                logger.warning(f"Skipping kicked group {group_id}")
                continue
                
            total_recipients += 1
            try:
                # Groups get PLAIN TEXT so other bots can read it
                await context.bot.send_message(
                    chat_id=group_id,
                    text=group_notification,
                    parse_mode=None  # NO markdown
                )
                success_count += 1
                logger.info(f"Notification sent to group {group_id}")
            except telegram.error.Forbidden as e:
                if "kicked" in str(e).lower():
                    logger.error(f"Bot was kicked from group {group_id}. Add to KICKED_GROUPS list.")
                else:
                    logger.error(f"Forbidden error for group {group_id}: {e}")
            except Exception as e:
                logger.error(f"Failed to send to group {group_id}: {e}")
    
    logger.info(f"Notifications sent to {success_count}/{total_recipients} recipients")
    return success_count > 0
    
# ===== HOSTEL SELECTION FUNCTIONS =====
async def male_halls(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show male halls."""
    query = update.callback_query
    await query.answer()
    
    selected_items = context.user_data.get('selected_items', [])
    
    if not selected_items:
        await query.edit_message_text("❌ Please add items to cart first.")
        return
    
    # Set delivery type
    context.user_data['delivery_type'] = 'hostel'
    
    keyboard = []
    for hall in MALE_HALLS:
        keyboard.append([InlineKeyboardButton(f"🏢 {hall} Hall", callback_data=f'hall_{hall}')])
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data='hostel_type')])
    
    await query.edit_message_text(
        "🏢 *Male Halls*\nSelect your delivery hall:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def female_halls(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show female halls."""
    query = update.callback_query
    await query.answer()
    
    selected_items = context.user_data.get('selected_items', [])
    
    if not selected_items:
        await query.edit_message_text("❌ Please add items to cart first.")
        return
    
    # Set delivery type
    context.user_data['delivery_type'] = 'hostel'
    
    keyboard = []
    for hall in FEMALE_HALLS:
        keyboard.append([InlineKeyboardButton(f"🏢 {hall} Hall", callback_data=f'hall_{hall}')])
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data='hostel_type')])
    
    await query.edit_message_text(
        "🏢 *Female Halls*\nSelect your delivery hall:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

# Find the function that handles hall selection (around line 1100-1200)
async def select_block(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show block selection after hall selection."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('hall_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    hall_name = callback_data[5:]  # Remove 'hall_'
    context.user_data['selected_hall'] = hall_name
    
    keyboard = []
    row = []
    for i, block in enumerate(BLOCKS):
        row.append(InlineKeyboardButton(f"🏢 {block}", callback_data=f'block_{block}'))
        if (i + 1) % 3 == 0 or i == len(BLOCKS) - 1:
            keyboard.append(row)
            row = []
    
    # Determine back button based on hall type
    if hall_name in MALE_HALLS:
        back_callback = 'male_halls'
    else:
        back_callback = 'female_halls'
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data=back_callback)])
    
    await query.edit_message_text(
        f"📍 *Hall Selected: {hall_name} Hall*\n\n"
        "🏢 *Select your block:*\n"
        "(A, B, C, D, E, F, G)",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )
async def select_floor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show floor selection after block selection."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('block_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    block = callback_data[6:]
    context.user_data['selected_block'] = block
    
    keyboard = []
    row = []
    for i, floor in enumerate(FLOORS):
        row.append(InlineKeyboardButton(f"🏢 {floor}", callback_data=f'floor_{floor}'))
        if (i + 1) % 2 == 0 or i == len(FLOORS) - 1:
            keyboard.append(row)
            row = []
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data=f'back_block_{block}')])
    
    await query.edit_message_text(
        f"📍 *Block Selected: {block} Block*\n\n"
        "🏢 *Select your floor:*\n"
        "(100, 200, 300, 400)",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def select_room(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show room number selection after floor selection."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('floor_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    floor = callback_data[6:]
    context.user_data['selected_floor'] = floor
    
    keyboard = []
    row = []
    for i, room in enumerate(ROOM_NUMBERS):
        row.append(InlineKeyboardButton(f"🚪 {room}", callback_data=f'room_{room}'))
        if (i + 1) % 4 == 0 or i == len(ROOM_NUMBERS) - 1:
            keyboard.append(row)
            row = []
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data=f'back_floor_{floor}')])
    
    await query.edit_message_text(
        f"📍 *Floor Selected: {floor} Floor*\n\n"
        "🚪 *Select your room number:*\n"
        "(1-8)",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def confirm_room(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Confirm room selection and ask for email."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('room_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    room = callback_data[5:]
    context.user_data['selected_room'] = room
    
    hall = context.user_data.get('selected_hall', 'Unknown')
    block = context.user_data.get('selected_block', 'Unknown')
    floor = context.user_data.get('selected_floor', 'Unknown')
    
    room_code = generate_room_code(block, floor, room)
    context.user_data['room_code'] = room_code
    
    selected_items = context.user_data.get('selected_items', [])
    cart_summary = format_cart_summary(selected_items)
    
    food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
    
    context.user_data['waiting_for_email'] = True
    
    await query.edit_message_text(
        f"📍 *Delivery Location Set!*\n\n"
        f"🏢 *Hall:* {hall} Hall\n"
        f"🏢 *Block:* {block}\n"
        f"🏢 *Floor:* {floor}\n"
        f"🚪 *Room:* {room}\n"
        f"📍 *Room Code:* `{room_code}`\n\n"
        f"{cart_summary}\n\n"
        f"📧 *Enter your {ALLOWED_DOMAIN} email:*\n\n"
        "Type your email below:",
        parse_mode='Markdown'
    )

# ===== BACK BUTTON HANDLERS =====
async def back_location_type(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to location type selection."""
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("🏢 Hostel", callback_data='hostel_type')],
        [InlineKeyboardButton("🎓 Other Campus Locations", callback_data='campus_locations')],
        [InlineKeyboardButton("⬅️ Back to Cart", callback_data='view_cart')]
    ]
    
    await query.edit_message_text(
        f"📍 *Select delivery location type:*\n\n"
        f"🏢 *Hostel:* For residential hall deliveries\n"
        f"🎓 *Other Campus Locations:* For academic buildings & other locations",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def back_male_halls(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to male halls selection."""
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("♂️ Male Halls", callback_data='male_halls')],
        [InlineKeyboardButton("♀️ Female Halls", callback_data='female_halls')],
        [InlineKeyboardButton("⬅️ Back", callback_data='back_location_type')]
    ]
    
    await query.edit_message_text(
        "🏢 *Select Hostel Type:*\n\n"
        "Choose your residential hall type:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def back_female_halls(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to female halls selection."""
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("♂️ Male Halls", callback_data='male_halls')],
        [InlineKeyboardButton("♀️ Female Halls", callback_data='female_halls')],
        [InlineKeyboardButton("⬅️ Back", callback_data='back_location_type')]
    ]
    
    await query.edit_message_text(
        "🏢 *Select Hostel Type:*\n\n"
        "Choose your residential hall type:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def back_block(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to block selection."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('back_block_'):
        return
    
    hall = context.user_data.get('selected_hall', 'Unknown')
    
    keyboard = []
    row = []
    for i, block in enumerate(BLOCKS):
        row.append(InlineKeyboardButton(f"🏢 {block}", callback_data=f'block_{block}'))
        if (i + 1) % 3 == 0 or i == len(BLOCKS) - 1:
            keyboard.append(row)
            row = []
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data=f'back_to_{"male" if hall in MALE_HALLS else "female"}_halls')])
    
    await query.edit_message_text(
        f"📍 *Hall Selected: {hall} Hall*\n\n"
        "🏢 *Select your block:*\n"
        "(A, B, C, D, E, F, G)",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def back_floor(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to floor selection."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('back_floor_'):
        return
    
    block = context.user_data.get('selected_block', 'Unknown')
    
    keyboard = []
    row = []
    for i, floor in enumerate(FLOORS):
        row.append(InlineKeyboardButton(f"🏢 {floor}", callback_data=f'floor_{floor}'))
        if (i + 1) % 2 == 0 or i == len(FLOORS) - 1:
            keyboard.append(row)
            row = []
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data=f'back_block_{block}')])
    
    await query.edit_message_text(
        f"📍 *Block Selected: {block} Block*\n\n"
        "🏢 *Select your floor:*\n"
        "(100, 200, 300, 400)",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

# ===== ADMIN FUNCTIONS =====
def is_command_admin(user_id):
    """Check if user is a command admin OR an Owner."""
    return user_id in ADMIN_IDS or user_id in OWNER_IDS

def is_super_admin(user_id):
    """Check if user is ONE OF the Owners/Super Admins."""
    return user_id in OWNER_IDS

def is_notification_admin(user_id):
    """Check if user is a notification admin."""
    return user_id in NOTIFICATION_ADMINS

# For backward compatibility, keep is_admin as command admin
def is_admin(user_id):
    """Check if user is a command admin (backward compatibility)."""
    return is_command_admin(user_id)

async def admin_view_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin callback to view specific order from notification - FIXED with Headers"""
    query = update.callback_query
    await query.answer()
    
    if not is_command_admin(query.from_user.id):
        await query.edit_message_text("❌ Admin only command.")
        return
    
    callback_data = query.data
    if not callback_data.startswith('admin_status_'):
        return
    
    # Extract order_id handling both old and new formats (with pipes)
    data_part = callback_data[13:]
    
    if '|' in data_part:
        if '_view' in data_part:
            order_id = data_part.replace('_view', '').split('|')[0]
        elif '_update' in data_part:
            order_id = data_part.replace('_update', '').split('|')[0]
        else:
            order_id = data_part.split('|')[0]
    else:
        if '_view' in data_part:
            order_id = data_part.replace('_view', '')
        elif '_update' in data_part:
            order_id = data_part.replace('_update', '')
        else:
            order_id = data_part
    
    order = get_order_by_id(order_id)
    
    if not order:
        await query.edit_message_text(f"❌ Order `{order_id}` not found.")
        return
    
    # Show order details
    order_id = order.get('order_id')
    timestamp = order.get('timestamp', 'Unknown')
    payment_status = order.get('payment_status', 'pending')
    
    # Determine location display
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
    else:
        location = order.get('delivery_location', 'Unknown Location')
    
    # ✅ ADDED VISUAL HEADER FOR SAFETY
    if payment_status == 'completed':
        header = "✅ PAID ORDER"
    elif payment_status == 'cancelled':
        header = "❌ CANCELLED ORDER"
    else:
        header = "⚠️ UNPAID / PENDING PAYMENT"

    # Use PLAIN TEXT formatting - no markdown
    message = f"{header}\n"
    message += f"📋 Order Details for Admin\n\n"
    message += f"🆔 Order ID: {order_id}\n"
    message += f"📅 Order Time: {timestamp}\n"
    message += f"👤 Customer: {order.get('telegram_username', 'N/A')} (ID: {order.get('telegram_user_id')})\n"
    message += f"📧 Email: {order.get('customer_email', 'N/A')}\n"
    message += f"📍 Location: {location}\n"
    message += f"🏠 Type: {'Hostel' if delivery_type == 'hostel' else 'Campus Location'}\n\n"
    
    message += f"🍽️ Items: {order.get('food_items', 'No items')}\n\n"
    
    try:
        amount = float(order.get('total_amount', 0) or 0)
    except:
        amount = 0.0
    
    message += f"💰 Amount: ₦{amount:,.2f}\n"
    message += f"💳 Payment Status: {payment_status.upper()}\n"
    message += f"🔄 Delivery Status: {order.get('delivery_status', 'unknown').upper()}\n\n"
    
    if order.get('delivery_start_time'):
        message += f"🚚 Delivery Started: {order.get('delivery_start_time')}\n"
    
    if order.get('delivery_end_time'):
        message += f"✅ Delivered At: {order.get('delivery_end_time')}\n"
    
    keyboard = []
    
    # Only show action buttons if NOT cancelled
    if payment_status == 'completed' and order.get('delivery_status') != 'cancelled':
        keyboard.append([
            InlineKeyboardButton("🛒 Preparing", callback_data=f'admin_update_{order_id}|preparing'),
            InlineKeyboardButton("🚚 In Delivery", callback_data=f'admin_update_{order_id}|in_delivery')
        ])
        keyboard.append([
            InlineKeyboardButton("✅ Delivered", callback_data=f'admin_update_{order_id}|delivered'),
            InlineKeyboardButton("❌ Cancel", callback_data=f'admin_update_{order_id}|cancelled')
        ])
    elif payment_status != 'completed':
        # Limited options for unpaid orders
        keyboard.append([
            InlineKeyboardButton("❌ Cancel Order", callback_data=f'admin_update_{order_id}|cancelled')
        ])
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode=None 
    )

async def admin_report(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id
    
    # 🔒 LOCKED: Only Owner
    if not is_super_admin(user_id):
        await update.message.reply_text("⛔ Security: Only the Owner can view financial reports.")
        return
    
    # ... rest of function ...    
    # Database stats
    total_orders_count = get_orders_count() # All time records
    total_revenue = get_total_revenue() # This function is already safe (checks for 'completed')
    
    # Active orders (Safe: get_active_orders already filters out delivered/cancelled)
    active_orders = len(get_active_orders())
    
    # Today's stats need manual filtering
    today_orders = get_todays_orders()
    
    # ✅ FIX: Calculate today's revenue strictly from COMPLETED payments
    today_revenue = 0
    today_paid_count = 0
    
    if today_orders:
        for order in today_orders:
            if order.get('payment_status') == 'completed':
                today_revenue += order.get('total_amount', 0)
                today_paid_count += 1

    report = "📊 ZIONBITES ADMIN REPORT\n\n"
    report += f"📅 Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
    report += f"📦 Total Records: {total_orders_count}\n"
    report += f"💰 Total Revenue (Verified): ₦{total_revenue:,.2f}\n"
    report += f"🚚 Active Deliveries: {active_orders}\n"
    report += f"💰 Delivery Fee: ₦{DELIVERY_FEE:,}\n\n"
    
    if today_orders:
        report += f"📈 Today's Performance ({datetime.now().strftime('%Y-%m-%d')}):\n"
        report += f"• Attempted Orders: {len(today_orders)}\n"
        report += f"• ✅ Paid & Valid: {today_paid_count}\n"
        report += f"• 💰 Today's Revenue: ₦{today_revenue:,.2f}\n\n"
    
    # Status Breakdown
    try:
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute('''
        SELECT delivery_status, COUNT(*) as count 
        FROM orders 
        GROUP BY delivery_status
        ''')
        status_counts = cursor.fetchall()
        conn.close()
        
        report += "Order Status Breakdown:\n"
        for status, count in status_counts:
            status_display = DELIVERY_STATUSES.get(status, status)
            report += f"• {status_display}: {count}\n"
    except sqlite3.Error as e:
        report += f"\n⚠️ Error fetching status breakdown: {e}\n"
    
    report += f"\nAdmin Commands:\n"
    report += "/deliveries - View active deliveries\n"
    report += "/update_status - Update delivery status\n"
    report += "/db_stats - Top customers (Paid)\n"
    
    await update.message.reply_text(
        report,
        reply_markup=get_bottom_menu()
    )

async def admin_deliveries(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command to view active deliveries."""
    user_id = update.message.from_user.id
    
    if not is_command_admin(user_id):
        await update.message.reply_text("❌ Access denied. Admin only.")
        return
    
    active_orders = get_active_orders()
    
    if not active_orders:
        await update.message.reply_text(
            "✅ No Active Deliveries\n\n"
            "All orders have been delivered or are waiting to be prepared."
        )
        return
    
    message = f"🚚 Active Deliveries - {len(active_orders)} orders\n\n"
    
    for i, order in enumerate(active_orders, 1):
        status = DELIVERY_STATUSES.get(order.get('delivery_status', ''), order.get('delivery_status', 'Unknown'))
        
        food_items = order.get('food_items', '')
        if len(food_items) > 30:
            food_items = food_items[:27] + "..."
        
        # Determine location display
        delivery_type = order.get('delivery_type', 'hostel')
        if delivery_type == 'hostel':
            location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
        else:
            location = order.get('delivery_location', 'Unknown Location')
        
        message += f"{i}. {order.get('order_id', 'Unknown')}\n"
        message += f"   🕒 {order.get('timestamp', '')[:16] if order.get('timestamp') else 'Unknown time'}\n"
        message += f"   📍 {location}\n"
        message += f"   🍽️ {food_items}\n"
        message += f"   🔄 Status: {status}\n"
        message += f"   👤 Customer: {order.get('telegram_username', 'N/A')}\n\n"
    
    message += "\nTo update status: Use /update_status <order_id>"
    
    await update.message.reply_text(message)

async def admin_update_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command to update delivery status - UPDATED WITH PIPE SEPARATOR"""
    user_id = update.message.from_user.id
    
    if not is_command_admin(user_id):
        await update.message.reply_text("❌ Access denied. Admin only.")
        return
    
    if not context.args:
        await update.message.reply_text(
            "📝 *Update Delivery Status*\n\n"
            "Usage: /update_status <order_id>\n\n"
            "Or send an order ID to update:",
            parse_mode='Markdown'
        )
        
        context.user_data['admin_waiting_order_id'] = True
        return
    
    order_id = context.args[0]
    await process_order_status_update(update, context, order_id)

async def process_order_status_update(update: Update, context: ContextTypes.DEFAULT_TYPE, search_term):
    """Process order status update with PAYMENT SAFETY CHECK."""
    order = search_order(search_term)
    
    if not order:
        await update.message.reply_text(f"❌ Order `{search_term}` not found.")
        return
    
    order_id = order.get('order_id')
    payment_status = order.get('payment_status', 'pending')
    
    # ==============================================================================
    # ✅ CRITICAL SAFETY CHECK: Prevent updating unpaid orders
    # ==============================================================================
    if payment_status != 'completed':
        # Check if it's already cancelled
        if order.get('delivery_status') == 'cancelled':
             await update.message.reply_text(
                f"⚠️ *Cannot Update: Order is Cancelled*\n\n"
                f"Order `{order_id}` is already cancelled.",
                parse_mode='Markdown'
            )
             return

        # Show warning for unpaid orders
        await update.message.reply_text(
            f"⚠️ *PAYMENT WARNING* ⚠️\n\n"
            f"Order `{order_id}` is **NOT PAID**.\n"
            f"Status: `{payment_status.upper()}`\n\n"
            f"❌ You cannot process a delivery for an unpaid order.\n"
            f"If the user has paid manually, use /debug to verify.",
            parse_mode='Markdown'
        )
        return
    # ==============================================================================

    current_status_display = DELIVERY_STATUSES.get(
        order.get('delivery_status', 'preparing'), 
        'Unknown'
    )

    # Create keyboard with pipe separator
    keyboard = [
        [
            InlineKeyboardButton("🛒 Preparing", callback_data=f'admin_status_{order_id}|preparing'),
            InlineKeyboardButton("🚚 In Delivery", callback_data=f'admin_status_{order_id}|in_delivery')
        ],
        [
            InlineKeyboardButton("✅ Delivered", callback_data=f'admin_status_{order_id}|delivered'),
            InlineKeyboardButton("❌ Cancelled", callback_data=f'admin_status_{order_id}|cancelled')
        ]
    ]

    # Determine location display
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        hall = order.get('delivery_hall', 'Unknown')
        room_code = order.get('room_code', 'Unknown')
        location = f"{hall} Hall, Room {room_code}"
    else:
        location = order.get('delivery_location', 'Unknown Location')
    
    # Use PLAIN TEXT to avoid formatting issues
    message = (
        f"📝 Update Delivery Status\n\n"
        f"📋 Order ID: {order_id}\n"
        f"📍 Location: {location}\n"
        f"🔄 Current Status: {current_status_display}\n\n"
        f"Select new status:"
    )

    await update.message.reply_text(
        text=message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode=None  # Plain text - no formatting
    )

async def admin_check_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command to check specific order status with better search - UPDATED WITH PIPE SEPARATOR"""
    user_id = update.message.from_user.id
    
    if not is_command_admin(user_id):
        await update.message.reply_text("❌ Access denied. Admin only.")
        return
    
    if not context.args:
        await update.message.reply_text(
            "🔍 Check Order Status\n\n"
            "Usage: /order_status <order_id>\n\n"
            "Examples:\n"
            "/order_status ZION-20251229-ABC123\n"
            "/order_status ABC123\n"
            "/order_status 20251229"
        )
        return
    
    search_term = context.args[0].strip()
    order = search_order(search_term)
    
    if not order:
        all_orders = get_all_orders()
        sample_orders = all_orders[-5:] if all_orders else []
        
        message = "❌ Order Not Found\n\n"
        message += f"Search: {search_term}\n\n"
        
        if sample_orders:
            message += "Recent orders format:\n"
            for o in sample_orders:
                message += f"• {o.get('order_id', 'N/A')}\n"
        
        await update.message.reply_text(message)
        return
    
    order_id = order.get('order_id')
    status = DELIVERY_STATUSES.get(order.get('delivery_status', ''), order.get('delivery_status', 'Unknown'))
    
    # Determine location display
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
    else:
        location = order.get('delivery_location', 'Unknown Location')
    
    message = f"📋 Order Details: {order_id}\n\n"
    message += f"📅 Order Time: {order.get('timestamp', '')}\n"
    message += f"👤 Customer: {order.get('telegram_username', 'N/A')} (ID: {order.get('telegram_user_id')})\n"
    message += f"📧 Email: {order.get('customer_email', '')}\n"
    message += f"📍 Location: {location}\n"
    message += f"🍽️ Items: {order.get('food_items', '')}\n"
    message += f"💰 Amount: ₦{float(order.get('total_amount', 0)):,.2f}\n"
    message += f"🔄 Delivery Status: {status}\n"
    message += f"💳 Payment Status: {order.get('payment_status', 'unknown')}\n"
    message += f"🏠 Delivery Type: {delivery_type.replace('_', ' ').title()}\n"
    
    if order.get('delivery_start_time'):
        message += f"🚚 Delivery Started: {order.get('delivery_start_time')}\n"
    
    if order.get('delivery_end_time'):
        message += f"✅ Delivered At: {order.get('delivery_end_time')}\n"
    
    # UPDATED: Use pipe separator
    keyboard = [
        [
            InlineKeyboardButton("🛒 Preparing", callback_data=f'admin_status_{order_id}|preparing'),
            InlineKeyboardButton("🚚 In Delivery", callback_data=f'admin_status_{order_id}|in_delivery')
        ],
        [
            InlineKeyboardButton("✅ Delivered", callback_data=f'admin_status_{order_id}|delivered'),
            InlineKeyboardButton("❌ Cancelled", callback_data=f'admin_status_{order_id}|cancelled')
        ]
    ]
    
    await update.message.reply_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# ===== ADMIN MENU MANAGEMENT =====
async def admin_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin menu management command."""
    if update.callback_query:
        query = update.callback_query
        await query.answer()
        user_id = query.from_user.id
        message = query.edit_message_text
    else:
        user_id = update.message.from_user.id
        message = update.message.reply_text
    
    # 🔒 LOCKED: Only Owner
    if not is_super_admin(user_id):
        await update.message.reply_text("⛔ Security: Only the Owner can edit the menu.")
        return
    
    keyboard = [
        [InlineKeyboardButton("📋 View Menu", callback_data='admin_view_menu')],
        [InlineKeyboardButton("➕ Add Item", callback_data='admin_add_item')],
        [InlineKeyboardButton("✏️ Edit Item", callback_data='admin_edit_item')],
        [InlineKeyboardButton("❌ Remove Item", callback_data='admin_remove_item')],
        [InlineKeyboardButton("🔄 Reload Menu", callback_data='admin_reload_menu')],
        [InlineKeyboardButton("⬅️ Back", callback_data='admin_back')]
    ]
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    
    if update.callback_query:
        await query.edit_message_text(
            "🍽️ *Menu Management*\n\n"
            "Select an option to manage the menu:",
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )
    else:
        await update.message.reply_text(
            "🍽️ *Menu Management*\n\n"
            "Select an option to manage the menu:",
            reply_markup=reply_markup,
            parse_mode='Markdown'
        )

async def admin_view_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View current menu items."""
    query = update.callback_query
    await query.answer()
    
    menu_items = FOOD_ITEMS
    
    if not menu_items:
        await query.edit_message_text(
            "📋 *Current Menu*\n\nNo items in menu.",
            parse_mode='Markdown'
        )
        return
    
    message = "📋 *Current Menu*\n\n"
    for i, (code, item) in enumerate(menu_items.items(), 1):
        message += f"{i}. *{item['name']}*\n"
        message += f"   💰 Price: ₦{item['price']:,}\n"
        message += f"   🔗 Code: `{code}`\n\n"
    
    message += f"*Total items:* {len(menu_items)}"
    
    keyboard = [[InlineKeyboardButton("⬅️ Back", callback_data='admin_menu')]]
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def admin_add_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Add new menu item."""
    query = update.callback_query
    await query.answer()
    
    context.user_data['admin_adding_item'] = True
    context.user_data['admin_step'] = 'item_name'
    
    await query.edit_message_text(
        "➕ *Add New Menu Item*\n\n"
        "Step 1: Enter the item name:\n"
        "(e.g., 'Fried Rice & Chicken')",
        parse_mode='Markdown'
    )

async def admin_edit_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Edit existing menu item."""
    query = update.callback_query
    await query.answer()
    
    menu_items = FOOD_ITEMS
    
    if not menu_items:
        await query.edit_message_text(
            "📋 *No items to edit*\n\nMenu is empty.",
            parse_mode='Markdown'
        )
        return
    
    keyboard = []
    for code, item in menu_items.items():
        keyboard.append([
            InlineKeyboardButton(
                f"✏️ {item['name'][:20]} - ₦{item['price']:,}",
                callback_data=f'admin_edit_{code}'
            )
        ])
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data='admin_menu')])
    
    await query.edit_message_text(
        "✏️ *Edit Menu Item*\n\n"
        "Select item to edit:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def admin_remove_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Remove menu item."""
    query = update.callback_query
    await query.answer()
    
    menu_items = FOOD_ITEMS
    
    if not menu_items:
        await query.edit_message_text(
            "❌ *No items to remove*\n\nMenu is empty.",
            parse_mode='Markdown'
        )
        return
    
    keyboard = []
    for code, item in menu_items.items():
        keyboard.append([
            InlineKeyboardButton(
                f"❌ {item['name'][:20]} - ₦{item['price']:,}",
                callback_data=f'admin_delete_{code}'
            )
        ])
    
    keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data='admin_menu')])
    
    await query.edit_message_text(
        "❌ *Remove Menu Item*\n\n"
        "Select item to remove:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def admin_reload_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Reload menu from file."""
    query = update.callback_query
    await query.answer()
    
    # Use global keyword at the beginning
    global FOOD_ITEMS
    FOOD_ITEMS = menu_manager.reload_menu()
    
    await query.edit_message_text(
        "🔄 *Menu Reloaded*\n\n"
        f"Menu refreshed ({len(FOOD_ITEMS)} items)",
        parse_mode='Markdown'
    )

async def admin_edit_item_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Edit specific item details."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    if not callback_data.startswith('admin_edit_'):
        return
    
    item_code = callback_data[11:]
    menu_items = FOOD_ITEMS
    item = menu_items.get(item_code)
    
    if not item:
        await query.edit_message_text("❌ Item not found.")
        return
    
    context.user_data['admin_editing_item'] = item_code
    context.user_data['admin_step'] = 'edit_item_name'
    
    await query.edit_message_text(
        f"✏️ *Editing: {item['name']}*\n\n"
        f"Current price: ₦{item['price']:,}\n\n"
        "Enter new name for this item:",
        parse_mode='Markdown'
    )

async def admin_delete_item_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Confirm deletion of menu item."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    if not callback_data.startswith('admin_delete_'):
        return
    
    item_code = callback_data[13:]
    menu_items = FOOD_ITEMS
    item = menu_items.get(item_code)
    
    if not item:
        await query.edit_message_text("❌ Item not found.")
        return
    
    keyboard = [
        [
            InlineKeyboardButton("✅ Yes, Delete", callback_data=f'admin_confirm_delete_{item_code}'),
            InlineKeyboardButton("❌ No, Cancel", callback_data='admin_menu')
        ]
    ]
    
    await query.edit_message_text(
        f"⚠️ *Confirm Delete*\n\n"
        f"Are you sure you want to delete:\n"
        f"*{item['name']}* - ₦{item['price']:,}\n\n"
        f"This action cannot be undone!",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def admin_confirm_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Confirm and delete menu item."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    if not callback_data.startswith('admin_confirm_delete_'):
        return
    
    item_code = callback_data[21:]
    
    success = menu_manager.delete_item(item_code)
    if success:
        global FOOD_ITEMS
        FOOD_ITEMS = menu_manager.get_menu()
        await query.edit_message_text(
            f"✅ *Item Deleted*\n\n"
            f"Successfully removed item from menu.\n\n"
            f"Menu has been updated!",
            parse_mode='Markdown'
        )
    else:
        await query.edit_message_text("❌ Failed to delete item.")

async def admin_back(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to admin menu."""
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("📋 View Menu", callback_data='admin_view_menu')],
        [InlineKeyboardButton("➕ Add Item", callback_data='admin_add_item')],
        [InlineKeyboardButton("✏️ Edit Item", callback_data='admin_edit_item')],
        [InlineKeyboardButton("❌ Remove Item", callback_data='admin_remove_item')],
        [InlineKeyboardButton("🔄 Reload Menu", callback_data='admin_reload_menu')],
    ]
    
    await query.edit_message_text(
        "🍽️ *Menu Management*\n\n"
        "Select an option to manage the menu:",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def handle_add_item_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle step-by-step item addition."""
    global FOOD_ITEMS  # Declare global at the beginning
    
    text = update.message.text.strip()
    step = context.user_data.get('admin_step')
    
    if step == 'item_name':
        context.user_data['item_name'] = text
        context.user_data['admin_step'] = 'item_price'
        
        await update.message.reply_text(
            "Step 2: Enter the item price (in Naira):\n"
            "(e.g., 1500)",
            parse_mode='Markdown'
        )
    
    elif step == 'item_price':
        try:
            price = int(text)
            item_name = context.user_data.get('item_name', '')
            
            item_code = item_name.lower().replace(' ', '_').replace('&', 'and')[:30]
            
            success = menu_manager.update_item(item_code, item_name, price)
            if success:
                FOOD_ITEMS = menu_manager.get_menu()
                
                await update.message.reply_text(
                    f"✅ *Item Added Successfully!*\n\n"
                    f"*Name:* {item_name}\n"
                    f"*Price:* ₦{price:,}\n"
                    f"*Code:* `{item_code}`\n\n"
                    f"Menu has been updated live!",
                    parse_mode='Markdown',
                    reply_markup=get_bottom_menu()
                )
                
                context.user_data.pop('admin_adding_item', None)
                context.user_data.pop('admin_step', None)
                context.user_data.pop('item_name', None)
            else:
                await update.message.reply_text(
                    "❌ Failed to save item. Please try again.",
                    parse_mode='Markdown'
                )
            
        except ValueError:
            await update.message.reply_text(
                "❌ Invalid price. Please enter a number:\n"
                "(e.g., 1500)",
                parse_mode='Markdown'
            )

async def handle_edit_item_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle step-by-step item editing."""
    global FOOD_ITEMS  # Declare global at the beginning
    
    text = update.message.text.strip()
    step = context.user_data.get('admin_step')
    item_code = context.user_data.get('admin_editing_item')
    
    if not item_code:
        return
    
    menu_items = FOOD_ITEMS
    old_item = menu_items.get(item_code)
    
    if not old_item:
        return
    
    if step == 'edit_item_name':
        new_name = text
        context.user_data['new_item_name'] = new_name
        context.user_data['admin_step'] = 'edit_item_price'
        
        await update.message.reply_text(
            f"Enter new price for *{new_name}*:\n"
            f"(Current price: ₦{old_item['price']:,})",
            parse_mode='Markdown'
        )
    
    elif step == 'edit_item_price':
        try:
            new_price = int(text)
            new_name = context.user_data.get('new_item_name', old_item['name'])
            
            success = menu_manager.update_item(item_code, new_name, new_price)
            if success:
                FOOD_ITEMS = menu_manager.get_menu()
                
                await update.message.reply_text(
                    f"✅ *Item Updated Successfully!*\n\n"
                    f"*Old Name:* {old_item['name']}\n"
                    f"*New Name:* {new_name}\n"
                    f"*Old Price:* ₦{old_item['price']:,}\n"
                    f"*New Price:* ₦{new_price:,}\n\n"
                    f"Menu has been updated live!",
                    parse_mode='Markdown',
                    reply_markup=get_bottom_menu()
                )
                
                context.user_data.pop('admin_editing_item', None)
                context.user_data.pop('admin_step', None)
                context.user_data.pop('new_item_name', None)
            else:
                await update.message.reply_text(
                    "❌ Failed to update item. Please try again.",
                    parse_mode='Markdown'
                )
            
        except ValueError:
            await update.message.reply_text(
                "❌ Invalid price. Please enter a number:\n"
                "(e.g., 1500)",
                parse_mode='Markdown'
            )

async def handle_admin_status_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle the actual status update logic."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    # Expecting format: admin_update_ORDERID|STATUS
    
    if not callback_data.startswith('admin_update_'):
        return

    try:
        # Remove prefix
        data_part = callback_data.replace('admin_update_', '')
        
        if '|' not in data_part:
            await query.edit_message_text("❌ Invalid data format")
            return
            
        order_id, new_status = data_part.split('|', 1)
        
        # Perform the update
        # This function updates DB and notifies user
        success = await update_delivery_status(context, order_id, new_status, "Status updated by admin")
        
        if success:
            # Show success message
            status_display = DELIVERY_STATUSES.get(new_status, new_status)
            
            keyboard = [[InlineKeyboardButton("⬅️ Back to Order", callback_data=f'admin_status_{order_id}')]]
            
            await query.edit_message_text(
                f"✅ *Update Successful*\n\n"
                f"Order `{order_id}` is now: *{status_display}*\n"
                f"Customer has been notified.",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode='Markdown'
            )
        else:
            await query.edit_message_text(f"❌ Failed to update order {order_id}")
            
    except Exception as e:
        logger.error(f"Error in status update: {e}")
        await query.edit_message_text("❌ System error during update")

async def list_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all order IDs with status indicators (FIXED)."""
    if not is_command_admin(update.message.from_user.id):
        await update.message.reply_text("❌ Access denied. Admin only.")
        return
    
    orders = get_all_orders()
    
    if not orders:
        await update.message.reply_text("No orders in system.")
        return
    
    message = f"📋 *All Orders ({len(orders)})*\n"
    message += "Legend: ✅Paid ⏳Pending ❌Cancelled 🚚Active\n\n"
    
    orders_by_date = {}
    for order in orders:
        order_id = order.get('order_id', '')
        # Extract date from ID (assuming format ZION-20251229-...)
        # If ID format is different, fallback to timestamp
        try:
            date_part = order_id.split('-')[1]
        except:
            date_part = order.get('timestamp', 'Unknown')[:10]
            
        if date_part not in orders_by_date:
            orders_by_date[date_part] = []
        orders_by_date[date_part].append(order)
    
    # Sort dates new to old
    for date, day_orders in sorted(orders_by_date.items(), reverse=True):
        message += f"📅 *{date}* ({len(day_orders)})\n"
        
        # Show first 10 orders per day to avoid hitting message limit
        for order in day_orders[:10]:
            pid = order.get('order_id', 'N/A')
            p_status = order.get('payment_status', 'pending')
            d_status = order.get('delivery_status', 'preparing')
            
            # Determine Icon
            if p_status == 'completed':
                if d_status == 'delivered':
                    icon = "✅"
                elif d_status in ['preparing', 'in_delivery']:
                    icon = "🚚"
                elif d_status == 'cancelled':
                    icon = "❌"
                else:
                    icon = "✅"
            elif p_status == 'failed':
                icon = "❌"
            elif p_status == 'cancelled':
                icon = "🚫"
            else:
                icon = "⏳" # Pending payment
            
            message += f"{icon} `{pid}`\n"
            
        if len(day_orders) > 10:
            message += f"  ... and {len(day_orders) - 10} more\n"
        message += "\n"
    
    await update.message.reply_text(message, parse_mode='Markdown')

async def db_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show database statistics (FIXED: Top customers only includes paid orders)."""
    user_id = update.message.from_user.id
    # 🔒 LOCKED: Only Owner
    if not is_super_admin(user_id):
        await update.message.reply_text("⛔ Security: Only the Owner can view financial reports.")
        return
    
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            
            cursor.execute('SELECT COUNT(*) as total_orders FROM orders')
            total_orders = cursor.fetchone()['total_orders']
            
            cursor.execute('SELECT COUNT(*) as today_orders FROM orders WHERE DATE(timestamp) = DATE("now")')
            today_orders = cursor.fetchone()['today_orders']
            
            cursor.execute('SELECT COUNT(DISTINCT telegram_user_id) as unique_customers FROM orders')
            unique_customers = cursor.fetchone()['unique_customers']
            
            cursor.execute('SELECT SUM(total_amount) as total_revenue FROM orders WHERE payment_status = "completed"')
            total_revenue = cursor.fetchone()['total_revenue'] or 0
            
            cursor.execute('SELECT SUM(total_amount) as today_revenue FROM orders WHERE DATE(timestamp) = DATE("now") AND payment_status = "completed"')
            today_revenue = cursor.fetchone()['today_revenue'] or 0
            
            cursor.execute('''
            SELECT delivery_status, COUNT(*) as count 
            FROM orders 
            GROUP BY delivery_status 
            ORDER BY count DESC
            ''')
            status_counts = cursor.fetchall()
            
            # ✅ FIX: Added WHERE clause to filter only completed payments
            cursor.execute('''
            SELECT telegram_user_id, telegram_username, COUNT(*) as order_count, SUM(total_amount) as total_spent
            FROM orders 
            WHERE payment_status = 'completed' 
            GROUP BY telegram_user_id 
            ORDER BY total_spent DESC 
            LIMIT 5
            ''')
            top_customers = cursor.fetchall()
            
            # Get delivery type distribution
            cursor.execute('''
            SELECT delivery_type, COUNT(*) as count 
            FROM orders 
            GROUP BY delivery_type
            ''')
            delivery_types = cursor.fetchall()
            
            conn.close()
            
            message = "📊 DATABASE STATISTICS\n\n"
            message += f"📦 Total Order Records: {total_orders}\n"
            message += f"📅 Today's Records: {today_orders}\n"
            message += f"👥 Unique Customers: {unique_customers}\n"
            message += f"💰 Total Revenue (Paid): ₦{total_revenue:,.2f}\n"
            message += f"💰 Today's Revenue (Paid): ₦{today_revenue:,.2f}\n\n"
            
            message += "Delivery Type Distribution:\n"
            for delivery_type, count in delivery_types:
                type_display = "Hostel" if delivery_type == 'hostel' else "Campus Location"
                percentage = (count / total_orders * 100) if total_orders > 0 else 0
                message += f"• {type_display}: {count} ({percentage:.1f}%)\n"
            
            message += "\nDelivery Status Distribution:\n"
            for status, count in status_counts:
                status_display = DELIVERY_STATUSES.get(status, status)
                percentage = (count / total_orders * 100) if total_orders > 0 else 0
                message += f"• {status_display}: {count} ({percentage:.1f}%)\n"
            
            message += "\n🏆 Top Customers (by ACTUAL spending):\n"
            if not top_customers:
                message += "No paid orders yet.\n"
            else:
                for i, customer in enumerate(top_customers, 1):
                    username = customer['telegram_username'] or f"User {customer['telegram_user_id']}"
                    message += f"{i}. {username}\n"
                    message += f"   📦 Paid Orders: {customer['order_count']}\n"
                    message += f"   💰 Total Spent: ₦{customer['total_spent']:,.2f}\n"
            
            message += f"\n📁 Database File: {DB_FILE}"
            
            await update.message.reply_text(message)
            
    except sqlite3.Error as e:
        await update.message.reply_text(f"❌ Database error: {e}")

# ===== USER ORDER TRACKING =====
# ===== UPDATED my_orders function =====
async def my_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user's orders menu - only completed orders."""
    query = update.callback_query
    if query:
        await query.answer()
        user_id = query.from_user.id
        raw_name = query.from_user.username or query.from_user.first_name
    else:
        user_id = update.message.from_user.id
        raw_name = update.message.from_user.username or update.message.from_user.first_name
    
    # FIX: Escape the username for Markdown (Version 1)
    # We use version=1 because your bot uses parse_mode='Markdown' (not MarkdownV2)
    user_name = escape_markdown(str(raw_name), version=1)
    
    # Get completed orders only
    completed_orders = get_orders_by_user(user_id)
    
    # Get pending payments separately
    pending_payments = get_pending_payments_by_user(user_id)
    
    if not completed_orders and not pending_payments:
        message = f"📋 *Your Orders*\n\nYou haven't placed any successful orders yet.\n\nReady to order? Tap 'View Menu'!"
        keyboard = [[InlineKeyboardButton("🍽️ View Menu", callback_data='menu')]]
        
        if query:
            await query.edit_message_text(
                message,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode='Markdown'
            )
        else:
            await update.message.reply_text(
                message,
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode='Markdown'
            )
        return
    
    message = f"📋 *Your Orders*\n\n"
    message += f"👤 User: {user_name}\n\n"
    
    if completed_orders:
        message += f"✅ *Successful Orders:* {len(completed_orders)} order(s)\n"
    
    if pending_payments:
        message += f"⏳ *Pending Payments:* {len(pending_payments)} order(s)\n"
        message += f"(These orders will appear here once payment is completed)\n\n"
    else:
        message += "\n"
    
    message += "Select category to view:"
    
    keyboard = []
    
    if completed_orders:
        keyboard.append([
            InlineKeyboardButton(f"✅ Completed Orders ({len(completed_orders)})", 
                                callback_data='completed_orders')
        ])
    
    if pending_payments:
        keyboard.append([
            InlineKeyboardButton(f"⏳ Pending Payments ({len(pending_payments)})", 
                                callback_data='pending_payments')
        ])
    
    if completed_orders:
        keyboard.append([
            InlineKeyboardButton("📦 All Orders", callback_data='all_orders')
        ])
    
    keyboard.append([
        InlineKeyboardButton("🍽️ New Order", callback_data='menu'),
        InlineKeyboardButton("⬅️ Back", callback_data='back_start')
    ])
    
    if query:
        await query.edit_message_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    else:
        await update.message.reply_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )

async def pending_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user's pending/active orders."""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    user_orders_list = get_orders_by_user(user_id)
    
    pending_orders_list = []
    for order in user_orders_list:
        status = order.get('delivery_status', '')
        if status in ['preparing', 'in_delivery']:
            pending_orders_list.append(order)
    
    if not pending_orders_list:
        message = f"🛒 *Active/Pending Orders*\n\nNo active or pending orders found.\n\nYour active orders will appear here!"
        keyboard = [
            [InlineKeyboardButton("✅ Completed Orders", callback_data='delivered_orders')],
            [InlineKeyboardButton("📋 All Orders", callback_data='all_orders')],
            [InlineKeyboardButton("⬅️ Back to Orders", callback_data='my_orders')]
        ]
    else:
        pending_orders_list.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        
        message = f"🛒 *Active/Pending Orders - {len(pending_orders_list)} order(s)*\n\n"
        
        for i, order in enumerate(pending_orders_list[:5], 1):
            status = DELIVERY_STATUSES.get(order.get('delivery_status', ''), order.get('delivery_status', 'Unknown'))
            
            timestamp = order.get('timestamp', '')
            if timestamp:
                time_str = timestamp[:16]
            else:
                time_str = "Unknown time"
            
            food_items = order.get('food_items', 'No items')
            if len(food_items) > 30:
                food_items = food_items[:27] + "..."
            
            # Determine location display
            delivery_type = order.get('delivery_type', 'hostel')
            if delivery_type == 'hostel':
                location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
            else:
                location = order.get('delivery_location', 'Unknown Location')
            
            message += f"{i}. *{order['order_id']}*\n"
            message += f"   🕒 {time_str}\n"
            message += f"   📍 {location}\n"
            message += f"   🍽️ {food_items}\n"
            message += f"   💰 ₦{float(order.get('total_amount', 0)):,.2f}\n"
            message += f"   🔄 *Status:* {status}\n\n"
        
        if len(pending_orders_list) > 5:
            message += f"... and {len(pending_orders_list) - 5} more active orders.\n\n"
        
        message += "Tap on an order to see details and track delivery."
        
        keyboard = []
        for order in pending_orders_list[:3]:
            status_icon = "🛒" if order.get('delivery_status') == 'preparing' else "🚚"
            status_text = "Preparing" if order.get('delivery_status') == 'preparing' else "In Delivery"
            keyboard.append([
                InlineKeyboardButton(
                    f"{status_icon} {order['order_id'][:10]}... - {status_text}",
                    callback_data=f'order_details_{order["order_id"]}'
                )
            ])
        
        keyboard.append([
            InlineKeyboardButton("✅ Completed Orders", callback_data='delivered_orders'),
            InlineKeyboardButton("📦 All Orders", callback_data='all_orders')
        ])
        keyboard.append([
            InlineKeyboardButton("⬅️ Back", callback_data='my_orders')
        ])
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

# ===== RENAMED delivered_orders to completed_orders =====
async def completed_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user's completed orders (successful payments)."""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    user_orders_list = get_orders_by_user(user_id)  # This now only returns completed payments
    
    if not user_orders_list:
        message = f"✅ *Completed Orders*\n\nNo completed orders found.\n\nYour successfully paid orders will appear here!"
        keyboard = [
            [InlineKeyboardButton("⏳ Pending Payments", callback_data='pending_payments')],
            [InlineKeyboardButton("⬅️ Back to Orders", callback_data='my_orders')]
        ]
    else:
        user_orders_list.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        
        message = f"✅ *Completed Orders - {len(user_orders_list)} order(s)*\n\n"
        message += "*Successfully paid orders:*\n\n"
        
        for i, order in enumerate(user_orders_list[:5], 1):
            status = DELIVERY_STATUSES.get(order.get('delivery_status', ''), 
                                          order.get('delivery_status', 'Unknown'))
            
            if order.get('delivery_status') == 'delivered':
                status_icon = "✅"
            elif order.get('delivery_status') == 'cancelled':
                status_icon = "❌"
            else:
                status_icon = "🔄"
            
            timestamp = order.get('timestamp', '')
            if timestamp:
                try:
                    dt = datetime.datetime.strptime(timestamp, '%Y-%m-%d %H:%M:%S')
                    time_str = dt.strftime('%b %d, %I:%M %p')
                except:
                    time_str = timestamp[:16]
            else:
                time_str = "Unknown time"
            
            food_items = order.get('food_items', 'No items')
            if len(food_items) > 40:
                food_items = food_items[:37] + "..."
            
            # Determine location display
            delivery_type = order.get('delivery_type', 'hostel')
            if delivery_type == 'hostel':
                location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
            else:
                location = order.get('delivery_location', 'Unknown Location')
            
            message += f"{i}. *{order['order_id']}*\n"
            message += f"   🕒 {time_str}\n"
            message += f"   📍 {location}\n"
            message += f"   🍽️ {food_items}\n"
            message += f"   💰 ₦{float(order.get('total_amount', 0)):,.2f}\n"
            message += f"   {status_icon} *Status:* {status}\n\n"
        
        if len(user_orders_list) > 5:
            message += f"... and {len(user_orders_list) - 5} more completed orders.\n\n"
        
        message += "Tap on an order to see details or leave feedback."
        
        keyboard = []
        for order in user_orders_list[:3]:
            status_icon = "✅" if order.get('delivery_status') == 'delivered' else \
                         "🔄" if order.get('delivery_status') in ['preparing', 'in_delivery'] else "❌"
            status_text = "Delivered" if order.get('delivery_status') == 'delivered' else \
                         "Active" if order.get('delivery_status') in ['preparing', 'in_delivery'] else "Cancelled"
            keyboard.append([
                InlineKeyboardButton(
                    f"{status_icon} {order['order_id'][:10]}... - {status_text}",
                    callback_data=f'order_details_{order["order_id"]}|completed'
                )
            ])
        
        keyboard.append([
            InlineKeyboardButton("⏳ Pending Payments", callback_data='pending_payments'),
            InlineKeyboardButton("📦 All Orders", callback_data='all_orders')
        ])
        keyboard.append([
            InlineKeyboardButton("⬅️ Back to Orders", callback_data='my_orders')
        ])
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def all_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show all user's orders (original my_orders view)."""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    user_orders_list = get_orders_by_user(user_id)
    
    if not user_orders_list:
        message = f"📦 *All Orders*\n\nYou haven't placed any orders yet.\n\nReady to order? Tap 'View Menu'!"
        keyboard = [[InlineKeyboardButton("🍽️ View Menu", callback_data='menu')]]
    else:
        message = f"📦 *All Orders - {len(user_orders_list)} total*\n\n"
        
        user_orders_list.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        
        for i, order in enumerate(user_orders_list[:5], 1):
            status = DELIVERY_STATUSES.get(order.get('delivery_status', ''), 
                                          order.get('delivery_status', 'Unknown'))
            
            timestamp = order.get('timestamp', '')
            if timestamp:
                time_str = timestamp[:16]
            else:
                time_str = "Unknown"
            
            food_items = order.get('food_items', 'No items')
            if len(food_items) > 30:
                food_items = food_items[:27] + "..."
            
            # Determine location display
            delivery_type = order.get('delivery_type', 'hostel')
            if delivery_type == 'hostel':
                location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
            else:
                location = order.get('delivery_location', 'Unknown Location')
            
            message += f"{i}. *{order['order_id']}*\n"
            message += f"   🕒 {time_str}\n"
            message += f"   📍 {location}\n"
            message += f"   🍽️ {food_items}\n"
            message += f"   💰 ₦{float(order.get('total_amount', 0)):,.2f}\n"
            message += f"   🔄 *Status:* {status}\n\n"
        
        if len(user_orders_list) > 5:
            message += f"... and {len(user_orders_list) - 5} more orders.\n\n"
        
        message += "Tap on an order for details."
        
        keyboard = []
        for order in user_orders_list[:3]:
            status_icon = "🛒" if order.get('delivery_status') == 'preparing' else \
                         "🚚" if order.get('delivery_status') == 'in_delivery' else \
                         "✅" if order.get('delivery_status') == 'delivered' else "❌"
            keyboard.append([
                InlineKeyboardButton(
                    f"{status_icon} {order['order_id'][:12]}...",
                    callback_data=f'order_details_{order["order_id"]}|all'
                )
            ])
        
        keyboard.append([
            InlineKeyboardButton("🛒 Active Orders", callback_data='pending_orders'),
            InlineKeyboardButton("✅ Completed", callback_data='delivered_orders')
        ])
        keyboard.append([
            InlineKeyboardButton("⬅️ Back to Orders", callback_data='my_orders')
        ])
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

# ===== UPDATED order_details function =====
async def order_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show details of a specific order with source tracking."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if callback_data.startswith('payment_details_'):
        # Handle payment details view
        order_id = callback_data[16:]  # Remove 'payment_details_'
        source = 'pending_payments'
    elif callback_data.startswith('order_details_'):
        # Handle regular order details
        data_part = callback_data[14:]
        if '|' in data_part:
            order_id, source = data_part.split('|', 1)
        else:
            order_id = data_part
            source = 'unknown'
    else:
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    order = get_order_by_id(order_id)
    
    if not order:
        await query.edit_message_text(
            f"❌ *Order Not Found*\n\nOrder ID `{order_id}` not found in our records.",
            parse_mode='Markdown'
        )
        return
    
    timestamp = order.get('timestamp', 'Unknown')
    
    # Determine location display based on delivery type
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        hall = order.get('delivery_hall', 'Unknown Hall')
        room_code = order.get('room_code', 'Unknown')
        location_display = f"{hall}, Room {room_code}"
    else:
        location = order.get('delivery_location', 'Unknown Location')
        location_display = location
    
    food_items = order.get('food_items', 'No items recorded')
    
    try:
        amount = float(order.get('total_amount', 0) or 0)
    except:
        amount = 0.0
    
    delivery_status = order.get('delivery_status', 'unknown')
    status_display = DELIVERY_STATUSES.get(delivery_status, delivery_status)
    payment_status = order.get('payment_status', 'unknown')
    
    if timestamp and timestamp != 'Unknown':
        try:
            dt = datetime.datetime.strptime(timestamp, '%Y-%m-%d %H:%M:%S')
            formatted_time = dt.strftime('%B %d, %Y at %I:%M %p')
        except:
            formatted_time = timestamp
    else:
        formatted_time = timestamp
    
    message = f"📋 *Order Details*\n\n"
    message += f"🆔 *Order ID:* `{order.get('order_id')}`\n"
    message += f"📅 *Order Time:* {formatted_time}\n"
    message += f"📍 *Location:* {location_display}\n"
    message += f"🏠 *Type:* {'Hostel' if delivery_type == 'hostel' else 'Campus Location'}\n"
    
    if food_items and food_items.strip():
        if len(food_items) > 50:
            message += f"🍽️ *Items:* {food_items[:50]}...\n"
        else:
            message += f"🍽️ *Items:* {food_items}\n"
    else:
        message += f"🍽️ *Items:* No items recorded\n"
    
    message += f"💰 *Amount:* ₦{amount:,.2f}\n"
    
    # Show payment status prominently
    payment_icon = "✅" if payment_status == 'completed' else "⏳" if payment_status == 'pending' else "❌"
    message += f"💳 *Payment Status:* {payment_icon} {payment_status.upper()}\n"
    
    if payment_status == 'completed':
        message += f"🔄 *Delivery Status:* {status_display}\n"
        
        if order.get('delivery_start_time'):
            message += f"🚚 *Delivery Started:* {order.get('delivery_start_time')}\n"
        
        if order.get('delivery_end_time'):
            message += f"✅ *Delivered At:* {order.get('delivery_end_time')}\n"
    
    if payment_status == 'completed' and order.get('customer_feedback'):
        message += f"🌟 *Your Feedback:* {order.get('customer_feedback')}\n"
    
    # Determine back button based on source
    if source == 'pending_payments':
        back_button = InlineKeyboardButton("⬅️ Back to Pending Payments", callback_data='pending_payments')
    elif source == 'completed':
        back_button = InlineKeyboardButton("⬅️ Back to Completed Orders", callback_data='completed_orders')
    elif source == 'all':
        back_button = InlineKeyboardButton("⬅️ Back to All Orders", callback_data='all_orders')
    else:
        back_button = InlineKeyboardButton("⬅️ Back to Orders", callback_data='my_orders')
    
    keyboard = [[back_button]]
    
# Add action buttons based on status
    if payment_status == 'pending':
    # Add payment retry button for pending payments
       keyboard.insert(0, [InlineKeyboardButton("💳 Check Payment Status", callback_data=f'check_specific_{order_id}')])
       keyboard.insert(0, [InlineKeyboardButton("🔄 Retry Payment", callback_data=f'retry_payment_{order_id}')])
    # Add cancel button for pending orders
       keyboard.insert(0, [InlineKeyboardButton("❌ Cancel Order", callback_data=f'cancel_order_{order_id}')])    
    if payment_status == 'completed' and order.get('delivery_status') == 'delivered' and not order.get('customer_feedback'):
        keyboard.insert(0, [InlineKeyboardButton("🌟 Leave Feedback", callback_data=f'feedback_{order.get("order_id")}|{source}')])
    
    if payment_status == 'completed' and order.get('delivery_status') == 'delivered':
        keyboard.append([InlineKeyboardButton("🔄 Reorder Similar", callback_data=f'reorder_{order.get("order_id")}')])
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )
async def reorder_similar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Reconstruct a cart from a past order."""
    query = update.callback_query
    await query.answer()

    # 1. Extract Order ID
    callback_data = query.data
    if not callback_data.startswith('reorder_'):
        return
    
    order_id = callback_data[8:] # Remove 'reorder_'
    
    # 2. Fetch the previous order
    order = get_order_by_id(order_id)
    if not order:
        await query.edit_message_text(
            "❌ *Error: Order Not Found*\n\n"
            "Could not retrieve details for this order.",
            parse_mode='Markdown'
        )
        return

    try:
        # 3. Parse items and prices back into a list
        # We stored them as "Item A; Item B" and "1000; 2000"
        item_names = order.get('food_items', '').split('; ')
        item_prices = order.get('food_prices', '').split('; ')
        
        cart_items = []
        
        for i, name in enumerate(item_names):
            if not name.strip(): 
                continue
                
            # specific logic to handle price parsing safely
            try:
                price = float(item_prices[i]) if i < len(item_prices) else 0
            except (ValueError, IndexError):
                price = 0
                
            cart_items.append({
                'name': name,
                'price': price,
                'code': 'reorder' # Placeholder code
            })
            
        if not cart_items:
            await query.edit_message_text(
                "❌ *Cannot Reorder*\n\n"
                "Could not identify items in this order record.",
                parse_mode='Markdown'
            )
            return

        # 4. Save to user session (Cart)
        context.user_data['selected_items'] = cart_items
        
        # 5. Notify and go to Cart
        # We calculate totals just for the notification message
        item_count = len(cart_items)
        food_total = sum(item['price'] for item in cart_items)
        
        await query.edit_message_text(
            f"🔄 *Reorder Successful!*\n\n"
            f"✅ Loaded {item_count} items from Order `{order_id}`\n"
            f"💰 Cart Total: ₦{food_total:,}\n\n"
            f"Redirecting to cart...",
            parse_mode='Markdown'
        )
        
        # Small delay for visual feedback, then show cart
        import asyncio
        await asyncio.sleep(1)
        await view_cart(update, context)

    except Exception as e:
        logger.error(f"Reorder error: {e}")
        await query.edit_message_text(
            "❌ *System Error*\n\n"
            "An error occurred while trying to reorder.",
            parse_mode='Markdown'
        )

# ===== FEEDBACK HANDLERS =====
async def leave_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle user feedback for delivered orders."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('feedback_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    data_part = callback_data[9:]
    
    if '|' in data_part:
        order_id, source = data_part.split('|', 1)
    else:
        order_id = data_part
        source = 'unknown'
    
    order = get_order_by_id(order_id)
    
    if not order or order.get('delivery_status') != 'delivered':
        await query.edit_message_text(
            "❌ *Cannot leave feedback*\n\n"
            "Order not found or not yet delivered.",
            parse_mode='Markdown'
        )
        return
    
    context.user_data['feedback_order_id'] = order_id
    context.user_data['feedback_source'] = source
    context.user_data['waiting_for_feedback'] = True
    
    keyboard = [
        [
            InlineKeyboardButton("⭐", callback_data='rate_1'),
            InlineKeyboardButton("⭐⭐", callback_data='rate_2'),
            InlineKeyboardButton("⭐⭐⭐", callback_data='rate_3'),
            InlineKeyboardButton("⭐⭐⭐⭐", callback_data='rate_4'),
            InlineKeyboardButton("⭐⭐⭐⭐⭐", callback_data='rate_5')
        ],
        [InlineKeyboardButton("⬅️ Cancel", callback_data=f'order_details_{order_id}|{source}')]
    ]
    
    # Determine location display
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
    else:
        location = order.get('delivery_location', 'Unknown Location')
    
    await query.edit_message_text(
        f"🌟 *Leave Feedback for Order {order_id}*\n\n"
        f"🍽️ *Items:* {order.get('food_items', '')}\n"
        f"📍 *Delivered to:* {location}\n\n"
        f"*Rate your experience:*\n"
        f"Tap a star rating below, then you can add comments.",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def handle_feedback_rating(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle feedback rating selection."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('rate_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    rating = int(callback_data[5:])
    context.user_data['feedback_rating'] = rating
    
    await query.edit_message_text(
        f"⭐ *Rating: {rating}/5 stars*\n\n"
        f"Thank you for your rating!\n\n"
        f"*Optional:* Add a comment about your experience:\n"
        f"(Type your comments below, or type 'skip' to skip)",
        parse_mode='Markdown'
    )

async def save_feedback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Save user feedback."""
    order_id = context.user_data.get('feedback_order_id')
    source = context.user_data.get('feedback_source', 'unknown')
    rating = context.user_data.get('feedback_rating', 0)
    comments = update.message.text.strip()
    
    if not order_id:
        await update.message.reply_text(
            "❌ No active feedback session.",
            parse_mode='Markdown'
        )
        return
    
    if comments.lower() == 'skip':
        comments = ''
    
    feedback_text = f"Rating: {rating}/5"
    if comments:
        feedback_text += f" | Comments: {comments}"
    
    update_order_status(order_id, 'customer_feedback', feedback_text)
    
    context.user_data.pop('feedback_order_id', None)
    context.user_data.pop('feedback_source', None)
    context.user_data.pop('feedback_rating', None)
    context.user_data.pop('waiting_for_feedback', None)
    
    keyboard = [[InlineKeyboardButton("⬅️ Back to Order", callback_data=f'order_details_{order_id}|{source}')]]
    
    await update.message.reply_text(
        f"🌟 *Thank You for Your Feedback!*\n\n"
        f"Your review for order `{order_id}` has been saved.\n\n"
        f"We appreciate your feedback and will use it to improve our service!",
        parse_mode='Markdown',
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

# ===== FIXED create_flutterwave_payment function with expiry parameter =====
# ===== FIXED create_flutterwave_payment function =====
def create_flutterwave_payment(email, amount, tx_ref, metadata):
    """Create a Flutterwave hosted payment link with expiry."""
    url = "https://api.flutterwave.com/v3/payments"
    headers = {
        "Authorization": f"Bearer {FLUTTERWAVE_SECRET_KEY}",
        "Content-Type": "application/json"
    }
    
    # Make sure the redirect URL is correct
    redirect_url = f"https://t.me/{BOT_USERNAME.lstrip('@')}?start=payment_{tx_ref}"
    
    payload = {
        "tx_ref": tx_ref,
        "amount": amount,
        "currency": "NGN",
        "redirect_url": redirect_url,
        "payment_options": "card,banktransfer,ussd,mobilemoney",
        "meta": metadata,
        "customer": {
            "email": email,
            "name": metadata.get("telegram_user", "LMU Student"),
        },
        "customizations": {
            "title": "ZionBites Food Delivery",
            "description": f"Payment for Order {metadata.get('order_id')}",
        },
        # ✅ Changed from 86400 to 1800
        "expiry": 1800,  # 30 minutes - Flutterwave's maximum for hosted links
    }
    
    try:
        logger.info(f"🚀 Creating Flutterwave payment:")
        logger.info(f"   TX_REF: {tx_ref}")
        logger.info(f"   Amount: {amount}")
        logger.info(f"   Email: {email}")
        logger.info(f"   Redirect URL: {redirect_url}")
        logger.info(f"   Expiry: 1800 seconds (30 minutes)")
        logger.info(f"   Metadata keys: {list(metadata.keys())}")
        
        # Log the full payload for debugging
        logger.info(f"   Full payload being sent to Flutterwave:")
        logger.info(json.dumps(payload, indent=2, ensure_ascii=False))
        
        response = requests.post(url, headers=headers, json=payload, timeout=30)
        
        logger.info(f"📡 Flutterwave Response:")
        logger.info(f"   Status Code: {response.status_code}")
        logger.info(f"   Response Time: {response.elapsed.total_seconds():.2f}s")
        
        response.raise_for_status()
        data = response.json()
        
        logger.info(f"📊 Flutterwave API Response:")
        logger.info(f"   Status: {data.get('status')}")
        logger.info(f"   Message: {data.get('message')}")
        
        if data.get("status") == "success":
            payment_link = data["data"]["link"]
            logger.info(f"✅ Payment link created for tx_ref {tx_ref}")
            logger.info(f"🔗 Link: {payment_link}")
            return payment_link
        else:
            logger.error(f"❌ Flutterwave payment creation failed:")
            logger.error(json.dumps(data, indent=2))
            return None
    except requests.exceptions.Timeout:
        logger.error(f"❌ Flutterwave API timeout after 30 seconds")
        return None
    except requests.exceptions.ConnectionError:
        logger.error(f"❌ Cannot connect to Flutterwave API")
        return None
    except json.JSONDecodeError as e:
        logger.error(f"❌ Flutterwave returned invalid JSON: {e}")
        logger.error(f"   Raw response: {response.text[:500]}")
        return None
    except Exception as e:
        logger.error(f"❌ Error creating Flutterwave payment: {str(e)}")
        logger.error(f"   Payload was: {json.dumps(payload, indent=2)}")
        return None
            
def verify_flutterwave_payment(tx_ref):
    """Verify payment status by tx_ref."""
    url = f"https://api.flutterwave.com/v3/transactions/verify_by_reference?tx_ref={tx_ref}"
    headers = {
        "Authorization": f"Bearer {FLUTTERWAVE_SECRET_KEY}"
    }
    
    try:
        response = requests.get(url, headers=headers)
        response.raise_for_status()
        data = response.json()
        
        if data.get("status") == "success" and data["data"].get("status") == "successful":
            amount = data["data"]["amount"]
            email = data["data"]["customer"]["email"]
            logger.info(f"Payment verified for tx_ref {tx_ref}: Amount {amount}, Email {email}")
            return True, amount, email
        else:
            logger.warning(f"Payment not successful for tx_ref {tx_ref}: {data}")
            return False, 0, None
    except requests.exceptions.RequestException as e:
        logger.error(f"Flutterwave API error during verification: {e}")
        return False, 0, None

async def debug_flutterwave_api(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Debug Flutterwave API connection with full details."""
    if not is_command_admin(update.message.from_user.id):
        await update.message.reply_text("❌ Admin only command.")
        return
    
    url = "https://api.flutterwave.com/v3/health"
    
    # Test with and without headers
    test_cases = [
        {"name": "With Auth Header", "headers": {"Authorization": f"Bearer {FLUTTERWAVE_SECRET_KEY}"}},
        {"name": "Without Auth Header", "headers": {}},
    ]
    
    for test in test_cases:
        await update.message.reply_text(f"🔄 Testing: {test['name']}...")
        
        try:
            response = requests.get(url, headers=test['headers'], timeout=10)
            
            message = f"📊 *{test['name']} Results:*\n\n"
            message += f"• Status Code: `{response.status_code}`\n"
            message += f"• Response Length: `{len(response.text)}` chars\n"
            
            # Show first 200 chars of response
            preview = response.text[:200].replace('\n', ' ')
            message += f"• Preview: `{preview}`\n\n"
            
            # Try to parse as JSON
            try:
                if response.text.strip():
                    data = response.json()
                    message += f"✅ *JSON Parsed Successfully*\n"
                    message += f"• JSON Keys: `{list(data.keys())}`\n"
                    if 'data' in data and 'environment' in data['data']:
                        message += f"• Environment: `{data['data']['environment']}`\n"
                else:
                    message += f"⚠️ *Empty Response Body*\n"
            except json.JSONDecodeError as e:
                message += f"❌ *JSON Parse Failed*\n"
                message += f"• Error: `{str(e)}`\n"
            
            await update.message.reply_text(message, parse_mode='Markdown')
            
        except requests.exceptions.Timeout:
            await update.message.reply_text(f"❌ {test['name']}: Request timeout (10s)")
        except requests.exceptions.ConnectionError as e:
            await update.message.reply_text(f"❌ {test['name']}: Connection error: {e}")
        except Exception as e:
            await update.message.reply_text(f"❌ {test['name']}: Error: {str(e)}")
        
        import time
        time.sleep(1)
    
    # Check API key format
    await update.message.reply_text(
        f"🔑 *API Key Check:*\n\n"
        f"• Key Length: `{len(FLUTTERWAVE_SECRET_KEY)}` chars\n"
        f"• Starts with: `{FLUTTERWAVE_SECRET_KEY[:10]}...`\n"
        f"• Contains 'TEST': `{'TEST' in FLUTTERWAVE_SECRET_KEY}`\n"
        f"• Contains 'FLWSECK': `{'FLWSECK' in FLUTTERWAVE_SECRET_KEY}`\n\n"
        f"*Note:* Live keys should NOT contain 'TEST'",
        parse_mode='Markdown'
    )

# ===== BOTTOM MENU =====
def get_bottom_menu():
    """Return the bottom menu keyboard."""
    return ReplyKeyboardMarkup(
        [
            ["🍽️ View Menu", "🛒 View Cart"],
            ["➕ Add Items", "📝 My Orders"],
            ["🛡️ Safety Protocols", "📞 Support"]
        ],
        resize_keyboard=True
    )

# ===== EMAIL VALIDATION =====
def validate_school_email(email):
    """Validate that email is from @lmu.edu.ng domain."""
    if not email:
        return False, "Email cannot be empty"
    
    email = email.strip().lower()
    
    if '@' not in email:
        return False, "Email must contain @ symbol"
    
    if not email.endswith(ALLOWED_DOMAIN.lower()):
        return False, f"Only {ALLOWED_DOMAIN} email addresses are allowed"
    
    return True, "Valid school email"

# ===== BOT HANDLERS =====
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /start command."""
    command_text = update.message.text
    
    if "payment_" in command_text:
        tx_ref = command_text.split("payment_")[-1].strip()
        await handle_payment_callback(update, context, tx_ref)
        return
    
    context.user_data.clear()
    
    welcome_text = (
        "🦁 *LMU'S SMART FOOD DELIVERY*\n"
        "*From Menu to Hall in Minutes!*\n\n"
    )
    
    # Add pause warning if orders are paused
    if ORDERS_PAUSED:
        welcome_text += "⚠️ *NOTICE: ORDERING IS TEMPORARILY PAUSED*\n\n"
        welcome_text += "We're currently not accepting new orders.\n"
        welcome_text += "You can still:\n"
        welcome_text += "• View menu\n• Check order status\n• Contact support\n\n"
    
    welcome_text += (
        "🎓 *Exclusive for LMU Students*\n"
        "🚚 *Fast Hall Delivery*\n"
        "💳 *Secure Flutterwave Payments*\n"
        "📦 *Real-time Delivery Tracking*\n\n"
        f"📧 *Requirement:* `{ALLOWED_DOMAIN}` email only\n"
        f"🚚 *Delivery Fee:* ₦{DELIVERY_FEE:,} per order\n"
        "⏰ *Delivery Time:* 20-30 minutes\n\n"
        "*Track your delivery in real-time with 'My Orders'!*\n\n"
        "*How to order:*\n"
        "1️⃣ Tap 'View Menu' to browse items\n"
        "2️⃣ Tap 'Add Items' to add to cart\n"
        "3️⃣ Tap 'View Cart' to see your order\n"
        "4️⃣ Tap 'My Orders' to track deliveries\n"
        "5️⃣ Choose delivery location and pay\n\n"
        "*Ready to order?* 🍽️"
    )
    
    await update.message.reply_text(
        welcome_text,
        reply_markup=get_bottom_menu(),
        parse_mode='Markdown'
    )

async def handle_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE, tx_ref):
    """Handle Flutterwave payment callback."""
    await update.message.reply_text(
        f"🔍 *Checking Payment Status...*\n\n"
        f"Reference: `{tx_ref}`",
        parse_mode='Markdown'
    )
    
    is_paid, amount, email = verify_flutterwave_payment(tx_ref)
    
    if is_paid:
        # ===== FIRST: TRY TO GET ORDER FROM DATABASE USING TX_REF =====
        order = None
        
        try:
            with db_lock:
                conn = get_db_connection()
                cursor = conn.cursor()
                cursor.execute('SELECT * FROM orders WHERE payment_reference = ?', (tx_ref,))
                order_row = cursor.fetchone()
                conn.close()
                
                if order_row:
                    order = dict(order_row)
                    logger.info(f"Found existing order in DB: {order.get('order_id')}")
        except Exception as e:
            logger.error(f"Error fetching order by tx_ref {tx_ref}: {e}")
        
        # ===== IF ORDER NOT FOUND IN DB, USE USER_DATA =====
        if not order:
            logger.warning(f"Order not found in DB for tx_ref {tx_ref}, using user_data")
            
            # Try to get from user_data (for backward compatibility)
            selected_items = context.user_data.get('selected_items', [])
            delivery_type = context.user_data.get('delivery_type', 'hostel')
            
            if delivery_type == 'hostel':
                hall = context.user_data.get('selected_hall', 'Unknown')
                block = context.user_data.get('selected_block', 'Unknown')
                floor = context.user_data.get('selected_floor', 'Unknown')
                room = context.user_data.get('selected_room', 'Unknown')
                room_code = context.user_data.get('room_code', generate_room_code(block, floor, room))
                delivery_location = None
            else:
                hall = None
                block = None
                floor = None
                room = None
                room_code = context.user_data.get('room_code', 'N/A')
                delivery_location = context.user_data.get('selected_location', 'Unknown Location')
            
            order_id = context.user_data.get('order_id', f"ORD-{tx_ref[:8]}")
            
            food_items = "; ".join([item['name'] for item in selected_items]) if selected_items else "No items recorded"
            food_prices = "; ".join([str(item['price']) for item in selected_items]) if selected_items else "0"
            
            food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
            
            order_data = {
                'order_id': order_id,
                'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'telegram_user_id': update.message.from_user.id,
                'telegram_username': update.message.from_user.username or update.message.from_user.first_name,
                'customer_email': email,
                'food_items': food_items,
                'food_prices': food_prices,
                'total_food_amount': food_total,
                'delivery_fee': delivery_fee,
                'total_amount': total_amount,
                'delivery_type': delivery_type,
                'delivery_hall': hall,
                'delivery_location': delivery_location,
                'delivery_block': block,
                'delivery_floor': floor,
                'delivery_room': room,
                'room_code': room_code,
                'payment_reference': tx_ref,
                'payment_status': 'completed',
                'payment_amount': amount,
                'payment_method': 'Flutterwave',
                'delivery_status': 'preparing',
                'order_status': 'confirmed',
                'delivery_start_time': '',
                'delivery_end_time': '',
                'customer_feedback': '',
                'notes': 'Payment confirmed via Flutterwave redirect'
            }
        else:
            # ===== ORDER FOUND IN DB, UPDATE PAYMENT STATUS =====
            order_id = order.get('order_id')
            logger.info(f"Updating existing order {order_id} with payment confirmation")
            
            # Update payment status in database
            update_order_status(order_id, 'payment_status', 'completed')
            update_order_status(order_id, 'order_status', 'confirmed')
            update_order_status(order_id, 'payment_amount', amount)
            update_order_status(order_id, 'payment_method', 'Flutterwave')
            update_order_status(order_id, 'delivery_status', 'preparing')
            update_order_status(order_id, 'notes', f'Payment confirmed at {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
            
            # Use existing order data
            order_data = order
            order_data['payment_status'] = 'completed'
            order_data['payment_amount'] = amount
            order_data['payment_method'] = 'Flutterwave'
            order_data['delivery_status'] = 'preparing'
        
        # ===== SAVE/UPDATE ORDER =====
        if 'order_data' in locals():
            save_order(order_data)
            
            # Send notification
            await send_order_notification(context, order_data)
            
            # Prepare confirmation message
            delivery_type = order_data.get('delivery_type', 'hostel')
            if delivery_type == 'hostel':
                hall = order_data.get('delivery_hall', 'Unknown')
                room_code = order_data.get('room_code', 'Unknown')
                location_display = f"{hall} Hall, Room {room_code}"
            else:
                location_display = order_data.get('delivery_location', 'Unknown Location')
            
            # Parse food items for display
            food_items_display = order_data.get('food_items', '')
            if ';' in food_items_display:
                food_items_list = food_items_display.split(';')
            else:
                food_items_list = [food_items_display] if food_items_display else ["No items recorded"]
            
            order_summary = "🎉 *ORDER CONFIRMED & RECORDED!*\n\n"
            order_summary += f"📋 *Order ID:* `{order_data.get('order_id', 'Unknown')}`\n"
            order_summary += f"📧 *Email:* {email}\n"
            order_summary += f"📍 *Location:* {location_display}\n\n"
            
            order_summary += "*Order Items:*\n"
            for i, item in enumerate(food_items_list, 1):
                order_summary += f"{i}. {item.strip()}\n"
            
            # Get amounts
            try:
                food_total = float(order_data.get('total_food_amount', 0))
                delivery_fee = float(order_data.get('delivery_fee', DELIVERY_FEE))
                total_amount = float(order_data.get('total_amount', 0))
            except:
                food_total = 0
                delivery_fee = DELIVERY_FEE
                total_amount = 0
            
            order_summary += f"\n📊 *Order Summary:*\n"
            order_summary += f"• Food Total: ₦{food_total:,}\n"
            order_summary += f"• Delivery Fee: ₦{delivery_fee:,}\n"
            order_summary += f"• *Total Paid:* ₦{total_amount:,}\n\n"
            
            order_summary += f"🔄 *Current Status:* {DELIVERY_STATUSES['preparing']}\n"
            order_summary += f"⏰ *Estimated Delivery:* 20-30 minutes\n\n"
            order_summary += f"📱 *Track your order:* Tap 'My Orders' below!\n\n"
            order_summary += f"*Thank you for choosing ZionBites!* 🦁"
            
            await update.message.reply_text(
                order_summary,
                parse_mode='Markdown',
                reply_markup=get_bottom_menu()
            )
            
            # Clear user data
            order_keys = ['selected_items', 'selected_hall', 'selected_block', 
                         'selected_floor', 'selected_room', 'room_code', 
                         'selected_location', 'delivery_type', 'tx_ref', 
                         'customer_email', 'order_id', 'waiting_for_email']
            for key in order_keys:
                if key in context.user_data:
                    del context.user_data[key]
        else:
            await update.message.reply_text(
                f"✅ *Payment Verified but Order Data Missing*\n\n"
                f"Payment reference `{tx_ref}` was verified.\n\n"
                f"*Contact support with this reference to complete your order.*",
                parse_mode='Markdown',
                reply_markup=get_bottom_menu()
            )
    else:
        await update.message.reply_text(
            f"❌ *Payment Not Verified*\n\n"
            f"Reference: `{tx_ref}`\n\n"
            f"Payment not found or still pending.\n"
            f"Please try 'Check Payment Status' in your order.",
            parse_mode='Markdown',
            reply_markup=get_bottom_menu()
        )

async def generate_new_payment_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Generate a fresh payment link for an existing order."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('new_payment_'):
        await query.edit_message_text("❌ Invalid request.")
        return
    
    order_id = callback_data[12:]  # Remove 'new_payment_'
    order = get_order_by_id(order_id)
    
    if not order:
        await query.edit_message_text(
            f"❌ *Order Not Found*\n\nOrder ID `{order_id}` not found.",
            parse_mode='Markdown'
        )
        return
    
    # Check if payment already completed
    if order.get('payment_status') == 'completed':
        await query.edit_message_text(
            f"✅ *Payment Already Completed*\n\n"
            f"Order `{order_id}` has already been paid.\n\n"
            f"Check your orders in 'My Orders' section.",
            parse_mode='Markdown'
        )
        return
    
    # Generate new transaction reference
    new_tx_ref = f"ZION-{uuid.uuid4().hex[:8].upper()}"
    
    # Update order with new payment reference
    update_order_status(order_id, 'payment_reference', new_tx_ref)
    
    # Prepare metadata
    metadata = {
        "order_id": order_id,
        "telegram_user": order.get('telegram_username') or str(order.get('telegram_user_id')),
        "food_items": order.get('food_items', ''),
        "food_total": float(order.get('total_food_amount', 0)),
        "delivery_fee": float(order.get('delivery_fee', DELIVERY_FEE)),
        "total_amount": float(order.get('total_amount', 0)),
        "location": f"{order.get('delivery_hall', '')} {order.get('room_code', '')}" if order.get('delivery_type') == 'hostel' else order.get('delivery_location', ''),
        "delivery_type": order.get('delivery_type', 'hostel')
    }
    
    # Create fresh payment link WITH EXPIRY
    payment_url = create_flutterwave_payment(
        email=order.get('customer_email', ''),
        amount=float(order.get('total_amount', 0)),
        tx_ref=new_tx_ref,
        metadata=metadata
    )
    
    if payment_url:
        keyboard = [
            [InlineKeyboardButton(f"💳 Pay ₦{float(order.get('total_amount', 0)):,.0f} Now", url=payment_url)],
            [InlineKeyboardButton("📋 View Order Details", callback_data=f'order_details_{order_id}|pending')],
            [InlineKeyboardButton("🔄 Generate Another Link", callback_data=f'new_payment_{order_id}')]
        ]
        
        message = (
            f"🔄 *New Payment Link Generated!*\n\n"
            f"📋 *Order ID:* `{order_id}`\n"
            f"📋 *New Payment Ref:* `{new_tx_ref}`\n"
            f"💰 *Amount:* ₦{float(order.get('total_amount', 0)):,.2f}\n\n"
            f"💳 *Fresh payment link created!*\n\n"
            f"⏰ *This link is valid for 30 minutes.*\n"
            f"Complete your payment now.\n\n"
            f"*Click the button below to pay:*"
        )
    else:
        keyboard = [
            [InlineKeyboardButton("🔄 Try Again", callback_data=f'new_payment_{order_id}')],
            [InlineKeyboardButton("📋 View Order Details", callback_data=f'order_details_{order_id}|pending')],
            [InlineKeyboardButton("📞 Contact Support", url='https://t.me/Zionbites_bot')]
        ]
        
        message = (
            f"❌ *Failed to Generate Payment Link*\n\n"
async def generate_new_payment_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Generate a fresh payment link for an existing order (FIXED: Matches handle_email logic)."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('new_payment_'):
        await query.edit_message_text("❌ Invalid request.")
        return
    
    order_id = callback_data[12:]  # Remove 'new_payment_'
    order = get_order_by_id(order_id)
    
    if not order:
        await query.edit_message_text(
            f"❌ *Order Not Found*\n\nOrder ID `{order_id}` not found.",
            parse_mode='Markdown'
        )
        return
    
    # Check if payment already completed
    if order.get('payment_status') == 'completed':
        await query.edit_message_text(
            f"✅ *Payment Already Completed*\n\n"
            f"Order `{order_id}` has already been paid.\n\n"
            f"Check your orders in 'My Orders' section.",
            parse_mode='Markdown'
        )
        return
    
    # Generate new transaction reference
    new_tx_ref = f"ZION-{uuid.uuid4().hex[:8].upper()}"
    
    # Update order with new payment reference
    update_order_status(order_id, 'payment_reference', new_tx_ref)
    
    # ===== DATA PREPARATION & CLEANING (MATCHING handle_email) =====
    
    def clean_metadata_value(value):
        """Remove problematic characters from metadata values."""
        if value is None:
            return ""
        # Remove emojis, special characters, and keep only ASCII
        cleaned = ''.join(char for char in str(value) if ord(char) < 128)
        # Truncate if too long (Flutterwave limits)
        if len(cleaned) > 100:
            cleaned = cleaned[:97] + "..."
        return cleaned

    # 1. Prepare Location String (Same format as handle_email)
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        hall = order.get('delivery_hall', '')
        room_code = order.get('room_code', '')
        location_raw = f"{hall} Hall, Room {room_code}"
    else:
        location_raw = order.get('delivery_location', '')

    cleaned_location = clean_metadata_value(location_raw)
    
    # 2. Prepare Food Items
    food_items_raw = order.get('food_items', '')
    cleaned_food_items = clean_metadata_value(food_items_raw)

    # 3. Prepare Metadata
    metadata = {
        "order_id": order_id,
        "telegram_user": order.get('telegram_username') or str(order.get('telegram_user_id')),
        "food_items": cleaned_food_items,
        "food_total": float(order.get('total_food_amount', 0)),
        "delivery_fee": float(order.get('delivery_fee', DELIVERY_FEE)),
        "total_amount": float(order.get('total_amount', 0)),
        "location": cleaned_location,
        "delivery_type": delivery_type
    }
    
    # Create fresh payment link
    payment_url = create_flutterwave_payment(
        email=order.get('customer_email', ''),
        amount=float(order.get('total_amount', 0)),
        tx_ref=new_tx_ref,
        metadata=metadata
    )
    
    if payment_url:
        keyboard = [
            [InlineKeyboardButton(f"💳 Pay ₦{float(order.get('total_amount', 0)):,.0f} Now", url=payment_url)],
            [InlineKeyboardButton("📋 View Order Details", callback_data=f'order_details_{order_id}|pending')],
            [InlineKeyboardButton("🔄 Generate Another Link", callback_data=f'new_payment_{order_id}')]
        ]
        
        message = (
            f"🔄 *New Payment Link Generated!*\n\n"
            f"📋 *Order ID:* `{order_id}`\n"
            f"📋 *New Payment Ref:* `{new_tx_ref}`\n"
            f"💰 *Amount:* ₦{float(order.get('total_amount', 0)):,.2f}\n\n"
            f"💳 *Fresh payment link created!*\n\n"
            f"⏰ *This link is valid for 30 minutes.*\n"
            f"Complete your payment now.\n\n"
            f"*Click the button below to pay:*"
        )
    else:
        keyboard = [
            [InlineKeyboardButton("🔄 Try Again", callback_data=f'new_payment_{order_id}')],
            [InlineKeyboardButton("📋 View Order Details", callback_data=f'order_details_{order_id}|pending')],
            [InlineKeyboardButton("📞 Contact Support", url='https://t.me/Zionbites_bot')]
        ]
        
        message = (
            f"❌ *Failed to Generate Payment Link*\n\n"
            f"📋 *Order ID:* `{order_id}`\n\n"
            f"Could not create a new payment link.\n\n"
            f"*Please try:*\n"
            f"1. Tap 'Try Again' below\n"
            f"2. Contact support if issue persists\n"
            f"3. Keep your order ID: `{order_id}`\n\n"
            f"*Your order is still saved and can be paid later.*"
        )
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )


async def cancel_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle order cancellation request."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('cancel_order_'):
        await query.edit_message_text("❌ Invalid request.")
        return
    
    order_id = callback_data[13:]  # Remove 'cancel_order_'
    order = get_order_by_id(order_id)
    
    if not order:
        await query.edit_message_text(
            f"❌ *Order Not Found*\n\nOrder ID `{order_id}` not found.",
            parse_mode='Markdown'
        )
        return
    
    # Check if order can be cancelled (only pending payment orders can be cancelled by user)
    payment_status = order.get('payment_status')
    if payment_status == 'completed':
        await query.edit_message_text(
            f"❌ *Cannot Cancel*\n\n"
            f"Order `{order_id}` has already been paid and confirmed.\n\n"
            f"Please contact support if you need assistance with this order.",
            parse_mode='Markdown'
        )
        return
    
    # Ask for confirmation
    keyboard = [
        [
            InlineKeyboardButton("✅ Yes, Cancel Order", callback_data=f'confirm_cancel_{order_id}'),
            InlineKeyboardButton("❌ No, Keep Order", callback_data=f'order_details_{order_id}|pending')
        ]
    ]
    
    # Determine location display
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
    else:
        location = order.get('delivery_location', 'Unknown Location')
    
    await query.edit_message_text(
        f"⚠️ *Confirm Order Cancellation*\n\n"
        f"📋 *Order ID:* `{order_id}`\n"
        f"📍 *Location:* {location}\n"
        f"🍽️ *Items:* {order.get('food_items', 'No items')}\n"
        f"💰 *Amount:* ₦{float(order.get('total_amount', 0)):,.2f}\n\n"
        f"*Are you sure you want to cancel this order?*\n\n"
        f"⚠️ *This action cannot be undone!*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def confirm_cancel_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Confirm and process order cancellation."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('confirm_cancel_'):
        await query.edit_message_text("❌ Invalid request.")
        return
    
    order_id = callback_data[15:]  # Remove 'confirm_cancel_'
    order = get_order_by_id(order_id)
    
    if not order:
        await query.edit_message_text(
            f"❌ *Order Not Found*\n\nOrder ID `{order_id}` not found.",
            parse_mode='Markdown'
        )
        return
    
    # Update order status to cancelled
    success = update_order_status(order_id, 'order_status', 'cancelled_by_user')
    success = success and update_order_status(order_id, 'delivery_status', 'cancelled')
    success = success and update_order_status(order_id, 'payment_status', 'cancelled')
    
    if success:
        # Determine location display for message
        delivery_type = order.get('delivery_type', 'hostel')
        if delivery_type == 'hostel':
            location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
        else:
            location = order.get('delivery_location', 'Unknown Location')
        
        # Clear user's cart if this was their current order
        user_id = query.from_user.id
        if context.user_data.get('order_id') == order_id:
            context.user_data['selected_items'] = []
            context.user_data.pop('order_id', None)
            context.user_data.pop('tx_ref', None)
        
        keyboard = [
            [InlineKeyboardButton("🔄 New Order", callback_data='menu')],
            [InlineKeyboardButton("📝 My Orders", callback_data='my_orders')]
        ]
        
        await query.edit_message_text(
            f"✅ *Order Cancelled Successfully!*\n\n"
            f"📋 *Order ID:* `{order_id}`\n"
            f"📍 *Location:* {location}\n"
            f"💰 *Amount:* ₦{float(order.get('total_amount', 0)):,.2f}\n\n"
            f"*This order has been cancelled and removed from the system.*\n\n"
            f"No payment will be processed for this order.\n\n"
            f"Ready to place a new order?",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
        
        # --- REMOVED NOTIFICATION LOGIC HERE ---
        # The block that sent "⚠️ ORDER CANCELLED BY USER" to admins/groups is deleted.

    else:
        await query.edit_message_text(
            f"❌ *Failed to Cancel Order*\n\n"
            f"Could not cancel order `{order_id}`.\n\n"
            f"Please try again or contact support.",
            parse_mode='Markdown'
        )

async def show_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show food menu from bottom button."""
    keyboard = []
    items = list(FOOD_ITEMS.items())
    
    for i in range(0, len(items), 2):
        row = []
        for j in range(2):
            if i + j < len(items):
                key, item = items[i + j]
                button_text = f"🍽️ {item['name'][:20]} - ₦{item['price']:,}"
                row.append(InlineKeyboardButton(button_text, callback_data=f'view_{key}'))
        keyboard.append(row)
    
    keyboard.append([
        InlineKeyboardButton("🛒 View Cart", callback_data='view_cart'),
        InlineKeyboardButton("📝 My Orders", callback_data='my_orders'),
        InlineKeyboardButton("⬅️ Back", callback_data='back_start')
    ])
    
    menu_text = "📋 *ZionBites Menu*\n\n"
    for key, item in FOOD_ITEMS.items():
        menu_text += f"• *{item['name']}* - ₦{item['price']:,}\n"
    
    menu_text += f"\n🚚 *Delivery Fee:* ₦{DELIVERY_FEE:,} per order\n\n"
    menu_text += "*Browse items or view your cart:*"
    
    await update.message.reply_text(
        menu_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def view_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View current cart."""
    query = update.callback_query
    if query:
        await query.answer()
    
    selected_items = context.user_data.get('selected_items', [])
    cart_summary = format_cart_summary(selected_items)
    
    if selected_items:
        keyboard = [
            [InlineKeyboardButton("➕ Add More Items", callback_data='add_items')],
            [InlineKeyboardButton("✏️ Edit Cart", callback_data='edit_cart')],
            [InlineKeyboardButton("✅ Proceed to Checkout", callback_data='proceed_checkout')],
            [InlineKeyboardButton("🗑️ Clear Cart", callback_data='clear_cart')],
            [InlineKeyboardButton("📝 My Orders", callback_data='my_orders'),
             InlineKeyboardButton("⬅️ Back", callback_data='back_start')]
        ]
    else:
        keyboard = [
            [InlineKeyboardButton("➕ Add Items", callback_data='add_items')],
            [InlineKeyboardButton("📝 My Orders", callback_data='my_orders'),
             InlineKeyboardButton("⬅️ Back", callback_data='back_start')]
        ]
    
    if query:
        await query.edit_message_text(
            cart_summary,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    else:
        await update.message.reply_text(
            cart_summary,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )

async def add_items(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show menu to add items to cart."""
    query = update.callback_query
    await query.answer()
    
    keyboard = []
    items = list(FOOD_ITEMS.items())
    
    for i in range(0, len(items), 2):
        row = []
        for j in range(2):
            if i + j < len(items):
                key, item = items[i + j]
                button_text = f"➕ {item['name'][:15]} - ₦{item['price']:,}"
                row.append(InlineKeyboardButton(button_text, callback_data=f'add_{key}'))
        keyboard.append(row)
    
    keyboard.append([
        InlineKeyboardButton("🛒 View Cart", callback_data='view_cart'),
        InlineKeyboardButton("📝 My Orders", callback_data='my_orders'),
        InlineKeyboardButton("⬅️ Back", callback_data='back_start')
    ])
    
    menu_text = "➕ *Add Items to Cart*\n\n"
    for key, item in FOOD_ITEMS.items():
        menu_text += f"• *{item['name']}* - ₦{item['price']:,}\n"
    
    menu_text += "\n*Select items to add to your cart:*"
    
    await query.edit_message_text(
        menu_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def add_item_to_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Add selected item to cart."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('add_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    food_key = callback_data[4:]
    food = FOOD_ITEMS.get(food_key)
    
    if not food:
        await query.edit_message_text("❌ Invalid item.")
        return
    
    if 'selected_items' not in context.user_data:
        context.user_data['selected_items'] = []
    
    context.user_data['selected_items'].append(food)
    
    selected_items = context.user_data['selected_items']
    item_count = len(selected_items)
    food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
    
    keyboard = [
        [InlineKeyboardButton("➕ Add More Items", callback_data='add_items')],
        [InlineKeyboardButton("🛒 View Cart", callback_data='view_cart')],
        [InlineKeyboardButton("✅ Checkout", callback_data='proceed_checkout')]
    ]
    
    await query.edit_message_text(
        f"✅ *{food['name']} added to cart!*\n\n"
        f"🛒 *Cart Summary:*\n"
        f"• Items in cart: {item_count}\n"
        f"• Food total: ₦{food_total:,}\n"
        f"• Delivery fee: ₦{delivery_fee:,}\n"
        f"• *Estimated total:* ₦{total_amount:,}\n\n"
        f"What would you like to do next?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def proceed_checkout(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Proceed to checkout after viewing cart."""
    query = update.callback_query
    await query.answer()
    
    # Check if orders are paused
    if ORDERS_PAUSED:
        await query.edit_message_text(
            f"{PAUSE_MESSAGE}\n\n"
            f"*Your cart has been saved.*\n"
            f"You can complete your order when we resume operations.",
            parse_mode='Markdown'
        )
        return
    
    selected_items = context.user_data.get('selected_items', [])
    
    if not selected_items:
        await query.edit_message_text(
            "🛒 *Your cart is empty!*\n\n"
            "Please add items to your cart before checkout.",
            parse_mode='Markdown'
        )
        return
    
    food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
    
    keyboard = [
        [InlineKeyboardButton("🏢 Hostel", callback_data='hostel_type')],
        [InlineKeyboardButton("🎓 Other Campus Locations", callback_data='campus_locations')],
        [InlineKeyboardButton("⬅️ Back to Cart", callback_data='view_cart')]
    ]
    
    await query.edit_message_text(
        f"✅ *Proceeding to Checkout*\n\n"
        f"{format_cart_summary(selected_items)}\n\n"
        f"📍 *Select delivery location type:*",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def debug_payment_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Debug payment link creation with detailed logging."""
    if not is_command_admin(update.message.from_user.id):
        await update.message.reply_text("❌ Admin only command.")
        return
    
    # Create a test payment with full debugging
    test_tx_ref = f"DEBUG-{uuid.uuid4().hex[:8].upper()}"
    test_email = "test@lmu.edu.ng"
    test_amount = 100
    
    metadata = {
        "order_id": f"TEST-{test_tx_ref}",
        "telegram_user": "debug_bot",
        "food_items": "Test Item",
        "food_total": 100,
        "delivery_fee": 0,
        "total_amount": 100,
        "location": "Test Location",
        "delivery_type": "hostel"
    }
    
    logger.info(f"Creating debug payment: tx_ref={test_tx_ref}, amount={test_amount}")
    
    payment_url = create_flutterwave_payment(
        email=test_email,
        amount=test_amount,
        tx_ref=test_tx_ref,
        metadata=metadata
    )
    
    debug_message = f"🔍 *Payment Link Debug*\n\n"
    debug_message += f"📋 *Transaction Ref:* `{test_tx_ref}`\n"
    debug_message += f"💰 *Amount:* ₦{test_amount}\n"
    debug_message += f"📧 *Email:* {test_email}\n\n"
    
    if payment_url:
        debug_message += f"✅ *Link Created Successfully!*\n"
        debug_message += f"🔗 *URL:* {payment_url}\n\n"
        debug_message += f"⏰ *Expiry:* 30 minutes (1800 seconds)\n"
        debug_message += f"📊 *Link Length:* {len(payment_url)} characters\n\n"
        debug_message += f"*Test this link now and see if it expires.*\n"
        
        # Add a button to test the link
        keyboard = [[InlineKeyboardButton("🔗 Test Payment Link", url=payment_url)]]
        await update.message.reply_text(
            debug_message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
    else:
        debug_message += f"❌ *Failed to Create Payment Link*\n\n"
        debug_message += f"*Possible Issues:*\n"
        debug_message += f"1. Invalid API keys\n"
        debug_message += f"2. Network issues\n"
        debug_message += f"3. Flutterwave account issues\n"
        debug_message += f"4. Incorrect redirect URL\n\n"
        debug_message += f"*Check:*\n"
        debug_message += f"• Are you using LIVE keys? (not TEST)\n"
        debug_message += f"• Is redirect URL set in Flutterwave dashboard?\n"
        debug_message += f"• Check Flutterwave dashboard → Settings → Webhook/Redirect\n"
        
        await update.message.reply_text(
            debug_message,
            parse_mode='Markdown'
        )

async def clear_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Clear all items from cart."""
    query = update.callback_query
    await query.answer()
    
    context.user_data['selected_items'] = []
    
    keyboard = [
        [InlineKeyboardButton("➕ Add Items", callback_data='add_items')],
        [InlineKeyboardButton("⬅️ Back", callback_data='back_start')]
    ]
    
    await query.edit_message_text(
        "🗑️ *Cart Cleared!*\n\n"
        "All items have been removed from your cart.\n\n"
        "Ready to start a new order?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def edit_cart(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Edit cart - remove items."""
    query = update.callback_query
    await query.answer()
    
    selected_items = context.user_data.get('selected_items', [])
    
    if not selected_items:
        await query.edit_message_text(
            "🛒 *Your cart is empty!*\n\n"
            "No items to edit.",
            parse_mode='Markdown'
        )
        return
    
    keyboard = []
    for i, item in enumerate(selected_items, 1):
        keyboard.append([InlineKeyboardButton(
            f"❌ Remove: {item['name'][:25]} - ₦{item['price']:,}",
            callback_data=f'remove_{i-1}'
        )])
    
    keyboard.append([
        InlineKeyboardButton("✅ Done Editing", callback_data='view_cart'),
        InlineKeyboardButton("⬅️ Back", callback_data='back_start')
    ])
    
    await query.edit_message_text(
        "✏️ *Edit Your Cart*\n\n"
        "Tap on items you want to remove:\n\n" +
        format_cart_summary(selected_items),
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def remove_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Remove item from cart."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('remove_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    try:
        item_index = int(callback_data[7:])
        selected_items = context.user_data.get('selected_items', [])
        
        if 0 <= item_index < len(selected_items):
            selected_items.pop(item_index)
            context.user_data['selected_items'] = selected_items
            
            await edit_cart(update, context)
        else:
            await query.edit_message_text("❌ Item not found in cart.")
    except ValueError:
        await query.edit_message_text("❌ Invalid item index.")

async def menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle menu callback from inline button."""
    query = update.callback_query
    await query.answer()
    
    keyboard = []
    items = list(FOOD_ITEMS.items())
    
    for i in range(0, len(items), 2):
        row = []
        for j in range(2):
            if i + j < len(items):
                key, item = items[i + j]
                button_text = f"🍽️ {item['name'][:20]} - ₦{item['price']:,}"
                row.append(InlineKeyboardButton(button_text, callback_data=f'view_{key}'))
        keyboard.append(row)
    
    keyboard.append([
        InlineKeyboardButton("🛒 View Cart", callback_data='view_cart'),
        InlineKeyboardButton("📝 My Orders", callback_data='my_orders'),
        InlineKeyboardButton("⬅️ Back", callback_data='back_start')
    ])
    
    menu_text = "📋 *ZionBites Menu*\n\n"
    for key, item in FOOD_ITEMS.items():
        menu_text += f"• *{item['name']}* - ₦{item['price']:,}\n"
    
    menu_text += f"\n🚚 *Delivery Fee:* ₦{DELIVERY_FEE:,} per order\n\n"
    menu_text += "*Browse items or view your cart:*"
    
    await query.edit_message_text(
        menu_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def view_item_details(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """View item details."""
    query = update.callback_query
    await query.answer()
    
    callback_data = query.data
    
    if not callback_data.startswith('view_'):
        await query.edit_message_text("❌ Invalid selection.")
        return
    
    food_key = callback_data[5:]
    food = FOOD_ITEMS.get(food_key)
    
    if not food:
        await query.edit_message_text("❌ Item not found.")
        return
    
    keyboard = [
        [InlineKeyboardButton("➕ Add to Cart", callback_data=f'add_{food_key}')],
        [InlineKeyboardButton("⬅️ Back to Menu", callback_data='menu')],
        [InlineKeyboardButton("🛒 View Cart", callback_data='view_cart')]
    ]
    
    await query.edit_message_text(
        f"🍽️ *{food['name']}*\n\n"
        f"💰 *Price:* ₦{food['price']:,}\n\n"
        f"Add this item to your cart?",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def back_hall(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to location type selection."""
    query = update.callback_query
    await query.answer()
    
    keyboard = [
        [InlineKeyboardButton("🏢 Hostel", callback_data='hostel_type')],
        [InlineKeyboardButton("🎓 Other Campus Locations", callback_data='campus_locations')],
        [InlineKeyboardButton("⬅️ Back to Cart", callback_data='view_cart')]
    ]
    
    await query.edit_message_text(
        f"📍 *Select delivery location type:*\n\n"
        f"🏢 *Hostel:* For residential hall deliveries\n"
        f"🎓 *Other Campus Locations:* For academic buildings & other locations",
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def back_start_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Go back to start from callback."""
    query = update.callback_query
    await query.answer()
    
    await query.edit_message_text(
        "🦁 *LMU'S SMART FOOD DELIVERY*\n"
        "*From Menu to Hall in Minutes!*\n\n"
        "Ready to order? Use the bottom buttons to navigate.",
        parse_mode='Markdown'
    )

# ===== MAIN MESSAGE HANDLER =====
async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle all text messages."""
    text = update.message.text
    
    if context.user_data.get('waiting_for_email'):
        await handle_email(update, context)
        return
    
    if context.user_data.get('waiting_for_feedback'):
        await save_feedback(update, context)
        return
    
    if context.user_data.get('waiting_for_custom_location'):
        await handle_custom_location_input(update, context)
        return
    
    if context.user_data.get('admin_waiting_order_id') and is_command_admin(update.message.from_user.id):
        await process_order_status_update(update, context, text)
        context.user_data.pop('admin_waiting_order_id', None)
        return
    
    if is_command_admin(update.message.from_user.id):
        if context.user_data.get('admin_adding_item'):
            await handle_add_item_input(update, context)
            return
        elif context.user_data.get('admin_editing_item'):
            await handle_edit_item_input(update, context)
            return
    
    if text == "🍽️ View Menu":
        await show_menu(update, context)
        
    elif text == "🛒 View Cart":
        await view_cart(update, context)
        
    elif text == "➕ Add Items":
        selected_items = context.user_data.get('selected_items', [])
        keyboard = []
        items = list(FOOD_ITEMS.items())
        
        for i in range(0, len(items), 2):
            row = []
            for j in range(2):
                if i + j < len(items):
                    key, item = items[i + j]
                    button_text = f"➕ {item['name'][:15]} - ₦{item['price']:,}"
                    row.append(InlineKeyboardButton(button_text, callback_data=f'add_{key}'))
            keyboard.append(row)
        
        keyboard.append([
            InlineKeyboardButton("🛒 View Cart", callback_data='view_cart'),
            InlineKeyboardButton("📝 My Orders", callback_data='my_orders'),
            InlineKeyboardButton("⬅️ Back", callback_data='back_start')
        ])
        
        menu_text = "➕ *Add Items to Cart*\n\n"
        for key, item in FOOD_ITEMS.items():
            menu_text += f"• *{item['name']}* - ₦{item['price']:,}\n"
        
        menu_text += f"\n🚚 *Delivery Fee:* ₦{DELIVERY_FEE:,} per order\n\n"
        menu_text += "*Select items to add to your cart:*"
        
        await update.message.reply_text(
            menu_text,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
        
    elif text == "📝 My Orders":
        user_id = update.message.from_user.id
        user_orders_list = get_orders_by_user(user_id)  # Completed orders only
        pending_payments = get_pending_payments_by_user(user_id)  # Pending/failed payments
        
        if not user_orders_list and not pending_payments:
            await update.message.reply_text(
                "📋 *Your Orders*\n\nYou haven't placed any successful orders yet.\n\nReady to order? Tap 'View Menu'!",
                parse_mode='Markdown',
                reply_markup=get_bottom_menu()
            )
            return
        
        message = "📋 *Your Orders*\n\n"
        message += "Tap the buttons below to view:\n\n"
        
        if user_orders_list:
            message += f"✅ *Successful Orders:* {len(user_orders_list)}\n"
        
        if pending_payments:
            message += f"⏳ *Pending Payments:* {len(pending_payments)}\n\n"
            message += "(Pending orders will appear here once payment is completed)"
        else:
            message += "\n"
        
        keyboard = []
        
        if user_orders_list:
            keyboard.append([InlineKeyboardButton(f"✅ Completed Orders ({len(user_orders_list)})", callback_data='completed_orders')])
        
        if pending_payments:
            keyboard.append([InlineKeyboardButton(f"⏳ Pending Payments ({len(pending_payments)})", callback_data='pending_payments')])
        
        if user_orders_list:
            keyboard.append([InlineKeyboardButton(f"📦 All Orders ({len(user_orders_list)})", callback_data='all_orders')])
        
        keyboard.append([InlineKeyboardButton("⬅️ Back", callback_data='back_start')])
        
        await update.message.reply_text(
            message,
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode='Markdown'
        )
        
    elif text == "🛡️ Safety Protocols":
        await update.message.reply_text(
            "🛡️ *Safety Protocols*\n\n"
            "✅ Branded insulated delivery bags for temperature control\n"
            "✅ Vendor-sealed containers only – riders cannot open packages\n"
            "✅ Daily sanitization of all delivery equipment\n"
            "✅ Approved vendors only (University Cafeteria & Alumni Kitchen)\n"
            "✅ Zero tolerance for prohibited items policy\n\n"
            "Your safety is our priority! 🦁",
            parse_mode='Markdown',
            reply_markup=get_bottom_menu()
        )
        
    elif text == "📞 Support":
        await update.message.reply_text(
            "📞 *Support*\n\n"
            "🦁 *ZionBites Support*\n\n"
            "📧 Email: therealzionbites@gmail.com\n"
            "📱 WhatsApp: +2348155540514\n"
            "⏰ Hours: 8AM - 10PM Daily\n\n"
            "Need help with:\n"
            "• Orders\n• Payments\n• Delivery\n• Special requests",
            parse_mode='Markdown',
            reply_markup=get_bottom_menu()
        )
    
    else:
        await update.message.reply_text(
            "🦁 *LMU'S SMART FOOD DELIVERY*\n"
            "*From Menu to Hall in Minutes!*\n\n"
            "To proceed, use /start or tap the buttons below.",
            reply_markup=get_bottom_menu()
        )

# ===== FIXED HANDLER FOR CUSTOM LOCATION INPUT =====
async def handle_custom_location_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle custom location input with error handling."""
    try:
        custom_location = update.message.text.strip()
        
        if not custom_location:
            # Use try-except for sending reply
            try:
                await update.message.reply_text(
                    "❌ *Location cannot be empty*\n\n"
                    "Please enter a valid location name.",
                    parse_mode='Markdown'
                )
            except Exception as send_error:
                logger.error(f"Error sending message: {send_error}")
                # Fallback - try to send a simpler message
                try:
                    await update.message.reply_text(
                        "Location cannot be empty. Please enter a valid location name."
                    )
                except:
                    logger.error("Could not send any message to user")
            return
        
        # Save custom location
        context.user_data['selected_location'] = custom_location
        context.user_data['location_code'] = custom_location.upper().replace(' ', '_')[:20]
        context.user_data['room_code'] = f"CUSTOM_{context.user_data['location_code']}"
        
        selected_items = context.user_data.get('selected_items', [])
        cart_summary = format_cart_summary(selected_items)
        
        food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
        
        context.user_data['waiting_for_custom_location'] = False
        context.user_data['waiting_for_email'] = True
        
        # Prepare the message with error handling
        message_text = (
            f"📍 *Custom Location Set!*\n\n"
            f"🏛️ *Location:* {custom_location}\n"
            f"📍 *Location Code:* `{context.user_data['location_code']}`\n\n"
            f"{cart_summary}\n\n"
            f"📧 *Enter your {ALLOWED_DOMAIN} email:*\n\n"
            "Type your email below:"
        )
        
        try:
            await update.message.reply_text(
                message_text,
                parse_mode='Markdown'
            )
        except Exception as send_error:
            logger.error(f"Error sending location confirmation: {send_error}")
            # Try without markdown
            try:
                await update.message.reply_text(
                    f"Custom Location Set!\n\n"
                    f"Location: {custom_location}\n\n"
                    f"{cart_summary}\n\n"
                    f"Enter your {ALLOWED_DOMAIN} email:\n\n"
                    "Type your email below:"
                )
            except Exception as final_error:
                logger.error(f"Final error sending message: {final_error}")
                # Store the message in user_data to send when possible
                context.user_data['pending_message'] = message_text
                
    except Exception as e:
        logger.error(f"Error in handle_custom_location_input: {e}")
        try:
            await update.message.reply_text(
                "Sorry, there was an error processing your location. "
                "Please try again or contact support."
            )
        except:
            logger.error("Could not send error message to user")

async def handle_email(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle email input and create order record with improved payment handling."""
    
    # ===== CHECK IF ORDERS ARE PAUSED =====
    if ORDERS_PAUSED:
        await update.message.reply_text(
            f"{PAUSE_MESSAGE}\n\n"
            f"*Your cart has been saved* but cannot be processed now.\n"
            f"We'll notify you when ordering resumes.\n\n"
            f"You can still:\n"
            f"• View your cart\n• Check order status\n• Contact support",
            parse_mode='Markdown',
            reply_markup=get_bottom_menu()
        )
        return
    
    email = update.message.text.strip()
    
    is_valid, error_message = validate_school_email(email)
    
    if not is_valid:
        await update.message.reply_text(
            f"❌ *Invalid Email*\n\n{error_message}\n\n"
            f"Please enter a valid {ALLOWED_DOMAIN} email:\n\n"
            f"Example: student{ALLOWED_DOMAIN}",
            parse_mode='Markdown',
            reply_markup=get_bottom_menu()
        )
        return
    
    selected_items = context.user_data.get('selected_items', [])
    delivery_type = context.user_data.get('delivery_type', 'hostel')
    
    # Get location data based on delivery type
    if delivery_type == 'hostel':
        hall = context.user_data.get('selected_hall', 'Unknown')
        block = context.user_data.get('selected_block', 'Unknown')
        floor = context.user_data.get('selected_floor', 'Unknown')
        room = context.user_data.get('selected_room', 'Unknown')
        room_code = context.user_data.get('room_code', generate_room_code(block, floor, room))
        delivery_location = ''
    else:
        hall = ''
        block = ''
        floor = ''
        room = ''
        room_code = context.user_data.get('room_code', 'N/A')
        delivery_location = context.user_data.get('selected_location', 'Unknown Location')
    
    food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
    
    order_id = generate_order_id()
    tx_ref = f"ZION-{uuid.uuid4().hex[:8].upper()}"
    
    food_items = "; ".join([item['name'] for item in selected_items])
    food_prices = "; ".join([str(item['price']) for item in selected_items])
    
    # Save order to database FIRST (with pending payment)
    order_data = {
        'order_id': order_id,
        'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
        'telegram_user_id': update.message.from_user.id,
        'telegram_username': update.message.from_user.username or update.message.from_user.first_name,
        'customer_email': email,
        'food_items': food_items,
        'food_prices': food_prices,
        'total_food_amount': food_total,
        'delivery_fee': delivery_fee,
        'total_amount': total_amount,
        'delivery_type': delivery_type,
        'delivery_hall': hall,
        'delivery_location': delivery_location,
        'delivery_block': block,
        'delivery_floor': floor,
        'delivery_room': room,
        'room_code': room_code,
        'payment_reference': tx_ref,
        'payment_status': 'pending',
        'payment_amount': 0,
        'payment_method': 'Flutterwave',
        'delivery_status': 'pending_payment',  # New status for unpaid orders
        'order_status': 'pending_payment',
        'delivery_start_time': '',
        'delivery_end_time': '',
        'customer_feedback': '',
        'notes': 'Order created, awaiting payment'
    }
    
    save_order(order_data)
    
    context.user_data['tx_ref'] = tx_ref
    context.user_data['customer_email'] = email
    context.user_data['waiting_for_email'] = False
    context.user_data['order_id'] = order_id
    
    # Determine location display for metadata
    if delivery_type == 'hostel':
        location_display = f"{hall} Hall, Room {room_code}"
    else:
        location_display = delivery_location
    
    # ===== CRITICAL FIX: Clean and prepare metadata =====
    def clean_metadata_value(value):
        """Remove problematic characters from metadata values."""
        if value is None:
            return ""
        # Remove emojis, special characters, and keep only ASCII
        cleaned = ''.join(char for char in str(value) if ord(char) < 128)
        # Truncate if too long (Flutterwave has limits)
        if len(cleaned) > 100:
            cleaned = cleaned[:97] + "..."
        return cleaned
    
    # Clean food items string
    cleaned_food_items = food_items
    if len(food_items) > 100:
        cleaned_food_items = food_items[:97] + "..."
    cleaned_food_items = clean_metadata_value(cleaned_food_items)
    
    # Clean location display
    cleaned_location = clean_metadata_value(location_display)
    
    # Prepare metadata for Flutterwave
    metadata = {
        "order_id": order_id,
        "telegram_user": update.message.from_user.username or str(update.message.from_user.id),
        "food_items": cleaned_food_items,
        "food_total": float(food_total),  # Ensure it's float, not string
        "delivery_fee": float(delivery_fee),  # Ensure it's float
        "total_amount": float(total_amount),  # Ensure it's float
        "location": cleaned_location,
        "delivery_type": delivery_type
    }
    
    # ===== DEBUG LOGGING =====
    logger.info("=" * 60)
    logger.info("🔄 Creating payment for real order:")
    logger.info(f"   Order ID: {order_id}")
    logger.info(f"   TX_REF: {tx_ref}")
    logger.info(f"   Email: {email}")
    logger.info(f"   Amount: ₦{total_amount} (type: {type(total_amount)})")
    logger.info(f"   Delivery Type: {delivery_type}")
    logger.info(f"   Food Items (original): {food_items}")
    logger.info(f"   Food Items (cleaned): {cleaned_food_items}")
    logger.info(f"   Metadata: {json.dumps(metadata, indent=2, ensure_ascii=False)}")
    logger.info("=" * 60)
    
    # ===== Create a FRESH payment link now =====
    payment_url = create_flutterwave_payment(
        email=email,
        amount=total_amount,
        tx_ref=tx_ref,
        metadata=metadata
    )
    
    if payment_url:
        keyboard = [
            [InlineKeyboardButton(f"💳 Pay ₦{total_amount:,} Now", url=payment_url)],
            [
                InlineKeyboardButton("🔄 Generate New Link", callback_data=f'new_payment_{order_id}'),
                InlineKeyboardButton("❌ Cancel Order", callback_data=f'cancel_order_{order_id}')
            ],
            [
                InlineKeyboardButton("📋 View Details", callback_data=f'order_details_{order_id}|pending'),
                InlineKeyboardButton("🔄 New Order", callback_data='menu')
            ]
        ]
        
        message_text = (
            f"✅ *Order Created Successfully!*\n\n"
            f"📋 *Order ID:* `{order_id}`\n"
            f"📍 *Location:* {location_display}\n"
            f"📧 *Email:* {email}\n"
            f"📋 *Payment Ref:* `{tx_ref}`\n\n"
            f"📊 *Order Summary:*\n"
            f"• Food Total: ₦{food_total:,}\n"
            f"• Delivery Fee: ₦{delivery_fee:,}\n"
            f"• *Total Amount:* ₦{total_amount:,}\n\n"
            f"💳 *Click to pay now:*\n\n"
            f"⏰ *Payment links are valid for 30 minutes!*\n\n"
            f"*Options:*\n"
            f"• Pay now to confirm your order\n"
            f"• Cancel if you changed your mind\n"
            f"• Generate new link if this expires\n\n"
            f"*Keep this order ID:* `{order_id}`"
        )
    else:
        keyboard = [
            [InlineKeyboardButton("🔄 Generate Payment Link", callback_data=f'new_payment_{order_id}')],
            [
                InlineKeyboardButton("❌ Cancel Order", callback_data=f'cancel_order_{order_id}'),
                InlineKeyboardButton("📋 View Details", callback_data=f'order_details_{order_id}|pending')
            ],
            [
                InlineKeyboardButton("🔄 New Order", callback_data='menu'),
                InlineKeyboardButton("📞 Contact Support", url='https://t.me/Zionbites_bot')
            ]
        ]
        
        message_text = (
            f"✅ *Order Created & Saved!*\n\n"
            f"📋 *Order ID:* `{order_id}`\n"
            f"📍 *Location:* {location_display}\n"
            f"📧 *Email:* {email}\n"
            f"📋 *Payment Ref:* `{tx_ref}`\n\n"
            f"📊 *Order Summary:*\n"
            f"• Food Total: ₦{food_total:,}\n"
            f"• Delivery Fee: ₦{delivery_fee:,}\n"
            f"• *Total Amount:* ₦{total_amount:,}\n\n"
            f"❌ *Payment Link Generation Failed*\n\n"
            f"*Don't worry! Your order is saved.*\n"
            f"Tap 'Generate Payment Link' below to create a fresh payment link.\n"
            f"Or cancel if you changed your mind."
        )
    
    await update.message.reply_text(
        message_text,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )
    
    # Clear cart data
    context.user_data['selected_items'] = []

async def check_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check Flutterwave payment status and update order record."""
    query = update.callback_query
    await query.answer()
    
    tx_ref = context.user_data.get('tx_ref')
    
    if not tx_ref:
        await query.edit_message_text("❌ No active order found.")
        return
    
    is_paid, amount, email = verify_flutterwave_payment(tx_ref)
    
    if is_paid:
        selected_items = context.user_data.get('selected_items', [])
        delivery_type = context.user_data.get('delivery_type', 'hostel')
        
        # Get location data based on delivery type
        if delivery_type == 'hostel':
            hall = context.user_data.get('selected_hall', 'Unknown')
            block = context.user_data.get('selected_block', 'Unknown')
            floor = context.user_data.get('selected_floor', 'Unknown')
            room = context.user_data.get('selected_room', 'Unknown')
            room_code = context.user_data.get('room_code', generate_room_code(block, floor, room))
            delivery_location = None
        else:
            hall = None
            block = None
            floor = None
            room = None
            room_code = context.user_data.get('room_code', 'N/A')
            delivery_location = context.user_data.get('selected_location', 'Unknown Location')
        
        order_id = context.user_data.get('order_id', f"ORD-{tx_ref[:8]}")
        
        food_total, delivery_fee, total_amount = calculate_order_summary(selected_items)
        
        food_items = "; ".join([item['name'] for item in selected_items])
        food_prices = "; ".join([str(item['price']) for item in selected_items])
        
        order_data = {
            'order_id': order_id,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'telegram_user_id': query.from_user.id,
            'telegram_username': query.from_user.username or query.from_user.first_name,
            'customer_email': email,
            'food_items': food_items,
            'food_prices': food_prices,
            'total_food_amount': food_total,
            'delivery_fee': delivery_fee,
            'total_amount': total_amount,
            'delivery_type': delivery_type,
            'delivery_hall': hall,
            'delivery_location': delivery_location,
            'delivery_block': block,
            'delivery_floor': floor,
            'delivery_room': room,
            'room_code': room_code,
            'payment_reference': tx_ref,
            'payment_status': 'completed',
            'payment_amount': amount,
            'payment_method': 'Flutterwave',
            'delivery_status': 'preparing',
            'order_status': 'confirmed',
            'delivery_start_time': '',
            'delivery_end_time': '',
            'customer_feedback': '',
            'notes': 'Verified via Check Status button'
        }
        
        save_order(order_data)
        
        # Determine location display for confirmation message
        if delivery_type == 'hostel':
            location_display = f"{hall} Hall, Room {room_code}"
        else:
            location_display = delivery_location
        
        order_summary = "🎉 *PAYMENT CONFIRMED & ORDER UPDATED!*\n\n"
        order_summary += f"📋 *Order ID:* `{order_id}`\n"
        order_summary += f"📧 *Email:* {email}\n"
        order_summary += f"📍 *Location:* {location_display}\n\n"
        
        order_summary += "*Order Items:*\n"
        for i, item in enumerate(selected_items, 1):
            order_summary += f"{i}. {item['name']} - ₦{item['price']:,}\n"
        
        order_summary += f"\n📊 *Order Summary:*\n"
        order_summary += f"• Food Total: ₦{food_total:,}\n"
        order_summary += f"• Delivery Fee: ₦{delivery_fee:,}\n"
        order_summary += f"• *Total Paid:* ₦{total_amount:,}\n\n"
        
        order_summary += f"🔄 *Current Status:* {DELIVERY_STATUSES['preparing']}\n"
        order_summary += f"⏰ *Estimated Delivery:* 20-30 minutes\n\n"
        order_summary += f"📱 *Track your order:* Tap 'My Orders' below!\n\n"
        order_summary += f"*Thank you for your order!* 🦁"
        
        await query.edit_message_text(
            order_summary,
            parse_mode='Markdown'
        )
        
        await query.message.reply_text(
            "👇 *Use buttons below for your next order:*",
            reply_markup=get_bottom_menu(),
            parse_mode='Markdown'
        )
        
        order_keys = ['selected_items', 'selected_hall', 'selected_block', 
                     'selected_floor', 'selected_room', 'room_code', 
                     'selected_location', 'delivery_type', 'tx_ref', 
                     'customer_email', 'order_id', 'waiting_for_email']
        for key in order_keys:
            if key in context.user_data:
                del context.user_data[key]
    else:
        await query.edit_message_text(
            f"⏳ *Payment Pending*\n\n"
            f"Ref: `{tx_ref}`\n\n"
            f"Payment not yet received.\n"
            f"Please complete the payment first.",
            parse_mode='Markdown'
        )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle /help command."""
    help_text = (
        "🦁 *LMU'S SMART FOOD DELIVERY*\n"
        "*From Menu to Hall in Minutes!*\n\n"
        "*How to use ZionBites:*\n\n"
        "1️⃣ *Start:* `/start` - Begin ordering\n"
        "2️⃣ *Browse:* Tap 'View Menu' (bottom button)\n"
        "3️⃣ *Add Items:* Tap 'Add Items' to select multiple items\n"
        "4️⃣ *View Cart:* Tap 'View Cart' to see your order\n"
        "5️⃣ *My Orders:* Track deliveries in real-time\n"
        "6️⃣ *Checkout:* Tap 'Checkout' when ready\n"
        "7️⃣ *Choose location type:* Hostel or Campus Location\n"
        "8️⃣ *Select specific location*\n"
        "9️⃣ *Enter email:* Your @lmu.edu.ng email\n"
        "🔟 *Pay:* Secure Flutterwave checkout\n\n"
        f"📧 *Email:* Only {ALLOWED_DOMAIN}\n"
        f"🚚 *Delivery Fee:* ₦{DELIVERY_FEE:,} per order\n"
        "⏰ *Delivery:* 20-30 minutes\n"
        "📱 *Track:* Real-time delivery updates\n\n"
        "*Location Types:*\n"
        "🏢 *Hostel:* Residential halls with room numbers\n"
        "🎓 *Campus Locations:* Lecture halls, chapel, etc.\n\n"
        "*Admin Commands:*\n"
        "/report - View sales report\n"
        "/deliveries - View active deliveries\n"
        "/update_status - Update delivery status\n"
        "/order_status - Check specific order\n"
        "/list_orders - List all order IDs\n"
        "/db_stats - Database statistics\n\n"
        "*Need help?* Tap 'Support' below!"
    )
    
    await update.message.reply_text(
        help_text,
        reply_markup=get_bottom_menu(),
        parse_mode='Markdown'
    )

# ===== ADDED: test_flutterwave_payment function =====
async def test_flutterwave_payment(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Test Flutterwave payment link creation."""
    if not is_command_admin(update.message.from_user.id):
        await update.message.reply_text("❌ Admin only command.")
        return
    
    url = "https://api.flutterwave.com/v3/payments"
    headers = {
        "Authorization": f"Bearer {FLUTTERWAVE_SECRET_KEY}",
        "Content-Type": "application/json"
    }
    
    test_tx_ref = f"TEST-{uuid.uuid4().hex[:8].upper()}"
    test_redirect = f"https://t.me/{BOT_USERNAME.lstrip('@')}?start=payment_{test_tx_ref}"
    
    test_payload = {
        "tx_ref": test_tx_ref,
        "amount": 100,
        "currency": "NGN",
        "redirect_url": test_redirect,
        "payment_options": "card",
        "customer": {
            "email": "test@lmu.edu.ng",
            "name": "Test User",
        },
        "customizations": {
            "title": "Test Payment",
            "description": "Test payment link"
        },
        "expiry": 1800,  # 30 minutes
        "payment_plan": None,
        "subaccounts": None,
        "frequency": 1,
        "duration": 1,
    }
    
    try:
        await update.message.reply_text("🔄 Testing Flutterwave API connection...")
        
        response = requests.post(url, headers=headers, json=test_payload)
        
        message = f"📊 Flutterwave API Test Results:\n\n"
        message += f"Status Code: {response.status_code}\n"
        
        if response.status_code == 200:
            data = response.json()
            message += f"Status: {data.get('status')}\n"
            message += f"Message: {data.get('message')}\n\n"
            
            if data.get("status") == "success":
                payment_link = data["data"]["link"]
                message += f"✅ SUCCESS! Payment link created:\n\n"
                message += f"Link: {payment_link}\n"
                message += f"Reference: {test_tx_ref}\n"
                message += f"Expiry: 30 minutes\n\n"
                message += f"Test this link to verify it doesn't expire immediately."
            else:
                message += f"❌ FAILED: {data}\n"
        else:
            message += f"❌ API Error: {response.text[:200]}\n"
        
        await update.message.reply_text(message)
        
    except Exception as e:
        await update.message.reply_text(f"❌ Exception during test: {str(e)}")

# ===== ADDED: check_flutterwave_status function =====
async def check_flutterwave_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check Flutterwave API status via banks endpoint."""
    if not is_command_admin(update.message.from_user.id):
        await update.message.reply_text("❌ Admin only command.")
        return
    
    url = "https://api.flutterwave.com/v3/banks/NG"
    headers = {"Authorization": f"Bearer {FLUTTERWAVE_SECRET_KEY}"}
    
    try:
        await update.message.reply_text("🔄 Checking Flutterwave API via banks endpoint...")
        
        response = requests.get(url, headers=headers)
        
        message = f"🏥 Flutterwave API Health Check:\n\n"
        message += f"Status Code: {response.status_code}\n"
        
        if response.status_code == 200:
            try:
                data = response.json()
                if data.get("status") == "success":
                    message += f"✅ API Status: HEALTHY\n"
                    message += f"Message: {data.get('message', 'API is working')}\n"
                    banks_count = len(data.get('data', []))
                    message += f"Banks Count: {banks_count}\n\n"
                    
                    # Check if using test or live keys
                    if "TEST" in FLUTTERWAVE_SECRET_KEY:
                        message += f"⚠️ WARNING: Using TEST keys (contains 'TEST')\n"
                        message += f"For production, use LIVE keys without 'TEST'\n"
                    else:
                        message += f"✅ Using LIVE production keys\n"
                        message += f"🔑 Key starts with: {FLUTTERWAVE_SECRET_KEY[:10]}...\n"
                else:
                    message += f"❌ API Status: UNHEALTHY\n"
                    message += f"Error: {data.get('message', 'Unknown error')}\n"
            except json.JSONDecodeError:
                message += f"⚠️ Got non-JSON response: {response.text[:100]}\n"
        elif response.status_code == 401:
            message += f"❌ UNAUTHORIZED: Invalid API key\n"
            message += f"Response: {response.text[:200]}\n"
        else:
            message += f"⚠️ Unexpected response: {response.text[:200]}\n"
        
        await update.message.reply_text(message)
        
    except requests.exceptions.ConnectionError as e:
        await update.message.reply_text(f"❌ Connection Error: Cannot connect to Flutterwave API\n{e}")
    except Exception as e:
        await update.message.reply_text(f"❌ Error checking Flutterwave status: {str(e)}")

# ===== ERROR HANDLER =====
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle errors in the bot."""
    logger.error(f"Update {update} caused error {context.error}")
    
    try:
        # Try to send error message to user
        if update and update.effective_chat:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="⚠️ *Network Issue Detected*\n\n"
                     "We encountered a connection issue. Please try your request again.\n\n"
                     "If the problem persists, check your internet connection or try again later.",
                parse_mode='Markdown'
            )
    except Exception as e:
        logger.error(f"Could not send error message to user: {e}")
    
    # Check if it's a network timeout error
    if isinstance(context.error, telegram.error.TimedOut):
        logger.warning("Network timeout occurred, will retry...")
        # You might want to implement retry logic here
    
    return

# ===== DEBUG COMMAND =====
async def debug_order(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Debug command to check order issues."""
    user_id = update.message.from_user.id
    
    if not is_command_admin(user_id):
        await update.message.reply_text("❌ Admin only command.")
        return
    
    if not context.args:
        await update.message.reply_text(
            "🔍 Debug Order\n\n"
            "Usage: /debug <order_id>\n\n"
            "Examples:\n"
            "/debug ZION-20251229-ABC123\n"
            "/debug ZION20251229ABC123\n"
            "/debug A25977\n"
            "/debug 20251229"
        )
        return
    
    search_term = context.args[0].strip()
    order = search_order(search_term)
    
    if not order:
        all_orders = get_all_orders()
        sample_orders = all_orders[-5:] if all_orders else []
        
        message = f"❌ Order Not Found\n\n"
        message += f"Searched for: {search_term}\n\n"
        
        if sample_orders:
            message += "Recent orders format:\n"
            for o in sample_orders:
                message += f"• {o.get('order_id', 'N/A')}\n"
        
        await update.message.reply_text(message)
        return
    
    order_id = order.get('order_id')
    debug_info = f"🔍 Debug Info for {order_id}\n\n"
    debug_info += f"📅 Order Time: {order.get('timestamp', '')}\n"
    debug_info += f"👤 Customer: {order.get('telegram_username', 'N/A')} (ID: {order.get('telegram_user_id')})\n"
    debug_info += f"📧 Email: {order.get('customer_email', '')}\n"
    
    # Determine location display
    delivery_type = order.get('delivery_type', 'hostel')
    if delivery_type == 'hostel':
        location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
    else:
        location = order.get('delivery_location', 'Unknown Location')
    
    debug_info += f"📍 Location: {location}\n"
    debug_info += f"🏠 Delivery Type: {delivery_type}\n"
    debug_info += f"🍽️ Items: {order.get('food_items', '')}\n"
    debug_info += f"💰 Amount: ₦{float(order.get('total_amount', 0)):,.2f}\n"
    debug_info += f"🔄 Delivery Status: {order.get('delivery_status', '')}\n"
    debug_info += f"💳 Payment Status: {order.get('payment_status', 'unknown')}\n\n"
    
    debug_info += "Database Fields:\n"
    
    for key, value in order.items():
        debug_info += f"• {key}: {value}\n"
    
    debug_info += "\nData Quality Check:\n"
    
    issues = []
    warnings = []
    
    try:
        amount = float(order.get('total_amount', 0) or 0)
        if amount == 0:
            issues.append("❌ Total amount is ₦0.00")
        elif amount < 0:
            issues.append("❌ Total amount is negative")
        elif amount < DELIVERY_FEE:
            warnings.append(f"⚠️ Total amount (₦{amount:,.2f}) seems low - less than delivery fee")
    except:
        issues.append("❌ Total amount cannot be parsed")
    
    food_items = order.get('food_items', '')
    if not food_items or food_items.strip() == '':
        issues.append("❌ Food items are empty")
    
    if delivery_type == 'hostel':
        hall = order.get('delivery_hall', '')
        if not hall or hall.strip() == '':
            issues.append("❌ Delivery hall is empty")
        elif hall.isdigit():
            warnings.append("⚠️ Delivery hall appears to be a number (should be hall name)")
    else:
        location = order.get('delivery_location', '')
        if not location or location.strip() == '':
            issues.append("❌ Delivery location is empty")
    
    room_code = order.get('room_code', '')
    if not room_code or room_code.strip() == '':
        warnings.append("⚠️ Room code is empty")
    
    delivery_status = order.get('delivery_status', '')
    if delivery_status not in DELIVERY_STATUSES:
        warnings.append(f"⚠️ Delivery status '{delivery_status}' not recognized")
    
    payment_status = order.get('payment_status', '')
    if payment_status not in ['pending', 'completed', 'failed']:
        warnings.append(f"⚠️ Payment status '{payment_status}' not standard")
    
    if issues:
        debug_info += "\n".join(issues) + "\n"
    
    if warnings:
        debug_info += "\n".join(warnings) + "\n"
    
    if not issues and not warnings:
        debug_info += "✅ All checks passed - data looks good!\n"
    
    debug_info += f"\n📁 Database: {DB_FILE}"
    
    await update.message.reply_text(debug_info)

# ===== USER DEBUG COMMAND =====
async def debug_user(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Debug user data."""
    user_id = update.message.from_user.id
    username = update.message.from_user.username or update.message.from_user.first_name
    
    user_orders = get_orders_by_user(user_id)
    
    message = f"🔍 *Debug Info for {username}*\n\n"
    message += f"👤 *User ID:* `{user_id}`\n"
    message += f"📊 *Type:* `{type(user_id)}`\n"
    message += f"🗂️ *User data keys:* `{list(context.user_data.keys())}`\n"
    message += f"📦 *Orders found:* {len(user_orders)}\n\n"
    
    if user_orders:
        message += "*Your orders:*\n"
        for order in user_orders[:3]:
            delivery_type = order.get('delivery_type', 'hostel')
            if delivery_type == 'hostel':
                location = f"{order.get('delivery_hall', '')} Hall"
            else:
                location = order.get('delivery_location', 'Unknown')
            message += f"• `{order['order_id']}` - {order['timestamp'][:10]} - {location}\n"
    
    try:
        with db_lock:
            conn = get_db_connection()
            cursor = conn.cursor()
            cursor.execute('SELECT COUNT(*) as count FROM orders WHERE telegram_user_id = ?', (int(user_id),))
            db_count = cursor.fetchone()['count']
            conn.close()
            message += f"\n📊 *Database count:* {db_count}"
    except Exception as e:
        message += f"\n⚠️ *DB error:* {e}"
    
    await update.message.reply_text(
        message,
        parse_mode='Markdown',
        reply_markup=get_bottom_menu()
    )

async def set_admin_commands(app: Application):
    """Set extra slash commands visible ONLY to admins."""
    if not ADMIN_IDS:
        logger.warning("No ADMIN_IDS configured – skipping admin commands")
        return

    admin_commands = [
        BotCommand("report", "View sales report 📊"),
        BotCommand("deliveries", "View active deliveries 🚚"),
        BotCommand("update_status", "Update delivery status 🔄"),
        BotCommand("order_status", "Check specific order 📋"),
        BotCommand("list_orders", "List all order IDs 📑"),
        BotCommand("db_stats", "Database statistics 🗄️"),
        BotCommand("debug", "Debug an order 🔍"),
        BotCommand("debugme", "Debug your own data 🛠️"),
        BotCommand("testpay", "Test Flutterwave payment 🔗"),  # ADDED
        BotCommand("fwstatus", "Check Flutterwave status 🏥"),  # ADDED
        BotCommand("adminmenu", "Manage menu items 🍽️"),
        BotCommand("pause_orders", "Pause all new orders ⏸️"),
        BotCommand("resume_orders", "Resume normal operations ▶️"),
        BotCommand("orders_status", "Check order system status 📊"),
        BotCommand("admin_list", "List all admins 👥"),
        BotCommand("test_notification", "Test notifications 📢"),
    ]

    for admin_id in ADMIN_IDS:
        try:
            await app.bot.set_my_commands(
                commands=admin_commands,
                scope=BotCommandScopeChat(chat_id=admin_id)
            )
            logger.info(f"Admin commands set for user {admin_id}")
        except Exception as e:
            logger.error(f"Failed to set admin commands for {admin_id}: {e}")

# ===== NEW handler for pending payments =====
async def pending_payments(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Show user's pending/failed payments."""
    query = update.callback_query
    await query.answer()
    
    user_id = query.from_user.id
    pending_orders = get_pending_payments_by_user(user_id)
    
    if not pending_orders:
        message = f"⏳ *Pending Payments*\n\nNo pending payments found.\n\nYour pending payments will appear here."
        keyboard = [
            [InlineKeyboardButton("✅ Completed Orders", callback_data='completed_orders')],
            [InlineKeyboardButton("⬅️ Back to Orders", callback_data='my_orders')]
        ]
    else:
        pending_orders.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        
        message = f"⏳ *Pending Payments - {len(pending_orders)} order(s)*\n\n"
        message += "*Orders waiting for payment confirmation:*\n\n"
        
        for i, order in enumerate(pending_orders[:5], 1):
            timestamp = order.get('timestamp', '')
            if timestamp:
                time_str = timestamp[:16]
            else:
                time_str = "Unknown time"
            
            food_items = order.get('food_items', 'No items')
            if len(food_items) > 30:
                food_items = food_items[:27] + "..."
            
            # Determine location display
            delivery_type = order.get('delivery_type', 'hostel')
            if delivery_type == 'hostel':
                location = f"{order.get('delivery_hall', '')} Hall, Room {order.get('room_code', '')}"
            else:
                location = order.get('delivery_location', 'Unknown Location')
            
            message += f"{i}. *{order['order_id']}*\n"
            message += f"   🕒 {time_str}\n"
            message += f"   📍 {location}\n"
            message += f"   🍽️ {food_items}\n"
            message += f"   💰 ₦{float(order.get('total_amount', 0)):,.2f}\n"
            message += f"   💳 *Payment Status:* {order.get('payment_status', 'pending')}\n\n"
        
        if len(pending_orders) > 5:
            message += f"... and {len(pending_orders) - 5} more pending payments.\n\n"
        
        message += "*What to do:*\n"
        message += "1. Tap 'Check Payment Status' to verify payment\n"
        message += "2. If payment failed, you can retry from the payment link\n"
        message += "3. Contact support if payment persists as pending\n"
        
        keyboard = []
        for order in pending_orders[:3]:
            status_icon = "⏳" if order.get('payment_status') == 'pending' else "❌"
            status_text = "Pending" if order.get('payment_status') == 'pending' else "Failed"
            keyboard.append([
                InlineKeyboardButton(
                    f"{status_icon} {order['order_id'][:10]}... - {status_text}",
                    callback_data=f'payment_details_{order["order_id"]}'
                )
            ])
        
        keyboard.append([
            InlineKeyboardButton("✅ Check Payment Status", callback_data='check_status'),
            InlineKeyboardButton("✅ Completed Orders", callback_data='completed_orders')
        ])
        keyboard.append([
            InlineKeyboardButton("⬅️ Back to Orders", callback_data='my_orders')
        ])
    
    await query.edit_message_text(
        message,
        reply_markup=InlineKeyboardMarkup(keyboard),
        parse_mode='Markdown'
    )

async def admin_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """List all command and notification admins."""
    user_id = update.message.from_user.id
    # 🔒 LOCKED: Only Owner
    if not is_super_admin(user_id):
        await update.message.reply_text("⛔ Security: Only the Owner can view this information.")
        return
    
    message = "👥 *Admin Configuration*\n\n"
    
    message += "*Command Admins:*\n"
    if ADMIN_IDS:
        for admin_id in ADMIN_IDS:
            message += f"• `{admin_id}`\n"
    else:
        message += "None configured\n"
    
    message += f"\n*Notification Admins:*\n"
    if NOTIFICATION_ADMINS:
        for admin_id in NOTIFICATION_ADMINS:
            status = " (also command admin)" if admin_id in ADMIN_IDS else ""
            message += f"• `{admin_id}`{status}\n"
    else:
        message += "None configured\n"
    
    message += f"\n*Total:* {len(ADMIN_IDS)} command admins, {len(NOTIFICATION_ADMINS)} notification admins"
    
    await update.message.reply_text(message, parse_mode='Markdown')
    
# ===== ORDER CONTROL ADMIN COMMANDS =====
async def pause_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command to pause all new orders."""
    # ✅ FIX: This line is required to actually update the global setting
    global ORDERS_PAUSED
    
    user_id = update.message.from_user.id
    
    # 🔒 LOCKED: Only Owner
    if not is_super_admin(user_id):
        await update.message.reply_text("⛔ Security: Only the Owner can pause operations.")
        return
    
    ORDERS_PAUSED = True  # Now this will actually stick!
        
    # Log which admin paused orders
    admin_name = update.message.from_user.username or update.message.from_user.first_name
    
    # 1. ESCAPE HYPHENS IN DATE (Use r'' for raw strings)
    raw_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    pause_time = raw_time.replace('-', r'\-').replace(':', r'\:')
    
    logger.info(f"Orders paused by admin {admin_name} (ID: {user_id}) at {raw_time}")
    
    # 2. ESCAPE ADMIN NAME (Use r'' for raw strings)
    safe_admin_name = str(admin_name).replace('_', r'\_').replace('*', r'\*').replace('[', r'\[')
    
    # 3. BUILD MESSAGE (Use double backslashes \\ for Python to be happy)
    message = (
        f"⏸️ *ORDERS PAUSED*\n\n"
        f"👤 Paused by: {safe_admin_name}\n"
        f"🕒 Time: {pause_time}\n\n"
        f"*What's paused:*\n"
        f"• New order checkout\n"
        f"• Payment link generation\n"
        f"• Order confirmation\n\n"
        f"*What's still allowed:*\n"
        f"• Viewing menu\n"
        f"• Viewing cart\n"
        f"• Checking order status\n"
        f"• All admin functions\n\n"
        f"Use /resume\\_orders to resume normal operations\\."
    )
    
    await update.message.reply_text(
        message,
        parse_mode='MarkdownV2'
    )

async def resume_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin command to resume orders."""
    # ✅ FIX: This line is required here too
    global ORDERS_PAUSED
    
    user_id = update.message.from_user.id
    
    # 🔒 LOCKED: Only Owner
    if not is_super_admin(user_id):
        await update.message.reply_text("⛔ Security: Only the Owner can resume operations.")
        return
    
    ORDERS_PAUSED = False
        
    admin_name = update.message.from_user.username or update.message.from_user.first_name
    
    # 1. ESCAPE HYPHENS IN DATE
    raw_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    resume_time = raw_time.replace('-', r'\-').replace(':', r'\:')
    
    logger.info(f"Orders resumed by admin {admin_name} (ID: {user_id}) at {raw_time}")
    
    # 2. ESCAPE ADMIN NAME
    safe_admin_name = str(admin_name).replace('_', r'\_').replace('*', r'\*').replace('[', r'\[')
    
    message = (
        f"▶️ *ORDERS RESUMED*\n\n"
        f"👤 Resumed by: {safe_admin_name}\n"
        f"🕒 Time: {resume_time}\n\n"
        f"✅ *Normal operations restored*\n"
        f"Users can now place new orders again\\."
    )
    
    await update.message.reply_text(
        message,
        parse_mode='MarkdownV2'
    )

async def check_orders_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check if orders are paused or active."""
    user_id = update.message.from_user.id
    
    if ORDERS_PAUSED:
        # Double backslash \\- so Python sends a single \- to Telegram
        status_text = "⏸️ *PAUSED* \\- No new orders allowed"
        status_emoji = "⏸️"
    else:
        status_text = "▶️ *ACTIVE* \\- Orders are being accepted"
        status_emoji = "▶️"
    
    message = f"{status_emoji} *ORDER SYSTEM STATUS*\n\n{status_text}\n\n"
    
    if is_command_admin(user_id):
        message += "*Admin Controls:*\n"
        # Double backslashes here too
        message += "/pause\\_orders \\- Pause all new orders\n"
        message += "/resume\\_orders \\- Resume normal operations\n"
        message += "/orders\\_status \\- Check current status\n\n"
        
        message += f"*Current State:* {'PAUSED' if ORDERS_PAUSED else 'ACTIVE'}"
    
    await update.message.reply_text(
        message,
        parse_mode='MarkdownV2'
    )
    
async def test_notification(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a test notification to all notification admins."""
    if not is_command_admin(update.message.from_user.id):
        await update.message.reply_text("❌ Command admin only.")
        return
    
    if not NOTIFICATION_ADMINS:
        await update.message.reply_text("❌ No notification admins configured.")
        return
    
    # Create test order data
    test_order = {
        'order_id': 'TEST-123456',
        'telegram_username': 'Test User',
        'telegram_user_id': 123456789,
        'customer_email': 'test@lmu.edu.ng',
        'delivery_type': 'hostel',
        'delivery_hall': 'Daniel',
        'room_code': 'B101',
        'delivery_location': '',
        'food_items': 'Test Item 1; Test Item 2',
        'total_amount': 3500.00,
        'payment_status': 'completed',
        'timestamp': '2026-01-01 12:00:00'
    }
    
    await update.message.reply_text("🔄 Sending test notification to all notification admins...")
    
    success = await send_order_notification(context, test_order)
    
    if success:
        await update.message.reply_text(f"✅ Test notification sent to {len(NOTIFICATION_ADMINS)} notification admins")
    else:
        await update.message.reply_text("❌ Failed to send test notifications")

# Update your error handler:
async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle errors in the bot with detailed logging."""
    # Get the full traceback
    tb_list = traceback.format_exception(None, context.error, context.error.__traceback__)
    tb_string = ''.join(tb_list)
    
    logger.error(f"Update {update} caused error {context.error}")
    logger.error(f"Full traceback:\n{tb_string}")
    
    # Log callback data if available
    if update and update.callback_query:
        logger.error(f"Callback data: {update.callback_query.data}")
        logger.error(f"Message text: {update.callback_query.message.text}")
        logger.error(f"Message entities: {update.callback_query.message.entities}")
    
    try:
        if update and update.effective_chat:
            await context.bot.send_message(
                chat_id=update.effective_chat.id,
                text="⚠️ An error occurred. Please try again.",
                parse_mode=None
            )
    except Exception as e:
        logger.error(f"Could not send error message: {e}")
    
    return

# ===== POST INIT FUNCTION =====
async def post_init(application: Application):
    """Set extra / commands visible only to command admins."""
    # Initialize the bot first
    await application.bot.initialize()
    
    if not ADMIN_IDS:
        print("⚠️ No ADMIN_IDS – skipping admin command menu setup")
        return
    
    # ... rest of your post_init code ...
    admin_commands = [
        BotCommand("adminmenu", "Manage menu items 🍽️"),
        BotCommand("report", "View sales report 📊"),
        BotCommand("deliveries", "View active deliveries 🚚"),
        BotCommand("update_status", "Update delivery status 🔄"),
        BotCommand("order_status", "Check specific order 📋"),
        BotCommand("list_orders", "List all order IDs 📑"),
        BotCommand("db_stats", "Database statistics 🗄️"),
        BotCommand("debug", "Debug an order 🔍"),
        BotCommand("debugme", "Debug your own data 🛠️"),
        BotCommand("testpay", "Test Flutterwave payment 🔗"),
        BotCommand("fwstatus", "Check Flutterwave status 🏥"),
        BotCommand("pause_orders", "Pause all new orders ⏸️"),
        BotCommand("resume_orders", "Resume normal operations ▶️"),
        BotCommand("orders_status", "Check order system status 📊"),
    # ... rest of commands ...
    ]

    import asyncio

    for admin_id in ADMIN_IDS:  # Only for command admins
        try:
            await application.bot.delete_my_commands(scope=BotCommandScopeChat(chat_id=admin_id))
            await asyncio.sleep(1)

            await application.bot.set_my_commands(
                commands=admin_commands,
                scope=BotCommandScopeChat(chat_id=admin_id)
            )
            print(f"✅ Admin commands set for command admin {admin_id}")
        except Exception as e:
            print(f"❌ Failed to set admin commands for {admin_id}: {e}")
            await asyncio.sleep(2)

async def check_group_access(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Check if bot can access notification groups."""
    user_id = update.message.from_user.id
    
    if not is_command_admin(user_id):
        await update.message.reply_text("❌ Admin only command.")
        return
    
    if not NOTIFICATION_GROUPS:
        await update.message.reply_text("❌ No notification groups configured.")
        return
    
    message = "📊 *Group Access Check*\n\n"
    
    for group_id in NOTIFICATION_GROUPS:
        try:
            # Try to get chat info
            chat = await context.bot.get_chat(group_id)
            message += f"✅ *Group {group_id}:*\n"
            message += f"   🏷️ Title: {chat.title}\n"
            message += f"   👥 Type: {chat.type}\n"
            message += f"   👤 Members: {chat.get_member_count() if hasattr(chat, 'get_member_count') else 'Unknown'}\n\n"
            
        except telegram.error.BadRequest as e:
            message += f"❌ *Group {group_id}:*\n"
            message += f"   Error: Chat not found or bot not member\n\n"
        except Exception as e:
            message += f"❌ *Group {group_id}:*\n"
            message += f"   Error: {str(e)[:50]}\n\n"
    
    await update.message.reply_text(message, parse_mode='Markdown')

async def get_chat_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Get the chat ID of current chat."""
    chat_id = update.effective_chat.id
    chat_type = update.effective_chat.type
    chat_title = update.effective_chat.title if hasattr(update.effective_chat, 'title') else 'Private Chat'
    
    message = f"📊 Chat Information\n\n"
    message += f"👥 Type: {chat_type}\n"
    message += f"🏷️ Title: {chat_title}\n"
    message += f"🆔 ID: {chat_id}\n\n"
    
    if chat_type in ['group', 'supergroup']:
        message += f"📝 For .env file:\n"
        message += f"NOTIFICATION_GROUPS='[{chat_id}]'\n\n"
        message += f"⚠️ Requirements:\n"
        message += f"1. Add @Zionbites_bot to this group ✓\n"
        message += f"2. Bot needs message permissions\n"
    
    # Send WITHOUT markdown to avoid parsing errors
    await update.message.reply_text(message, parse_mode=None)

async def test_group_send(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Test sending a message to the group."""
    group_id = -5179312370  # From your logs
    
    try:
        await context.bot.send_message(
            chat_id=group_id,
            text="🧪 Test message from @Zionbites_bot",
            parse_mode=None  # No markdown for test
        )
        await update.message.reply_text(f"✅ Test message sent to group {group_id}")
        
        # Ask the other bot owner if they see it
        await update.message.reply_text(
            "Ask the other bot owner: Did you see '🧪 Test message from @Zionbites_bot'?"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to send: {e}")

async def test_notification_function(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Test if notification functions work."""
    test_order = {
        'order_id': 'TEST-123456',
        'telegram_username': 'Test User',
        'telegram_user_id': 123456789,
        'customer_email': 'test@lmu.edu.ng',
        'delivery_type': 'hostel',
        'delivery_hall': 'Daniel',
        'room_code': 'B101',
        'delivery_location': '',
        'food_items': 'Test Item 1; Test Item 2',
        'total_amount': 3500.00,
        'payment_status': 'completed',
        'timestamp': '2026-01-01 12:00:00'
    }
    
    # Test plain version
    plain = prepare_order_notification_plain(test_order)
    await update.message.reply_text(f"Plain text length: {len(plain)} chars")
    await update.message.reply_text(plain[:200] + "..." if len(plain) > 200 else plain)
    
    # Test markdown version
    md = prepare_order_notification(test_order)
    await update.message.reply_text(f"Markdown length: {len(md)} chars")

async def any_group_message_function(context, group_id, message_text):
    """Generic function to send messages to groups with reply control."""
    
    if group_id in GROUPS_NO_REPLY:
        # NO REPLY VERSION
        await context.bot.send_message(
            chat_id=group_id,
            text=message_text,
            reply_to_message_id=None,  # Critical: explicitly None
            allow_sending_without_reply=True
        )
    else:
        # Normal version (can reply)
        await context.bot.send_message(
            chat_id=group_id,
            text=message_text
        )

async def test_no_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Test sending messages without replying."""
    if not is_command_admin(update.message.from_user.id):
        await update.message.reply_text("❌ Admin only.")
        return
    
    # Define test groups
    test_group = -5179312370  # Your group
    
    test_scenarios = [
        ("Test 1: Direct message", "🧪 Direct message test"),
        ("Test 2: With reply parameter", "🧪 Testing reply parameter")
    ]
    
    for test_name, message_text in test_scenarios:
        try:
            # Send WITHOUT reply (even if update has message_id)
            await context.bot.send_message(
                chat_id=test_group,
                text=message_text,
                reply_to_message_id=None,  # Explicitly no reply
                allow_sending_without_reply=True
            )
            await update.message.reply_text(f"✅ {test_name}: Sent (no reply)")
        except Exception as e:
            await update.message.reply_text(f"❌ {test_name}: {e}")

def ignore_group_commands(update: Update) -> bool:
    """Filter to ignore commands in specific groups."""
    if not update.message or not update.message.text:
        return True
    
    chat_id = update.effective_chat.id
    NO_COMMAND_GROUPS = [-1003206857681]  # Your group
    
    # Check if this is a command in a restricted group
    if chat_id in NO_COMMAND_GROUPS and update.message.text.startswith('/'):
        logger.info(f"Ignoring command in restricted group {chat_id}: {update.message.text}")
        return False  # Don't process this update
    
    return True  # Process normally
def setup_handlers(app: Application):
    """Set up all bot handlers."""
    # Command handlers
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("report", admin_report))
    # ... add all your other handlers here ...
    
    # Message handler
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Callback query handlers
    app.add_handler(CallbackQueryHandler(menu_callback, pattern='^menu$'))
    # ... add all your other callback handlers ...

# ===== HEALTH CHECK SERVER FOR RENDER =====
class HealthCheckHandler(BaseHTTPRequestHandler):
    """Simple HTTP server for health checks."""
    def do_GET(self):
        if self.path == '/health':
            self.send_response(200)
            self.send_header('Content-type', 'text/plain')
            self.end_headers()
            self.wfile.write(b'Bot is running')
        elif self.path == '/':
            self.send_response(200)
            self.send_header('Content-type', 'text/html')
            self.end_headers()
            self.wfile.write(b'<h1>ZionBites Bot is Running</h1>')
        else:
            self.send_response(404)
            self.end_headers()
            self.wfile.write(b'Not Found')
    
    def log_message(self, format, *args):
        """Disable logging for health checks."""
        pass

def run_health_server(port=8080):
    """Run a simple HTTP server for health checks."""
    try:
        server = HTTPServer(('0.0.0.0', port), HealthCheckHandler)
        print(f"✅ Health check server running on port {port}")
        server.serve_forever()
    except Exception as e:
        print(f"❌ Health server error: {e}")

# Add this function to your bot.py
async def export_orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.message.from_user.id

    # 🔒 LOCKED: Only Owner
    if not is_super_admin(user_id):
        await update.message.reply_text("⛔ Security: Only the Owner can export customer data.")
        return
    
    await update.message.reply_text("🔄 Creating CSV export...")
    
    try:
        orders = get_all_orders()
        
        if not orders:
            await update.message.reply_text("No orders to export.")
            return
        
        # Create CSV content
        import csv
        import io
        
        # Create CSV in memory
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=orders[0].keys())
        writer.writeheader()
        writer.writerows(orders)
        
        csv_content = output.getvalue().encode('utf-8')
        
        # Send as document
        from telegram import InputFile
        
        await update.message.reply_document(
            document=InputFile(
                io.BytesIO(csv_content),
                filename=f"zionbites_orders_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            ),
            caption=f"📊 Exported {len(orders)} orders"
        )
        
    except Exception as e:
        logger.error(f"Export error: {e}")
        await update.message.reply_text(f"❌ Export failed: {str(e)}")
       
# ===== CORRECTED MAIN FUNCTION =====
def main():
    """Main function to run the bot with proper webhook handling."""
    # Initialize database
    init_database()
    migrate_database()
    
    print(f"🚀 Starting ZionBites Bot on Render...")
    print(f"📅 Current time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"🌍 Timezone: {time.tzname}")
    print(f"🗄️ Database: {DB_FILE}")
    print(f"👑 Admin IDs: {len(ADMIN_IDS)} command admins, {len(NOTIFICATION_ADMINS)} notification admins")
    print(f"📢 Notification groups: {len(NOTIFICATION_GROUPS)}")
    print(f"🍽️ Menu items: {len(FOOD_ITEMS)}")
    
    # Create Application
    application = Application.builder().token(TELEGRAM_TOKEN).build()
    
    # ===== ADD ALL HANDLERS =====
    print("🔧 Setting up handlers...")
    
    # Command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("menu", show_menu))
    application.add_handler(CommandHandler("report", admin_report))
    application.add_handler(CommandHandler("deliveries", admin_deliveries))
    application.add_handler(CommandHandler("update_status", admin_update_status))
    application.add_handler(CommandHandler("order_status", admin_check_order))
    application.add_handler(CommandHandler("list_orders", list_orders))
    application.add_handler(CommandHandler("db_stats", db_stats))
    application.add_handler(CommandHandler("debug", debug_order))
    application.add_handler(CommandHandler("debugme", debug_user))
    application.add_handler(CommandHandler("adminmenu", admin_menu))
    application.add_handler(CommandHandler("pause_orders", pause_orders))
    application.add_handler(CommandHandler("resume_orders", resume_orders))
    application.add_handler(CommandHandler("orders_status", check_orders_status))
    application.add_handler(CommandHandler("testpay", test_flutterwave_payment))
    application.add_handler(CommandHandler("fwstatus", check_flutterwave_status))
    application.add_handler(CommandHandler("admin_list", admin_list))
    application.add_handler(CommandHandler("test_notification", test_notification))
    application.add_handler(CommandHandler("export", export_orders))

    # Callback query handlers
    print("🔧 Setting up callback handlers...")
    application.add_handler(CallbackQueryHandler(menu_callback, pattern='^menu$'))
    application.add_handler(CallbackQueryHandler(view_cart, pattern='^view_cart$'))
    application.add_handler(CallbackQueryHandler(add_items, pattern='^add_items$'))
    application.add_handler(CallbackQueryHandler(proceed_checkout, pattern='^proceed_checkout$'))
    application.add_handler(CallbackQueryHandler(clear_cart, pattern='^clear_cart$'))
    application.add_handler(CallbackQueryHandler(edit_cart, pattern='^edit_cart$'))
    application.add_handler(CallbackQueryHandler(remove_item, pattern='^remove_'))
    application.add_handler(CallbackQueryHandler(view_item_details, pattern='^view_'))
    application.add_handler(CallbackQueryHandler(add_item_to_cart, pattern='^add_'))
    application.add_handler(CallbackQueryHandler(select_location_type, pattern='^select_location_type$'))
    application.add_handler(CallbackQueryHandler(select_hostel_type, pattern='^hostel_type$'))
    application.add_handler(CallbackQueryHandler(select_campus_location, pattern='^campus_locations$'))
    application.add_handler(CallbackQueryHandler(confirm_campus_location, pattern='^campus_loc_'))
    application.add_handler(CallbackQueryHandler(handle_custom_location, pattern='^custom_location$'))
    application.add_handler(CallbackQueryHandler(male_halls, pattern='^male_halls$'))
    application.add_handler(CallbackQueryHandler(female_halls, pattern='^female_halls$'))
    application.add_handler(CallbackQueryHandler(select_block, pattern='^hall_'))
    application.add_handler(CallbackQueryHandler(select_floor, pattern='^block_'))
    application.add_handler(CallbackQueryHandler(select_room, pattern='^floor_'))
    application.add_handler(CallbackQueryHandler(confirm_room, pattern='^room_'))
    application.add_handler(CallbackQueryHandler(back_location_type, pattern='^back_location_type$'))
    application.add_handler(CallbackQueryHandler(back_male_halls, pattern='^back_to_male_halls$'))
    application.add_handler(CallbackQueryHandler(back_female_halls, pattern='^back_to_female_halls$'))
    application.add_handler(CallbackQueryHandler(back_block, pattern='^back_block_'))
    application.add_handler(CallbackQueryHandler(back_floor, pattern='^back_floor_'))
    application.add_handler(CallbackQueryHandler(back_hall, pattern='^back_hall$'))
    application.add_handler(CallbackQueryHandler(back_start_callback, pattern='^back_start$'))
    application.add_handler(CallbackQueryHandler(admin_view_order, pattern='^admin_status_'))
    application.add_handler(CallbackQueryHandler(handle_admin_status_update, pattern='^admin_update_'))
    application.add_handler(CallbackQueryHandler(admin_view_menu, pattern='^admin_view_menu$'))
    application.add_handler(CallbackQueryHandler(admin_add_item, pattern='^admin_add_item$'))
    application.add_handler(CallbackQueryHandler(admin_edit_item, pattern='^admin_edit_item$'))
    application.add_handler(CallbackQueryHandler(admin_remove_item, pattern='^admin_remove_item$'))
    application.add_handler(CallbackQueryHandler(admin_reload_menu, pattern='^admin_reload_menu$'))
    application.add_handler(CallbackQueryHandler(admin_back, pattern='^admin_back$'))
    application.add_handler(CallbackQueryHandler(admin_menu, pattern='^admin_menu$'))
    application.add_handler(CallbackQueryHandler(admin_edit_item_details, pattern='^admin_edit_'))
    application.add_handler(CallbackQueryHandler(admin_delete_item_confirm, pattern='^admin_delete_'))
    application.add_handler(CallbackQueryHandler(admin_confirm_delete, pattern='^admin_confirm_delete_'))
    application.add_handler(CallbackQueryHandler(handle_admin_status_update, pattern='^admin_status_'))
    application.add_handler(CallbackQueryHandler(my_orders, pattern='^my_orders$'))
    application.add_handler(CallbackQueryHandler(pending_orders, pattern='^pending_orders$'))
    application.add_handler(CallbackQueryHandler(completed_orders, pattern='^completed_orders$'))
    application.add_handler(CallbackQueryHandler(all_orders, pattern='^all_orders$'))
    application.add_handler(CallbackQueryHandler(order_details, pattern='^order_details_'))
    application.add_handler(CallbackQueryHandler(reorder_similar, pattern='^reorder_'))
    application.add_handler(CallbackQueryHandler(pending_payments, pattern='^pending_payments$'))
    application.add_handler(CallbackQueryHandler(leave_feedback, pattern='^feedback_'))
    application.add_handler(CallbackQueryHandler(handle_feedback_rating, pattern='^rate_'))
    application.add_handler(CallbackQueryHandler(check_status, pattern='^check_status$'))
    application.add_handler(CallbackQueryHandler(generate_new_payment_link, pattern='^new_payment_'))
    application.add_handler(CallbackQueryHandler(cancel_order, pattern='^cancel_order_'))
    application.add_handler(CallbackQueryHandler(confirm_cancel_order, pattern='^confirm_cancel_'))
    
    # Message handler for text messages
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Error handler
    application.add_error_handler(error_handler)
    
    # Set up admin commands
    application.post_init = set_admin_commands
    
    print("✅ All handlers set up successfully!")
    
    # ===== CHECK IF RUNNING ON RENDER =====
    if os.environ.get('RENDER'):
        print("🌐 Running on Render detected")
        
        # Get port from environment (Render provides this)
        port = int(os.environ.get('PORT', 10000))
        print(f"🔌 Render PORT environment variable: {port}")
        
        # Start health check server in a separate thread
        health_thread = threading.Thread(
            target=run_health_server, 
            args=(port,), 
            daemon=True
        )
        health_thread.start()
        print(f"🏥 Health check server started on port {port}")
        
        # Check if we should use webhook or polling
        # Since we deleted the webhook, we'll use polling
        print("🤖 Starting bot in POLLING mode...")
        
        # Final check to ensure no webhook is active
        try:
            check_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getWebhookInfo"
            response = requests.get(check_url, timeout=10)
            if response.status_code == 200:
                data = response.json()
                if data.get('result', {}).get('url'):
                    print(f"⚠️ Warning: Webhook still active at {data['result']['url']}")
                    print("🔄 Attempting to delete it again...")
                    delete_url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/deleteWebhook"
                    requests.get(delete_url, timeout=10)
                else:
                    print("✅ No active webhook found - ready for polling")
        except Exception as e:
            print(f"⚠️ Could not check webhook status: {e}")
        
        # Start polling
        print("🔄 Starting bot polling...")
        application.run_polling(
            drop_pending_updates=True,
            allowed_updates=Update.ALL_TYPES,
            poll_interval=1.0,
            timeout=30
        )
        
    else:
        # Local development
        print("💻 Running in local development mode")
        print("🔄 Starting bot polling...")
        
        # Start polling with more verbose settings for debugging
        application.run_polling(
            drop_pending_updates=True,
            allowed_updates=Update.ALL_TYPES,
            poll_interval=0.5,
            timeout=30
        )

# ===== SIGNAL HANDLERS FOR GRACEFUL SHUTDOWN =====
def signal_handler(signum, frame):
    """Handle shutdown signals."""
    print(f"\n⚠️ Received signal {signum}, shutting down gracefully...")
    print("👋 Goodbye!")
    sys.exit(0)

# Register signal handlers
signal.signal(signal.SIGINT, signal_handler)
signal.signal(signal.SIGTERM, signal_handler)

# ===== ENTRY POINT =====
if __name__ == '__main__':
    print("=" * 50)
    print("🦁 ZIONBITES FOOD DELIVERY BOT")
    print("=" * 50)
    
    # Run the main function
    try:
        main()
    except KeyboardInterrupt:
        print("\n👋 Bot stopped by user")
    except Exception as e:
        print(f"❌ Fatal error: {e}")
        traceback.print_exc()
        sys.exit(1)


