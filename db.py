
import mysql.connector
from mysql.connector import Error
import bcrypt


DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "",
    "database": "db_kasir"
}


def get_connection():
    """Create new database connection"""
    try:
        return mysql.connector.connect(**DB_CONFIG)
    except Error as e:
        print(f"[DB ERROR] Connection failed: {e}")
        return None


def connect_db():
    return get_connection()



def fetch_all(query, params=None, dict_mode=True):
    """Execute SELECT query (multiple rows)"""
    conn = get_connection()
    if not conn:
        return []

    try:
        cursor = conn.cursor(dictionary=dict_mode)
        cursor.execute(query, params or ())
        return cursor.fetchall()

    except Error as e:
        print(f"[DB ERROR] fetch_all: {e}")
        return []

    finally:
        conn.close()


def fetch_one(query, params=None, dict_mode=True):
    """Execute SELECT query (single row)"""
    conn = get_connection()
    if not conn:
        return None

    try:
        cursor = conn.cursor(dictionary=dict_mode)
        cursor.execute(query, params or ())
        return cursor.fetchone()

    except Error as e:
        print(f"[DB ERROR] fetch_one: {e}")
        return None

    finally:
        conn.close()


def execute(query, params=None):
    """Execute INSERT / UPDATE / DELETE"""
    conn = get_connection()
    if not conn:
        return False

    try:
        cursor = conn.cursor()
        cursor.execute(query, params or ())
        conn.commit()
        return True

    except Error as e:
        print(f"[DB ERROR] execute: {e}")
        return False

    finally:
        conn.close()


def execute_return_id(query, params=None):
    """Execute INSERT and return last inserted ID"""
    conn = get_connection()
    if not conn:
        return None

    try:
        cursor = conn.cursor()
        cursor.execute(query, params or ())
        conn.commit()
        return cursor.lastrowid

    except Error as e:
        print(f"[DB ERROR] execute_return_id: {e}")
        return None

    finally:
        conn.close()



def hash_password(password):
    """Hash password using bcrypt"""
    try:
        salt = bcrypt.gensalt(rounds=10)
        hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
        return hashed.decode('utf-8')
    except Exception as e:
        print(f"[DB ERROR] Failed to hash password: {e}")
        return password


def verify_password(input_password, hashed_password):
    """Verify password with bcrypt, with fallback for invalid hashes"""
    try:
        if isinstance(hashed_password, str):
            hashed_password_bytes = hashed_password.encode('utf-8')
        else:
            hashed_password_bytes = hashed_password
        
        if not isinstance(hashed_password, (str, bytes)):
            print(f"[DB ERROR] Invalid password hash type: {type(hashed_password)}")
            return False
            
        hash_str = hashed_password if isinstance(hashed_password, str) else hashed_password.decode('utf-8', errors='ignore')
        if not (hash_str.startswith('$2a$') or hash_str.startswith('$2b$') or hash_str.startswith('$2y$')):
            print(f"[DB ERROR] Password hash is not bcrypt format. Hash starts with: {hash_str[:10]}")
            return input_password == hashed_password
        
        return bcrypt.checkpw(
            input_password.encode('utf-8'),
            hashed_password_bytes
        )
    except ValueError as e:
        print(f"[DB ERROR] bcrypt verification failed: {e}")
        print("[DB WARNING] Using fallback comparison (test mode)")
        return input_password == hashed_password
    except Exception as e:
        print(f"[DB ERROR] Unexpected error in verify_password: {e}")
        return False



def get_user_by_username(username):
    query = "SELECT * FROM user WHERE username = %s"
    return fetch_one(query, (username,), dict_mode=True)


def validate_login(username, password):
    user = get_user_by_username(username)

    if not user:
        print(f"[DB] User '{username}' not found")
        return None

    print(f"[DB] User '{username}' found, verifying password...")
    if verify_password(password, user["password"]):
        print(f"[DB] Password verified for '{username}'")
        return user
    
    print(f"[DB] Password verification failed for '{username}'")
    return None


def create_user(username, password, nama, role, email):
    hashed = hash_password(password)

    query = """
    INSERT INTO user (username, password, nama_lengkap, role, email)
    VALUES (%s, %s, %s, %s, %s)
    """

    return execute(query, (username, hashed, nama, role, email))



def get_dashboard_stats():
    query = """
    SELECT
        (SELECT COUNT(*) FROM barang) AS produk,
        (SELECT COUNT(*) FROM user) AS user,
        (SELECT COUNT(*) FROM transaksi_penjualan) AS transaksi,
        (SELECT IFNULL(SUM(total_harga),0) FROM transaksi_penjualan) AS pendapatan
    """
    return fetch_one(query, dict_mode=True)


def get_weekly_sales():
    query = """
    SELECT DATE(tanggal_transaksi) as tanggal,
           IFNULL(SUM(total_harga),0) as total
    FROM transaksi_penjualan
    WHERE tanggal_transaksi >= DATE_SUB(CURDATE(), INTERVAL 7 DAY)
    GROUP BY DATE(tanggal_transaksi)
    ORDER BY tanggal ASC
    """
    return fetch_all(query)


def get_monthly_sales():
    query = """
    SELECT DATE_FORMAT(tanggal_transaksi, '%Y-%m') as bulan,
           IFNULL(SUM(total_harga),0) as total
    FROM transaksi_penjualan
    WHERE tanggal_transaksi >= DATE_SUB(CURDATE(), INTERVAL 6 MONTH)
    GROUP BY bulan
    ORDER BY bulan ASC
    """
    return fetch_all(query)



def get_all_products():
    return fetch_all("SELECT * FROM barang ORDER BY id_barang DESC", dict_mode=False)


def search_products(keyword):
    query = "SELECT * FROM barang WHERE nama_barang LIKE %s"
    return fetch_all(query, (f"%{keyword}%",), dict_mode=False)



def get_all_users():
    return fetch_all("SELECT id_user, username, nama_lengkap, role, email FROM user", dict_mode=False)