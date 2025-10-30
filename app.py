import os
from datetime import datetime
from urllib.parse import quote_plus

from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_mail import Mail, Message
from flask_sock import Sock
from pymongo import MongoClient
from werkzeug.security import generate_password_hash, check_password_hash
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-secret')

# MongoDB setup
MONGO_URI = os.getenv('MONGO_URI', 'mongodb://localhost:27017')
MONGO_DB = os.getenv('MONGO_DB', 'contact_app')
client = MongoClient(MONGO_URI)
db = client[MONGO_DB]
users_col = db['users']
contacts_col = db['contacts']

# Email setup
app.config.update(
    MAIL_SERVER=os.getenv('MAIL_SERVER', 'smtp.gmail.com'),
    MAIL_PORT=int(os.getenv('MAIL_PORT', '587')),
    MAIL_USE_TLS=os.getenv('MAIL_USE_TLS', 'true').lower() == 'true',
    MAIL_USE_SSL=os.getenv('MAIL_USE_SSL', 'false').lower() == 'true',
    MAIL_USERNAME=os.getenv('MAIL_USERNAME'),
    MAIL_PASSWORD=os.getenv('MAIL_PASSWORD'),
    MAIL_DEFAULT_SENDER=os.getenv('MAIL_DEFAULT_SENDER', os.getenv('MAIL_USERNAME', 'noreply@example.com')),
)
mail = Mail(app)

# WebSocket setup
sock = Sock(app)

# Token serializer for password resets
serializer = URLSafeTimedSerializer(app.config['SECRET_KEY'])
SECURITY_PASSWORD_SALT = os.getenv('SECURITY_PASSWORD_SALT', 'change-this-salt')


def login_required(f):
    from functools import wraps

    @wraps(f)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return wrapper


@app.route('/')
def index():
    if 'user_id' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        if not username or not email or not password:
            flash('All fields are required', 'error')
            return render_template('register.html')
        if users_col.find_one({'$or': [{'username': username}, {'email': email}]}):
            flash('Username or email already exists', 'error')
            return render_template('register.html')
        users_col.insert_one({
            'username': username,
            'email': email,
            'password_hash': generate_password_hash(password),
            'created_at': datetime.utcnow()
        })
        flash('Registration successful. Please login.', 'success')
        return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        user = users_col.find_one({'username': username})
        if not user or not check_password_hash(user.get('password_hash', ''), password):
            flash('Invalid username or password', 'error')
            return render_template('login.html')
        session['user_id'] = str(user['_id'])
        session['username'] = user['username']
        flash('Logged in successfully', 'success')
        return redirect(url_for('dashboard'))
    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Logged out', 'info')
    return redirect(url_for('login'))


@app.route('/forgot', methods=['GET', 'POST'])
def forgot():
    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        user = users_col.find_one({'email': email})
        if not user:
            flash('If the email exists, a reset link will be sent', 'info')
            return redirect(url_for('login'))
        token = serializer.dumps(email, salt=SECURITY_PASSWORD_SALT)
        reset_link = url_for('reset_password', token=token, _external=True)
        try:
            msg = Message('Password Reset', recipients=[email])
            msg.body = f'Click the link to reset your password: {reset_link}\nThis link expires in 1 hour.'
            mail.send(msg)
            flash('Reset link sent to your email', 'success')
        except Exception as e:
            flash(f'Failed to send email: {e}', 'error')
        return redirect(url_for('login'))
    return render_template('forgot.html')


@app.route('/reset/<token>', methods=['GET', 'POST'])
def reset_password(token):
    try:
        email = serializer.loads(token, salt=SECURITY_PASSWORD_SALT, max_age=3600)
    except SignatureExpired:
        flash('The reset link has expired.', 'error')
        return redirect(url_for('forgot'))
    except BadSignature:
        flash('Invalid reset token.', 'error')
        return redirect(url_for('forgot'))

    if request.method == 'POST':
        password = request.form.get('password', '')
        if not password:
            flash('Password is required', 'error')
            return render_template('reset.html')
        users_col.update_one({'email': email}, {'$set': {'password_hash': generate_password_hash(password)}})
        flash('Password updated. Please login.', 'success')
        return redirect(url_for('login'))

    return render_template('reset.html')


@app.route('/dashboard', methods=['GET', 'POST'])
@login_required
def dashboard():
    if request.method == 'POST':
        mobile = request.form.get('mobile', '').strip()
        email = request.form.get('email', '').strip().lower()
        address = request.form.get('address', '').strip()
        registration_number = request.form.get('registration_number', '').strip()
        if not registration_number:
            flash('Registration number is required', 'error')
        else:
            contacts_col.update_one(
                {'registration_number': registration_number},
                {'$set': {
                    'username': session.get('username'),
                    'mobile': mobile,
                    'email': email,
                    'address': address,
                    'registration_number': registration_number,
                    'updated_at': datetime.utcnow()
                }, '$setOnInsert': {
                    'created_at': datetime.utcnow()
                }},
                upsert=True
            )
            flash('Contact saved', 'success')
            return redirect(url_for('dashboard'))

    query = request.args.get('q', '').strip()
    found = None
    if query:
        found = contacts_col.find_one({'registration_number': query})
        if not found:
            flash('No contact found for that registration number', 'info')
    return render_template('dashboard.html', found=found)


# Simple WebSocket echo server
@sock.route('/ws')
def ws_echo(ws):
    while True:
        data = ws.receive()
        if data is None:
            break
        ws.send(f"Echo: {data}")


@app.route('/websocket-demo')
def websocket_demo():
    return render_template('websocket.html')


if __name__ == '__main__':
    # For standard Flask dev server (HTTP only)
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', '5000')), debug=True)
