import sqlite3
import logging
from datetime import datetime
from contextlib import contextmanager

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class Database:
    def __init__(self, db_name="bot_database.db"):
        self.db_name = db_name
        self.init_db()

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_name)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception as e:
            conn.rollback()
            logger.error(f"Database error: {e}")
            raise
        finally:
            conn.close()

    def init_db(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()

            # Таблица пользователей
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    balance INTEGER DEFAULT 0,
                    last_opened TIMESTAMP,
                    last_free_opened TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Таблица карточек пользователей
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS user_cards (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    card_name TEXT,
                    rarity TEXT,
                    file_path TEXT,
                    obtained_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_sold BOOLEAN DEFAULT FALSE,
                    FOREIGN KEY (user_id) REFERENCES users (user_id)
                )
            ''')

            # Таблица редкостей карточек
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS rarities (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE,
                    price INTEGER DEFAULT 0,
                    weight INTEGER DEFAULT 10,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Таблица заблокированных пользователей
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS blocked_users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    blocked_by TEXT,
                    reason TEXT,
                    blocked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Таблица админов
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS admins (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Таблица для рассылок
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS mailing_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    admin_id INTEGER,
                    message_text TEXT,
                    recipients_count INTEGER,
                    sent_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')

            # Инициализация стандартных редкостей
            default_rarities = [
                ("Обычный", 10, 40),
                ("Редкий", 15, 30),
                ("Мифик", 30, 15),
                ("Легендарный", 50, 10),
                ("Секрет", 100, 5)
            ]

            for name, price, weight in default_rarities:
                cursor.execute('''
                    INSERT OR IGNORE INTO rarities (name, price, weight)
                    VALUES (?, ?, ?)
                ''', (name, price, weight))

    # === МЕТОДЫ ДЛЯ РАБОТЫ С РЕДКОСТЯМИ ===

    def get_all_rarities(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM rarities ORDER BY weight DESC')
            return cursor.fetchall()

    def add_rarity(self, name, price, weight=10):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            try:
                cursor.execute('''
                    INSERT INTO rarities (name, price, weight)
                    VALUES (?, ?, ?)
                ''', (name, price, weight))
                return True
            except sqlite3.IntegrityError:
                return False

    def delete_rarity(self, name):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM rarities WHERE name = ?', (name,))
            return cursor.rowcount > 0

    def update_rarity_price(self, name, price):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE rarities SET price = ? WHERE name = ?
            ''', (price, name))
            return cursor.rowcount > 0

    def update_rarity_weight(self, name, weight):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE rarities SET weight = ? WHERE name = ?
            ''', (weight, name))
            return cursor.rowcount > 0

    def get_rarity_price(self, rarity_name):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT price FROM rarities WHERE name = ?', (rarity_name,))
            result = cursor.fetchone()
            return result['price'] if result else 0

    def get_rarity_weight(self, rarity_name):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT weight FROM rarities WHERE name = ?', (rarity_name,))
            result = cursor.fetchone()
            return result['weight'] if result else 10

    # === МЕТОДЫ ДЛЯ РАБОТЫ С КАРТОЧКАМИ ===

    def add_card_to_user(self, user_id, card_name, rarity, file_path):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO user_cards (user_id, card_name, rarity, file_path)
                VALUES (?, ?, ?, ?)
            ''', (user_id, card_name, rarity, file_path))
            return cursor.lastrowid

    def get_user_cards(self, user_id, unsold_only=True):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if unsold_only:
                cursor.execute('''
                    SELECT * FROM user_cards 
                    WHERE user_id = ? AND is_sold = 0 
                    ORDER BY obtained_at DESC
                ''', (user_id,))
            else:
                cursor.execute('''
                    SELECT * FROM user_cards 
                    WHERE user_id = ? 
                    ORDER BY obtained_at DESC
                ''', (user_id,))
            return cursor.fetchall()

    def sell_card(self, card_id, user_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT rarity FROM user_cards 
                WHERE id = ? AND user_id = ? AND is_sold = 0
            ''', (card_id, user_id))
            card = cursor.fetchone()

            if card:
                cursor.execute('''
                    UPDATE user_cards 
                    SET is_sold = 1 
                    WHERE id = ? AND user_id = ?
                ''', (card_id, user_id))
                return card['rarity']
            return None

    def get_card_count(self, user_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT COUNT(*) as count 
                FROM user_cards 
                WHERE user_id = ? AND is_sold = 0
            ''', (user_id,))
            return cursor.fetchone()['count']

    # === МЕТОДЫ ДЛЯ РАБОТЫ С ПОЛЬЗОВАТЕЛЯМИ ===

    def add_user(self, user_id, username):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR IGNORE INTO users (user_id, username) 
                VALUES (?, ?)
            ''', (user_id, username))

    def get_user(self, user_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM users WHERE user_id = ?', (user_id,))
            return cursor.fetchone()

    def update_balance(self, user_id, amount):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE users 
                SET balance = balance + ? 
                WHERE user_id = ?
            ''', (amount, user_id))
            return cursor.rowcount > 0

    def set_balance(self, user_id, amount):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                UPDATE users 
                SET balance = ? 
                WHERE user_id = ?
            ''', (amount, user_id))
            return cursor.rowcount > 0

    def update_last_opened(self, user_id, is_free=True):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            now = datetime.now()
            if is_free:
                cursor.execute('''
                    UPDATE users 
                    SET last_free_opened = ? 
                    WHERE user_id = ?
                ''', (now, user_id))
            cursor.execute('''
                UPDATE users 
                SET last_opened = ? 
                WHERE user_id = ?
            ''', (now, user_id))

    def can_open_box(self, user_id, is_free=True):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            if is_free:
                cursor.execute('SELECT last_free_opened FROM users WHERE user_id = ?', (user_id,))
            else:
                cursor.execute('SELECT last_opened FROM users WHERE user_id = ?', (user_id,))
            user = cursor.fetchone()

            if not user or not user[0]:
                return True

            last_opened = datetime.fromisoformat(user[0])
            time_passed = (datetime.now() - last_opened).total_seconds()
            return time_passed >= 3600  # 1 час

    def get_top_players(self, limit=10):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT 
                    u.user_id,
                    u.username,
                    u.balance,
                    COUNT(uc.id) as card_count
                FROM users u
                LEFT JOIN user_cards uc ON u.user_id = uc.user_id AND uc.is_sold = 0
                GROUP BY u.user_id
                ORDER BY u.balance DESC, card_count DESC
                LIMIT ?
            ''', (limit,))
            return cursor.fetchall()

    def get_all_users(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT user_id FROM users')
            return cursor.fetchall()

    # === МЕТОДЫ ДЛЯ БЛОКИРОВОК ===

    def is_user_blocked(self, user_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT 1 FROM blocked_users WHERE user_id = ?', (user_id,))
            return cursor.fetchone() is not None

    def block_user(self, user_id, username, blocked_by, reason="Не указана"):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT OR REPLACE INTO blocked_users (user_id, username, blocked_by, reason)
                VALUES (?, ?, ?, ?)
            ''', (user_id, username, blocked_by, reason))

    def unblock_user(self, user_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM blocked_users WHERE user_id = ?', (user_id,))

    def get_blocked_users(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM blocked_users ORDER BY blocked_at DESC')
            return cursor.fetchall()

    # === МЕТОДЫ ДЛЯ АДМИНОВ ===

    def add_admin(self, user_id, username):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('INSERT OR IGNORE INTO admins (user_id, username) VALUES (?, ?)',
                           (user_id, username))

    def remove_admin(self, user_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM admins WHERE user_id = ?', (user_id,))

    def is_admin(self, user_id):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT 1 FROM admins WHERE user_id = ?', (user_id,))
            return cursor.fetchone() is not None

    def get_admins(self):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT * FROM admins')
            return cursor.fetchall()

    # === МЕТОДЫ ДЛЯ СТАТИСТИКИ ===

    def get_user_stats(self, user_id=None):
        with self.get_connection() as conn:
            cursor = conn.cursor()

            if user_id:
                cursor.execute('''
                    SELECT 
                        u.user_id,
                        u.username,
                        u.balance,
                        COUNT(uc.id) as total_cards,
                        SUM(CASE WHEN uc.is_sold = 1 THEN 1 ELSE 0 END) as sold_cards,
                        SUM(CASE WHEN uc.is_sold = 0 THEN 1 ELSE 0 END) as active_cards,
                        u.created_at
                    FROM users u
                    LEFT JOIN user_cards uc ON u.user_id = uc.user_id
                    WHERE u.user_id = ?
                    GROUP BY u.user_id
                ''', (user_id,))
                return cursor.fetchone()
            else:
                cursor.execute('SELECT COUNT(*) as total_users FROM users')
                total_users = cursor.fetchone()['total_users']

                cursor.execute('SELECT COUNT(*) as blocked_users FROM blocked_users')
                blocked_users = cursor.fetchone()['blocked_users']

                cursor.execute('SELECT SUM(balance) as total_balance FROM users')
                result = cursor.fetchone()
                total_balance = result['total_balance'] if result['total_balance'] else 0

                cursor.execute('SELECT COUNT(*) as total_cards FROM user_cards')
                total_cards = cursor.fetchone()['total_cards']

                cursor.execute('SELECT COUNT(*) as active_cards FROM user_cards WHERE is_sold = 0')
                active_cards = cursor.fetchone()['active_cards']

                cursor.execute('SELECT COUNT(*) as rarities_count FROM rarities')
                rarities_count = cursor.fetchone()['rarities_count']

                return {
                    'total_users': total_users,
                    'blocked_users': blocked_users,
                    'total_balance': total_balance,
                    'total_cards': total_cards,
                    'active_cards': active_cards,
                    'rarities_count': rarities_count
                }

    def search_users(self, search_term):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT user_id, username, balance, created_at 
                FROM users 
                WHERE username LIKE ? OR user_id LIKE ?
                LIMIT 20
            ''', (f'%{search_term}%', f'%{search_term}%'))
            return cursor.fetchall()

    # === МЕТОДЫ ДЛЯ РАССЫЛОК ===

    def add_mailing_history(self, admin_id, message_text, recipients_count):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                INSERT INTO mailing_history (admin_id, message_text, recipients_count)
                VALUES (?, ?, ?)
            ''', (admin_id, message_text, recipients_count))

    def get_mailing_history(self, limit=10):
        with self.get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT * FROM mailing_history 
                ORDER BY sent_at DESC 
                LIMIT ?
            ''', (limit,))
            return cursor.fetchall()