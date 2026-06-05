import sqlite3
from functools import wraps
from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, g
)
from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db, init_db

app = Flask(__name__)
app.secret_key = 'bilimadrus-secret-key-2026'


@app.template_filter('format_date')
def format_date_filter(value, fmt='%d.%m.%Y'):
    if not value:
        return ''
    if isinstance(value, str):
        try:
            from datetime import datetime
            dt = datetime.strptime(value[:19], '%Y-%m-%d %H:%M:%S')
            return dt.strftime(fmt)
        except (ValueError, TypeError):
            try:
                dt = datetime.strptime(value[:10], '%Y-%m-%d')
                return dt.strftime(fmt)
            except (ValueError, TypeError):
                return value
    return value.strftime(fmt)


# ==================== HELPERS ====================

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.url))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            return redirect(url_for('login', next=request.url))
        if session.get('role') != 'admin':
            return 'Доступ запрещён', 403
        return f(*args, **kwargs)
    return decorated_function


def get_current_user():
    if 'user_id' not in session:
        return None
    db = get_db()
    user = db.execute("SELECT * FROM users WHERE id = ?", (session['user_id'],)).fetchone()
    db.close()
    return user


@app.context_processor
def inject_current_user():
    return dict(current_user=get_current_user())


@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()


# ==================== PUBLIC ROUTES ====================

@app.route('/')
def index():
    db = get_db()
    top_institutions = db.execute('''
        SELECT i.*, COALESCE(AVG(r.rating), 0) as avg_rating
        FROM institutions i
        LEFT JOIN reviews r ON r.institution_id = i.id AND r.is_approved = 1
        GROUP BY i.id
        ORDER BY avg_rating DESC
        LIMIT 6
    ''').fetchall()
    latest_news = db.execute("SELECT * FROM news ORDER BY created_at DESC LIMIT 3").fetchall()
    stats = {
        'university_count': db.execute("SELECT COUNT(*) FROM institutions WHERE type='university'").fetchone()[0],
        'college_count': db.execute("SELECT COUNT(*) FROM institutions WHERE type='college'").fetchone()[0],
        'profession_count': db.execute("SELECT COUNT(*) FROM professions").fetchone()[0],
        'student_count': db.execute("SELECT COUNT(*) FROM users WHERE role='user'").fetchone()[0],
    }
    db.close()
    return render_template('index.html', top_institutions=top_institutions, latest_news=latest_news, stats=stats)


@app.route('/catalog')
def catalog():
    db = get_db()

    query = "SELECT i.*, COALESCE(AVG(r.rating), 0) as avg_rating FROM institutions i LEFT JOIN reviews r ON r.institution_id = i.id AND r.is_approved = 1"
    conditions = []
    params = []

    inst_type = request.args.get('type', '')
    city = request.args.get('city', '')
    min_cost = request.args.get('min_cost', '')
    max_cost = request.args.get('max_cost', '')
    min_ent = request.args.get('min_ent', '')
    max_ent = request.args.get('max_ent', '')
    has_grant = request.args.get('has_grant', '')
    profession_id = request.args.get('profession_id', '')
    q = request.args.get('q', '')

    if inst_type:
        conditions.append("i.type = ?")
        params.append(inst_type)
    if city:
        conditions.append("i.city = ?")
        params.append(city)
    if min_cost:
        conditions.append("i.tuition_cost >= ?")
        params.append(int(min_cost))
    if max_cost:
        conditions.append("i.tuition_cost <= ?")
        params.append(int(max_cost))
    if min_ent:
        conditions.append("i.min_ent_score >= ?")
        params.append(int(min_ent))
    if max_ent:
        conditions.append("i.min_ent_score <= ?")
        params.append(int(max_ent))
    if has_grant:
        conditions.append("i.has_grant = 1")
    if profession_id:
        conditions.append("i.id IN (SELECT institution_id FROM institution_professions WHERE profession_id = ?)")
        params.append(int(profession_id))
    if q:
        conditions.append("(i.name LIKE ? OR i.description LIKE ? OR i.city LIKE ?)")
        search = f'%{q}%'
        params.extend([search, search, search])

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " GROUP BY i.id ORDER BY i.name"

    institutions = db.execute(query, params).fetchall()
    professions = db.execute("SELECT * FROM professions ORDER BY category, name").fetchall()
    cities = db.execute("SELECT DISTINCT city FROM institutions ORDER BY city").fetchall()

    filters = {
        'type': inst_type, 'city': city, 'min_cost': min_cost, 'max_cost': max_cost,
        'min_ent': min_ent, 'max_ent': max_ent, 'has_grant': has_grant,
        'profession_id': profession_id, 'q': q,
    }

    db.close()
    return render_template('catalog.html', institutions=institutions, professions=professions,
                           cities=cities, filters=filters, institution_type=inst_type)


@app.route('/institution/<int:id>')
def institution_detail(id):
    db = get_db()
    institution = db.execute("SELECT * FROM institutions WHERE id = ?", (id,)).fetchone()
    if not institution:
        db.close()
        return 'Учреждение не найдено', 404

    professions = db.execute('''
        SELECT p.* FROM professions p
        JOIN institution_professions ip ON ip.profession_id = p.id
        WHERE ip.institution_id = ?
        ORDER BY p.category, p.name
    ''', (id,)).fetchall()

    reviews = db.execute('''
        SELECT r.*, u.username FROM reviews r
        JOIN users u ON u.id = r.user_id
        WHERE r.institution_id = ? AND r.is_approved = 1
        ORDER BY r.created_at DESC
    ''', (id,)).fetchall()

    avg_row = db.execute(
        "SELECT COALESCE(AVG(rating), 0) as avg_rating, COUNT(*) as cnt FROM reviews WHERE institution_id = ? AND is_approved = 1",
        (id,)
    ).fetchone()
    avg_rating = round(avg_row['avg_rating'], 1)
    review_count = avg_row['cnt']

    is_favorite = False
    if 'user_id' in session:
        fav = db.execute("SELECT id FROM favorites WHERE user_id = ? AND institution_id = ?",
                         (session['user_id'], id)).fetchone()
        is_favorite = fav is not None

    all_institutions = db.execute("SELECT id, name FROM institutions ORDER BY name").fetchall()

    db.close()
    return render_template('institution.html', institution=institution, professions=professions,
                           reviews=reviews, avg_rating=avg_rating, review_count=review_count,
                           is_favorite=is_favorite, all_institutions=all_institutions)


@app.route('/institution/<int:id>/review', methods=['POST'])
@login_required
def add_review(id):
    rating = int(request.form.get('rating', 5))
    text = request.form.get('text', '').strip()

    if rating < 1 or rating > 5:
        flash('Оценка должна быть от 1 до 5', 'error')
        return redirect(url_for('institution_detail', id=id))

    db = get_db()
    db.execute("INSERT INTO reviews (user_id, institution_id, rating, text, is_approved) VALUES (?, ?, ?, ?, 0)",
               (session['user_id'], id, rating, text))
    db.commit()
    db.close()
    flash('Ваш отзыв отправлен на модерацию', 'success')
    return redirect(url_for('institution_detail', id=id))


@app.route('/professions')
def professions_page():
    db = get_db()

    category = request.args.get('category', '')
    min_ent = request.args.get('min_ent', '')
    max_budget = request.args.get('max_budget', '')
    q = request.args.get('q', '')

    query = '''
        SELECT p.*, COUNT(DISTINCT ip.institution_id) as institution_count
        FROM professions p
        LEFT JOIN institution_professions ip ON ip.profession_id = p.id
    '''
    conditions = []
    params = []

    if category:
        conditions.append("p.category = ?")
        params.append(category)
    if q:
        conditions.append("(p.name LIKE ? OR p.description LIKE ?)")
        search = f'%{q}%'
        params.extend([search, search])

    if conditions:
        query += " WHERE " + " AND ".join(conditions)

    query += " GROUP BY p.id ORDER BY p.category, p.name"

    professions = db.execute(query, params).fetchall()
    categories = db.execute("SELECT DISTINCT category FROM professions ORDER BY category").fetchall()

    # Build institutions_by_profession dict
    institutions_by_profession = {}
    for prof in professions:
        inst_query = '''
            SELECT i.* FROM institutions i
            JOIN institution_professions ip ON ip.institution_id = i.id
            WHERE ip.profession_id = ?
        '''
        inst_conditions = []
        inst_params = [prof['id']]

        if min_ent:
            inst_conditions.append("i.min_ent_score >= ?")
            inst_params.append(int(min_ent))
        if max_budget:
            inst_conditions.append("i.tuition_cost <= ?")
            inst_params.append(int(max_budget))

        if inst_conditions:
            inst_query += " AND " + " AND ".join(inst_conditions)

        inst_query += " ORDER BY i.name"
        institutions_by_profession[prof['id']] = db.execute(inst_query, inst_params).fetchall()

    filters = {'category': category, 'min_ent': min_ent, 'max_budget': max_budget, 'q': q}

    db.close()
    return render_template('professions.html', professions=professions, categories=categories,
                           filters=filters, institutions_by_profession=institutions_by_profession)


@app.route('/quiz')
def quiz():
    db = get_db()
    questions_raw = db.execute("SELECT * FROM quiz_questions ORDER BY order_num").fetchall()
    questions = []
    for q in questions_raw:
        options = db.execute("SELECT * FROM quiz_options WHERE question_id = ? ORDER BY id", (q['id'],)).fetchall()
        questions.append({'question': q, 'options': options})
    db.close()
    return render_template('quiz.html', questions=questions)


@app.route('/quiz/result', methods=['POST'])
def quiz_result():
    db = get_db()
    category_counts = {}
    total = 0

    for key, value in request.form.items():
        if key.startswith('q_'):
            category = value
            category_counts[category] = category_counts.get(category, 0) + 1
            total += 1

    if total == 0:
        db.close()
        return redirect(url_for('quiz'))

    results = []
    for cat, count in category_counts.items():
        percentage = round((count / total) * 100)
        results.append((cat, percentage))
    results.sort(key=lambda x: x[1], reverse=True)

    top_category = results[0][0] if results else ''

    recommended_professions = db.execute(
        "SELECT * FROM professions WHERE category = ? ORDER BY name", (top_category,)
    ).fetchall()

    recommended_institutions = db.execute('''
        SELECT DISTINCT i.*, COALESCE(AVG(r.rating), 0) as avg_rating
        FROM institutions i
        JOIN institution_professions ip ON ip.institution_id = i.id
        JOIN professions p ON p.id = ip.profession_id
        LEFT JOIN reviews r ON r.institution_id = i.id AND r.is_approved = 1
        WHERE p.category = ?
        GROUP BY i.id
        ORDER BY avg_rating DESC
    ''', (top_category,)).fetchall()

    db.close()
    return render_template('quiz_result.html', results=results, top_category=top_category,
                           recommended_professions=recommended_professions,
                           recommended_institutions=recommended_institutions)


@app.route('/compare')
def compare():
    db = get_db()
    id1 = request.args.get('id1', type=int)
    id2 = request.args.get('id2', type=int)

    institution1 = None
    institution2 = None

    if id1:
        institution1 = db.execute("SELECT * FROM institutions WHERE id = ?", (id1,)).fetchone()
        if institution1:
            institution1 = dict(institution1)
            institution1['professions'] = db.execute('''
                SELECT p.* FROM professions p
                JOIN institution_professions ip ON ip.profession_id = p.id
                WHERE ip.institution_id = ?
            ''', (id1,)).fetchall()
            avg = db.execute(
                "SELECT COALESCE(AVG(rating), 0) as avg_rating, COUNT(*) as cnt FROM reviews WHERE institution_id = ? AND is_approved = 1",
                (id1,)
            ).fetchone()
            institution1['avg_rating'] = round(avg['avg_rating'], 1)
            institution1['review_count'] = avg['cnt']

    if id2:
        institution2 = db.execute("SELECT * FROM institutions WHERE id = ?", (id2,)).fetchone()
        if institution2:
            institution2 = dict(institution2)
            institution2['professions'] = db.execute('''
                SELECT p.* FROM professions p
                JOIN institution_professions ip ON ip.profession_id = p.id
                WHERE ip.institution_id = ?
            ''', (id2,)).fetchall()
            avg = db.execute(
                "SELECT COALESCE(AVG(rating), 0) as avg_rating, COUNT(*) as cnt FROM reviews WHERE institution_id = ? AND is_approved = 1",
                (id2,)
            ).fetchone()
            institution2['avg_rating'] = round(avg['avg_rating'], 1)
            institution2['review_count'] = avg['cnt']

    all_institutions = db.execute("SELECT id, name FROM institutions ORDER BY name").fetchall()
    db.close()
    return render_template('compare.html', institution1=institution1, institution2=institution2,
                           all_institutions=all_institutions)


@app.route('/favorites')
@login_required
def favorites():
    db = get_db()
    favs = db.execute('''
        SELECT i.*, COALESCE(AVG(r.rating), 0) as avg_rating
        FROM favorites f
        JOIN institutions i ON i.id = f.institution_id
        LEFT JOIN reviews r ON r.institution_id = i.id AND r.is_approved = 1
        WHERE f.user_id = ?
        GROUP BY i.id
        ORDER BY i.name
    ''', (session['user_id'],)).fetchall()
    db.close()
    return render_template('favorites.html', favorites=favs)


@app.route('/api/favorites/toggle', methods=['POST'])
@login_required
def toggle_favorite():
    data = request.get_json()
    institution_id = data.get('institution_id')
    if not institution_id:
        return jsonify({'error': 'institution_id required'}), 400

    db = get_db()
    existing = db.execute("SELECT id FROM favorites WHERE user_id = ? AND institution_id = ?",
                          (session['user_id'], institution_id)).fetchone()
    if existing:
        db.execute("DELETE FROM favorites WHERE id = ?", (existing['id'],))
        db.commit()
        db.close()
        return jsonify({'status': 'removed'})
    else:
        db.execute("INSERT INTO favorites (user_id, institution_id) VALUES (?, ?)",
                   (session['user_id'], institution_id))
        db.commit()
        db.close()
        return jsonify({'status': 'added'})


@app.route('/news')
def news_page():
    db = get_db()
    category = request.args.get('category', '')
    if category:
        news = db.execute("SELECT * FROM news WHERE category = ? ORDER BY created_at DESC", (category,)).fetchall()
    else:
        news = db.execute("SELECT * FROM news ORDER BY created_at DESC").fetchall()
    categories = ['grants', 'ent', 'open_days', 'general']
    db.close()
    return render_template('news.html', news=news, categories=categories)


@app.route('/news/<int:id>')
def news_detail(id):
    db = get_db()
    article = db.execute("SELECT * FROM news WHERE id = ?", (id,)).fetchone()
    if not article:
        db.close()
        return 'Новость не найдена', 404
    recent_news = db.execute("SELECT * FROM news WHERE id != ? ORDER BY created_at DESC LIMIT 3", (id,)).fetchall()
    db.close()
    return render_template('news_detail.html', article=article, recent_news=recent_news)


# ==================== AUTH ROUTES ====================

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        db.close()

        if user and check_password_hash(user['password_hash'], password):
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash('Вы успешно вошли в систему', 'success')
            next_url = request.args.get('next') or request.form.get('next') or url_for('index')
            return redirect(next_url)
        else:
            flash('Неверное имя пользователя или пароль', 'error')

    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        password_confirm = request.form.get('password_confirm', '')

        if not username or not email or not password:
            flash('Все поля обязательны для заполнения', 'error')
            return render_template('register.html')

        if password != password_confirm:
            flash('Пароли не совпадают', 'error')
            return render_template('register.html')

        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE username = ? OR email = ?", (username, email)).fetchone()
        if existing:
            db.close()
            flash('Пользователь с таким именем или email уже существует', 'error')
            return render_template('register.html')

        password_hash = generate_password_hash(password)
        db.execute("INSERT INTO users (username, email, password_hash, role) VALUES (?, ?, ?, 'user')",
                   (username, email, password_hash))
        db.commit()

        user = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        session['user_id'] = user['id']
        session['username'] = user['username']
        session['role'] = user['role']
        db.close()

        flash('Регистрация прошла успешно!', 'success')
        return redirect(url_for('index'))

    return render_template('register.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Вы вышли из системы', 'success')
    return redirect(url_for('index'))


# ==================== ADMIN ROUTES ====================

@app.route('/admin')
@admin_required
def admin_dashboard():
    db = get_db()
    stats = {
        'user_count': db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
        'institution_count': db.execute("SELECT COUNT(*) FROM institutions").fetchone()[0],
        'review_count': db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0],
        'news_count': db.execute("SELECT COUNT(*) FROM news").fetchone()[0],
        'pending_review_count': db.execute("SELECT COUNT(*) FROM reviews WHERE is_approved = 0").fetchone()[0],
    }
    db.close()
    return render_template('admin/dashboard.html', stats=stats)


@app.route('/admin/institutions')
@admin_required
def admin_institutions():
    db = get_db()
    institutions = db.execute("SELECT * FROM institutions ORDER BY type, name").fetchall()
    db.close()
    return render_template('admin/institutions.html', institutions=institutions)


@app.route('/admin/institutions/add', methods=['GET', 'POST'])
@admin_required
def admin_institution_add():
    db = get_db()
    try:
        if request.method == 'POST':
            name = request.form.get('name', '').strip()
            inst_type = request.form.get('type', 'university')
            city = request.form.get('city', '').strip()
            address = request.form.get('address', '').strip()
            description = request.form.get('description', '').strip()
            photo_url = request.form.get('photo_url', '').strip()
            tuition_cost = int(request.form.get('tuition_cost', 0) or 0)
            has_grant = 1 if request.form.get('has_grant') else 0
            min_ent_score = int(request.form.get('min_ent_score', 0) or 0)
            instagram = request.form.get('instagram', '').strip()
            phone = request.form.get('phone', '').strip()
            latitude = float(request.form.get('latitude', 0) or 0)
            longitude = float(request.form.get('longitude', 0) or 0)
            has_dormitory = 1 if request.form.get('has_dormitory') else 0
            dormitory_cost = int(request.form.get('dormitory_cost', 0) or 0)
            dormitory_distance = request.form.get('dormitory_distance', '').strip()
            profession_ids = request.form.getlist('profession_ids')

            cursor = db.execute('''INSERT INTO institutions
                (name, type, city, address, description, photo_url, tuition_cost, has_grant, min_ent_score,
                 instagram, phone, latitude, longitude, has_dormitory, dormitory_cost, dormitory_distance)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)''',
                (name, inst_type, city, address, description, photo_url, tuition_cost, has_grant,
                 min_ent_score, instagram, phone, latitude, longitude, has_dormitory, dormitory_cost, dormitory_distance))
            inst_id = cursor.lastrowid

            for pid in profession_ids:
                db.execute("INSERT INTO institution_professions (institution_id, profession_id) VALUES (?, ?)",
                           (inst_id, int(pid)))

            db.commit()
            flash('Учебное заведение добавлено', 'success')
            return redirect(url_for('admin_institutions'))

        professions = db.execute("SELECT * FROM professions ORDER BY category, name").fetchall()
        return render_template('admin/institution_form.html', institution=None, professions=professions,
                               selected_professions=[])
    finally:
        db.close()


@app.route('/admin/institutions/edit/<int:id>', methods=['GET', 'POST'])
@admin_required
def admin_institution_edit(id):
    db = get_db()
    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        inst_type = request.form.get('type', 'university')
        city = request.form.get('city', '').strip()
        address = request.form.get('address', '').strip()
        description = request.form.get('description', '').strip()
        photo_url = request.form.get('photo_url', '').strip()
        tuition_cost = int(request.form.get('tuition_cost', 0) or 0)
        has_grant = 1 if request.form.get('has_grant') else 0
        min_ent_score = int(request.form.get('min_ent_score', 0) or 0)
        instagram = request.form.get('instagram', '').strip()
        phone = request.form.get('phone', '').strip()
        latitude = float(request.form.get('latitude', 0) or 0)
        longitude = float(request.form.get('longitude', 0) or 0)
        has_dormitory = 1 if request.form.get('has_dormitory') else 0
        dormitory_cost = int(request.form.get('dormitory_cost', 0) or 0)
        dormitory_distance = request.form.get('dormitory_distance', '').strip()
        profession_ids = request.form.getlist('profession_ids')

        db.execute('''UPDATE institutions SET
            name=?, type=?, city=?, address=?, description=?, photo_url=?, tuition_cost=?, has_grant=?,
            min_ent_score=?, instagram=?, phone=?, latitude=?, longitude=?, has_dormitory=?,
            dormitory_cost=?, dormitory_distance=?
            WHERE id=?''',
            (name, inst_type, city, address, description, photo_url, tuition_cost, has_grant,
             min_ent_score, instagram, phone, latitude, longitude, has_dormitory, dormitory_cost,
             dormitory_distance, id))

        db.execute("DELETE FROM institution_professions WHERE institution_id = ?", (id,))
        for pid in profession_ids:
            db.execute("INSERT INTO institution_professions (institution_id, profession_id) VALUES (?, ?)",
                       (id, int(pid)))

        db.commit()
        db.close()
        flash('Учебное заведение обновлено', 'success')
        return redirect(url_for('admin_institutions'))

    institution = db.execute("SELECT * FROM institutions WHERE id = ?", (id,)).fetchone()
    professions = db.execute("SELECT * FROM professions ORDER BY category, name").fetchall()
    selected_professions = [row['profession_id'] for row in
                            db.execute("SELECT profession_id FROM institution_professions WHERE institution_id = ?",
                                       (id,)).fetchall()]
    db.close()
    return render_template('admin/institution_form.html', institution=institution, professions=professions,
                           selected_professions=selected_professions)


@app.route('/admin/institutions/delete/<int:id>', methods=['POST'])
@admin_required
def admin_institution_delete(id):
    db = get_db()
    db.execute("DELETE FROM institution_professions WHERE institution_id = ?", (id,))
    db.execute("DELETE FROM reviews WHERE institution_id = ?", (id,))
    db.execute("DELETE FROM favorites WHERE institution_id = ?", (id,))
    db.execute("DELETE FROM institutions WHERE id = ?", (id,))
    db.commit()
    db.close()
    flash('Учебное заведение удалено', 'success')
    return redirect(url_for('admin_institutions'))


@app.route('/admin/news')
@admin_required
def admin_news():
    db = get_db()
    news = db.execute("SELECT * FROM news ORDER BY created_at DESC").fetchall()
    db.close()
    return render_template('admin/news.html', news=news)


@app.route('/admin/news/add', methods=['GET', 'POST'])
@admin_required
def admin_news_add():
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        image_url = request.form.get('image_url', '').strip()
        category = request.form.get('category', 'general')

        db = get_db()
        db.execute("INSERT INTO news (title, content, image_url, category) VALUES (?, ?, ?, ?)",
                   (title, content, image_url, category))
        db.commit()
        db.close()
        flash('Новость добавлена', 'success')
        return redirect(url_for('admin_news'))

    return render_template('admin/news_form.html', article=None)


@app.route('/admin/news/edit/<int:id>', methods=['GET', 'POST'])
@admin_required
def admin_news_edit(id):
    db = get_db()
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        image_url = request.form.get('image_url', '').strip()
        category = request.form.get('category', 'general')

        db.execute("UPDATE news SET title=?, content=?, image_url=?, category=? WHERE id=?",
                   (title, content, image_url, category, id))
        db.commit()
        db.close()
        flash('Новость обновлена', 'success')
        return redirect(url_for('admin_news'))

    article = db.execute("SELECT * FROM news WHERE id = ?", (id,)).fetchone()
    db.close()
    return render_template('admin/news_form.html', article=article)


@app.route('/admin/news/delete/<int:id>', methods=['POST'])
@admin_required
def admin_news_delete(id):
    db = get_db()
    db.execute("DELETE FROM news WHERE id = ?", (id,))
    db.commit()
    db.close()
    flash('Новость удалена', 'success')
    return redirect(url_for('admin_news'))


@app.route('/admin/reviews')
@admin_required
def admin_reviews():
    db = get_db()
    reviews = db.execute('''
        SELECT r.*, i.name as institution_name, u.username
        FROM reviews r
        JOIN institutions i ON i.id = r.institution_id
        JOIN users u ON u.id = r.user_id
        ORDER BY r.is_approved ASC, r.created_at DESC
    ''').fetchall()
    db.close()
    return render_template('admin/reviews.html', reviews=reviews)


@app.route('/admin/reviews/approve/<int:id>', methods=['POST'])
@admin_required
def admin_review_approve(id):
    db = get_db()
    db.execute("UPDATE reviews SET is_approved = 1 WHERE id = ?", (id,))
    db.commit()
    db.close()
    flash('Отзыв одобрен', 'success')
    return redirect(url_for('admin_reviews'))


@app.route('/admin/reviews/delete/<int:id>', methods=['POST'])
@admin_required
def admin_review_delete(id):
    db = get_db()
    db.execute("DELETE FROM reviews WHERE id = ?", (id,))
    db.commit()
    db.close()
    flash('Отзыв удалён', 'success')
    return redirect(url_for('admin_reviews'))


@app.route('/admin/users')
@admin_required
def admin_users():
    db = get_db()
    users = db.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
    db.close()
    return render_template('admin/users.html', users=users)


# ==================== RUN ====================

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5007)
