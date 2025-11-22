import os
from datetime import datetime, timedelta, date
from flask import Flask, render_template, request, redirect, url_for, flash
import mysql.connector
from mysql.connector import Error
from dotenv import load_dotenv

# Load environment variables from .env if present
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'dev-secret-key')

# DB config from env with sensible defaults
DB_CONFIG = {
    'host': os.getenv('DB_HOST', 'localhost'),
    'user': os.getenv('DB_USER', 'root'),
    'password': os.getenv('DB_PASSWORD', ''),
    'database': os.getenv('DB_NAME', 'expense_tracker')
}

def get_db():
    try:
        conn = mysql.connector.connect(**DB_CONFIG)
        return conn
    except Error as e:
        print(f"Error connecting to MySQL: {e}")
        return None

def init_db():
    """Create database and table if not present."""
    try:
        # create DB if not exists
        conn = mysql.connector.connect(
            host=DB_CONFIG['host'],
            user=DB_CONFIG['user'],
            password=DB_CONFIG['password']
        )
        cursor = conn.cursor()
        cursor.execute(f"CREATE DATABASE IF NOT EXISTS {DB_CONFIG['database']}")
        cursor.close()
        conn.close()

        # create table
        conn = get_db()
        if conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS expenses (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    date DATE NOT NULL,
                    category VARCHAR(50) NOT NULL,
                    description VARCHAR(255) NOT NULL,
                    amount DECIMAL(10, 2) NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.commit()
            cursor.close()
            conn.close()
            print("Database initialized successfully!")
    except Error as e:
        print(f"Error initializing database: {e}")

@app.route('/')
def index():
    conn = get_db()
    if not conn:
        flash('Database unavailable', 'error')
        return render_template('index.html',
                               expenses=[], total=0.0, month_total=0.0, week_total=0.0,
                               count=0, category_data=[], today=datetime.now().strftime('%Y-%m-%d'),
                               current_date=datetime.now().strftime('%B %d, %Y'),
                               month_change=0.0, avg_per_day=0.0)

    try:
        cursor = conn.cursor()
        cursor.execute('SELECT id, date, category, description, amount FROM expenses ORDER BY date DESC, id DESC')
        expenses = cursor.fetchall()

        # total
        cursor.execute('SELECT SUM(amount) FROM expenses')
        total = float(cursor.fetchone()[0] or 0.0)

        # this month
        current_month = datetime.now().strftime('%Y-%m')
        cursor.execute("SELECT SUM(amount) FROM expenses WHERE DATE_FORMAT(date, '%Y-%m') = %s", (current_month,))
        month_total = float(cursor.fetchone()[0] or 0.0)

        # last month
        last_month = (datetime.now().replace(day=1) - timedelta(days=1)).strftime('%Y-%m')
        cursor.execute("SELECT SUM(amount) FROM expenses WHERE DATE_FORMAT(date, '%Y-%m') = %s", (last_month,))
        last_month_total = float(cursor.fetchone()[0] or 0.0)

        month_change = ((month_total - last_month_total) / last_month_total * 100) if last_month_total > 0 else 0.0

        # this week
        week_ago = (datetime.now() - timedelta(days=7)).strftime('%Y-%m-%d')
        cursor.execute('SELECT SUM(amount) FROM expenses WHERE date >= %s', (week_ago,))
        week_total = float(cursor.fetchone()[0] or 0.0)

        # count & avg/day
        cursor.execute('SELECT COUNT(*) FROM expenses')
        count = cursor.fetchone()[0] or 0

        cursor.execute('SELECT MIN(date) FROM expenses')
        first_date_row = cursor.fetchone()[0]
        if first_date_row:
            if isinstance(first_date_row, datetime):
                first_date = first_date_row.date()
            elif isinstance(first_date_row, date):
                first_date = first_date_row
            else:
                first_date = datetime.strptime(str(first_date_row), '%Y-%m-%d').date()
            days = (datetime.now().date() - first_date).days + 1
            avg_per_day = round((count / days), 1) if days > 0 else 0.0
        else:
            avg_per_day = 0.0

        # categories
        cursor.execute('SELECT category, SUM(amount) FROM expenses GROUP BY category ORDER BY SUM(amount) DESC')
        categories = cursor.fetchall()
        category_data = []
        for cat, amt in categories:
            percent = (float(amt) / total * 100) if total > 0 else 0.0
            category_data.append((cat, float(amt), percent))

        cursor.close()
        conn.close()
    except Error as e:
        try:
            cursor.close()
        except:
            pass
        try:
            conn.close()
        except:
            pass
        flash(f'Database error: {e}', 'error')
        return redirect(url_for('index'))

    return render_template('index.html',
                           expenses=expenses,
                           total=total,
                           month_total=month_total,
                           week_total=week_total,
                           count=count,
                           category_data=category_data,
                           today=datetime.now().strftime('%Y-%m-%d'),
                           current_date=datetime.now().strftime('%B %d, %Y'),
                           month_change=month_change,
                           avg_per_day=avg_per_day)

@app.route('/add', methods=['POST'])
def add_expense():
    date_val = request.form.get('date')
    category = request.form.get('category')
    description = request.form.get('description')
    try:
        amount = float(request.form.get('amount', '0'))
    except ValueError:
        flash('Invalid amount', 'error')
        return redirect(url_for('index'))

    conn = get_db()
    if not conn:
        flash('Database connection error!', 'error')
        return redirect(url_for('index'))

    try:
        cursor = conn.cursor()
        cursor.execute('INSERT INTO expenses (date, category, description, amount) VALUES (%s, %s, %s, %s)',
                       (date_val, category, description, amount))
        conn.commit()
        cursor.close()
        conn.close()
        flash('Expense added successfully!', 'success')
    except Error as e:
        try:
            cursor.close()
            conn.close()
        except:
            pass
        flash(f'Error adding expense: {e}', 'error')

    return redirect(url_for('index'))

@app.route('/delete/<int:id>', methods=['POST'])
def delete_expense(id):
    conn = get_db()
    if not conn:
        flash('Database connection error!', 'error')
        return redirect(url_for('index'))

    try:
        cursor = conn.cursor()
        cursor.execute('DELETE FROM expenses WHERE id = %s', (id,))
        conn.commit()
        cursor.close()
        conn.close()
        flash('Expense deleted successfully!', 'success')
    except Error as e:
        try:
            cursor.close()
            conn.close()
        except:
            pass
        flash(f'Error deleting expense: {e}', 'error')

    return redirect(url_for('index'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True)
