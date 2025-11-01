import os
import smtplib
import random
import string
import traceback
import json
from email.message import EmailMessage
from email.mime.text import MIMEText
from flask import Flask, flash, redirect, render_template, request, session, url_for, jsonify, send_from_directory
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename
from flask_mail import Mail, Message
from datetime import datetime
import db
from db import log_error_to_db
from customer_support_agent import CustomerSupportAgent
#load environment variables from .env file
from dotenv import load_dotenv
from waitress import serve
load_dotenv()

app = Flask(__name__)
app.secret_key = 'your-secret-key'  # Replace with a secure random key in production

# Configure session to be permanent and last longer
app.config['PERMANENT_SESSION_LIFETIME'] = 86400  # 24 hours in seconds
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['SESSION_COOKIE_SECURE'] = False  # Set to True in production with HTTPS
app.config['SESSION_COOKIE_SAMESITE'] = 'Lax'

# File upload configuration
app.config['UPLOAD_FOLDER'] = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'static', 'uploads', 'grocery_lists')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp'}

def allowed_file(filename):
    return '.' in filename and \
           filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# Validate email configuration on startup
email_sender = os.getenv('EMAIL_SENDER')
email_password = os.getenv('EMAIL_PASSWORD')

# Flask-Mail configuration
app.config['MAIL_SERVER'] = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
app.config['MAIL_PORT'] = int(os.getenv('SMTP_PORT', 587))
app.config['MAIL_USE_TLS'] = True
app.config['MAIL_USERNAME'] = os.getenv('EMAIL_SENDER', '')
app.config['MAIL_PASSWORD'] = os.getenv('EMAIL_PASSWORD', '')
app.config['MAIL_DEFAULT_SENDER'] = os.getenv('EMAIL_SENDER', '')
mail = Mail(app)

# Initialize customer support agent with mail
support_agent = CustomerSupportAgent(db, mail)
 
# Add favicon route
@app.route('/favicon.ico')
def favicon():
    return send_from_directory(os.path.join(app.root_path, 'static'), 'favicon.ico', mimetype='image/vnd.microsoft.icon')

# Route to serve uploaded grocery list images
@app.route('/uploads/grocery_lists/<filename>')
def uploaded_grocery_image(filename):
    """Serve uploaded grocery list images"""
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    # Security: Only allow access to image files
    if not any(filename.lower().endswith(ext) for ext in ['.png', '.jpg', '.jpeg', '.gif', '.webp']):
        return "Invalid file type", 400
    
    try:
        return send_from_directory(app.config['UPLOAD_FOLDER'], filename)
    except FileNotFoundError:
        return "Image not found", 404

@app.errorhandler(Exception)
def handle_error(error):
    # Clean error message (don’t show to user)
    error_message = str(error)
    url_path = request.path
    user_agent = request.headers.get('User-Agent')

    # Save error silently
    log_error_to_db(error_message, url_path, user_agent)

    # Render user-friendly error page
    return render_template('error.html'), 500

@app.route('/')
def home():
    show_modal = request.args.get('show_modal', None)
    default_pincode = '638008'
    is_logged_in = 'user_id' in session
    username = None
    if is_logged_in:
        user = db.get_user_by_id(session['user_id'])
        username = user['username'] if user else None
        default_pincode = user.get('pincode', default_pincode)
    # Show shops based on user's pincode or default pincode
    shops = db.get_shops_by_pincode(default_pincode)
    return render_template('index.html', shops=shops, pincode=default_pincode, is_logged_in=is_logged_in, username=username,show_modal=show_modal)

 # function to open privacy_policy
@app.route('/privacy_policy')
def privacy_policy():
    return render_template('privacy_policy.html')
   
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        user = db.get_user_by_username(username)
        if user and check_password_hash(user['password'], password):
            session['user_id'] = user['user_id']
            session.permanent = True  # Make session permanent
            flash("Login successful!", 'success')
            return redirect(url_for('home'))
        else:
            flash('Invalid username or password', 'error')
            return redirect(url_for('home', show_modal='login'))
    return redirect(url_for('home', show_modal='login'))
@app.route('/reset_password', methods=['GET', 'POST'])
def reset_password():
    if request.method == 'POST':
        email = request.form['email']
        user = db.get_user_by_email(email)
        if user:
            otp = str(random.randint(100000, 999999))
            db.save_password_reset_otp(user['user_id'], otp)
        
            send_reset_otp_email(email, otp)
            session['reset_user_id'] = user['user_id']
            flash("A 6-digit code has been sent to your email.", 'success')
            return redirect(url_for('reset_password_verify'))
        else:
            flash("Email not found.", 'error')
            return redirect(url_for('reset_password'))
    return render_template('reset_password.html')

@app.route('/reset_password_verify', methods=['GET', 'POST'])
def reset_password_verify():
    if 'reset_user_id' not in session:
        flash("Session expired. Please try again.", 'error')
        return redirect(url_for('reset_password'))
    if request.method == 'POST':
        otp = request.form['otp']
        user_id = session['reset_user_id']
        if db.verify_password_reset_otp(user_id, otp):
            session['otp_verified'] = True
            return redirect(url_for('reset_password_change'))
        else:
            flash("Invalid code. Please try again.", 'error')
            return redirect(url_for('reset_password_verify'))
    return render_template('index.html',show_modal='verify_otp')

@app.route('/reset_password_change', methods=['GET', 'POST'])
def reset_password_change():
    if 'reset_user_id' not in session or not session.get('otp_verified'):
        flash("Session expired. Please try again.", 'error')
        return redirect(url_for('reset_password'))
    if request.method == 'POST':
        password = request.form['password']
        confirm_password = request.form['confirm_password']
        if password != confirm_password:
            flash("Passwords do not match.", 'error')
            return redirect(url_for('reset_password_change'))
        hashed_password = generate_password_hash(password)
        user_id = session['reset_user_id']
        db.update_user_password(user_id, hashed_password)
        session.pop('reset_user_id', None)
        session.pop('otp_verified', None)
        flash("Password reset successful. Please log in.", 'success')
        return redirect(url_for('login'))
    return render_template('index.html', show_modal='change_password')

def send_reset_otp_email(email, otp):
    try:
        sender_email = os.getenv('EMAIL_SENDER')
        sender_password = os.getenv('EMAIL_PASSWORD')
        smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.getenv('SMTP_PORT', 587))
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    background-color: #f4f4f4;
                    margin: 0;
                    padding: 0;
                }}
                .container {{
                    max-width: 600px;
                    margin: 20px auto;
                    background-color: #ffffff;
                    padding: 20px;
                    border-radius: 8px;
                    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
                }}
                .header {{
                    text-align: center;
                    padding-bottom: 20px;
                }}
                .header h1 {{
                    color: #333333;
                    font-size: 24px;
                    margin: 0;
                }}
                .content {{
                    text-align: center;
                    color: #666666;
                    font-size: 16px;
                    line-height: 1.5;
                }}
                .otp {{
                    display: inline-block;
                    background-color: #007bff;
                    color: #ffffff;
                    font-size: 24px;
                    font-weight: bold;
                    padding: 10px 20px;
                    border-radius: 4px;
                    margin: 20px 0;
                }}
                .footer {{
                    text-align: center;
                    color: #999999;
                    font-size: 14px;
                    margin-top: 20px;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>Time2Order Password Reset</h1>
                </div>
                <div class="content">
                    <p>Your password reset code is:</p>
                    <div class="otp">{otp}</div>
                    <p>If you did not request this, please ignore this email.</p>
                </div>
                <div class="footer">
                    <p>© 2025 Time2Order. All rights reserved.</p>
                </div>
            </div>
        </body>
        </html>
        """

        msg = EmailMessage()
        msg['Subject'] = 'Time2Order - Password Reset Code'
        msg['From'] = sender_email
        msg['To'] = email
        msg.set_content(html_content, subtype='html')

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(sender_email, sender_password)
            server.send_message(msg)
    except Exception as e:
        print(f"Failed to send reset OTP email: {str(e)}")
        flash("Failed to send email. Please try again later.", 'error')

# In-memory store for OTPs and verified emails (use a database in production)
otp_store = {}
verified_emails = {}

def generate_otp(length=6):
    return ''.join(random.choices(string.digits, k=length))

@app.route('/send_otp', methods=['POST'])

def send_otp():
    try:
        data = request.get_json()
        if not data or 'email' not in data:
            return jsonify({'error': 'Email is required in JSON payload'}), 400

        email = data['email'].strip()
        if not email:
            return jsonify({'error': 'Email cannot be empty'}), 400

        # ✅ Check if user already exists by email
        exists, field = db.check_user_exists(email=email)
        if exists:
            return jsonify({'error': f'{field.capitalize()} already exists.'}), 400

        # ✅ Generate OTP and store it
        otp = generate_otp()
        otp_store[email] = otp

        # ✅ Email configuration - use environment variables
        sender_email = os.getenv('EMAIL_SENDER')
        sender_password = os.getenv('EMAIL_PASSWORD')
        smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.getenv('SMTP_PORT', 587))
        
        if not sender_email or not sender_password:
            app.logger.error('Email credentials not configured in environment variables')
            return jsonify({'error': 'Email service not configured'}), 500

        # Create HTML email with better formatting
        html_content = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <style>
                body {{
                    font-family: Arial, sans-serif;
                    background-color: #f4f4f4;
                    margin: 0;
                    padding: 0;
                }}
                .container {{
                    max-width: 600px;
                    margin: 20px auto;
                    background-color: #ffffff;
                    padding: 20px;
                    border-radius: 8px;
                    box-shadow: 0 2px 4px rgba(0, 0, 0, 0.1);
                }}
                .header {{
                    text-align: center;
                    padding-bottom: 20px;
                }}
                .header h1 {{
                    color: #333333;
                    font-size: 24px;
                    margin: 0;
                }}
                .content {{
                    text-align: center;
                    color: #666666;
                    font-size: 16px;
                    line-height: 1.5;
                }}
                .otp {{
                    display: inline-block;
                    background-color: #007bff;
                    color: #ffffff;
                    font-size: 24px;
                    font-weight: bold;
                    padding: 10px 20px;
                    border-radius: 4px;
                    margin: 20px 0;
                }}
                .footer {{
                    text-align: center;
                    color: #999999;
                    font-size: 14px;
                    margin-top: 20px;
                }}
            </style>
        </head>
        <body>
            <div class="container">
                <div class="header">
                    <h1>Time2Order Email Verification</h1>
                </div>
                <div class="content">
                    <p>Your email verification code is:</p>
                    <div class="otp">{otp}</div>
                    <p>This code will expire in 10 minutes.</p>
                    <p>If you did not request this verification, please ignore this email.</p>
                </div>
                <div class="footer">
                    <p>© 2025 Time2Order. All rights reserved.</p>
                </div>
            </div>
        </body>
        </html>
        """

        msg = EmailMessage()
        msg['Subject'] = 'Time2Order - Email Verification Code'
        msg['From'] = sender_email
        msg['To'] = email
        msg.set_content(html_content, subtype='html')

        try:
            with smtplib.SMTP(smtp_server, smtp_port) as server:
                server.starttls()
                server.login(sender_email, sender_password)
                server.send_message(msg)
            return jsonify({'message': 'OTP sent'}), 200
        except Exception as e:
            app.logger.error(f'Failed to send OTP to {email}: {str(e)}')
            return jsonify({'error': f'Failed to send OTP: {str(e)}'}), 500

    except Exception as e:
        app.logger.error(f'Error in send_otp: {str(e)}')
        return jsonify({'error': 'Invalid request'}), 400


@app.route('/verify_otp', methods=['POST'])
def verify_otp():
    try:
        data = request.get_json()
        if not data or 'email' not in data or 'otp' not in data:
            return jsonify({'error': 'Email and OTP are required in JSON payload'}), 400
        
        email = data['email'].strip()
        otp = data['otp'].strip()

        if not email or not otp:
            return jsonify({'error': 'Email and OTP cannot be empty'}), 400

        if otp_store.get(email) == otp:
            verified_emails[email] = True
            del otp_store[email]
            return jsonify({'message': 'OTP verified'}), 200
        return jsonify({'error': 'Invalid OTP'}), 400
    except Exception as e:
        app.logger.error(f'Error in verify_otp: {str(e)}')
        return jsonify({'error': 'Invalid request'}), 400
@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        try:
            # Ensure all required fields are present
            required_fields = ['name', 'username', 'email', 'phone_number', 'password', 'confirm_password', 'address', 'postal_code']
            form_data = {}
            form_data['email'] = request.form.get('email', '').strip()
            if not form_data['email']:
                flash("Email is required.", 'error')
                return redirect(url_for('home', show_modal='signup'))
            for field in required_fields:
                value = request.form.get(field)
                if not value:
                    flash(f"Missing required field: {field.capitalize()}.", 'error')
                    return redirect(url_for('home', show_modal='signup'))
                form_data[field] = value.strip()
            form_data['alt_phone_number'] = request.form.get('alt_phone_number', '').strip() or None
            
            
            # Check if email is verified
            if not verified_emails.get(form_data['email']):
                flash("Please verify your email first.", 'error')
                return redirect(url_for('home', show_modal='signup'))

            if form_data['password'] != form_data['confirm_password']:
                flash("Passwords do not match.", 'error')
                return redirect(url_for('home', show_modal='signup'))
            
            if db.check_username_exists(form_data['username']):
                flash("Username already exists.", 'error')
                return redirect(url_for('home', show_modal='signup'))
            
            hashed_password = generate_password_hash(form_data['password'])
            try:
                db.insert_user(
                    form_data['username'],
                    hashed_password,
                    form_data['phone_number'],
                    form_data['email'],
                    form_data['address'],
                    form_data['postal_code'],
                    form_data['name'],
                    form_data['alt_phone_number']
                )
                del verified_emails[form_data['email']]  # Clear verified email after successful registration
                flash("Registration successful! Please log in.", 'success')
                return redirect(url_for('home', show_modal='login'))
            except Exception as e:
                app.logger.error(f'Registration failed for {form_data["username"]}: {str(e)}')
                flash(f"Registration failed: {str(e)}.", 'error')
                return redirect(url_for('home', show_modal='signup'))
        except KeyError as e:
            missing_field = str(e).strip("'")
            app.logger.error(f'Missing form field: {missing_field}')
            flash(f"Missing required field: {missing_field.capitalize()}.", 'error')
            return redirect(url_for('home', show_modal='signup'))
        except Exception as e:
            app.logger.error(f'Error in register: {str(e)}')
            flash("An error occurred during registration. Please try again.", 'error')
            return redirect(url_for('home', show_modal='signup'))
    return redirect(url_for('home', show_modal='signup'))
@app.route('/terms')
def accept_terms():
    return render_template('terms.html')
@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('cart', None)
    flash("You have been logged out.")
    return redirect(url_for('home'))

@app.route('/search', methods=['POST'])
def search_by_pincode():
    default_pincode = '600001'
    pincode = request.form.get('pincode') or default_pincode
    shops = db.get_shops_by_pincode(pincode)
    is_logged_in = 'user_id' in session
    username = None
    if is_logged_in:
        user = db.get_user_by_id(session['user_id'])
        username = user['username'] if user else None
        default_pincode = user.get('pincode', default_pincode)
    return render_template('index.html', shops=shops, pincode=pincode, is_logged_in=is_logged_in, username=username)


@app.route('/searchshop', methods=['GET'])
def search_shop():
    shop_name = request.args.get('shop_name', '')
    pincode = request.args.get('pincode', '600001')  # Get pincode from the HTML form or default to '600001'
    shops = db.get_shops_by_name(shop_name, pincode)  # Update the DB function to filter by pincode as well
    
    is_logged_in = 'user_id' in session
    username = None
    
    if is_logged_in:
        user = db.get_user_by_id(session['user_id'])
        username = user['username'] if user else None

    return render_template('index.html', shops=shops, pincode=pincode, is_logged_in=is_logged_in, username=username)


@app.route("/shop/<int:vendor_id>")
def shop_products(vendor_id):
    try:
        shop = db.get_shop_by_id(vendor_id)
        if not shop:
            return "Shop not found", 404
        shop_category = shop.get('category')
        
        # Check preorder settings
        allow_preorder = shop.get('allow_preorder', False)
        preorder_notice = shop.get('preorder_notice', '')
        
        if shop_category.lower() == 'grocery':
            products = db.get_products_by_vendor_grocery(vendor_id)
        else:
            products = db.get_products_by_vendor(vendor_id)
        
        highlight_product = request.args.get('highlight', '').strip()
        
        return render_template("shop_products.html", 
                             shop=shop, 
                             products=products, 
                             highlight_product=highlight_product,
                             allow_preorder=allow_preorder,
                             preorder_notice=preorder_notice)
    except Exception as e:
        print(f"Error in shop_products: {str(e)}")
        return "An error occurred", 500
@app.route('/add-to-cart', methods=['POST'])
def add_to_cart():
    if 'cart' not in session:
        session['cart'] = []
    product_id_str = request.form.get('product_id', '').strip()
    vendor_id = request.form.get('vendor_id', '').strip()
    product_measure = request.form.get('product_measure', '').strip()
    quantity_str = request.form.get('quantity', '1').strip()
    if not product_id_str.isdigit() or not quantity_str.isdigit():
        flash("Invalid product ID or quantity.")
        return redirect(url_for('shop_products', vendor_id=vendor_id))
    product_id = int(product_id_str)
    quantity = int(quantity_str)
    item = {
        'product_id': product_id,
        'product_measure': product_measure,
        'quantity': quantity
    }
    item_exists = False
    for cart_item in session['cart']:
        if cart_item['product_id'] == product_id and cart_item['product_measure'] == product_measure:
            cart_item['quantity'] += quantity
            item_exists = True
            break
    if not item_exists:
        session['cart'].append(item)
    session.modified = True
    flash("Product added to cart!")
    return redirect(url_for('shop_products', vendor_id=vendor_id))

@app.route('/update-cart-quantity', methods=['POST'])
def update_cart_quantity():
    if 'cart' not in session or not session['cart']:
        return jsonify({'success': False, 'message': 'Cart is empty.'}), 400

    product_id = request.form.get('product_id')
    product_measure = request.form.get('product_measure')
    change = request.form.get('change')

    try:
        product_id = int(product_id)
        change = int(change)
    except (ValueError, TypeError):
        return jsonify({'success': False, 'message': 'Invalid input.'}), 400

    cart_updated = False
    new_quantity = 0
    subtotal = 0
    total = 0

    # Find and update the cart item
    for item in session['cart']:
        if item['product_id'] == product_id and item['product_measure'] == product_measure:
            new_quantity = item['quantity'] + change
            if new_quantity <= 0:
                session['cart'].remove(item)  # Remove item if quantity becomes 0
            else:
                item['quantity'] = new_quantity
            cart_updated = True
            break

    if not cart_updated:
        return jsonify({'success': False, 'message': 'Item not found in cart.'}), 404

    # Recalculate cart totals
    product_ids = [item['product_id'] for item in session['cart'] if isinstance(item, dict) and 'product_id' in item]
    products_data = db.get_products_by_id(product_ids)
    products_dict = {product['id']: product for product in products_data}

    total = 0
    cart_display = []
    for item in session['cart']:
        if not isinstance(item, dict) or 'product_id' not in item:
            continue
        product = products_dict.get(item['product_id'])
        if product:
            quantity = int(item.get('quantity', 1))
            item_subtotal = float(product['product_price']) * quantity
            total += item_subtotal
            cart_display.append({
                'product_id': item['product_id'],
                'product_name': product['product_name'],
                'product_price': product['product_price'],
                'product_measure': item.get('product_measure', 'N/A'),
                'quantity': quantity,
                'subtotal': item_subtotal,
                'availability': product['availability'],
                'product_image': product.get('product_image', '/static/default.jpg')
            })
            if item['product_id'] == product_id and item['product_measure'] == product_measure:
                subtotal = item_subtotal if new_quantity > 0 else 0

    session.modified = True

    return jsonify({
        'success': True,
        'quantity': new_quantity,
        'subtotal': subtotal,
        'total': total,
        'remove': new_quantity <= 0
    })

@app.route('/view_cart')
def view_cart():
    if 'user_id' not in session:
        flash("Please log in to view your cart.")
        return redirect(url_for('login'))
    cart_items = session.get('cart', [])
    if not cart_items:
        return render_template('view_cart.html', products=[], total=0)
    product_ids = [item.get('product_id') for item in cart_items if isinstance(item, dict) and 'product_id' in item]
    products_data = db.get_products_by_id(product_ids)
    products_dict = {product['id']: product for product in products_data}
    cart_display = []
    total = 0
    for item in cart_items:
        if not isinstance(item, dict) or 'product_id' not in item:
            continue
        product_id = item['product_id']
        product = products_dict.get(product_id)
        if product:
            measure = item.get('product_measure', 'N/A')
            quantity = int(item.get('quantity', 1))
            subtotal = float(product['product_price']) * quantity
            total += subtotal
            cart_display.append({
                'product_id': product_id,
                'product_name': product['product_name'],
                'product_price': product['product_price'],
                'product_measure': measure,
                'quantity': quantity,
                'subtotal': subtotal,
                'availability': product['availability'],
                'product_image': product.get('product_image', '/static/default.jpg')
            })
    return render_template('view_cart.html', products=cart_display, total=total)

@app.route('/place-order', methods=['POST'])
def place_order():
    cart_items = session.get('cart', [])
    user_id = session.get('user_id')
    picking_time = request.form.get('picking_time')
    if not cart_items or not user_id or not picking_time:
        return jsonify({'success': False, 'message': 'Incomplete order data.'}), 400
    
    # Check user reliability before allowing order placement
    eligibility = db.check_user_order_eligibility(user_id)
    if not eligibility['eligible']:
        return jsonify({
            'success': False, 
            'message': eligibility['message'],
            'reliability_blocked': True
        }), 403
    
    try:
        picking_time = datetime.strptime(picking_time, '%Y-%m-%dT%H:%M').strftime('%Y-%m-%d %H:%M:%S')
    except ValueError as e:
        return jsonify({'success': False, 'message': f'Invalid picking time format: {str(e)}'}), 400

    try:
        # Group items by shop
        shop_items = {}
        product_ids = [item['product_id'] for item in cart_items]
        products_data = db.get_products_by_id(product_ids)
        products_dict = {product['id']: product for product in products_data}

        for item in cart_items:
            product = products_dict.get(item['product_id'])
            if not product:
                return jsonify({'success': False, 'message': f'Product ID {item["product_id"]} not found.'}), 404
            if not product['availability']:
                return jsonify({'success': False, 'message': f'Product {product["product_name"]} is not available.'}), 400
            shop_id = product['vendor_id']
            if shop_id not in shop_items:
                shop_items[shop_id] = []
            shop_items[shop_id].append({
                'product': product,
                'quantity': int(item.get('quantity', 1)),
                'measure': item.get('product_measure', 'N/A')
            })

        total_price = 0
        for shop_id, items in shop_items.items():
            for item in items:
                product = item['product']
                quantity = item['quantity']
                price = float(product['product_price'])
                total_price += price * quantity

        shop_ids = list(shop_items.keys())
        shop_orders_limit = db.get_shop_orders_limit(','.join(map(str, shop_ids)))
        minimum_items_by_shop = db.get_minimum_order_quantity(','.join(map(str, shop_ids)))

        if not isinstance(minimum_items_by_shop, dict):
            print(f"Error: Expected dictionary from db.get_minimum_order_quantity, got {type(minimum_items_by_shop)}: {minimum_items_by_shop}")
            return jsonify({
                'success': False,
                'message': 'Invalid response from minimum order quantity check.'
            }), 500

        for shop_id in shop_ids:
            db.increment_order_count(shop_id)

        for shop_id, items in shop_items.items():
            total_items_in_shop = len(items)
            min_items = minimum_items_by_shop.get(str(shop_id), 0)
            if total_items_in_shop < int(min_items):
                return jsonify({
                    'success': False,
                    'message': f'Minimum {min_items} items required to place an order for shop_id: {shop_id}'
                }), 400

        remark = request.form.get('remarks', '')
        order_ids = []
        for shop_id, items in shop_items.items():
            order_id = db.insert_order(user_id, shop_id, picking_time, total_price, remark)
            if not order_id:
                return jsonify({'success': False, 'message': 'Failed to create order.'}), 500
            
            for item in items:
                product = item['product']
                quantity = item['quantity']
                price = float(product['product_price'])
                success = db.insert_order_item(order_id, shop_id, product['id'], quantity, price)
                if not success:
                    return jsonify({
                        'success': False,
                        'message': f'Failed to insert item for product_id: {product["id"]}'
                    }, 500)
            order_ids.append(order_id)

        formatted_email_time = datetime.strptime(picking_time, '%Y-%m-%d %H:%M:%S').strftime('%Y-%m-%d %I:%M %p')
        user = db.get_user_by_id(user_id)
        for shop_id, items in shop_items.items():
            shop = db.get_shop_by_id(shop_id)
            if shop and shop.get('email'):
                send_shop_confirmation_email(shop, items, formatted_email_time, order_ids[-1], user, total_price)
            else:
                print(f"Warning: No email found for shop_id {shop_id}")
        
        if user and user.get('email'):
            send_user_confirmation_email(user, shop_items, formatted_email_time, order_ids, total_price)
        else:
            print(f"Warning: No email found for user_id {user_id}")

        session.pop('cart', None)
        return jsonify({
            'success': True,
            'message': 'Your order has been submitted successfully!',
            'redirect': url_for('orders')
        })

    except Exception as e:
        print(f"Exception occurred: {str(e)}")
        return jsonify({
            'success': False,
            'message': f'Something went wrong while placing the order: {str(e)}'
        }), 500

@app.route('/place-order-grocery', methods=['POST'])
def place_order_grocery():
    try:
        # Check if this is a multipart form request (with file upload)
        if request.content_type and 'multipart/form-data' in request.content_type:
            # Handle multipart form data with potential file upload
            cart_items_json = request.form.get('cart', '[]')
            cart_items = json.loads(cart_items_json) if cart_items_json else []
            picking_time = request.form.get('picking_time')
            remarks = request.form.get('remarks', '')
            vendor_id = request.form.get('vendor_id')  # Get vendor_id from form
            
            # Handle file upload
            grocery_list_image_path = None
            if 'grocery_list_image' in request.files:
                file = request.files['grocery_list_image']
                if file and file.filename != '' and allowed_file(file.filename):
                    # Create unique filename with timestamp
                    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                    filename = secure_filename(f"grocery_list_{timestamp}_{file.filename}")
                    
                    # Ensure upload directory exists
                    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
                    
                    # Save file
                    file_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    file.save(file_path)
                    
                    # Store relative path for database
                    grocery_list_image_path = f"uploads/grocery_lists/{filename}"
        else:
            # Handle JSON data (backward compatibility)
            data = request.get_json()
            if not data:
                return jsonify({'success': False, 'message': 'No data provided.'}), 400

            cart_items = data.get('cart', [])
            picking_time = data.get('picking_time')
            remarks = data.get('remarks', '')
            grocery_list_image_path = None

        user_id = session.get('user_id')
        if not user_id:
            return jsonify({'success': False, 'message': 'User not logged in.'}), 401

        # Removed user eligibility restriction for grocery orders
        # Users can now place orders regardless of pickup history

        # Check if we have an image upload OR manual items
        has_image = grocery_list_image_path is not None
        has_manual_items = cart_items and len(cart_items) > 0
        
        # Validate that user has either uploaded an image OR added manual items
        if not has_image and not has_manual_items:
            return jsonify({'success': False, 'message': 'Please either upload a grocery list image OR add products manually.'}), 400

        if not picking_time:
            return jsonify({'success': False, 'message': 'Please select a pickup time.'}), 400

        # If only image is provided, create a placeholder cart item
        if has_image and not has_manual_items:
            cart_items = [{
                'product_name': 'Grocery List (See uploaded image)',
                'quantity': 1,
                'product_measure': 'order',
                'vendor_id': vendor_id if request.content_type and 'multipart/form-data' in request.content_type else (cart_items[0].get('vendor_id') if cart_items else None)
            }]

        # Validate manual items if provided
        if has_manual_items:
            for item in cart_items:
                if not item.get('product_name') or int(item.get('quantity', 0)) <= 0:
                    return jsonify({'success': False, 'message': 'Invalid product details in cart.'}), 400

        parsed_picking_time = datetime.strptime(picking_time, '%Y-%m-%dT%H:%M')
        formatted_picking_time = parsed_picking_time.strftime('%Y-%m-%d %H:%M:%S')
        formatted_email_time = parsed_picking_time.strftime('%Y-%m-%d %I:%M %p')

        shop_items = {}
        for item in cart_items:
            shop_id = item.get('vendor_id')
            if not shop_id:
                return jsonify({'success': False, 'message': 'Vendor ID missing in cart item.'}), 400
            shop_items.setdefault(shop_id, []).append({
                'product_name': item.get('product_name'),
                'quantity': int(item.get('quantity', 1)),
                'measure': item.get('product_measure', 'N/A')
            })

        shop_ids = list(shop_items.keys())
        shop_orders_limit = db.get_shop_orders_limit(','.join(map(str, shop_ids)))
        for shop_id in shop_ids:
            limit = shop_orders_limit.get(str(shop_id))
            if limit is not None and limit <= 0:
                return jsonify({'success': False, 'message': f'Shop {shop_id} cannot accept more orders.'}), 400

        minimum_items_by_shop = db.get_minimum_order_quantity(','.join(map(str, shop_ids)))
        if not isinstance(minimum_items_by_shop, dict):
            return jsonify({'success': False, 'message': 'Invalid response from minimum order quantity check.'}), 500

        for shop_id, items in shop_items.items():
            if len(items) < int(minimum_items_by_shop.get(str(shop_id), 0)):
                return jsonify({'success': False, 'message': f'Minimum {minimum_items_by_shop[shop_id]} items required for shop_id: {shop_id}'}), 400

        shop_order_map = {}
        for shop_id, items in shop_items.items():
            db.increment_order_count(shop_id)
            order_id = db.insert_order(user_id, shop_id, formatted_picking_time, total_price=0, remark=remarks, grocery_list_image=grocery_list_image_path)
            if not order_id:
                return jsonify({'success': False, 'message': 'Failed to create order.'}), 500
            shop_order_map[shop_id] = order_id

            for item in items:
                if not db.insert_order_item_grocery(order_id, shop_id, item['product_name'], item['quantity'], price=0):
                    return jsonify({'success': False, 'message': f'Failed to insert item: {item["product_name"]}'}), 500

        user = db.get_user_by_id(user_id)
        for shop_id, items in shop_items.items():
            shop = db.get_shop_by_id(shop_id)
            if shop and shop.get('email'):
                send_shop_confirmation_email(shop, items, formatted_email_time, shop_order_map[shop_id], user, total_price=0)
        
        if user and user.get('email'):
            send_user_confirmation_email(user, shop_items, formatted_email_time, list(shop_order_map.values()), total_price=0)

        session.pop('cart', None)
        return jsonify({'success': True, 'message': 'Your order has been submitted successfully!', 'redirect': url_for('orders')})

    except Exception as e:
        print(f"Exception occurred: {traceback.format_exc()}")
        return jsonify({'success': False, 'message': f'Something went wrong: {str(e)}'}), 500

def send_user_confirmation_email(user, shop_items, picking_time, order_ids, total_price):
    try:
        sender_email = os.getenv('EMAIL_SENDER')
        sender_password = os.getenv('EMAIL_PASSWORD')
        smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.getenv('SMTP_PORT', 587))

        msg = EmailMessage()
        msg['Subject'] = 'Time2Order - Your Order Confirmation'
        msg['From'] = sender_email
        msg['To'] = user['email']

        order_details = f"Dear {user.get('name', 'Customer')},\n\nThank you for your order at Time2Order! Below are the details of your order(s):\n\n"
        for shop_id, items in shop_items.items():
            shop = db.get_shop_by_id(shop_id)
            order_id = order_ids.pop(0)
            order_details += f"Order ID: {order_id}\nShop: {shop.get('shop_name', 'Unknown Shop')}\nItems:\n"
            for item in items:
                product_name = item.get('product_name', item['product']['product_name'] if 'product' in item else 'N/A')
                quantity = item['quantity']
                measure = item['measure']
                price = float(item['product']['product_price']) if 'product' in item else 0.0
                subtotal = price * quantity
                order_details += f"- {product_name} (Qty: {quantity}, Measure: {measure}) - ₹{subtotal:.2f}\n"
            order_details += "\n"
        order_details += f"Total Price: ₹{total_price:.2f}\nPicking Time: {picking_time}\n\n"
        order_details += "You can view your order details in your account at Time2Order.\n\nBest regards,\nThe Time2Order Team"

        msg.set_content(order_details)

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(sender_email, sender_password)
            server.send_message(msg)
    except Exception as e:
        print(f"Failed to send user confirmation email: {str(e)}")

def send_shop_confirmation_email(shop, items, picking_time, order_id, user, total_price):
    try:
        # Get user reliability information
        reliability = db.calculate_user_reliability_score(user['user_id'])
        
        sender_email = os.getenv('EMAIL_SENDER')
        sender_password = os.getenv('EMAIL_PASSWORD')
        smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.getenv('SMTP_PORT', 587))

        # Determine subject based on reliability rating
        if reliability['rating'] == 'red':
            subject = f'⚠️ Time2Order - New Order #{order_id} (High Risk Customer)'
        elif reliability['rating'] == 'yellow':
            subject = f'⚡ Time2Order - New Order #{order_id} (Monitor Customer)'
        else:
            subject = f'Time2Order - New Order #{order_id}'

        msg = EmailMessage()
        msg['Subject'] = subject
        msg['From'] = sender_email
        msg['To'] = shop['email']

        order_details = f"Dear {shop.get('name', 'Shop Owner')},\n\nYou have received a new order from {user.get('name', 'Customer')} at Time2Order. Below are the details:\n\n"
        order_details += f"Order ID: {order_id}\nCustomer: {user.get('name', 'N/A')} ({user.get('phone_number', 'N/A')})\n\n"
        
        # Add customer reliability information
        reliability_icon = "🟢" if reliability['rating'] == 'green' else "🟡" if reliability['rating'] == 'yellow' else "🔴"
        order_details += f"CUSTOMER RELIABILITY {reliability_icon}\n"
        order_details += f"Score: {reliability['score'].upper()}\n"
        order_details += f"Pickup Rate: {reliability['reliability_percentage']}% ({reliability['picked_up']}/{reliability['total_orders']} orders)\n"
        order_details += f"Missed Pickups: {reliability['not_picked_up']}\n"
        
        if reliability['rating'] == 'red':
            order_details += f"⚠️  HIGH RISK: This customer has missed {reliability['not_picked_up']} pickups. Please monitor closely.\n\n"
        elif reliability['rating'] == 'yellow':
            order_details += f"⚡ CAUTION: This customer has missed {reliability['not_picked_up']} pickup(s). Please remind them about pickup time.\n\n"
        else:
            order_details += f"✅ RELIABLE CUSTOMER: Excellent pickup history.\n\n"
        
        order_details += "ITEMS:\n"
        for item in items:
            product_name = item.get('product_name', item['product']['product_name'] if 'product' in item else 'N/A')
            quantity = item['quantity']
            measure = item['measure']
            price = float(item['product']['product_price']) if 'product' in item else 0.0
            subtotal = price * quantity
            order_details += f"- {product_name} (Qty: {quantity}, Measure: {measure}) - ₹{subtotal:.2f}\n"
        order_details += f"\nTotal Price: ₹{total_price:.2f}\nPicking Time: {picking_time}\n\n"
        order_details += "Please prepare the order for the specified picking time.\n\nBest regards,\nThe Time2Order Team"

        msg.set_content(order_details)

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(sender_email, sender_password)
            server.send_message(msg)
    except Exception as e:
        print(f"Failed to send shop confirmation email: {str(e)}")     
        # Log the error but don't fail the order placement
@app.route('/order/<int:order_id>')
def view_order(order_id):
    if 'user_id' not in session:
        flash("Please log in to view your order.")
        return redirect(url_for('login'))
    order_details = db.get_order_details(order_id)
    if not order_details:
        flash("Order not found.")
        return redirect(url_for('home'))
    return render_template('order_details.html', order_details=order_details)


@app.route('/remove-from-cart', methods=['POST'])
def remove_from_cart():
    product_id = request.form.get('product_id')
    product_measure = request.form.get('product_measure')
    if product_id and product_measure and 'cart' in session:
        try:
            product_id = int(product_id)
            session['cart'] = [
                item for item in session['cart']
                if not (item['product_id'] == product_id and item['product_measure'] == product_measure)
            ]
            session.modified = True
            flash("Item removed from cart")
        except (ValueError, TypeError):
            flash("Invalid product ID or measure.")
    else:
        flash("Item could not be removed from cart.")
    return redirect(url_for('view_cart'))

@app.route('/profile', methods=['GET', 'POST'])
def profile():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user = db.get_user_by_id(session['user_id'])
    if not user:
        flash("User not found.")
        return redirect(url_for('login'))
    if request.method == 'POST':
        address = request.form['address']
        pincode = request.form['pincode']
        alt_phone_number = request.form.get('alt_phone_number', None)
        try:
            success = db.update_user(user['user_id'], user['email'], user['phone_number'], address, pincode, alt_phone_number)
            if success:
                flash('Profile updated successfully.', 'success')
                return redirect(url_for('profile'))
            else:
                flash('Failed to update profile.', 'error')
                return redirect(url_for('profile'))
        except Exception as e:
            flash(f'Error updating profile: {str(e)}', 'error')
            return redirect(url_for('profile'))
    return render_template('profile.html', user=user)
   

   
 

@app.route('/orders')
def orders():
    if 'user_id' not in session:
        flash("Please log in to view your orders.")
        return redirect(url_for('login'))
    orders = db.get_user_orders(session['user_id'])
    return render_template('orders.html', orders=orders)

@app.route('/about')
def about():
    return render_template('about.html')

# Route for contact form
# Route for contact form
@app.route('/contact', methods=['GET', 'POST'])
def contact():
    if request.method == 'POST':
        try:
            name = request.form['name']
            email = request.form['email']
            subject = request.form['subject']
            message = request.form['message']

            # Prepare email
            msg = Message(
                subject=f"Contact Form Submission: {subject}",
                sender=app.config['MAIL_DEFAULT_SENDER'],
                recipients=['info@time2due.com'],
                body=f"""
                New Contact Form Submission

                Name: {name}
                Email: {email}
                Subject: {subject}
                Message: {message}
                """
            )

            # Send email
            mail.send(msg)

            # Optionally store in database (uncomment if needed)
            # contact_entry = ContactSubmission(name=name, email=email, subject=subject, message=message)
            # db.session.add(contact_entry)
            # db.session.commit()

            return jsonify({'status': 'success', 'message': 'Message sent successfully'})
        except Exception as e:
            return jsonify({'status': 'error', 'message': str(e)}), 500
    return render_template('contact.html')

# Customer Support Chat Routes
@app.route('/chat', methods=['GET'])
def chat():
    """Render the chat interface"""
    return render_template('chat.html')

@app.route('/api/chat', methods=['POST'])
def api_chat():
    """Chat API with conversation context support"""
    try:
        data = request.get_json()
        message = data.get('message', '').strip()
        conversation_context = data.get('conversation_context', {})
        
        if not message:
            return jsonify({
                'success': False,
                'message': 'Please enter a message'
            })
        
        # Get user ID if logged in
        user_id = session.get('user_id')
        
        # Process message with support agent and conversation context
        response = support_agent.process_message(message, user_id, conversation_context)
        
        return jsonify(response)
        
    except Exception as e:
        print(f"Chat API error: {e}")
        return jsonify({
            'success': False,
            'message': 'Sorry, something went wrong. Please try again.'
        }), 500

@app.route('/api/chat/quick-actions', methods=['GET'])
def get_quick_actions():
    """Get quick action buttons for chat"""
    actions = support_agent.get_quick_actions()
    return jsonify({'actions': actions})

@app.route('/api/chat/order-status/<order_id>', methods=['GET'])
def get_order_status_api(order_id):
    """API endpoint for order status"""
    user_id = session.get('user_id')
    response = support_agent.get_order_status(order_id, user_id)
    return jsonify(response)

# Chat History API Routes - DISABLED (chat storage removed)
# @app.route('/api/chat/history', methods=['GET'])
# def get_chat_history():
#     """Get chat history for the current user"""
#     return jsonify({
#         'success': True,
#         'sessions': [],
#         'message': 'Chat history disabled'
#     })

# @app.route('/api/chat/history/<session_id>', methods=['GET'])
# def get_chat_session(session_id):
#     """Get messages for a specific chat session"""
#     return jsonify({
#         'success': True,
#         'messages': [],
#         'message': 'Chat history disabled'
#     })

# @app.route('/api/chat/history/<session_id>', methods=['DELETE'])
# def delete_chat_session_api(session_id):
#     """Delete a chat session"""
#     return jsonify({
#         'success': True,
#         'message': 'Chat history disabled'
#     })
    """Delete a chat session"""
    try:
        user_id = session.get('user_id')
        success = db.delete_chat_session(session_id, user_id)
        
        if success:
            return jsonify({
                'success': True,
                'message': 'Chat session deleted'
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Failed to delete chat session'
            }), 400
            
    except Exception as e:
        print(f"Error deleting chat session: {e}")
        return jsonify({
            'success': False,
            'message': 'Failed to delete chat session'
        }), 500



# Core features for user support
@app.route('/search_products')
def search_products():
    """Search for products across multiple shops and show results"""
    product_name = request.args.get('product', '').strip()
    pincode = request.args.get('pincode', '').strip()
    show_single = request.args.get('single', '').lower() == 'true'  # Option to show single shop
    
    if not product_name:
        flash("Please specify a product to search for.")
        return redirect(url_for('home'))
        
    try:
        # Get user's pincode if logged in and not provided
        user_pincode = pincode
        if not user_pincode and 'user_id' in session:
            user = db.get_user_by_id(session['user_id'])
            if user:
                user_pincode = user.get('pincode', '632009')
        
        if not user_pincode:
            user_pincode = '632009'  # Default pincode
            
        # Collect all shops that have the product
        shops_with_products = []
        searched_pincodes = [user_pincode]
        
        # Search in user's pincode first
        shops = db.get_shops_by_pincode(user_pincode)
        for shop in shops:
            products = db.search_products_by_name(product_name, shop_id=shop['id'])
            if products:
                shops_with_products.append({
                    'shop': shop,
                    'products': products,
                    'pincode': user_pincode
                })
        
        # If no shops found in user's pincode, or we want more options, try other areas
        if len(shops_with_products) < 5:  # Try to find at least 5 shops
            default_pincodes = ['632009', '600001', '110001', '638112']
            for pc in default_pincodes:
                if pc not in searched_pincodes:
                    searched_pincodes.append(pc)
                    pc_shops = db.get_shops_by_pincode(pc)
                    for shop in pc_shops:
                        products = db.search_products_by_name(product_name, shop_id=shop['id'])
                        if products:
                            shops_with_products.append({
                                'shop': shop,
                                'products': products,
                                'pincode': pc
                            })
                    
                    # Stop if we have enough results
                    if len(shops_with_products) >= 10:
                        break
        
        # If show_single is true (for backwards compatibility), redirect to first shop
        if show_single and shops_with_products:
            first_shop = shops_with_products[0]
            return redirect(url_for('shop_products', vendor_id=first_shop['shop']['id'], highlight=product_name))
        
        # Sort shops by: online status first, then by number of matching products
        shops_with_products.sort(key=lambda x: (
            x['shop'].get('shop_status', 'Offline') != 'Online',  # Online shops first
            -len([p for p in x['products'] if p.get('availability', True)])  # More available products first
        ))
        # Render search results page
        return render_template('search_results.html',
                             product_name=product_name,
                             pincode=user_pincode,
                             shops_with_products=shops_with_products[:9],  # Limit to 9 for better UI
                             shops_found=len(shops_with_products),
                             searched_pincodes=searched_pincodes)
                             
    except Exception as e:
        print(f"Error in search_products: {str(e)}")
        flash("An error occurred while searching for products.")
        return redirect(url_for('home'))

# Enhanced Shop Finder Routes
@app.route('/find_shops')
def find_shops():
    """Render the enhanced shop finder page"""
    # Get optional parameters from URL (for deep linking from chatbot)
    pincode = request.args.get('pincode', '').strip()
    shop_name = request.args.get('shop_name', '').strip()
    
    return render_template('find_shops.html', 
                         initial_pincode=pincode, 
                         initial_shop_name=shop_name)

@app.route('/api/find_shops')
def api_find_shops():
    """API endpoint for shop search with enhanced features"""
    try:
        pincode = request.args.get('pincode', '').strip()
        shop_name = request.args.get('shop_name', '').strip()
        show_all = request.args.get('show_all', '').lower() == 'true'
        
        shops = []
        search_type = 'all'
        search_value = ''
        
        if pincode and len(pincode) == 6 and pincode.isdigit():
            # Search by pincode
            shops = db.get_shops_by_pincode_enhanced(pincode)
            search_type = 'pincode'
            search_value = pincode
            
        elif shop_name and len(shop_name) >= 2:
            # Search by shop name
            shops = db.get_shops_by_name(shop_name)
            search_type = 'name'
            search_value = shop_name
            
        elif show_all:
            # Show all shops (limit to prevent performance issues)
            shops = db.get_all_shops_limited(50)  # Limit to 50 shops
            search_type = 'all'
            search_value = 'All Shops'
            
        else:
            return jsonify({
                'success': False,
                'message': 'Please provide a valid pincode (6 digits) or shop name (at least 2 characters)',
                'hint': 'Try searching for: Chennai (600001), Mumbai (400001), Delhi (110001), Bangalore (560001)'
            })
        
        # Enhance shop data with additional info
        enhanced_shops = []
        for shop in shops:
            enhanced_shop = dict(shop)
            
            # Ensure map_link is properly formatted
            if enhanced_shop.get('map_link') and not enhanced_shop['map_link'].startswith('http'):
                enhanced_shop['map_link'] = 'https://' + enhanced_shop['map_link']
            
            # Add product count
            try:
                product_count = db.get_shop_product_count(shop['id'])
                enhanced_shop['product_count'] = product_count
            except:
                enhanced_shop['product_count'] = 0
            
            enhanced_shops.append(enhanced_shop)
        
        # Sort shops: Online first, then by product count
        enhanced_shops.sort(key=lambda x: (
            x.get('shop_status', 'Offline') != 'Online',  # Online shops first
            -x.get('product_count', 0)  # More products first
        ))
        
        # Provide helpful message if no shops found
        if len(enhanced_shops) == 0:
            if search_type == 'pincode':
                message = f"No shops found in pincode {search_value}. Try nearby areas like: 600001 (Chennai), 400001 (Mumbai), 110001 (Delhi)"
            elif search_type == 'name':
                message = f"No shops found matching '{search_value}'. Try: Fresh, Spice, Green, Milk, Bazaar, or Organic"
            else:
                message = "No shops available at the moment. Please try again later."
                
            return jsonify({
                'success': False,
                'message': message,
                'search_type': search_type,
                'search_value': search_value,
                'total_found': 0
            })
        
        return jsonify({
            'success': True,
            'shops': enhanced_shops,
            'search_type': search_type,
            'search_value': search_value,
            'total_found': len(enhanced_shops)
        })
        
    except Exception as e:
        print(f"Error in api_find_shops: {str(e)}")
        return jsonify({
            'success': False,
            'message': 'An error occurred while searching for shops. Please try again.'
        }), 500

# Enhanced Place Order Routes
@app.route('/place_order_new')
def place_order_new():
    """Render the new enhanced place order page"""
    if 'user_id' not in session:
        flash("Please log in to place an order.")
        return redirect(url_for('login'))
    return render_template('place_order.html')

@app.route('/api/search_product_for_order')
def api_search_product_for_order():
    """API endpoint to search for products across shops for order placement"""
    try:
        product_name = request.args.get('product', '').strip()
        
        if not product_name:
            return jsonify({
                'success': False,
                'message': 'Please provide a product name'
            })
        
        if len(product_name) < 2:
            return jsonify({
                'success': False,
                'message': 'Product name must be at least 2 characters'
            })
        
        # Get user's pincode for better results
        user_pincode = '632009'  # default
        if 'user_id' in session:
            user = db.get_user_by_id(session['user_id'])
            if user and user.get('pincode'):
                user_pincode = user['pincode']
        
        # Search for shops that have this product
        shops_with_products = []
        searched_pincodes = [user_pincode]
        
        # First search in user's pincode
        shops = db.get_shops_by_pincode(user_pincode)
        for shop in shops:
            products = db.search_products_for_order(product_name, shop_id=shop['id'])
            if products:
                shops_with_products.append({
                    'shop': shop,
                    'products': products,
                    'pincode': user_pincode
                })
        
        # If not enough results, search in common pincodes
        if len(shops_with_products) < 5:
            common_pincodes = ['600001', '110001', '400001', '560001', '638112']
            for pincode in common_pincodes:
                if pincode not in searched_pincodes and len(shops_with_products) < 10:
                    searched_pincodes.append(pincode)
                    shops = db.get_shops_by_pincode(pincode)
                    for shop in shops:
                        products = db.search_products_for_order(product_name, shop_id=shop['id'])
                        if products:
                            shops_with_products.append({
                                'shop': shop,
                                'products': products,
                                'pincode': pincode
                            })
        
        # Sort by: online shops first, then by number of available products
        shops_with_products.sort(key=lambda x: (
            x['shop'].get('shop_status', 'Offline') != 'Online',
            -len([p for p in x['products'] if p.get('availability', False)])
        ))
        
        if not shops_with_products:
            return jsonify({
                'success': False,
                'message': f'No shops found with "{product_name}". Try different keywords like: Rice, Chicken, Milk, Bread, Vegetables, Fruits'
            })
        
        return jsonify({
            'success': True,
            'shops_with_products': shops_with_products[:10],  # Limit to 10 shops
            'total_found': len(shops_with_products),
            'searched_pincodes': searched_pincodes
        })
        
    except Exception as e:
        print(f"Error in api_search_product_for_order: {str(e)}")
        return jsonify({
            'success': False,
            'message': 'An error occurred while searching. Please try again.'
        }), 500

@app.route('/api/check_order_eligibility', methods=['GET'])
def api_check_order_eligibility():
    """API endpoint to check if user is eligible to place orders"""
    try:
        if 'user_id' not in session:
            return jsonify({
                'success': False,
                'message': 'Please log in to check eligibility'
            }), 401
        
        user_id = session['user_id']
        eligibility = db.check_user_order_eligibility(user_id)
        
        return jsonify({
            'success': True,
            'eligibility': eligibility
        })
        
    except Exception as e:
        print(f"Error in api_check_order_eligibility: {str(e)}")
        return jsonify({
            'success': False,
            'message': 'An error occurred while checking eligibility.'
        }), 500

@app.route('/api/place_order', methods=['POST'])
def api_place_order():
    """API endpoint to place order with the new flow"""
    try:
        if 'user_id' not in session:
            return jsonify({
                'success': False,
                'message': 'Please log in to place an order'
            }), 401
        
        data = request.get_json()
        
        if not data:
            return jsonify({
                'success': False,
                'message': 'Invalid request data'
            }), 400
        
        shop_id = data.get('shop_id')
        pickup_time = data.get('pickup_time')
        remarks = data.get('remarks', '')
        items = data.get('items', [])
        user_id = session['user_id']
        
        # Check user eligibility to place orders
        eligibility = db.check_user_order_eligibility(user_id)
        if not eligibility['eligible']:
            return jsonify({
                'success': False,
                'message': eligibility['message'],
                'blocked': True
            }), 403
        
        # Validate required fields
        if not shop_id or not pickup_time or not items:
            return jsonify({
                'success': False,
                'message': 'Missing required fields: shop, pickup time, or items'
            }), 400
        
        # Validate pickup time format
        try:
            pickup_datetime = datetime.strptime(pickup_time, '%Y-%m-%dT%H:%M')
            pickup_time_formatted = pickup_datetime.strftime('%Y-%m-%d %H:%M:%S')
            
            # Check if pickup time is in the future
            if pickup_datetime <= datetime.now():
                return jsonify({
                    'success': False,
                    'message': 'Pickup time must be in the future'
                }), 400
                
        except ValueError:
            return jsonify({
                'success': False,
                'message': 'Invalid pickup time format'
            }), 400
        
        # Validate items
        if len(items) == 0:
            return jsonify({
                'success': False,
                'message': 'Please select at least one product'
            }), 400
        
        # Verify shop exists and is active
        shop = db.get_shop_by_id(shop_id)
        if not shop:
            return jsonify({
                'success': False,
                'message': 'Selected shop not found'
            }), 404
        
        if shop.get('shop_status', '').lower() != 'online':
            return jsonify({
                'success': False,
                'message': 'Selected shop is currently offline'
            }), 400
        
        # Verify products exist and are available in the selected shop
        product_ids = [item['product_id'] for item in items]
        
        # Get products specifically from the selected shop
        products_data = []
        conn = db.get_connection()
        if conn:
            try:
                cursor = conn.cursor(dictionary=True)
                # Get products only from the selected shop
                placeholders = ','.join(['%s'] * len(product_ids))
                query = f"""
                SELECT * FROM products 
                WHERE id IN ({placeholders}) AND vendor_id = %s
                """
                cursor.execute(query, product_ids + [shop_id])
                products_data = cursor.fetchall()
            except Exception as e:
                print(f"Error fetching products: {e}")
                return jsonify({
                    'success': False,
                    'message': 'Error validating products'
                }), 500
            finally:
                cursor.close()
                conn.close()
        
        products_dict = {p['id']: p for p in products_data}
        
        total_price = 0
        validated_items = []
        
        for item in items:
            product_id = item['product_id']
            quantity = int(item.get('quantity', 1))
            
            if product_id not in products_dict:
                return jsonify({
                    'success': False,
                    'message': f'Product not found in selected shop'
                }), 404
            
            product = products_dict[product_id]
            
            # Check availability (handle both boolean and string values)
            availability = product.get('availability', False)
            if isinstance(availability, str):
                availability = availability.lower() in ['available', 'true', '1']
            elif isinstance(availability, int):
                availability = bool(availability)
            
            if not availability:
                return jsonify({
                    'success': False,
                    'message': f'Product {product["product_name"]} is not available'
                }), 400
            
            # Validate quantity
            if quantity <= 0 or quantity > 99:
                return jsonify({
                    'success': False,
                    'message': f'Invalid quantity for {product["product_name"]}'
                }), 400
            
            price = float(product['product_price'])
            subtotal = price * quantity
            total_price += subtotal
            
            validated_items.append({
                'product_id': product_id,
                'product': product,
                'quantity': quantity,
                'price': price,
                'subtotal': subtotal
            })
        
        # Check minimum order requirements if any
        minimum_items_by_shop = db.get_minimum_order_quantity(str(shop_id))
        if isinstance(minimum_items_by_shop, dict):
            min_items = minimum_items_by_shop.get(str(shop_id), 0)
            if len(validated_items) < int(min_items):
                return jsonify({
                    'success': False,
                    'message': f'Minimum {min_items} items required for this shop'
                }), 400
        
        # Create the order
        order_id = db.insert_order(user_id, shop_id, pickup_time_formatted, total_price, remarks)
        
        if not order_id:
            return jsonify({
                'success': False,
                'message': 'Failed to create order'
            }), 500
        
        # Insert order items
        for item in validated_items:
            success = db.insert_order_item(
                order_id, 
                shop_id, 
                item['product_id'], 
                item['quantity'], 
                item['price']
            )
            
            if not success:
                return jsonify({
                    'success': False,
                    'message': f'Failed to add product {item["product"]["product_name"]} to order'
                }), 500
        
        # Increment shop order count
        db.increment_order_count(shop_id)
        
        # Send confirmation emails
        try:
            user = db.get_user_by_id(user_id)
            
            # Format pickup time for emails
            pickup_display = pickup_datetime.strftime('%Y-%m-%d %I:%M %p')
            
            # Send email to shop
            if shop.get('email'):
                send_shop_order_email(shop, validated_items, pickup_display, order_id, user)
            
            # Send email to user
            if user and user.get('email'):
                send_user_order_email(user, shop, validated_items, pickup_display, order_id)
                
        except Exception as e:
            print(f"Error sending emails: {str(e)}")
            # Don't fail the order if email fails
        
        return jsonify({
            'success': True,
            'message': 'Order placed successfully!',
            'order_id': order_id,
            'total_price': total_price
        })
        
    except Exception as e:
        print(f"Error in api_place_order: {str(e)}")
        return jsonify({
            'success': False,
            'message': 'An error occurred while placing the order'
        }), 500

def send_shop_order_email(shop, items, picking_time, order_id, user):
    """Send order notification email to shop"""
    try:
        # Get user reliability information
        reliability = db.calculate_user_reliability_score(user['user_id'])
        
        sender_email = os.getenv('EMAIL_SENDER')
        sender_password = os.getenv('EMAIL_PASSWORD')
        smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.getenv('SMTP_PORT', 587))

        msg = EmailMessage()
        msg['Subject'] = f'Time2Order - New Order #{order_id}'
        msg['From'] = sender_email
        msg['To'] = shop['email']

        total_price = sum(item['subtotal'] for item in items)
        
        order_details = f"""
Dear {shop.get('shop_owner_name', 'Shop Owner')},

You have received a new order from Time2Order!

Order Details:
- Order ID: {order_id}
- Customer: {user.get('name', 'N/A')} ({user.get('phone_number', 'N/A')})
- Pickup Time: {picking_time}

Items Ordered:
"""
        
        for item in items:
            product = item['product']
            order_details += f"- {product['product_name']} (Qty: {item['quantity']}) - ₹{item['subtotal']:.2f}\n"
        
        order_details += f"\nTotal Amount: ₹{total_price:.2f}\n\n"
        order_details += "Please prepare the order for the specified pickup time.\n\n"
        order_details += "Best regards,\nThe Time2Order Team"

        msg.set_content(order_details)

        with smtplib.SMTP_SSL(smtp_server, smtp_port) as server:
            server.login(sender_email, sender_password)
            server.send_message(msg)
                    
    except Exception as e:
        print(f"Failed to send shop order email: {str(e)}")

def send_user_order_email(user, shop, items, pickup_time, order_id):
    """Send order confirmation email to user"""
    try:
        sender_email = os.getenv('EMAIL_SENDER')
        sender_password = os.getenv('EMAIL_PASSWORD')
        smtp_server = os.getenv('SMTP_SERVER', 'smtp.gmail.com')
        smtp_port = int(os.getenv('SMTP_PORT', 587))

        msg = EmailMessage()
        msg['Subject'] = f'Time2Order - Order Confirmation #{order_id}'
        msg['From'] = sender_email
        msg['To'] = user['email']

        total_price = sum(item['subtotal'] for item in items)
        
        order_details = f"""
Dear {user.get('name', 'Customer')},

Thank you for your order at Time2Order!

Order Details:
- Order ID: {order_id}
- Shop: {shop['shop_name']}
- Shop Address: {shop['shop_address']}, {shop['pincode']}
- Shop Phone: {shop['mobile_number']}
- Pickup Time: {pickup_time}

Items Ordered:
"""
        
        for item in items:
            product = item['product']
            order_details += f"- {product['product_name']} (Qty: {item['quantity']}) - ₹{item['subtotal']:.2f}\n"
        
        order_details += f"\nTotal Amount: ₹{total_price:.2f}\n\n"
        order_details += "You can view your order details in your account at Time2Order.\n\n"
        order_details += "Best regards,\nThe Time2Order Team"

        msg.set_content(order_details)

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(sender_email, sender_password)
            server.send_message(msg)
            
        
    except Exception as e:
        print(f"Failed to send user order email: {str(e)}")

# Test features route
@app.route('/test-features')
def test_features():
    """Test page for chat history and complaint system"""
    return render_template('test_features.html')

@app.route('/api/complaints/user', methods=['GET'])
def get_user_complaints():
    """Get complaints for the current user"""
    try:
        user_id = session.get('user_id')
        
        # If user is not logged in, return empty list
        if not user_id:
            return jsonify({
                'success': True,
                'complaints': [],
                'message': 'Please log in to view complaints'
            })
        
        complaints = db.get_user_complaints(user_id)
        
        # Format the response
        formatted_complaints = []
        if complaints:
            for complaint in complaints:
                formatted_complaints.append({
                    'id': complaint.get('complaint_id', complaint.get('id')),
                    'order_id': complaint.get('order_id'),
                    'details': complaint.get('details', ''),
                    'status': complaint.get('status', 'Open'),
                    'priority': complaint.get('priority', 'medium'),
                    'created_at': complaint['submitted_at'].isoformat() if complaint.get('submitted_at') else complaint.get('created_at', ''),
                    'updated_at': complaint.get('last_activity', '')
                })
        
        return jsonify({
            'success': True,
            'complaints': formatted_complaints,
            'total_complaints': len(formatted_complaints),
            'message': 'No complaints found' if len(formatted_complaints) == 0 else f'Found {len(formatted_complaints)} complaints'
        })
        
    except Exception as e:
        print(f"Error getting user complaints: {e}")
        return jsonify({
            'success': False,
            'message': f'Failed to load complaints: {str(e)}'
        }), 500

@app.route('/api/tickets/user', methods=['GET'])
def get_user_tickets_api():
    """Get tickets for the current user with enhanced filtering"""
    try:
        user_id = session.get('user_id')
        
        if not user_id:
            return jsonify({
                'success': True,
                'tickets': [],
                'message': 'Please log in to view tickets'
            })
        
        # Get filter parameters
        status_filter = request.args.get('status', '').strip()
        limit = int(request.args.get('limit', '10'))
        
        complaints = db.get_user_complaints(user_id)
        
        # Apply status filter if specified
        if status_filter:
            complaints = [c for c in complaints if c.get('status', '').lower() == status_filter.lower()]
        
        # Format the response with enhanced data
        formatted_tickets = []
        if complaints:
            for complaint in complaints[:limit]:
                # Get message count for this ticket
                messages = db.get_complaint_messages(complaint.get('complaint_id', complaint.get('id')))
                message_count = len(messages) if messages else 1
                
                formatted_tickets.append({
                    'id': complaint.get('complaint_id', complaint.get('id')),
                    'order_id': complaint.get('order_id'),
                    'details': complaint.get('details', ''),
                    'status': complaint.get('status', 'Open'),
                    'priority': complaint.get('priority', 'medium'),
                    'created_at': complaint['submitted_at'].isoformat() if complaint.get('submitted_at') else complaint.get('created_at', ''),
                    'updated_at': complaint.get('last_activity', ''),
                    'message_count': message_count,
                    'can_close': complaint.get('status', '').lower() not in ['closed', 'resolved'],
                    'can_reopen': complaint.get('status', '').lower() in ['closed', 'resolved']
                })
        
        return jsonify({
            'success': True,
            'tickets': formatted_tickets,
            'total_tickets': len(formatted_tickets),
            'filtered_by': status_filter if status_filter else 'all',
            'message': 'No tickets found' if len(formatted_tickets) == 0 else f'Found {len(formatted_tickets)} tickets'
        })
        
    except Exception as e:
        print(f"Error getting user tickets: {e}")
        return jsonify({
            'success': False,
            'message': f'Failed to load tickets: {str(e)}'
        }), 500

@app.route('/api/tickets/<ticket_id>', methods=['GET'])
def get_ticket_details_api(ticket_id):
    """Get detailed information about a specific ticket"""
    try:
        user_id = session.get('user_id')
        
        if not user_id:
            return jsonify({
                'success': False,
                'message': 'Please log in to view ticket details'
            }), 401
        
        ticket = db.get_complaint_details(ticket_id, user_id)
        
        if not ticket:
            return jsonify({
                'success': False,
                'message': 'Ticket not found'
            }), 404
        
        # Get conversation thread
        messages = db.get_complaint_messages(ticket_id)
        formatted_messages = []
        
        if messages:
            for msg in messages:
                formatted_messages.append({
                    'content': msg.get('message', ''),
                    'sender_type': msg.get('sender_type', 'user'),
                    'sender_id': msg.get('sender_id'),
                    'created_at': msg.get('created_at').isoformat() if msg.get('created_at') else None
                })
        
        return jsonify({
            'success': True,
            'ticket': {
                'id': ticket.get('complaint_id', ticket.get('id')),
                'order_id': ticket.get('order_id'),
                'details': ticket.get('details', ''),
                'status': ticket.get('status', 'Open'),
                'priority': ticket.get('priority', 'medium'),
                'created_at': ticket['submitted_at'].isoformat() if ticket.get('submitted_at') else ticket.get('created_at', ''),
                'updated_at': ticket.get('last_activity', ''),
                'messages': formatted_messages,
                'can_close': ticket.get('status', '').lower() not in ['closed', 'resolved'],
                'can_reopen': ticket.get('status', '').lower() in ['closed', 'resolved']
            }
        })
        
    except Exception as e:
        print(f"Error getting ticket details: {e}")
        return jsonify({
            'success': False,
            'message': f'Failed to load ticket details: {str(e)}'
        }), 500

@app.route('/api/tickets/<ticket_id>/update', methods=['POST'])
def update_ticket_api(ticket_id):
    """Update ticket with new information or status changes"""
    try:
        user_id = session.get('user_id')
        
        if not user_id:
            return jsonify({
                'success': False,
                'message': 'Please log in to update tickets'
            }), 401
        
        data = request.get_json()
        action = data.get('action', '').lower()
        content = data.get('content', '').strip()
        
        # Verify user owns this ticket
        ticket = db.get_complaint_details(ticket_id, user_id)
        if not ticket:
            return jsonify({
                'success': False,
                'message': 'Ticket not found'
            }), 404
        
        success = False
        message = ""
        
        if action == 'add_message' and content:
            # Add a message to the ticket
            success = db.add_complaint_message(ticket_id, 'user', user_id, content)
            message = 'Message added successfully' if success else 'Failed to add message'
            
        elif action == 'close':
            # Close the ticket
            if ticket.get('status', '').lower() not in ['closed', 'resolved']:
                success = db.update_complaint_status(ticket_id, 'Closed', 'Closed by customer via API')
                if success:
                    db.add_complaint_message(ticket_id, 'user', user_id, content or 'Ticket closed by customer')
                message = 'Ticket closed successfully' if success else 'Failed to close ticket'
            else:
                return jsonify({'success': False, 'message': 'Ticket is already closed'})
                
        elif action == 'reopen':
            # Reopen the ticket
            if ticket.get('status', '').lower() in ['closed', 'resolved']:
                success = db.update_complaint_status(ticket_id, 'Open', 'Reopened by customer via API')
                if success:
                    db.add_complaint_message(ticket_id, 'user', user_id, content or 'Ticket reopened by customer')
                message = 'Ticket reopened successfully' if success else 'Failed to reopen ticket'
            else:
                return jsonify({'success': False, 'message': 'Ticket is already open'})
                
        elif action == 'escalate':
            # Escalate the ticket
            if ticket.get('status', '').lower() not in ['closed', 'resolved']:
                success = db.update_complaint_priority(ticket_id, 'high')
                if success:
                    db.update_complaint_status(ticket_id, 'In Progress', 'Escalated by customer via API')
                    db.add_complaint_message(ticket_id, 'user', user_id, content or 'Ticket escalated by customer - requires urgent attention')
                message = 'Ticket escalated successfully' if success else 'Failed to escalate ticket'
            else:
                return jsonify({'success': False, 'message': 'Cannot escalate closed tickets'})
        else:
            return jsonify({
                'success': False,
                'message': 'Invalid action or missing content'
            }), 400
        
        if success:
            return jsonify({
                'success': True,
                'message': message
            })
        else:
            return jsonify({
                'success': False,
                'message': message
            }), 500
            
    except Exception as e:
        print(f"Error updating ticket: {e}")
        return jsonify({
            'success': False,
            'message': f'Failed to update ticket: {str(e)}'
        }), 500

@app.route('/api/user/orders/recent', methods=['GET'])
def get_user_recent_orders():
    """Get recent orders for notification monitoring"""
    try:
        user_id = session.get('user_id')
        if not user_id:
            return jsonify({
                'success': False,
                'message': 'Not authenticated'
            }), 401
        
        # Get user's recent orders (last 5 orders or orders from last 7 days)
        orders = db.get_user_orders(user_id, limit=5)
        
        if not orders:
            return jsonify({
                'success': True,
                'orders': []
            })
        
        # Format orders for notification system
        formatted_orders = []
        for order in orders:
            formatted_orders.append({
                'order_id': order.get('order_id'),
                'status': order.get('status', '').lower(),
                'shop_name': order.get('shop_name', ''),
                'order_date': order.get('order_date', ''),
                'total_amount': order.get('total_amount', 0),
                'picking_time': order.get('picking_time', '')
            })
        
        return jsonify({
            'success': True,
            'orders': formatted_orders
        })
        
    except Exception as e:
        print(f"Error getting recent orders: {e}")
        return jsonify({
            'success': False,
            'message': 'Error fetching orders'
        }), 500

@app.route('/api/user/status', methods=['GET'])
def get_user_status():
    """Get current user login status"""
    try:
        user_id = session.get('user_id')
        if user_id:
            user = db.get_user_by_id(user_id)
            if user:
                return jsonify({
                    'logged_in': True,
                    'user_id': user_id,
                    'username': user.get('username', '')
                })
        
        return jsonify({
            'logged_in': False
        })
        
    except Exception as e:
        print(f"Error checking user status: {e}")
        return jsonify({
            'logged_in': False
        })

@app.route('/notification-demo')
def notification_demo():
    """Demo page for order notification system"""
    return render_template('notification_demo.html')

@app.route('/reliability-demo')
def reliability_demo():
    """Demo page for user reliability system"""
    return render_template('reliability_demo.html')

# =================== USER RELIABILITY API ROUTES ===================

@app.route('/api/user/reliability', methods=['GET'])
def get_user_reliability():
    """Get current user's reliability score and pickup history"""
    user_id = session.get('user_id')
    if not user_id:
        return jsonify({'success': False, 'message': 'User not logged in'}), 401
    
    try:
        eligibility = db.check_user_order_eligibility(user_id)
        history = db.get_user_pickup_history(user_id, 10)
        
        return jsonify({
            'success': True,
            'eligibility': eligibility,
            'history': history
        })
    except Exception as e:
        print(f"Error fetching user reliability: {e}")
        return jsonify({'success': False, 'message': 'Error fetching reliability data'}), 500

@app.route('/api/order/<int:order_id>/status', methods=['POST'])
def update_order_status(order_id):
    """Update order pickup status (for shop owners)"""
    # This would typically require shop owner authentication
    # For now, we'll check if user is logged in
    if 'user_id' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    try:
        data = request.get_json()
        status = data.get('status')  # 'picked_up', 'not_picked_up', 'expired'
        
        if status not in ['picked_up', 'not_picked_up', 'expired', 'completed']:
            return jsonify({'success': False, 'message': 'Invalid status'}), 400
        
        success = db.update_order_pickup_status(order_id, status)
        
        if success:
            return jsonify({'success': True, 'message': f'Order status updated to {status}'})
        else:
            return jsonify({'success': False, 'message': 'Failed to update order status'}), 500
            
    except Exception as e:
        print(f"Error updating order status: {e}")
        return jsonify({'success': False, 'message': 'Error updating order status'}), 500

if __name__ == '__main__':
    # Run the Flask app with Flask's built-in development server
    app.run(host='0.0.0.0', port=5000, debug=True)
