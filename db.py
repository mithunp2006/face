import os
import json
import mysql.connector
from datetime import datetime
import json
#load environment variables from .env file
from dotenv import load_dotenv
load_dotenv()

            
def get_connection():
    try:
        conn = mysql.connector.connect(
            host=os.getenv("DB_HOST", "localhost"),
            user=os.getenv("DB_USER", "root"),
            password=os.getenv("DB_PASSWORD", "root"),
            database=os.getenv("DB_NAME", "Time2order"),
            port=os.getenv("DB_PORT", 3306)
        )
        return conn
    except mysql.connector.Error as e:
        print(f"Database connection failed: {e}")
        return None



def get_shops_by_pincode(pincode):
    """Enhanced version of get_shops_by_pincode with better error handling"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT id, mobile_number, email, shop_name, shop_owner_name, 
                   map_link, category, shop_address, pincode, shop_status 
            FROM vendors 
            WHERE pincode = %s 
            ORDER BY shop_status DESC, shop_name
        """
        cursor.execute(query, (pincode,))
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching shops by pincode: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def get_user_pincode(user_id):
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT pincode FROM users WHERE user_id = %s"
        cursor.execute(query, (user_id,))
        result = cursor.fetchone()
        conn.commit()
        return result['pincode'] if result else None
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching user pincode: {e}")
        return None
    finally:
        cursor.close()
        conn.close()

def get_shops_by_name(shop_name, default_pincode=None):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        if default_pincode:
            query = "SELECT id,mobile_number,email,shop_name,shop_owner_name,map_link,category,shop_address,pincode,shop_status FROM vendors WHERE shop_name LIKE %s AND pincode = %s"
            cursor.execute(query, ('%' + shop_name + '%', default_pincode))
        else:
            query = "SELECT id,mobile_number,email,shop_name,shop_owner_name,map_link,category,shop_address,pincode,shop_status FROM vendors WHERE shop_name LIKE %s"
            cursor.execute(query, ('%' + shop_name + '%',))
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching shops by name: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def get_products_by_vendor(vendor_id):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT * FROM products WHERE vendor_id = %s"
        cursor.execute(query, (vendor_id,))
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching products by vendor: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def get_products_by_id(product_ids):
    if not product_ids:
        return []
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        placeholders = ','.join(['%s'] * len(product_ids))
        query = f"SELECT * FROM products WHERE id IN ({placeholders})"
        cursor.execute(query, tuple(product_ids))
        products = cursor.fetchall()
        conn.commit()
        return products
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching products by ID: {e}")
        return []
    finally:
        cursor.close()
        conn.close()
def insert_order(user_id, shop_id, picking_time, total_price, remark, grocery_list_image=None):
    conn = get_connection()
    if not conn:
        print("Database connection failed.")
        return None
    try:
        cursor = conn.cursor()
        query = """
            INSERT INTO orders (user_id, shop_id, picking_time, total_price, remarks, status, image_path)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(query, (user_id, shop_id, picking_time, total_price, remark, 'pending', grocery_list_image))
        conn.commit()
        order_id = cursor.lastrowid
        return order_id
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error inserting order: {e}")
        return None
    finally:
        cursor.close()
        conn.close()


def insert_order_item(order_id, shop_id, product_id, quantity, price):
    conn = get_connection()
    if not conn:
        print("Database connection failed.")
        return False
    try:
        cursor = conn.cursor()
        query = """
            INSERT INTO order_items (order_id, shop_id, product_id, quantity, price)
            VALUES (%s, %s, %s, %s, %s)
        """
        cursor.execute(query, (order_id, shop_id, product_id, quantity, price))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error inserting order item: {e}")
        return False
    finally:
        cursor.close()
        conn.close()
def insert_order_item_grocery(order_id, shop_id, product_name, quantity, price=0):
    conn = get_connection()
    if not conn:
        print("Database connection failed.")
        return False
    try:
        cursor = conn.cursor()
        query = """
            INSERT INTO order_item_grocery (order_id, shop_id, product_name, quantity, product_price)
            VALUES (%s, %s, %s, %s, %s)
        """
        cursor.execute(query, (order_id, shop_id, product_name, quantity, price))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error inserting grocery order item: {e}")
        return False
        
def get_order_details(order_id):
    """Get complete order details including order info and items"""
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        
        # First get the main order information
        order_query = """
            SELECT o.order_id, o.user_id, o.shop_id, o.picking_time, o.total_price, o.remarks, o.order_date,
                   v.shop_name, v.shop_address, v.pincode as shop_pincode
            FROM orders o
            JOIN vendors v ON o.shop_id = v.id
            WHERE o.order_id = %s
        """
        cursor.execute(order_query, (order_id,))
        order_info = cursor.fetchone()
        
        if not order_info:
            return None
        
        # Then get order items
        items_query = """
            SELECT oi.order_item_id, oi.product_id, oi.quantity, oi.price,
                   p.product_name, p.product_image
            FROM order_items oi
            JOIN products p ON oi.product_id = p.id
            WHERE oi.order_id = %s
        """
        cursor.execute(items_query, (order_id,))
        order_items = cursor.fetchall()
        
        # Combine order info with items
        order_info['items'] = order_items
        
        conn.commit()
        return order_info
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching order details: {e}")
        return None
    finally:
        cursor.close()
        conn.close()

def insert_user(username, hashed_password, phone_number, email, address, pincode, name, alt_phone_number):
    conn = get_connection()
    if not conn:
        return
    try:
        cursor = conn.cursor()
        query = """
            INSERT INTO users (username, password, phone_number, email, address, pincode, name, alt_phone_number)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        cursor.execute(query, (username, hashed_password, phone_number, email, address, pincode, name, alt_phone_number))
        conn.commit()
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error inserting user: {e}")
    finally:
        cursor.close()
        conn.close()

def check_username_exists(username):
    conn = get_connection()
    if not conn:
        return True
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT username FROM users WHERE username = %s"
        cursor.execute(query, (username,))
        user = cursor.fetchone()
        conn.commit()
        return user is not None
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error checking username: {e}")
        return True
    finally:
        cursor.close()
        conn.close()

def check_user_exists(email):
    conn = get_connection()
    if not conn:
        return True, "database"
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT email FROM users WHERE email = %s "
        cursor.execute(query, (email,))
        user = cursor.fetchone()
        if user:
            if user.get('email') == email:
                return True, "email"
        return False, None
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error checking user exists: {e}")
        return True, "database"
    finally:
        if 'cursor' in locals():
            cursor.close()
        if 'conn' in locals() and conn.is_connected():
            conn.close()
#get_user_by_email
def get_user_by_email(email):
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT user_id FROM users WHERE email = %s"
        cursor.execute(query, (email,))
        user = cursor.fetchone()
        conn.commit()
        return user
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching user by email: {e}")
        return None
    finally:
        cursor.close()
        conn.close()
def get_user_by_username(username):
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT * FROM users WHERE username = %s OR email = %s"
        cursor.execute(query, (username,username))
        user = cursor.fetchone()
        conn.commit()
        return user
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching user by username: {e}")
        return None
    finally:
        cursor.close()
        conn.close()

def get_user_by_id(user_id):
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT * FROM users WHERE user_id = %s"
        cursor.execute(query, (user_id,))
        user = cursor.fetchone()
        conn.commit()
        return user
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching user by ID: {e}")
        return None
    finally:
        cursor.close()
        conn.close()
#verify_password_reset_otp(user_id, otp)
def verify_password_reset_otp(user_id, otp):
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT * FROM password_reset_otp WHERE user_id = %s AND otp = %s"
        cursor.execute(query, (user_id, otp))
        result = cursor.fetchone()
        conn.commit()
        if result:
            return True
        else:
            return False
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error verifying password reset OTP: {e}")
        return False
    finally:
        cursor.close()
        conn.close()
#save_password_reset_otp
def save_password_reset_otp(user_id, otp):
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = "INSERT INTO password_reset_otp (user_id, otp, expires_at) VALUES (%s, %s, DATE_ADD(NOW(), INTERVAL 10 MINUTE))"
        cursor.execute(query, (user_id, otp))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error saving password reset OTP: {e}")
        return False
    finally:
        cursor.close()
        conn.close()
#update_password
def update_user_password(user_id, new_password):
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = "UPDATE users SET password = %s WHERE user_id = %s"
        cursor.execute(query, (new_password, user_id))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error updating password: {e}")
        return False
    finally:
        cursor.close()
        conn.close()
def get_shop_by_id(shop_id):
    """Get shop details by ID"""
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT id,
                   username,
                   mobile_number,
                   email,
                   shop_name,
                   shop_owner_name,
                   map_link,
                   category,
                   submitted_at,
                   shop_address,
                   pincode,
                   minimum_order_quantity,
                   default_open_time,
                   default_close_time,
                   allow_preorders,
                   allow_preorder,
                   preorder_notice,
                   max_preorder_days,
                   shop_status,
                   shop_status_update_time as updated_at
            FROM vendors
            WHERE id = %s
        """
        cursor.execute(query, (shop_id,))
        result = cursor.fetchone()
        conn.commit()
        return result
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching shop by ID: {e}")
        return None
    finally:
        cursor.close()
        conn.close()
        
#get_products_by_vendor_grocery
def get_products_by_vendor_grocery(vendor_id):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT DISTINCT product_name FROM order_item_grocery WHERE shop_id = %s"
        cursor.execute(query, (vendor_id,))
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching grocery products by vendor: {e}")
        return []
    finally:
        cursor.close()
        conn.close()
def get_user_orders(user_id, limit=None):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT o.order_id, 
                   o.status, 
                   o.total_price as total_amount, 
                   o.order_date,
                   o.picking_time,
                   o.remarks,
                   o.image_path,
                   v.shop_name, 
                   v.category as shop_category,
                   o.shop_id
            FROM orders o 
            JOIN vendors v ON o.shop_id = v.id 
            WHERE o.user_id = %s
            ORDER BY o.order_id DESC
        """
        
        # Add limit if specified
        if limit:
            query += f" LIMIT {int(limit)}"
            
        cursor.execute(query, (user_id,))
        orders = cursor.fetchall()
        conn.commit()
        return orders
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching user orders: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def get_vendor_orders(shop_id):
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT o.order_id, o.shop_id, o.picking_time, o.status, p.product_name, oi.quantity, oi.price
            FROM orders o
            JOIN order_items oi ON o.order_id = oi.order_id
            JOIN products p ON oi.product_id = p.id
            WHERE o.shop_id = %s AND o.status != 'cancelled'
        """
        cursor.execute(query, (shop_id,))
        orders = cursor.fetchall()
        conn.commit()
        return orders
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching vendor orders: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def get_minimum_order_quantity(shop_ids):
    conn = get_connection()
    if not conn:
        print("Error: Failed to get database connection")
        return {}
    try:
        cursor = conn.cursor(dictionary=True)
        if not shop_ids:
            print("Warning: Empty shop_ids provided")
            return {}
        id_list = [id.strip() for id in shop_ids.split(',') if id.strip()]
        if not id_list:
            print("Warning: No valid shop IDs after parsing")
            return {}
        placeholders = ','.join(['%s'] * len(id_list))
        query = f"SELECT id, minimum_order_quantity FROM vendors WHERE id IN ({placeholders})"
        cursor.execute(query, tuple(id_list))
        results = cursor.fetchall()
        result_dict = {str(row['id']): int(row['minimum_order_quantity']) for row in results}
        conn.commit()
        return result_dict
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error in get_minimum_order_quantity: {e}")
        return {}
    finally:
        cursor.close()
        conn.close()
        
def update_user(user_id, email, phone_number, address, pincode, alt_phone_number):
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = """
            UPDATE users 
            SET email = %s, phone_number = %s, address = %s, pincode = %s, alt_phone_number = %s
            WHERE user_id = %s
        """
        cursor.execute(query, (email, phone_number, address, pincode, alt_phone_number, user_id))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error updating user: {e}")
        return False
    finally:
        cursor.close()
        conn.close()
        
def increment_order_count(shop_id):
    conn = get_connection()
    if not conn:
        print("Error: Failed to get database connection")
        return False
    try:
        cursor = conn.cursor()
        query = "UPDATE subscriptions SET current_order_count = current_order_count + 1 WHERE vendor_id = %s"
        cursor.execute(query, (shop_id,))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error incrementing order count: {e}")
        return False
    finally:
        cursor.close()
        conn.close()
        
def get_shop_orders_limit(shop_id):
    conn = get_connection()
    if not conn:
        print("Error: Failed to get database connection")
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        query = "SELECT current_order_count, order_limit FROM subscriptions WHERE vendor_id = %s"
        cursor.execute(query, (shop_id,))
        result = cursor.fetchone()
        conn.commit()
        return result
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching shop orders limit: {e}")
        return None
    finally:
        cursor.close()
        conn.close()
        
#function to insert the error message into the database
def log_error_to_db(error_message, url_path=None, user_agent=None):
    try:
        conn = get_connection()
        with conn.cursor() as cursor:
            sql = """
                INSERT INTO error_logs (error_message, url_path, user_agent)
                VALUES (%s, %s, %s)
            """
            cursor.execute(sql, (error_message, url_path, user_agent))
            conn.commit()
    except Exception as e:
        print("Failed to log error:", e)
    finally:
        if 'conn' in locals() and conn is not None:
            conn.close()


def get_all_shops():
    """Get all active shops with complete information"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
        SELECT id, mobile_number, email, shop_name, shop_owner_name, 
               map_link, category, shop_address, pincode, shop_status,
               minimum_order_quantity, orders_limit
        FROM vendors 
        WHERE shop_status = 'active'
        ORDER BY shop_name ASC
        """
        cursor.execute(query)
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching all shops: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def search_products_by_name(product_name, shop_id=None):
    """Search products by name with optional shop filter"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        
        if shop_id:
            # Search within specific shop - Fixed status filter
            query = """
            SELECT p.*, v.shop_name, v.pincode
            FROM products p
            JOIN vendors v ON p.vendor_id = v.id
            WHERE p.product_name LIKE %s AND p.vendor_id = %s 
                  AND p.availability = 'Available' AND v.shop_status = 'Online'
            ORDER BY p.product_price ASC
            LIMIT 10
            """
            cursor.execute(query, (f'%{product_name}%', shop_id))
        else:
            # Search across all shops - Fixed status filter
            query = """
            SELECT p.*, v.shop_name, v.pincode
            FROM products p
            JOIN vendors v ON p.vendor_id = v.id
            WHERE p.product_name LIKE %s AND p.availability = 'Available' AND v.shop_status = 'Online'
            ORDER BY p.product_price ASC
            LIMIT 20
            """
            cursor.execute(query, (f'%{product_name}%',))
            
        results = cursor.fetchall()
        
        # If no results with availability=1, try with availability=0 but show warning
        if not results:
            print(f"No available products found for '{product_name}', checking unavailable products...")
            if shop_id:
                query_unavailable = """
                SELECT p.*, v.shop_name, v.pincode
                FROM products p
                JOIN vendors v ON p.vendor_id = v.id
                WHERE p.product_name LIKE %s AND p.vendor_id = %s 
                      AND v.shop_status = 'Online'
                ORDER BY p.product_price ASC
                LIMIT 10
                """
                cursor.execute(query_unavailable, (f'%{product_name}%', shop_id))
            else:
                query_unavailable = """
                SELECT p.*, v.shop_name, v.pincode
                FROM products p
                JOIN vendors v ON p.vendor_id = v.id
                WHERE p.product_name LIKE %s AND v.shop_status = 'Online'
                ORDER BY p.product_price ASC
                LIMIT 20
                """
                cursor.execute(query_unavailable, (f'%{product_name}%',))
            
            unavailable_results = cursor.fetchall()
            if unavailable_results:
                print(f"Found {len(unavailable_results)} unavailable products for '{product_name}'")
                # Add a flag to indicate these are unavailable
                for result in unavailable_results:
                    result['_unavailable_notice'] = True
                results = unavailable_results
        
        # If still no results and not shop_id, try broader search with keywords
        if not results and not shop_id:
            keywords = ['chicken', 'meat', 'milk', 'rice', 'bread', 'egg', 'oil', 'fish']
            for keyword in keywords:
                if keyword in product_name.lower():
                    # Try with available products first
                    cursor.execute("""
                        SELECT p.*, v.shop_name, v.pincode
                        FROM products p
                        JOIN vendors v ON p.vendor_id = v.id
                        WHERE p.product_name LIKE %s AND p.availability = 1 AND v.shop_status = 'Online'
                        ORDER BY p.product_price ASC
                        LIMIT 20
                    """, (f'%{keyword}%',))
                    results = cursor.fetchall()
                    if results:
                        break
                    
                    # If no available products, try unavailable ones
                    cursor.execute("""
                        SELECT p.*, v.shop_name, v.pincode
                        FROM products p
                        JOIN vendors v ON p.vendor_id = v.id
                        WHERE p.product_name LIKE %s AND v.shop_status = 'Online'
                        ORDER BY p.product_price ASC
                        LIMIT 20
                    """, (f'%{keyword}%',))
                    results = cursor.fetchall()
                    if results:
                        for result in results:
                            result['_unavailable_notice'] = True
                        break
        
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error searching products: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def get_best_shops_by_orders():
    """Get top shops by order count - using shop ID as fallback ordering"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
        SELECT id, shop_name, shop_address, pincode, category, shop_status
        FROM vendors 
        WHERE shop_status = 'active'
        ORDER BY id ASC
        LIMIT 10
        """
        cursor.execute(query)
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching best shops: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

# Threaded Chat Functions for Complaints

def add_complaint_message(complaint_id, sender_type, sender_id, message):
    """Add a message to a complaint thread"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = """
        INSERT INTO complaint_messages (complaint_id, sender_type, sender_id, message)
        VALUES (%s, %s, %s, %s)
        """
        cursor.execute(query, (complaint_id, sender_type, sender_id, message))
        
        # Update last_activity in complaints table
        update_query = "UPDATE complaints SET last_activity = CURRENT_TIMESTAMP WHERE id = %s"
        cursor.execute(update_query, (complaint_id,))
        
        conn.commit()
        return cursor.lastrowid
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error adding complaint message: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def get_complaint_messages(complaint_id):
    """Get all messages for a complaint thread"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
        SELECT cm.*, u.username as sender_name
        FROM complaint_messages cm
        LEFT JOIN users u ON cm.sender_id = u.user_id AND cm.sender_type = 'user'
        WHERE cm.complaint_id = %s
        ORDER BY cm.created_at ASC
        """
        cursor.execute(query, (complaint_id,))
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching complaint messages: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def update_complaint_status(complaint_id, status):
    """Update complaint status"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = """
        UPDATE complaints 
        SET status = %s, last_activity = CURRENT_TIMESTAMP
        WHERE id = %s
        """
        cursor.execute(query, (status, complaint_id))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error updating complaint status: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def get_complaint_with_messages(complaint_id):
    """Get complaint details with all messages"""
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        
        # Get complaint details
        complaint_query = """
        SELECT c.*, u.username
        FROM complaints c
        LEFT JOIN users u ON c.user_id = u.user_id
        WHERE c.id = %s
        """
        cursor.execute(complaint_query, (complaint_id,))
        complaint = cursor.fetchone()
        
        if complaint:
            # Get messages
            messages = get_complaint_messages(complaint_id)
            complaint['messages'] = messages
        
        conn.commit()
        return complaint
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching complaint with messages: {e}")
        return None
    finally:
        cursor.close()
        conn.close()

# Enhanced shop search by pincode
def get_shops_by_pincode_enhanced(pincode):
    """Enhanced shop search by pincode with more details"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
        SELECT id, mobile_number, email, shop_name, shop_owner_name, 
               map_link, category, shop_address, pincode, shop_status,
        FROM vendors 
        WHERE pincode = %s
        ORDER BY (shop_status = 'Online') DESC, shop_name ASC
        """
        cursor.execute(query, (pincode,))
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching shops by pincode: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

# Enhanced order placement support
def get_product_details_for_order(product_name, shop_id=None):
    """Get detailed product information for order placement"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        
        if shop_id:
            query = """
            SELECT p.*, v.shop_name, v.pincode, v.shop_status
            FROM products p
            JOIN vendors v ON p.vendor_id = v.id
            WHERE p.product_name LIKE %s AND p.vendor_id = %s 
                  AND p.availability = 1 AND v.shop_status = 'active'
            ORDER BY p.product_price ASC
            """
            cursor.execute(query, (f'%{product_name}%', shop_id))
        else:
            query = """
            SELECT p.*, v.shop_name, v.pincode, v.shop_status
            FROM products p
            JOIN vendors v ON p.vendor_id = v.id
            WHERE p.product_name LIKE %s AND p.availability = 1 AND v.shop_status = 'active'
            ORDER BY p.product_price ASC
            LIMIT 10
            """
            cursor.execute(query, (f'%{product_name}%',))
        
        results = cursor.fetchall()
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching product details for order: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def create_ai_assisted_order(user_id, products_data, shop_id=None):
    """Create an order with AI assistance - supports multiple products"""
    conn = get_connection()
    if not conn:
        return {"success": False, "message": "Database connection failed"}
    
    try:
        cursor = conn.cursor()
        
        # If shop_id not provided, use the shop from first product
        if not shop_id and products_data:
            first_product = products_data[0]
            shop_id = first_product.get('vendor_id')
        
        # Create order
        order_query = """
        INSERT INTO orders (user_id, vendor_id, order_status, total_amount, pickup_time)
        VALUES (%s, %s, 'pending', %s, %s)
        """
        
        total_amount = sum(float(item.get('price', 0)) * int(item.get('quantity', 1)) for item in products_data)
        pickup_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        
        cursor.execute(order_query, (user_id, shop_id, total_amount, pickup_time))
        order_id = cursor.lastrowid
        
        # Add order items
        for product in products_data:
            item_query = """
            INSERT INTO order_items (order_id, product_id, quantity, price)
            VALUES (%s, %s, %s, %s)
            """
            cursor.execute(item_query, (
                order_id, 
                product.get('product_id'),
                product.get('quantity', 1),
                product.get('price', 0)
            ))
        
        conn.commit()
        return {
            "success": True,
            "order_id": order_id,
            "message": f"Order #{order_id} created successfully with {len(products_data)} item(s)",
            "total_amount": total_amount
        }
        
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error creating AI assisted order: {e}")
        return {"success": False, "message": f"Failed to create order: {str(e)}"}
    finally:
        cursor.close()
        conn.close()

def create_order(order_data):
    """Create a new order in the database"""
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor()
        query = """
            INSERT INTO orders (user_id, vendor_id, total_amount, order_status, 
                              payment_method, pickup_address, order_type, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
        """
        values = (
            order_data['user_id'],
            order_data['vendor_id'],
            order_data['total_amount'],
            order_data.get('order_status', 'pending'),
            order_data.get('payment_method', 'cash_on_pickup'),
            order_data.get('pickup_address', ''),
            order_data.get('order_type', 'ai_chat_order'),
            datetime.now()
        )
        cursor.execute(query, values)
        order_id = cursor.lastrowid
        conn.commit()
        return order_id
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error creating order: {e}")
        return None
    finally:
        cursor.close()
        conn.close()

def create_order_item(item_data):
    """Create a new order item in the database"""
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor()
        query = """
            INSERT INTO order_items (order_id, product_id, quantity, unit_price, total_price)
            VALUES (%s, %s, %s, %s, %s)
        """
        values = (
            item_data['order_id'],
            item_data['product_id'],
            item_data['quantity'],
            item_data['unit_price'],
            item_data['total_price']
        )
        cursor.execute(query, values)
        item_id = cursor.lastrowid
        conn.commit()
        return item_id
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error creating order item: {e}")
        return None
    finally:
        cursor.close()
        conn.close()

def search_products_for_order(product_name, shop_id=None, pincode=None):
    """Enhanced product search for ordering with shop filtering"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        
        if shop_id:
            # Search products only in specific shop
            query = """
                SELECT p.*, v.shop_name, v.pincode, v.shop_status
                FROM products p
                JOIN vendors v ON p.vendor_id = v.id
                WHERE p.vendor_id = %s 
                AND (p.product_name LIKE %s OR p.category LIKE %s)
                AND p.availability > 0
                ORDER BY p.product_name
            """
            search_term = f"%{product_name}%"
            cursor.execute(query, (shop_id, search_term, search_term))
        else:
            # Search across all shops
            query = """
                SELECT p.*, v.shop_name, v.pincode, v.shop_status
                FROM products p
                JOIN vendors v ON p.vendor_id = v.id
                WHERE (p.product_name LIKE %s OR p.category LIKE %s)
                AND p.availability > 0
                AND v.shop_status = 'Online'
            """
            search_term = f"%{product_name}%"
            params = [search_term, search_term]
            
            if pincode:
                query += " AND v.pincode = %s"
                params.append(pincode)
            
            query += " ORDER BY v.pincode, p.product_name"
            cursor.execute(query, params)
        
        results = cursor.fetchall()
        
        # Add availability status
        for result in results:
            if result.get('availability', 0) > 0:
                result['available_quantity'] = result.get('availability', 0)
                result['availability'] = True
            else:
                result['availability'] = False
        
        conn.commit()
        return results
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error searching products for order: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

# Chat History Database Functions
def create_chat_session(session_id, user_id=None, title='New Chat'):
    """Create a new chat session"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = """
            INSERT INTO chat_sessions (session_id, user_id, title) 
            VALUES (%s, %s, %s)
        """
        cursor.execute(query, (session_id, user_id, title))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error creating chat session: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def save_chat_message(session_id, message_type, message_content, message_metadata=None):
    """Save a message to a chat session"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = """
            INSERT INTO chat_messages (session_id, message_type, message_content, message_metadata) 
            VALUES (%s, %s, %s, %s)
        """
        metadata_json = json.dumps(message_metadata) if message_metadata else None
        cursor.execute(query, (session_id, message_type, message_content, metadata_json))
        
        # Update session timestamp
        update_query = "UPDATE chat_sessions SET updated_at = CURRENT_TIMESTAMP WHERE session_id = %s"
        cursor.execute(update_query, (session_id,))
        
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error saving chat message: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def get_user_chat_sessions(user_id, limit=20):
    """Get all chat sessions for a user"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT 
                cs.session_id, 
                cs.title, 
                cs.created_at,
                cs.updated_at,
                (SELECT message_content 
                 FROM chat_messages cm 
                 WHERE cm.session_id = cs.session_id 
                   AND cm.message_type = 'bot' 
                 ORDER BY cm.created_at DESC 
                 LIMIT 1) as last_bot_message
            FROM chat_sessions cs 
            WHERE (cs.user_id = %s OR cs.user_id IS NULL) AND cs.is_active = TRUE 
            ORDER BY cs.updated_at DESC 
            LIMIT %s
        """
        cursor.execute(query, (user_id, limit))
        results = cursor.fetchall()
        return results
    except mysql.connector.Error as e:
        print(f"Error fetching user chat sessions: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def get_chat_messages(session_id):
    """Get all messages for a specific chat session"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT message_type, message_content, message_metadata, created_at 
            FROM chat_messages 
            WHERE session_id = %s 
            ORDER BY created_at ASC
        """
        cursor.execute(query, (session_id,))
        results = cursor.fetchall()
        
        # Parse JSON metadata
        for result in results:
            if result['message_metadata']:
                try:
                    result['message_metadata'] = json.loads(result['message_metadata'])
                except:
                    result['message_metadata'] = None
        
        return results
    except mysql.connector.Error as e:
        print(f"Error fetching chat messages: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def update_chat_session_title(session_id, title):
    """Update chat session title based on first user message"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        # Truncate title if too long
        if len(title) > 50:
            title = title[:47] + '...'
        
        query = """
            UPDATE chat_sessions 
            SET title = %s, updated_at = CURRENT_TIMESTAMP 
            WHERE session_id = %s
        """
        cursor.execute(query, (title, session_id))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error updating chat session title: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def delete_chat_session(session_id, user_id=None):
    """Delete a chat session (soft delete by setting is_active = FALSE)"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        if user_id:
            query = "UPDATE chat_sessions SET is_active = FALSE WHERE session_id = %s AND user_id = %s"
            cursor.execute(query, (session_id, user_id))
        else:
            query = "UPDATE chat_sessions SET is_active = FALSE WHERE session_id = %s"
            cursor.execute(query, (session_id,))
        
        conn.commit()
        return cursor.rowcount > 0
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error deleting chat session: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def get_order_by_id(order_id, user_id):
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
            SELECT o.order_id, 
                   o.status, 
                   o.total_price as total_amount, 
                   o.order_date,
                   o.picking_time,
                   v.shop_name, 
                   o.shop_id
            FROM orders o 
            JOIN vendors v ON o.shop_id = v.id 
            WHERE o.order_id = %s AND o.user_id = %s
        """
        cursor.execute(query, (order_id, user_id))
        order = cursor.fetchone()
        conn.commit()
        return order
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error fetching order by ID: {e}")
        return None
    finally:
        cursor.close()
        conn.close()
def create_complaint_ticket(order_id, user_id, complaint_details, status='Open', priority='medium'):
    """Create a new complaint ticket"""
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor()
        query = """
        INSERT INTO complaints (order_id, user_id, details, status, priority, submitted_at) 
        VALUES (%s, %s, %s, %s, %s, CURRENT_TIMESTAMP)
        """
        cursor.execute(query, (order_id, user_id, complaint_details, status, priority))
        complaint_id = cursor.lastrowid
        conn.commit()
        return complaint_id
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error creating complaint ticket: {e}")
        return None
    finally:
        cursor.close()
        conn.close()

def get_user_complaints(user_id):
    """Get all complaints for a specific user"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        query = """
        SELECT complaint_id, order_id, details, status, priority, submitted_at, last_activity
        FROM complaints 
        WHERE user_id = %s 
        ORDER BY submitted_at DESC
        """
        cursor.execute(query, (user_id,))
        complaints = cursor.fetchall()
        return complaints
    except mysql.connector.Error as e:
        print(f"Error getting user complaints: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def get_complaint_details(complaint_id, user_id=None):
    """Get detailed information about a specific complaint"""
    conn = get_connection()
    if not conn:
        return None
    try:
        cursor = conn.cursor(dictionary=True)
        if user_id:
            # For user requests, verify ownership
            query = """
            SELECT complaint_id, order_id, user_id, details, status, priority, submitted_at, last_activity
            FROM complaints 
            WHERE complaint_id = %s AND user_id = %s
            """
            cursor.execute(query, (complaint_id, user_id))
        else:
            # For system requests, get any complaint
            query = """
            SELECT complaint_id, order_id, user_id, details, status, priority, submitted_at, last_activity
            FROM complaints 
            WHERE complaint_id = %s
            """
            cursor.execute(query, (complaint_id,))
        
        complaint = cursor.fetchone()
        return complaint
    except mysql.connector.Error as e:
        print(f"Error getting complaint details: {e}")
        return None
    finally:
        cursor.close()
        conn.close()

def update_complaint_status(complaint_id, status=None, update_details=None):
    """Update complaint status and add update details"""
    from datetime import datetime
    
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        
        # Build update query based on what needs to be updated
        update_parts = []
        params = []
        
        if status:
            update_parts.append("status = %s")
            params.append(status)
        
        if update_details:
            # Append update details to existing details
            update_parts.append("details = CONCAT(details, %s)")
            params.append(f"\n\n--- UPDATE ({datetime.now().strftime('%Y-%m-%d %H:%M:%S')}) ---\n{update_details}")
        
        # Always update last_activity
        update_parts.append("last_activity = CURRENT_TIMESTAMP")
        
        if update_parts:
            query = f"""
            UPDATE complaints 
            SET {', '.join(update_parts)}
            WHERE complaint_id = %s
            """
            params.append(complaint_id)
            
            cursor.execute(query, params)
            conn.commit()
            return cursor.rowcount > 0
        
        return False
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error updating complaint status: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def get_all_complaints(status=None, priority=None, limit=50):
    """Get all complaints with optional filtering (for system use)"""
    conn = get_connection()
    if not conn:
        return []
    try:
        cursor = conn.cursor(dictionary=True)
        
        query = """
        SELECT c.complaint_id, c.order_id, c.user_id, c.details, c.status, c.priority, 
               c.submitted_at, c.last_activity, u.name as user_name, u.email as user_email
        FROM complaints c
        LEFT JOIN users u ON c.user_id = u.user_id
        WHERE 1=1
        """
        params = []
        
        if status:
            query += " AND c.status = %s"
            params.append(status)
        
        if priority:
            query += " AND c.priority = %s"
            params.append(priority)
        
        query += " ORDER BY c.submitted_at DESC LIMIT %s"
        params.append(limit)
        
        cursor.execute(query, params)
        complaints = cursor.fetchall()
        return complaints
    except mysql.connector.Error as e:
        print(f"Error getting all complaints: {e}")
        return []
    finally:
        cursor.close()
        conn.close()
def update_complaint_priority(complaint_id, priority):
    """Update complaint priority"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = """
        UPDATE complaints 
        SET priority = %s, last_activity = CURRENT_TIMESTAMP
        WHERE id = %s
        """
        cursor.execute(query, (priority, complaint_id))
        conn.commit()
        return True
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error updating complaint priority: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

# =================== USER RELIABILITY SYSTEM ===================

def get_user_not_pickup_count(user_id):
    """Get count of user's orders with 'not_pickup' status - simple function like get_minimum_order_quantity"""
    conn = get_connection()
    if not conn:
        return 0
    try:
        cursor = conn.cursor()
        query = "SELECT COUNT(*) FROM orders WHERE user_id = %s AND status = 'not_pickup'"
        cursor.execute(query, (user_id,))
        count = cursor.fetchone()[0]
        conn.commit()
        return count
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error getting user not_pickup count: {e}")
        return 0
    finally:
        cursor.close()
        conn.close()

def calculate_user_reliability_score(user_id):
    """Calculate user reliability score using simple not_pickup count"""
    not_picked_up = get_user_not_pickup_count(user_id)
    
    # Get total orders and calculate picked up orders
    conn = get_connection()
    total_orders = 0
    picked_up = 0
    
    if conn:
        try:
            cursor = conn.cursor()
            # Get total orders for this user
            cursor.execute("SELECT COUNT(*) FROM orders WHERE user_id = %s", (user_id,))
            total_orders = cursor.fetchone()[0]
            
            # Calculate picked up orders (total - not_picked_up)
            picked_up = max(0, total_orders - not_picked_up)
            
        except Exception as e:
            print(f"Error calculating total orders: {e}")
        finally:
            cursor.close()
            conn.close()
    
    # Calculate reliability percentage
    reliability_percentage = 0
    if total_orders > 0:
        reliability_percentage = round((picked_up / total_orders) * 100, 1)
    
    # Determine score and rating based on not_pickup count
    if not_picked_up == 0:
        score = 'excellent'
        rating = 'green'
        warning_level = 'none'
        message = 'Excellent customer - No missed pickups'
    elif not_picked_up == 1:
        score = 'good'
        rating = 'yellow'
        warning_level = 'low'
        message = 'Good customer - 1 order marked as not_pickup. Please ensure to collect your order on time.'
    elif not_picked_up == 2:
        score = 'warning'
        rating = 'yellow'
        warning_level = 'medium'
        message = 'Warning: 2 orders marked as not_pickup. One more missed pickup may restrict future orders.'
    elif not_picked_up >= 3:
        score = 'blocked'
        rating = 'red'
        warning_level = 'high'
        message = 'Account restricted: 3+ orders marked as not_pickup. Please contact support to place new orders.'
    else:
        score = 'good'
        rating = 'green'
        warning_level = 'none'
        message = 'Good customer'
    
    return {
        'score': score,
        'rating': rating,
        'not_picked_up': not_picked_up,
        'picked_up': picked_up,
        'total_orders': total_orders,
        'reliability_percentage': reliability_percentage,
        'warning_level': warning_level,
        'message': message
    }

def check_user_order_eligibility(user_id):
    """Check if user is eligible to place new orders - simple version"""
    not_picked_up = get_user_not_pickup_count(user_id)
    
    if not_picked_up >= 2:
        return {
            'eligible': False,
            'warning_level': 'blocked',
            'message': 'You are not eligible to place new orders due to 2 or more orders with status "not_pickup". Please contact the shops to resolve this issue.',
            'not_picked_up_count': not_picked_up
        }
    elif not_picked_up == 1:
        return {
            'eligible': True,
            'warning_level': 'warning',
            'message': 'Warning: You have 1 order with status "not_pickup". If this order is not picked up, your future orders may be restricted.',
            'not_picked_up_count': not_picked_up
        }
    else:
        return {
            'eligible': True,
            'warning_level': 'none',
            'message': '',
            'not_picked_up_count': not_picked_up
        }

def update_order_pickup_status(order_id, status, shop_id=None):
    """Update order pickup status (completed, not_pickup, cancelled, etc.)"""
    conn = get_connection()
    if not conn:
        return False
    try:
        cursor = conn.cursor()
        query = "UPDATE orders SET status = %s WHERE order_id = %s"
        params = [status, order_id]
        
        if shop_id:
            query += " AND shop_id = %s"
            params.append(shop_id)
            
        cursor.execute(query, params)
        conn.commit()
        return cursor.rowcount > 0
    except mysql.connector.Error as e:
        conn.rollback()
        print(f"Error updating order pickup status: {e}")
        return False
    finally:
        cursor.close()
        conn.close()
