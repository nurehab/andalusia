"""مستشفى الأندلسية — سموحة، الإسكندرية.

نظام مستشفى إلكتروني بسيط: أقسام، أطباء، مرضى، حجوزات، تحاليل وعمليات.
The whole backend is in this file: settings, database, helpers and routes.

    python app.py      # creates database.db on the first run and starts the site

The admin account is created automatically:  admin@gmail.com / 12345
"""
from flask import Flask, render_template, request, redirect, url_for, session, flash, abort, g
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date, timedelta
from functools import wraps
from urllib.parse import quote
import sqlite3
import secrets
import os
import re

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'andalusia-change-this-secret-key')
DATABASE = os.environ.get('DATABASE_PATH', os.path.join(BASE_DIR, 'database.db'))

# Hospital details shown in the top bar, footer and contact section. Change them here.
MAPS_QUERY = 'مستشفى الأندلسية سموحة الإسكندرية'
HOSPITAL = {
    'name': 'مستشفى الأندلسية',
    'short_name': 'الأندلسية',
    'branch': 'سموحة · الإسكندرية',
    'address': 'سموحة، الإسكندرية، مصر',
    'hotline': '19555',
    'clinic_hours': 'العيادات من السبت للخميس · 9 ص – 4 م',
    'maps_url': 'https://www.google.com/maps/search/?api=1&query=' + quote(MAPS_QUERY),
    'maps_embed': 'https://maps.google.com/maps?q=' + quote(MAPS_QUERY) + '&z=15&output=embed',
}

ADMIN_EMAIL = 'admin@gmail.com'
ADMIN_PASSWORD = '12345'
DEMO_PASSWORD = '12345'          # password of the sample doctors added on the first run
PASSWORD_MIN = 6

SLOTS = [f'{hour:02d}:{minute:02d}' for hour in range(9, 16) for minute in (0, 30)]  # 09:00 … 15:30
BOOKING_DAYS = 14                # how many working days ahead a patient can book
FRIDAY = 4                       # date.weekday() of Friday: clinics are closed

APPOINTMENT_STATUSES = {'booked': 'محجوز', 'completed': 'تم الكشف', 'cancelled': 'ملغي'}
TEST_STATUSES = {'requested': 'قيد التحليل', 'ready': 'النتيجة جاهزة'}
OPERATION_STATUSES = {'scheduled': 'مجدولة', 'done': 'تمت', 'cancelled': 'ملغاة'}
GENDERS = {'male': 'ذكر', 'female': 'أنثى'}
ARABIC_MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو',
                 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر']
ARABIC_DAYS = ['الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد']

# Icons the admin can pick for a department (Font Awesome 5 class → label).
DEPARTMENT_ICONS = {
    'fa-stethoscope': 'سماعة طبيب', 'fa-heartbeat': 'قلب', 'fa-brain': 'مخ', 'fa-bone': 'عظام',
    'fa-baby': 'أطفال', 'fa-female': 'نساء', 'fa-procedures': 'جراحة', 'fa-tooth': 'أسنان',
    'fa-eye': 'عيون', 'fa-lungs': 'صدر', 'fa-x-ray': 'أشعة', 'fa-vial': 'تحاليل',
    'fa-allergies': 'جلدية', 'fa-ambulance': 'طوارئ', 'fa-syringe': 'حقن', 'fa-user-md': 'طبيب',
}
COMMON_TESTS = ['صورة دم كاملة CBC', 'سكر صائم', 'سكر تراكمي HbA1c', 'وظائف كبد', 'وظائف كلى',
                'دهون وكوليسترول', 'تحليل بول', 'هرمون الغدة الدرقية TSH', 'فيتامين د',
                'رسم قلب ECG', 'أشعة سينية X-Ray', 'أشعة مقطعية CT', 'رنين مغناطيسي MRI', 'سونار']

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------

SCHEMA = '''
CREATE TABLE IF NOT EXISTS departments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT 'fa-stethoscope',
    created_at TEXT NOT NULL
);

-- Patients, doctors and the admin share one table; doctors also have a department.
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    role TEXT NOT NULL DEFAULT 'patient' CHECK (role IN ('patient', 'doctor', 'admin')),
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    phone TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    gender TEXT,
    date_of_birth TEXT,
    department_id INTEGER REFERENCES departments(id),
    specialization TEXT,
    bio TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS appointments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    appointment_date TEXT NOT NULL,
    appointment_time TEXT NOT NULL,
    reason TEXT,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'booked' CHECK (status IN ('booked', 'completed', 'cancelled')),
    created_at TEXT NOT NULL
);

-- A doctor's time slot can only be held by one appointment that isn't cancelled.
CREATE UNIQUE INDEX IF NOT EXISTS one_booking_per_slot
    ON appointments (doctor_id, appointment_date, appointment_time) WHERE status != 'cancelled';

CREATE TABLE IF NOT EXISTS lab_tests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'requested' CHECK (status IN ('requested', 'ready')),
    result TEXT,
    created_at TEXT NOT NULL,
    result_at TEXT
);

CREATE TABLE IF NOT EXISTS operations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    patient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    doctor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    operation_date TEXT NOT NULL,
    room TEXT,
    notes TEXT,
    status TEXT NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'done', 'cancelled')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    comment TEXT NOT NULL,
    created_at TEXT NOT NULL
);
'''

SAMPLE_DEPARTMENTS = [
    ('الباطنة العامة', 'fa-stethoscope', 'تشخيص وعلاج أمراض الجهاز الهضمي والسكر والضغط والكبد، ومتابعة الحالات المزمنة.'),
    ('القلب والأوعية الدموية', 'fa-heartbeat', 'كشف ورسم قلب وإيكو، ومتابعة مرضى الضغط والشرايين.'),
    ('المخ والأعصاب', 'fa-brain', 'علاج الصداع المزمن والصرع والجلطات وأمراض الأعصاب الطرفية.'),
    ('العظام', 'fa-bone', 'الكسور وخشونة المفاصل وإصابات الملاعب وآلام العمود الفقري.'),
    ('الأطفال وحديثي الولادة', 'fa-baby', 'متابعة نمو الأطفال والتطعيمات وعلاج أمراض الطفولة.'),
    ('النساء والتوليد', 'fa-female', 'متابعة الحمل والولادة الطبيعية والقيصرية وأمراض النساء.'),
    ('الجراحة العامة', 'fa-procedures', 'جراحات المناظير والفتق والمرارة والزائدة الدودية.'),
    ('الأسنان', 'fa-tooth', 'حشو وعلاج عصب وتركيبات وتقويم وتجميل الأسنان.'),
    ('الرمد', 'fa-eye', 'فحص النظر وعلاج المياه البيضاء والزرقاء وتصحيح الإبصار.'),
]
# (name, email, department index, specialization, bio)
SAMPLE_DOCTORS = [
    ('د. أحمد سامي', 'dr.ahmed', 0, 'استشاري الباطنة والسكر', 'خبرة 15 سنة في علاج السكر والضغط وأمراض الكبد.'),
    ('د. منى عبد الرحمن', 'dr.mona', 0, 'أخصائي الجهاز الهضمي', 'متخصصة في مناظير الجهاز الهضمي وعلاج القولون.'),
    ('د. كريم فؤاد', 'dr.karim', 1, 'استشاري أمراض القلب', 'زميل الجمعية الأوروبية للقلب، خبرة في القسطرة التشخيصية.'),
    ('د. سلمى الشريف', 'dr.salma', 1, 'أخصائي الإيكو ورسم القلب', 'متابعة مرضى قصور الشرايين والضغط المرتفع.'),
    ('د. هشام نبيل', 'dr.hesham', 2, 'استشاري المخ والأعصاب', 'علاج الصداع النصفي والصرع وتأهيل ما بعد الجلطات.'),
    ('د. ياسر منصور', 'dr.yasser', 3, 'استشاري جراحة العظام', 'تغيير المفاصل وإصابات الملاعب والمناظير.'),
    ('د. نهى جلال', 'dr.noha', 4, 'استشاري طب الأطفال', 'متابعة النمو والتغذية والتطعيمات من الولادة لحد 16 سنة.'),
    ('د. ريم عادل', 'dr.reem', 5, 'استشاري النساء والتوليد', 'متابعة الحمل عالي الخطورة والولادة الطبيعية.'),
    ('د. عمرو حلمي', 'dr.amr', 6, 'استشاري الجراحة العامة والمناظير', 'جراحات المرارة والفتق بالمنظار بأقل تدخل جراحي.'),
    ('د. دينا مصطفى', 'dr.dina', 7, 'أخصائي تقويم وتجميل الأسنان', 'تقويم شفاف وابتسامة هوليوود وعلاج أسنان الأطفال.'),
    ('د. شريف الألفي', 'dr.sherif', 8, 'استشاري طب وجراحة العيون', 'عمليات المياه البيضاء وتصحيح الإبصار بالليزر.'),
]


def get_db():
    """One connection per request, closed at the end of the request."""
    if 'db' not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute('PRAGMA foreign_keys = ON')
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop('db', None)
    if db is not None:
        db.close()


def query(sql, args=(), one=False):
    rows = get_db().execute(sql, args).fetchall()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql, args=()):
    """Run one write statement and save it."""
    db = get_db()
    cursor = db.execute(sql, args)
    db.commit()
    return cursor


def count(sql, args=()):
    return get_db().execute(sql, args).fetchone()[0]


def now_text():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def init_db():
    """Create the tables and the admin account. On the very first run also add sample departments and doctors."""
    first_run = not os.path.exists(DATABASE)
    db = sqlite3.connect(DATABASE)
    db.executescript(SCHEMA)
    if not db.execute('SELECT 1 FROM users WHERE email = ?', (ADMIN_EMAIL,)).fetchone():
        db.execute('''INSERT INTO users (role, full_name, email, phone, password_hash, created_at)
                      VALUES ('admin', 'مدير النظام', ?, '01000000000', ?, ?)''',
                   (ADMIN_EMAIL, generate_password_hash(ADMIN_PASSWORD), now_text()))
    if first_run:
        department_ids = []
        for name, icon, description in SAMPLE_DEPARTMENTS:
            cursor = db.execute('INSERT INTO departments (name, description, icon, created_at) VALUES (?, ?, ?, ?)',
                                (name, description, icon, now_text()))
            department_ids.append(cursor.lastrowid)
        password_hash = generate_password_hash(DEMO_PASSWORD)
        for number, (name, email, dept, specialization, bio) in enumerate(SAMPLE_DOCTORS, start=1):
            db.execute('''INSERT INTO users (role, full_name, email, phone, password_hash, department_id,
                                             specialization, bio, created_at)
                          VALUES ('doctor', ?, ?, ?, ?, ?, ?, ?, ?)''',
                       (name, f'{email}@andalusia.local', f'012000000{number:02d}', password_hash,
                        department_ids[dept], specialization, bio, now_text()))
    db.commit()
    db.close()


def flash_errors(errors):
    for message in errors:
        flash(message, 'error')


def form_values(*keys):
    return {key: request.form.get(key, '').strip() for key in keys}


def safe_back(default):
    """Go back to the page that sent the form, but only if it is a page of this site."""
    back = request.form.get('back', '')
    return back if back.startswith('/') and not back.startswith('//') else default


# ---------------------------------------------------------------------------
# Login, roles and CSRF
# ---------------------------------------------------------------------------

def current_user():
    if 'user' not in g:
        user_id = session.get('user_id')
        g.user = query('SELECT * FROM users WHERE id = ?', (user_id,), one=True) if user_id else None
    return g.user


def home_url(user):
    return {'admin': url_for('admin_dashboard'), 'doctor': url_for('doctor_dashboard')}.get(
        user['role'], url_for('patient_home'))


def login_required(*roles):
    """@login_required() for any logged-in user, or @login_required('admin') for some roles only."""
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = current_user()
            if user is None:
                flash('سجّل دخولك الأول عشان تكمّل.', 'error')
                return redirect(url_for('login', next=request.path))
            if roles and user['role'] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


def csrf_token():
    if 'csrf_token' not in session:
        session['csrf_token'] = secrets.token_hex(16)
    return session['csrf_token']


app.jinja_env.globals['csrf_token'] = csrf_token


@app.before_request
def check_csrf():
    if request.method == 'POST':
        token = session.get('csrf_token')
        if not token or request.form.get('csrf_token') != token:
            abort(400)


# ---------------------------------------------------------------------------
# Dates, time slots and template filters
# ---------------------------------------------------------------------------

def parse_day(text):
    try:
        return datetime.strptime((text or '')[:10], '%Y-%m-%d').date()
    except ValueError:
        return None


def booking_days():
    """The next BOOKING_DAYS working days, starting today (Fridays are skipped)."""
    days, day = [], date.today()
    while len(days) < BOOKING_DAYS:
        if day.weekday() != FRIDAY:
            days.append(day)
        day += timedelta(days=1)
    return days


def slot_is_past(day, slot):
    return datetime.combine(day, datetime.strptime(slot, '%H:%M').time()) <= datetime.now()


def taken_slots(doctor_id, day_text):
    rows = query('''SELECT appointment_time FROM appointments
                    WHERE doctor_id = ? AND appointment_date = ? AND status != 'cancelled' ''',
                 (doctor_id, day_text))
    return {row['appointment_time'] for row in rows}


def next_free_slot(doctor_id):
    for day in booking_days():
        taken = taken_slots(doctor_id, day.isoformat())
        for slot in SLOTS:
            if slot not in taken and not slot_is_past(day, slot):
                return {'date': day.isoformat(), 'time': slot}
    return None


@app.template_filter('nice_date')
def nice_date(value):
    day = parse_day(value) if isinstance(value, str) else value
    return f'{day.day} {ARABIC_MONTHS[day.month - 1]} {day.year}' if day else ''


@app.template_filter('short_date')
def short_date(value):
    day = parse_day(value) if isinstance(value, str) else value
    return f'{day.day} {ARABIC_MONTHS[day.month - 1]}' if day else ''


@app.template_filter('day_num')
def day_num(value):
    day = parse_day(value) if isinstance(value, str) else value
    return day.day if day else ''


@app.template_filter('month_name')
def month_name(value):
    day = parse_day(value) if isinstance(value, str) else value
    return ARABIC_MONTHS[day.month - 1] if day else ''


@app.template_filter('day_name')
def day_name(value):
    day = parse_day(value) if isinstance(value, str) else value
    if not day:
        return ''
    if day == date.today():
        return 'النهارده'
    if day == date.today() + timedelta(days=1):
        return 'بكرة'
    return ARABIC_DAYS[day.weekday()]


@app.template_filter('time_label')
def time_label(slot):
    try:
        hour, minute = (int(part) for part in slot.split(':'))
    except (AttributeError, ValueError):
        return slot or ''
    return f'{(hour - 1) % 12 + 1}:{minute:02d} {"ص" if hour < 12 else "م"}'


@app.template_filter('age')
def age(value):
    born = parse_day(value)
    if not born:
        return None
    today = date.today()
    return today.year - born.year - ((today.month, today.day) < (born.month, born.day))


@app.template_filter('short_name')
def short_name(name):
    words = (name or '').split()
    return ' '.join(words[:2]) if words and words[0] == 'د.' else (words[0] if words else '')


@app.template_filter('initials')
def initials(name):
    words = [word for word in (name or '').split() if not word.endswith('.')]
    return ''.join(word[0] for word in words[:2]) or '؟'


@app.context_processor
def template_values():
    return {
        'current_user': current_user(), 'HOSPITAL': HOSPITAL, 'GENDERS': GENDERS,
        'APPOINTMENT_STATUSES': APPOINTMENT_STATUSES, 'TEST_STATUSES': TEST_STATUSES,
        'OPERATION_STATUSES': OPERATION_STATUSES, 'today': date.today().isoformat(),
    }


# Doctors are always shown with their department.
DOCTOR_SQL = '''
    SELECT u.*, d.name AS department_name, d.icon AS department_icon
    FROM users u LEFT JOIN departments d ON d.id = u.department_id
    WHERE u.role = 'doctor'
'''
# Appointments are always shown with the patient, doctor and department names.
APPOINTMENT_SQL = '''
    SELECT a.*, p.full_name AS patient_name, p.phone AS patient_phone,
           doc.full_name AS doctor_name, doc.specialization, d.name AS department_name, d.icon AS department_icon
    FROM appointments a
    JOIN users p ON p.id = a.patient_id
    JOIN users doc ON doc.id = a.doctor_id
    LEFT JOIN departments d ON d.id = doc.department_id
'''
TEST_SQL = '''
    SELECT t.*, p.full_name AS patient_name, doc.full_name AS doctor_name
    FROM lab_tests t JOIN users p ON p.id = t.patient_id LEFT JOIN users doc ON doc.id = t.doctor_id
'''
OPERATION_SQL = '''
    SELECT o.*, p.full_name AS patient_name, doc.full_name AS doctor_name
    FROM operations o JOIN users p ON p.id = o.patient_id LEFT JOIN users doc ON doc.id = o.doctor_id
'''


def departments_list():
    return query('''SELECT d.*, (SELECT COUNT(*) FROM users u WHERE u.department_id = d.id AND u.role = 'doctor')
                           AS doctors_count
                    FROM departments d ORDER BY d.id''')


def rating_summary():
    row = query('SELECT COUNT(*) AS total, ROUND(AVG(rating), 1) AS average FROM feedback', one=True)
    return {'total': row['total'], 'average': row['average'] or 0}


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------

@app.route('/')
def landing():
    return render_template(
        'landing/landing.html',
        departments=departments_list(),
        doctors=query(DOCTOR_SQL + ' ORDER BY u.id LIMIT 4'),
        stats={
            'doctors': count("SELECT COUNT(*) FROM users WHERE role = 'doctor'"),
            'departments': count('SELECT COUNT(*) FROM departments'),
            'patients': count("SELECT COUNT(*) FROM users WHERE role = 'patient'"),
            'visits': count("SELECT COUNT(*) FROM appointments WHERE status = 'completed'"),
        },
        reviews=query('''SELECT fb.*, u.full_name FROM feedback fb JOIN users u ON u.id = fb.user_id
                         WHERE fb.rating >= 4 ORDER BY fb.id DESC LIMIT 3'''),
        rating=rating_summary(),
    )


@app.route('/about')
def about():
    return render_template('about/about.html', rating=rating_summary())


@app.route('/departments')
def departments():
    return render_template('departments/departments.html', departments=departments_list())


@app.route('/departments/<int:department_id>')
def department(department_id):
    item = query('SELECT * FROM departments WHERE id = ?', (department_id,), one=True) or abort(404)
    return render_template('department/department.html', department=item,
                           doctors=query(DOCTOR_SQL + ' AND u.department_id = ? ORDER BY u.full_name', (department_id,)),
                           others=query('SELECT id, name, icon FROM departments WHERE id != ? ORDER BY id', (department_id,)))


@app.route('/doctors')
def doctors():
    search = request.args.get('q', '').strip()
    department_id = request.args.get('department', type=int)
    sql, args = DOCTOR_SQL, []
    if search:
        sql += ' AND (u.full_name LIKE ? OR u.specialization LIKE ? OR d.name LIKE ?)'
        args += [f'%{search}%'] * 3
    if department_id:
        sql += ' AND u.department_id = ?'
        args.append(department_id)
    return render_template('doctors/doctors.html', doctors=query(sql + ' ORDER BY d.id, u.full_name', args),
                           departments=departments_list(), search=search, department_id=department_id)


@app.route('/doctors/<int:doctor_id>')
def doctor_profile(doctor_id):
    doctor = query(DOCTOR_SQL + ' AND u.id = ?', (doctor_id,), one=True) or abort(404)
    return render_template(
        'doctor_profile/doctor_profile.html', doctor=doctor, next_slot=next_free_slot(doctor_id),
        visits=count("SELECT COUNT(*) FROM appointments WHERE doctor_id = ? AND status = 'completed'", (doctor_id,)),
        colleagues=query(DOCTOR_SQL + ' AND u.department_id = ? AND u.id != ? LIMIT 3', (doctor['department_id'], doctor_id)),
    )


# ---------------------------------------------------------------------------
# Accounts
# ---------------------------------------------------------------------------

def check_person(form, password=None, need_password=False):
    """Validation shared by registration, the profile page and the admin's doctor form."""
    errors = []
    if not 3 <= len(form['full_name']) <= 80:
        errors.append('اكتب الاسم بالكامل (من 3 إلى 80 حرفًا).')
    if 'email' in form and not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', form['email']):
        errors.append('اكتب بريدًا إلكترونيًا صحيحًا.')
    if not re.fullmatch(r'01[0-9]{9}', form['phone']):
        errors.append('رقم الموبايل 11 رقم ويبدأ بـ 01.')
    if 'gender' in form and form['gender'] not in GENDERS:
        errors.append('اختار النوع.')
    if 'date_of_birth' in form:
        born = parse_day(form['date_of_birth'])
        if not born or born >= date.today() or born.year < 1900:
            errors.append('اكتب تاريخ ميلاد صحيح.')
    if (need_password or password) and len(password or '') < PASSWORD_MIN:
        errors.append(f'كلمة المرور {PASSWORD_MIN} حروف أو أرقام على الأقل.')
    return errors


@app.route('/register', methods=['GET', 'POST'])
def register():
    if current_user():
        return redirect(home_url(current_user()))
    form = form_values('full_name', 'email', 'phone', 'gender', 'date_of_birth')

    if request.method == 'POST':
        password = request.form.get('password', '')
        errors = check_person(form, password, need_password=True)
        if not errors and password != request.form.get('password_confirm', ''):
            errors.append('كلمتا المرور مش متطابقتين.')
        if not errors:
            try:
                execute('''INSERT INTO users (role, full_name, email, phone, password_hash, gender, date_of_birth, created_at)
                           VALUES ('patient', ?, ?, ?, ?, ?, ?, ?)''',
                        (form['full_name'], form['email'], form['phone'], generate_password_hash(password),
                         form['gender'], form['date_of_birth'], now_text()))
                flash('تم إنشاء حسابك بنجاح. سجّل دخولك واحجز موعدك.', 'success')
                return redirect(url_for('login', email=form['email']))
            except sqlite3.IntegrityError:
                errors.append('البريد الإلكتروني ده مسجّل قبل كده.')
        flash_errors(errors)

    return render_template('register/register.html', form=form)


@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user():
        return redirect(home_url(current_user()))
    email = request.form.get('email', request.args.get('email', '')).strip()

    if request.method == 'POST':
        user = query('SELECT * FROM users WHERE email = ?', (email,), one=True)
        if user and check_password_hash(user['password_hash'], request.form.get('password', '')):
            session.clear()
            session['user_id'] = user['id']
            flash(f'أهلاً {user["full_name"]} 👋', 'success')
            next_page = request.args.get('next', '')
            if next_page.startswith('/') and not next_page.startswith('//'):
                return redirect(next_page)
            return redirect(home_url(user))
        flash('البريد الإلكتروني أو كلمة المرور غلط.', 'error')

    return render_template('login/login.html', email=email)


@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    flash('تم تسجيل الخروج. نتمنالك دوام الصحة.', 'success')
    return redirect(url_for('landing'))


@app.route('/profile', methods=['GET', 'POST'])
@login_required()
def profile():
    user = current_user()
    keys = ['full_name', 'phone']
    if user['role'] == 'patient':
        keys += ['gender', 'date_of_birth']
    if user['role'] == 'doctor':
        keys += ['bio']

    if request.method == 'POST':
        form = form_values(*keys)
        new_password = request.form.get('new_password', '')
        errors = check_person(form, new_password)
        if len(form.get('bio', '')) > 500:
            errors.append('النبذة 500 حرف بحد أقصى.')
        if new_password:
            if not check_password_hash(user['password_hash'], request.form.get('current_password', '')):
                errors.append('كلمة المرور الحالية غلط.')
            elif new_password != request.form.get('password_confirm', ''):
                errors.append('كلمتا المرور الجديدتين مش متطابقتين.')
        if not errors:
            execute(f'UPDATE users SET {", ".join(key + " = ?" for key in keys)} WHERE id = ?',
                    [form[key] for key in keys] + [user['id']])
            if new_password:
                execute('UPDATE users SET password_hash = ? WHERE id = ?', (generate_password_hash(new_password), user['id']))
            flash('تم حفظ بياناتك.', 'success')
            return redirect(url_for('profile'))
        flash_errors(errors)
    else:
        form = {key: user[key] or '' for key in keys}

    return render_template('profile/profile.html', form=form)


# ---------------------------------------------------------------------------
# Patient: home, booking, appointments, medical file, feedback
# ---------------------------------------------------------------------------

@app.route('/my')
@login_required('patient')
def patient_home():
    user_id = current_user()['id']
    return render_template(
        'patient_home/patient_home.html',
        next_appointment=query(APPOINTMENT_SQL + ''' WHERE a.patient_id = ? AND a.status = 'booked'
                               AND a.appointment_date >= ? ORDER BY a.appointment_date, a.appointment_time LIMIT 1''',
                               (user_id, date.today().isoformat()), one=True),
        counts={
            'booked': count("SELECT COUNT(*) FROM appointments WHERE patient_id = ? AND status = 'booked'", (user_id,)),
            'visits': count("SELECT COUNT(*) FROM appointments WHERE patient_id = ? AND status = 'completed'", (user_id,)),
            'tests': count("SELECT COUNT(*) FROM lab_tests WHERE patient_id = ? AND status = 'ready'", (user_id,)),
            'operations': count("SELECT COUNT(*) FROM operations WHERE patient_id = ? AND status = 'scheduled'", (user_id,)),
        },
        departments=departments_list(),
        doctors=query(DOCTOR_SQL + ' ORDER BY u.id LIMIT 4'),
    )


@app.route('/book/<int:doctor_id>', methods=['GET', 'POST'])
@login_required('patient')
def book(doctor_id):
    doctor = query(DOCTOR_SQL + ' AND u.id = ?', (doctor_id,), one=True) or abort(404)
    days = booking_days()
    day_texts = [day.isoformat() for day in days]
    chosen = request.values.get('date', '')
    if chosen not in day_texts:
        chosen = day_texts[0]
    chosen_day = parse_day(chosen)
    reason = request.form.get('reason', '').strip()
    slot = request.form.get('time', '')

    if request.method == 'POST':
        errors = []
        if request.form.get('date') not in day_texts:
            errors.append('اختار يوم من الأيام المتاحة.')
        elif slot not in SLOTS or slot_is_past(chosen_day, slot):
            errors.append('اختار وقت من المواعيد المتاحة.')
        elif len(reason) > 300:
            errors.append('سبب الزيارة 300 حرف بحد أقصى.')
        elif slot in taken_slots(doctor_id, chosen):
            errors.append('الموعد ده مش متاح، اتحجز قبلك. اختار وقت تاني.')
        elif count('''SELECT COUNT(*) FROM appointments WHERE patient_id = ? AND appointment_date = ?
                      AND appointment_time = ? AND status = 'booked' ''', (current_user()['id'], chosen, slot)):
            errors.append('عندك حجز تاني في نفس اليوم والساعة. اختار وقت تاني.')
        if not errors:
            try:
                cursor = execute('''INSERT INTO appointments (patient_id, doctor_id, appointment_date, appointment_time,
                                                              reason, created_at) VALUES (?, ?, ?, ?, ?, ?)''',
                                 (current_user()['id'], doctor_id, chosen, slot, reason, now_text()))
                flash(f'تم تأكيد حجزك مع {doctor["full_name"]} يوم {day_name(chosen)} {nice_date(chosen)} '
                      f'الساعة {time_label(slot)}.', 'success')
                return redirect(url_for('my_appointments', new=cursor.lastrowid))
            except sqlite3.IntegrityError:
                errors.append('الموعد ده مش متاح، اتحجز قبلك. اختار وقت تاني.')
        flash_errors(errors)

    taken = taken_slots(doctor_id, chosen)
    slots = [{'time': s, 'free': s not in taken and not slot_is_past(chosen_day, s)} for s in SLOTS]
    return render_template('book/book.html', doctor=doctor, days=days, chosen=chosen, slots=slots,
                           selected=slot, reason=reason)


@app.route('/my/appointments')
@login_required('patient')
def my_appointments():
    rows = query(APPOINTMENT_SQL + ' WHERE a.patient_id = ? ORDER BY a.appointment_date DESC, a.appointment_time DESC',
                 (current_user()['id'],))
    today = date.today().isoformat()
    upcoming = [a for a in rows if a['status'] == 'booked' and a['appointment_date'] >= today][::-1]
    history = [a for a in rows if a not in upcoming]
    return render_template('my_appointments/my_appointments.html', upcoming=upcoming, history=history,
                           new_id=request.args.get('new', type=int))


@app.route('/my/file')
@login_required('patient')
def my_file():
    user_id = current_user()['id']
    return render_template(
        'my_file/my_file.html',
        visits=query(APPOINTMENT_SQL + " WHERE a.patient_id = ? AND a.status = 'completed' ORDER BY a.appointment_date DESC",
                     (user_id,)),
        tests=query(TEST_SQL + ' WHERE t.patient_id = ? ORDER BY t.id DESC', (user_id,)),
        operations=query(OPERATION_SQL + ' WHERE o.patient_id = ? ORDER BY o.operation_date DESC', (user_id,)),
    )


@app.route('/feedback', methods=['GET', 'POST'])
@login_required('patient')
def feedback():
    user_id = current_user()['id']
    mine = query('SELECT * FROM feedback WHERE user_id = ?', (user_id,), one=True)

    if request.method == 'POST':
        rating = request.form.get('rating', type=int)
        comment = request.form.get('comment', '').strip()
        errors = []
        if rating not in (1, 2, 3, 4, 5):
            errors.append('اختار تقييم من 1 لـ 5 نجوم.')
        if not 5 <= len(comment) <= 500:
            errors.append('اكتب رأيك في 5 حروف على الأقل و500 بحد أقصى.')
        if not errors:
            if mine:
                execute('UPDATE feedback SET rating = ?, comment = ?, created_at = ? WHERE user_id = ?',
                        (rating, comment, now_text(), user_id))
            else:
                execute('INSERT INTO feedback (user_id, rating, comment, created_at) VALUES (?, ?, ?, ?)',
                        (user_id, rating, comment, now_text()))
            flash('شكرًا على رأيك! بيساعدنا نحسّن خدماتنا.', 'success')
            return redirect(url_for('feedback'))
        flash_errors(errors)
        mine = {'rating': rating, 'comment': comment}

    return render_template('feedback/feedback.html', mine=mine, rating=rating_summary(),
                           reviews=query('''SELECT fb.*, u.full_name FROM feedback fb JOIN users u ON u.id = fb.user_id
                                            ORDER BY fb.id DESC LIMIT 6'''))


# ---------------------------------------------------------------------------
# Appointment actions (patient, doctor or admin)
# ---------------------------------------------------------------------------

def appointment_for_action(appointment_id):
    """The appointment if the current user may change it, else 403/404."""
    appointment = query('SELECT * FROM appointments WHERE id = ?', (appointment_id,), one=True) or abort(404)
    user = current_user()
    allowed = (user['role'] == 'admin'
               or (user['role'] == 'patient' and appointment['patient_id'] == user['id'])
               or (user['role'] == 'doctor' and appointment['doctor_id'] == user['id']))
    if not allowed:
        abort(403)
    return appointment


@app.route('/appointments/<int:appointment_id>/cancel', methods=['POST'])
@login_required()
def cancel_appointment(appointment_id):
    appointment = appointment_for_action(appointment_id)
    if appointment['status'] != 'booked':
        flash('الحجز ده مش ممكن يتلغي.', 'error')
    else:
        execute("UPDATE appointments SET status = 'cancelled' WHERE id = ?", (appointment_id,))
        flash('تم إلغاء الحجز.', 'success')
    return redirect(safe_back(home_url(current_user())))


@app.route('/appointments/<int:appointment_id>/complete', methods=['POST'])
@login_required('doctor', 'admin')
def complete_appointment(appointment_id):
    appointment = appointment_for_action(appointment_id)
    notes = request.form.get('notes', '').strip()
    if appointment['status'] != 'booked':
        flash('الحجز ده اتقفل قبل كده.', 'error')
    elif len(notes) > 1000:
        flash('ملاحظات الكشف 1000 حرف بحد أقصى.', 'error')
    else:
        execute("UPDATE appointments SET status = 'completed', notes = ? WHERE id = ?", (notes, appointment_id))
        flash('تم تسجيل الكشف.', 'success')
    return redirect(safe_back(home_url(current_user())))


# ---------------------------------------------------------------------------
# Doctor: dashboard, patient file, lab tests and operations
# ---------------------------------------------------------------------------

@app.route('/doctor')
@login_required('doctor')
def doctor_dashboard():
    doctor_id = current_user()['id']
    today = date.today().isoformat()
    tabs = {
        'today': ("a.appointment_date = ? AND a.status = 'booked'", 'a.appointment_time'),
        'upcoming': ("a.appointment_date > ? AND a.status = 'booked'", 'a.appointment_date, a.appointment_time'),
        'past': ("(a.appointment_date < ? OR a.status != 'booked')", 'a.appointment_date DESC, a.appointment_time DESC'),
    }
    tab = request.args.get('tab') if request.args.get('tab') in tabs else 'today'
    where, order = tabs[tab]
    counts = {name: count(f'SELECT COUNT(*) FROM appointments a WHERE a.doctor_id = ? AND {cond}', (doctor_id, today))
              for name, (cond, _) in tabs.items()}
    return render_template(
        'doctor_dashboard/doctor_dashboard.html', tab=tab, counts=counts,
        appointments=query(APPOINTMENT_SQL + f' WHERE a.doctor_id = ? AND {where} ORDER BY {order} LIMIT 100',
                           (doctor_id, today)),
        operations=query(OPERATION_SQL + " WHERE o.doctor_id = ? AND o.status = 'scheduled' ORDER BY o.operation_date LIMIT 5",
                         (doctor_id,)),
        pending_tests=query(TEST_SQL + " WHERE t.doctor_id = ? AND t.status = 'requested' ORDER BY t.id DESC LIMIT 5",
                            (doctor_id,)),
        patients_count=count('SELECT COUNT(DISTINCT patient_id) FROM appointments WHERE doctor_id = ?', (doctor_id,)),
    )


@app.route('/patients/<int:patient_id>')
@login_required('doctor', 'admin')
def patient_file(patient_id):
    patient = query("SELECT * FROM users WHERE id = ? AND role = 'patient'", (patient_id,), one=True) or abort(404)
    return render_template(
        'patient_file/patient_file.html', patient=patient, common_tests=COMMON_TESTS,
        appointments=query(APPOINTMENT_SQL + ' WHERE a.patient_id = ? ORDER BY a.appointment_date DESC, a.appointment_time DESC',
                           (patient_id,)),
        tests=query(TEST_SQL + ' WHERE t.patient_id = ? ORDER BY t.id DESC', (patient_id,)),
        operations=query(OPERATION_SQL + ' WHERE o.patient_id = ? ORDER BY o.operation_date DESC', (patient_id,)),
    )


def own_record_or_admin(row):
    user = current_user()
    if user['role'] != 'admin' and row['doctor_id'] != user['id']:
        abort(403)


@app.route('/patients/<int:patient_id>/tests', methods=['POST'])
@login_required('doctor')
def add_test(patient_id):
    query("SELECT id FROM users WHERE id = ? AND role = 'patient'", (patient_id,), one=True) or abort(404)
    name = request.form.get('name', '').strip()
    if not 2 <= len(name) <= 100:
        flash('اكتب اسم التحليل أو الأشعة.', 'error')
    else:
        execute('INSERT INTO lab_tests (patient_id, doctor_id, name, created_at) VALUES (?, ?, ?, ?)',
                (patient_id, current_user()['id'], name, now_text()))
        flash(f'تم طلب «{name}».', 'success')
    return redirect(url_for('patient_file', patient_id=patient_id) + '#tests')


@app.route('/tests/<int:test_id>/result', methods=['POST'])
@login_required('doctor', 'admin')
def test_result(test_id):
    test = query('SELECT * FROM lab_tests WHERE id = ?', (test_id,), one=True) or abort(404)
    own_record_or_admin(test)
    result = request.form.get('result', '').strip()
    if not 1 <= len(result) <= 1000:
        flash('اكتب النتيجة (1000 حرف بحد أقصى).', 'error')
    else:
        execute("UPDATE lab_tests SET result = ?, status = 'ready', result_at = ? WHERE id = ?",
                (result, now_text(), test_id))
        flash('تم حفظ النتيجة، والمريض هيشوفها في ملفه.', 'success')
    return redirect(safe_back(url_for('patient_file', patient_id=test['patient_id'])))


@app.route('/tests/<int:test_id>/delete', methods=['POST'])
@login_required('doctor', 'admin')
def delete_test(test_id):
    test = query('SELECT * FROM lab_tests WHERE id = ?', (test_id,), one=True) or abort(404)
    own_record_or_admin(test)
    execute('DELETE FROM lab_tests WHERE id = ?', (test_id,))
    flash('تم حذف التحليل.', 'success')
    return redirect(safe_back(url_for('patient_file', patient_id=test['patient_id'])))


@app.route('/patients/<int:patient_id>/operations', methods=['POST'])
@login_required('doctor')
def add_operation(patient_id):
    query("SELECT id FROM users WHERE id = ? AND role = 'patient'", (patient_id,), one=True) or abort(404)
    form = form_values('name', 'operation_date', 'room', 'notes')
    day = parse_day(form['operation_date'])
    errors = []
    if not 3 <= len(form['name']) <= 100:
        errors.append('اكتب اسم العملية.')
    if not day or day < date.today():
        errors.append('اختار تاريخ العملية (النهارده أو بعد كده).')
    if len(form['room']) > 40 or len(form['notes']) > 500:
        errors.append('رقم الغرفة 40 حرف والملاحظات 500 حرف بحد أقصى.')
    if errors:
        flash_errors(errors)
    else:
        execute('''INSERT INTO operations (patient_id, doctor_id, name, operation_date, room, notes, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)''',
                (patient_id, current_user()['id'], form['name'], form['operation_date'], form['room'], form['notes'], now_text()))
        flash(f'تم جدولة عملية «{form["name"]}» يوم {nice_date(form["operation_date"])}.', 'success')
    return redirect(url_for('patient_file', patient_id=patient_id) + '#operations')


@app.route('/operations/<int:operation_id>/status', methods=['POST'])
@login_required('doctor', 'admin')
def operation_status(operation_id):
    operation = query('SELECT * FROM operations WHERE id = ?', (operation_id,), one=True) or abort(404)
    own_record_or_admin(operation)
    status = request.form.get('status')
    if operation['status'] != 'scheduled' or status not in ('done', 'cancelled'):
        flash('مش ممكن تغيير حالة العملية دي.', 'error')
    else:
        execute('UPDATE operations SET status = ? WHERE id = ?', (status, operation_id))
        flash('تم تحديث حالة العملية.', 'success')
    return redirect(safe_back(url_for('patient_file', patient_id=operation['patient_id'])))


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------

@app.route('/admin')
@login_required('admin')
def admin_dashboard():
    today = date.today().isoformat()
    return render_template(
        'admin_dashboard/admin_dashboard.html',
        stats={
            'patients': count("SELECT COUNT(*) FROM users WHERE role = 'patient'"),
            'doctors': count("SELECT COUNT(*) FROM users WHERE role = 'doctor'"),
            'departments': count('SELECT COUNT(*) FROM departments'),
            'today': count("SELECT COUNT(*) FROM appointments WHERE appointment_date = ? AND status != 'cancelled'", (today,)),
            'booked': count("SELECT COUNT(*) FROM appointments WHERE status = 'booked' AND appointment_date >= ?", (today,)),
            'operations': count("SELECT COUNT(*) FROM operations WHERE status = 'scheduled'"),
            'tests': count("SELECT COUNT(*) FROM lab_tests WHERE status = 'requested'"),
        },
        by_department=query('''SELECT d.name, d.icon, COUNT(a.id) AS total
                               FROM departments d
                               LEFT JOIN users u ON u.department_id = d.id AND u.role = 'doctor'
                               LEFT JOIN appointments a ON a.doctor_id = u.id AND a.status != 'cancelled'
                               GROUP BY d.id ORDER BY total DESC, d.id'''),
        today_appointments=query(APPOINTMENT_SQL + " WHERE a.appointment_date = ? AND a.status != 'cancelled' "
                                 'ORDER BY a.appointment_time LIMIT 8', (today,)),
        new_patients=query("SELECT * FROM users WHERE role = 'patient' ORDER BY id DESC LIMIT 5"),
        rating=rating_summary(),
    )


def check_department(form):
    errors = []
    if not 2 <= len(form['name']) <= 60:
        errors.append('اسم القسم من 2 لـ 60 حرف.')
    if not 10 <= len(form['description']) <= 400:
        errors.append('وصف القسم من 10 لـ 400 حرف.')
    if form['icon'] not in DEPARTMENT_ICONS:
        errors.append('اختار أيقونة للقسم.')
    return errors


@app.route('/admin/departments', methods=['GET', 'POST'])
@login_required('admin')
def admin_departments():
    editing = None
    if request.method == 'POST':
        form = form_values('name', 'description', 'icon')
        errors = check_department(form)
        if not errors:
            try:
                execute('INSERT INTO departments (name, description, icon, created_at) VALUES (?, ?, ?, ?)',
                        (form['name'], form['description'], form['icon'], now_text()))
                flash(f'تمت إضافة قسم «{form["name"]}».', 'success')
                return redirect(url_for('admin_departments'))
            except sqlite3.IntegrityError:
                errors.append('في قسم بنفس الاسم.')
        flash_errors(errors)
    else:
        editing = query('SELECT * FROM departments WHERE id = ?', (request.args.get('edit', type=int),), one=True)
        form = dict(editing) if editing else {'name': '', 'description': '', 'icon': 'fa-stethoscope'}
    return render_template('admin_departments/admin_departments.html', departments=departments_list(),
                           form=form, editing=editing, icons=DEPARTMENT_ICONS)


@app.route('/admin/departments/<int:department_id>/edit', methods=['POST'])
@login_required('admin')
def admin_department_edit(department_id):
    editing = query('SELECT * FROM departments WHERE id = ?', (department_id,), one=True) or abort(404)
    form = form_values('name', 'description', 'icon')
    errors = check_department(form)
    if not errors:
        try:
            execute('UPDATE departments SET name = ?, description = ?, icon = ? WHERE id = ?',
                    (form['name'], form['description'], form['icon'], department_id))
            flash('تم حفظ التعديلات.', 'success')
            return redirect(url_for('admin_departments'))
        except sqlite3.IntegrityError:
            errors.append('في قسم بنفس الاسم.')
    flash_errors(errors)
    return render_template('admin_departments/admin_departments.html', departments=departments_list(),
                           form=form, editing=editing, icons=DEPARTMENT_ICONS)


@app.route('/admin/departments/<int:department_id>/delete', methods=['POST'])
@login_required('admin')
def admin_department_delete(department_id):
    item = query('SELECT * FROM departments WHERE id = ?', (department_id,), one=True) or abort(404)
    if count("SELECT COUNT(*) FROM users WHERE department_id = ? AND role = 'doctor'", (department_id,)):
        flash('القسم فيه أطباء. انقلهم لقسم تاني أو احذفهم الأول.', 'error')
    else:
        execute('DELETE FROM departments WHERE id = ?', (department_id,))
        flash(f'تم حذف قسم «{item["name"]}».', 'success')
    return redirect(url_for('admin_departments'))


DOCTOR_FIELDS = ('full_name', 'email', 'phone', 'department_id', 'specialization', 'bio')


def check_doctor(form, password, need_password):
    errors = check_person(form, password, need_password)
    if not query('SELECT id FROM departments WHERE id = ?', (form['department_id'],), one=True):
        errors.append('اختار قسم الطبيب.')
    if not 3 <= len(form['specialization']) <= 80:
        errors.append('اكتب تخصص الطبيب (من 3 لـ 80 حرف).')
    if len(form['bio']) > 500:
        errors.append('النبذة 500 حرف بحد أقصى.')
    return errors


def render_admin_doctors(form, editing=None):
    return render_template('admin_doctors/admin_doctors.html', form=form, editing=editing,
                           doctors=query(DOCTOR_SQL + ' ORDER BY d.id, u.full_name'), departments=departments_list())


@app.route('/admin/doctors', methods=['GET', 'POST'])
@login_required('admin')
def admin_doctors():
    if request.method == 'POST':
        form = form_values(*DOCTOR_FIELDS)
        password = request.form.get('password', '')
        errors = check_doctor(form, password, need_password=True)
        if not errors:
            try:
                execute('''INSERT INTO users (role, full_name, email, phone, department_id, specialization, bio,
                                              password_hash, created_at)
                           VALUES ('doctor', ?, ?, ?, ?, ?, ?, ?, ?)''',
                        [form[key] for key in DOCTOR_FIELDS] + [generate_password_hash(password), now_text()])
                flash(f'تمت إضافة {form["full_name"]}. يقدر يدخل بإيميله وكلمة المرور اللي كتبتها.', 'success')
                return redirect(url_for('admin_doctors'))
            except sqlite3.IntegrityError:
                errors.append('البريد الإلكتروني ده مسجّل قبل كده.')
        flash_errors(errors)
        return render_admin_doctors(form)

    editing = query(DOCTOR_SQL + ' AND u.id = ?', (request.args.get('edit', type=int),), one=True)
    form = {key: (editing[key] or '') for key in DOCTOR_FIELDS} if editing else dict.fromkeys(DOCTOR_FIELDS, '')
    return render_admin_doctors(form, editing)


@app.route('/admin/doctors/<int:doctor_id>/edit', methods=['POST'])
@login_required('admin')
def admin_doctor_edit(doctor_id):
    editing = query(DOCTOR_SQL + ' AND u.id = ?', (doctor_id,), one=True) or abort(404)
    form = form_values(*DOCTOR_FIELDS)
    password = request.form.get('password', '')
    errors = check_doctor(form, password, need_password=False)
    if not errors:
        try:
            execute(f'UPDATE users SET {", ".join(key + " = ?" for key in DOCTOR_FIELDS)} WHERE id = ?',
                    [form[key] for key in DOCTOR_FIELDS] + [doctor_id])
            if password:
                execute('UPDATE users SET password_hash = ? WHERE id = ?', (generate_password_hash(password), doctor_id))
            flash('تم حفظ بيانات الطبيب.', 'success')
            return redirect(url_for('admin_doctors'))
        except sqlite3.IntegrityError:
            errors.append('البريد الإلكتروني ده مسجّل لحساب تاني.')
    flash_errors(errors)
    return render_admin_doctors(form, editing)


@app.route('/admin/users/<int:user_id>/delete', methods=['POST'])
@login_required('admin')
def admin_user_delete(user_id):
    user = query("SELECT * FROM users WHERE id = ? AND role != 'admin'", (user_id,), one=True) or abort(404)
    execute('DELETE FROM users WHERE id = ?', (user_id,))
    flash(f'تم حذف {user["full_name"]}.', 'success')
    return redirect(safe_back(url_for('admin_doctors' if user['role'] == 'doctor' else 'admin_patients')))


@app.route('/admin/patients')
@login_required('admin')
def admin_patients():
    search = request.args.get('q', '').strip()
    sql = '''SELECT u.*, (SELECT COUNT(*) FROM appointments a WHERE a.patient_id = u.id) AS appointments_count
             FROM users u WHERE u.role = 'patient' '''
    args = []
    if search:
        sql += ' AND (u.full_name LIKE ? OR u.email LIKE ? OR u.phone LIKE ?)'
        args = [f'%{search}%'] * 3
    return render_template('admin_patients/admin_patients.html', patients=query(sql + ' ORDER BY u.id DESC', args),
                           search=search)


@app.route('/admin/appointments')
@login_required('admin')
def admin_appointments():
    status = request.args.get('status', '')
    day = request.args.get('date', '')
    search = request.args.get('q', '').strip()
    conditions, args = [], []
    if status in APPOINTMENT_STATUSES:
        conditions.append('a.status = ?')
        args.append(status)
    if parse_day(day):
        conditions.append('a.appointment_date = ?')
        args.append(day)
    if search:
        conditions.append('(p.full_name LIKE ? OR doc.full_name LIKE ?)')
        args += [f'%{search}%'] * 2
    where = ' WHERE ' + ' AND '.join(conditions) if conditions else ''
    return render_template(
        'admin_appointments/admin_appointments.html', status=status, day=day, search=search,
        appointments=query(APPOINTMENT_SQL + where + ' ORDER BY a.appointment_date DESC, a.appointment_time LIMIT 200', args),
        totals={key: count('SELECT COUNT(*) FROM appointments WHERE status = ?', (key,)) for key in APPOINTMENT_STATUSES},
    )


@app.route('/admin/medical')
@login_required('admin')
def admin_medical():
    tab = 'tests' if request.args.get('tab') == 'tests' else 'operations'
    return render_template(
        'admin_medical/admin_medical.html', tab=tab,
        operations=query(OPERATION_SQL + " ORDER BY o.status = 'scheduled' DESC, o.operation_date LIMIT 200"),
        tests=query(TEST_SQL + " ORDER BY t.status = 'requested' DESC, t.id DESC LIMIT 200"),
    )


@app.route('/admin/feedback')
@login_required('admin')
def admin_feedback():
    return render_template('admin_feedback/admin_feedback.html', rating=rating_summary(),
                           reviews=query('''SELECT fb.*, u.full_name, u.email FROM feedback fb
                                            JOIN users u ON u.id = fb.user_id ORDER BY fb.id DESC'''),
                           star_counts={n: count('SELECT COUNT(*) FROM feedback WHERE rating = ?', (n,)) for n in range(5, 0, -1)})


@app.route('/admin/feedback/<int:feedback_id>/delete', methods=['POST'])
@login_required('admin')
def admin_feedback_delete(feedback_id):
    execute('DELETE FROM feedback WHERE id = ?', (feedback_id,))
    flash('تم حذف التقييم.', 'success')
    return redirect(url_for('admin_feedback'))


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

ERRORS = {
    400: ('الطلب مش مكتمل', 'يمكن الصفحة فضلت مفتوحة كتير. حدّث الصفحة وجرّب تاني.'),
    403: ('مش مسموح', 'الصفحة دي مش متاحة لحسابك.'),
    404: ('الصفحة مش موجودة', 'الرابط غلط أو الصفحة اتشالت.'),
}


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
def show_error(error):
    title, text = ERRORS[error.code]
    return render_template('error/error.html', code=error.code, title=title, text=text), error.code


init_db()

if __name__ == '__main__':
    app.run(debug=True)
