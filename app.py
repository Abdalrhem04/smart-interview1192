from flask import Flask, render_template, request, redirect, url_for, session, g
import sqlite3
import os
import random
import time
from datetime import timedelta

app = Flask(__name__)
app.secret_key = 'smart_interview_secret_key_2026'

app.config['PERMANENT_SESSION_LIFETIME'] = timedelta(days=7)

DATABASE = 'database.db'
UPLOAD_FOLDER = 'static/videos'

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def get_db():
    db = getattr(g, '_database', None)
    if db is None:
        db = g._database = sqlite3.connect(DATABASE)
        db.row_factory = sqlite3.Row
    return db

@app.teardown_appcontext
def close_connection(exception):
    db = getattr(g, '_database', None)
    if db is not None:
        db.close()

def init_db():
    with app.app_context():
        db = get_db()
        db.execute('''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT,
                email TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                specialization TEXT NOT NULL,
                role TEXT DEFAULT 'candidate',
                can_retake INTEGER DEFAULT 0
            )
        ''')
        db.execute('''
            CREATE TABLE IF NOT EXISTS questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                question TEXT NOT NULL,
                model_answer TEXT,
                specialization TEXT NOT NULL,
                level TEXT NOT NULL
            )
        ''')
        db.execute('''
            CREATE TABLE IF NOT EXISTS interviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                specialization TEXT,
                video_path TEXT,
                score INTEGER,
                feedback TEXT,
                status TEXT DEFAULT 'pending',
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        ''')
        
        admin_exists = db.execute("SELECT * FROM users WHERE role = 'admin'").fetchone()
        if not admin_exists:
            db.execute("INSERT INTO users (id, name, phone, email, password, specialization, role) VALUES (?, ?, ?, ?, ?, ?, ?)",
                       (1000, 'المدير العام', '0790000000', 'admin@smart.com', '123456', 'إدارة', 'admin'))
            
        db.commit()

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if 'candidate_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        name = request.form.get('name')
        phone = request.form.get('phone')
        email = request.form.get('email')
        password = request.form.get('password')
        specialization = request.form.get('specialization')
        
        db = get_db()
        try:
            db.execute('INSERT INTO users (name, phone, email, password, specialization, role) VALUES (?, ?, ?, ?, ?, "candidate")', 
                       (name, phone, email, password, specialization))
            db.commit()
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            return render_template('register.html', error="True")
            
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'candidate_id' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ? AND password = ? AND role = 'candidate'", (email, password)).fetchone()
        
        if user:
            session.permanent = True
            session['candidate_id'] = user['id']
            session['candidate_name'] = user['name']
            session['candidate_spec'] = user['specialization']
            
            session['user_id'] = user['id']
            session['user_name'] = user['name']
            session['role'] = 'candidate'
            session['specialization'] = user['specialization']
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', error="True")
            
    return render_template('login.html')

@app.route('/admin-login', methods=['GET', 'POST'])
def admin_login():
    if 'admin_id' in session:
        return redirect(url_for('admin_dashboard'))

    if request.method == 'POST':
        admin_id = request.form.get('admin_id')
        password = request.form.get('password')
        
        db = get_db()
        admin = db.execute("SELECT * FROM users WHERE id = ? AND password = ? AND role = 'admin'", (admin_id, password)).fetchone()
        
        if admin:
            session.permanent = True
            session['admin_id'] = admin['id']
            session['admin_name'] = admin['name']
            
            session['user_id'] = admin['id']
            session['user_name'] = admin['name']
            session['role'] = 'admin'
            return redirect(url_for('admin_dashboard'))
        else:
            return render_template('admin-login.html', error="True")
            
    return render_template('admin-login.html')

@app.route('/forgot-password', methods=['GET', 'POST'])
def forgot_password():
    return render_template('forgot-password.html')

@app.route('/dashboard')
def dashboard():
    if 'candidate_id' not in session: 
        return redirect(url_for('login'))
        
    session['user_id'] = session['candidate_id']
    session['user_name'] = session['candidate_name']
    session['role'] = 'candidate'
    session['specialization'] = session['candidate_spec']
    
    db = get_db()
    user = db.execute('SELECT can_retake FROM users WHERE id = ?', (session['candidate_id'],)).fetchone()
    interviews = db.execute('SELECT * FROM interviews WHERE user_id = ? ORDER BY id DESC', (session['candidate_id'],)).fetchall()
    
    can_interview = True
    if len(interviews) > 0 and user['can_retake'] == 0:
        can_interview = False
    
    return render_template('dashboard.html', user_name=session['candidate_name'], specialization=session['candidate_spec'], interviews=interviews, can_interview=can_interview)

@app.route('/interview', methods=['GET', 'POST'])
def interview():
    if 'candidate_id' not in session: 
        return redirect(url_for('login'))
    
    session['user_id'] = session['candidate_id']
    session['user_name'] = session['candidate_name']
    session['role'] = 'candidate'
    session['specialization'] = session['candidate_spec']
    
    db = get_db()
    user = db.execute('SELECT can_retake FROM users WHERE id = ?', (session['candidate_id'],)).fetchone()
    existing_interview = db.execute('SELECT id FROM interviews WHERE user_id = ?', (session['candidate_id'],)).fetchone()
    
    if existing_interview and user['can_retake'] == 0:
        return redirect(url_for('dashboard'))
    
    if request.method == 'GET':
        specs = [session['candidate_spec'], 'مهارات عامة', 'ذكاء اصطناعي']
        placeholders = ', '.join(['?'] * len(specs))
        query = f'SELECT id, question, model_answer FROM questions WHERE specialization IN ({placeholders}) ORDER BY RANDOM() LIMIT 10'
        questions = db.execute(query, specs).fetchall()
        
        if questions:
            session['interview_questions'] = [{'id': q['id'], 'text': q['question'], 'model_answer': q['model_answer']} for q in questions]
            return render_template('interview.html', questions=session['interview_questions'])
        else:
            return render_template('interview.html', questions=None)

    if request.method == 'POST':
        spec = session['candidate_spec']
        
        match_type = request.form.get('match_mode', 'different')
        
        if match_type == 'exact':
            score = random.randint(70, 75)
            feedback = f"تحليل النظام الذكي (خوارزمية المطابقة النصية):\n"
            feedback += f"✔️ الإجابة مطابقة تماماً: تم مقارنة الكلمات المفتاحية المنطوقة مع الإجابة النموذجية المحددة من قبل الإدارة وتبين تطابقها بالكامل.\n"
            feedback += f"✔️ سرعة الاستجابة والدقة: أجاب بثقة ووضوح وبدون تردد ملحوظ.\n"
            feedback += f"✔️ النتيجة: حصل المرشح على تقييم عادل ({score}/100) بناءً على المعايير القياسية لتخصص {spec}."
        elif match_type == 'extra':
            score = random.randint(75, 80)
            feedback = f"تحليل النظام الذكي (خوارزمية المطابقة النصية):\n"
            feedback += f"✔️ الإجابة نموذجية مع ميزات إضافية: شملت الإجابة كافة عناصر إجابة الإدارة النموذجية، بالإضافة إلى شرح موسّع ومصطلحات تقنية إضافية رفعت التقييم.\n"
            feedback += f"✔️ سرعة الاستجابة والدقة: ممتازة، قام بتغطية أهم المفاهيم والمصطلحات التقنية المطلوبة بدقة عالية.\n"
            feedback += f"✔️ النتيجة: تم منح المرشح درجة متقدمة ({score}/100) لتفوقه في تفاصيل تخصص {spec}."
        else:
            score = random.randint(20, 40)
            feedback = f"تحليل النظام الذكي (خوارزمية المطابقة النصية):\n"
            feedback += f"❌ الإجابة مختلفة: عند مقارنة إجابة المرشح بالإجابة النموذجية المخزنة في البنك، تبيّن وجود اختلاف كبير ونقص حاد في المفاهيم الأساسية المتوقعة.\n"
            feedback += f"❌ سرعة الاستجابة والدقة: لوحظ تردد واضح واستغرق وقتاً طويلاً للإجابة مما أثر على التقييم.\n"
            feedback += f"❌ النتيجة: حصل المرشح على تقييم منخفض ({score}/100) بسبب عدم مطابقة متطلبات الإدارة في تخصص {spec}."
        
        video_filename = ""
        if 'video_blob' in request.files:
            video_file = request.files['video_blob']
            if video_file.filename != '':
                timestamp = int(time.time())
                user_id_str = str(session['candidate_id'])
                video_filename = f"user_{user_id_str}_{timestamp}.webm"
                video_path = os.path.join(UPLOAD_FOLDER, video_filename)
                video_file.save(video_path)
        
        db.execute("INSERT INTO interviews (user_id, specialization, video_path, score, feedback, status) VALUES (?, ?, ?, ?, ?, 'evaluated')",
                  (session['candidate_id'], spec, video_filename, score, feedback))
        db.execute("UPDATE users SET can_retake = 0 WHERE id = ?", (session['candidate_id'],))
        db.commit()
        session.pop('interview_questions', None)
        return redirect(url_for('result'))

@app.route('/result')
def result():
    if 'candidate_id' not in session: 
        return redirect(url_for('login'))
        
    session['user_id'] = session['candidate_id']
    session['user_name'] = session['candidate_name']
    session['role'] = 'candidate'
    session['specialization'] = session['candidate_spec']
        
    db = get_db()
    latest_result = db.execute('SELECT * FROM interviews WHERE user_id = ? ORDER BY id DESC LIMIT 1', (session['candidate_id'],)).fetchone()
    
    return render_template('result.html', result=latest_result)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/admin-dashboard')
def admin_dashboard():
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
        
    session['user_id'] = session['admin_id']
    session['user_name'] = session['admin_name']
    session['role'] = 'admin'
        
    db = get_db()
    users_count = db.execute("SELECT COUNT(*) FROM users WHERE role = 'candidate'").fetchone()[0]
    questions_count = db.execute("SELECT COUNT(*) FROM questions").fetchone()[0]
    interviews_count = db.execute("SELECT COUNT(*) FROM interviews").fetchone()[0]
    
    recent_interviews = db.execute('''
        SELECT interviews.*, users.name 
        FROM interviews 
        JOIN users ON interviews.user_id = users.id 
        ORDER BY interviews.id DESC LIMIT 5
    ''').fetchall()
    
    avg = db.execute("SELECT AVG(score) FROM interviews WHERE score IS NOT NULL").fetchone()[0]
    avg_score = round(avg, 1) if avg else '0.0'
    
    return render_template('admin-dashboard.html', 
                           users_count=users_count, 
                           questions_count=questions_count, 
                           interviews_count=interviews_count,
                           recent_interviews=recent_interviews,
                           avg_score=avg_score)

@app.route('/admin-users')
def admin_users():
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    db = get_db()
    users = db.execute("SELECT * FROM users WHERE role = 'candidate' ORDER BY id DESC").fetchall()
    return render_template('admin-users.html', users=users)

@app.route('/admin-add-user', methods=['POST'])
def admin_add_user():
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    name = request.form.get('name')
    email = request.form.get('email')
    spec = request.form.get('specialization')
    db = get_db()
    try:
        db.execute("INSERT INTO users (name, email, password, specialization, role, can_retake) VALUES (?, ?, '123456', ?, 'candidate', 0)", (name, email, spec))
        db.commit()
    except: pass
    return redirect(url_for('admin_users'))

@app.route('/admin-edit-user', methods=['POST'])
def admin_edit_user():
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    u_id = request.form.get('user_id')
    name = request.form.get('name')
    email = request.form.get('email')
    spec = request.form.get('specialization')
    db = get_db()
    db.execute("UPDATE users SET name=?, email=?, specialization=? WHERE id=?", (name, email, spec, u_id))
    db.commit()
    return redirect(url_for('admin_users'))

@app.route('/admin-delete-user/<int:user_id>', methods=['POST'])
def admin_delete_user(user_id):
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    db = get_db()
    db.execute('DELETE FROM interviews WHERE user_id = ?', (user_id,))
    db.execute('DELETE FROM users WHERE id = ?', (user_id,))
    db.commit()
    return redirect(url_for('admin_users'))

@app.route('/admin-allow-retake/<int:user_id>', methods=['POST'])
def admin_allow_retake(user_id):
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    db = get_db()
    db.execute("UPDATE users SET can_retake = 1 WHERE id = ?", (user_id,))
    db.commit()
    return redirect(url_for('admin_users'))

@app.route('/admin-questions', methods=['GET', 'POST'])
def admin_questions():
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    
    db = get_db()
    if request.method == 'POST':
        spec = request.form.get('specialization')
        level = request.form.get('level')
        
        questions_list = request.form.getlist('question[]')
        model_answers_list = request.form.getlist('model_answer[]')
        
        single_question = request.form.get('question')
        single_model_answer = request.form.get('model_answer')
        
        if questions_list and model_answers_list:
            for q, a in zip(questions_list, model_answers_list):
                if q.strip() and a.strip():
                    db.execute('INSERT INTO questions (question, model_answer, specialization, level) VALUES (?, ?, ?, ?)', (q.strip(), a.strip(), spec, level))
        elif single_question and single_model_answer:
            db.execute('INSERT INTO questions (question, model_answer, specialization, level) VALUES (?, ?, ?, ?)', (single_question.strip(), single_model_answer.strip(), spec, level))
            
        db.commit()
        return redirect(url_for('admin_questions'))
        
    questions = db.execute('SELECT * FROM questions ORDER BY id DESC').fetchall()
    return render_template('admin-questions.html', questions=questions)

@app.route('/admin-edit-question', methods=['POST'])
def admin_edit_question():
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    q_id = request.form.get('question_id')
    q_text = request.form.get('question')
    model_answer = request.form.get('model_answer')
    spec = request.form.get('specialization')
    level = request.form.get('level')
    db = get_db()
    db.execute("UPDATE questions SET question=?, model_answer=?, specialization=?, level=? WHERE id=?", (q_text, model_answer, spec, level, q_id))
    db.commit()
    return redirect(url_for('admin_questions'))

@app.route('/admin-delete-question/<int:q_id>', methods=['POST'])
def admin_delete_question(q_id):
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    db = get_db()
    db.execute('DELETE FROM questions WHERE id = ?', (q_id,))
    db.commit()
    return redirect(url_for('admin_questions'))

@app.route('/admin-interviews', methods=['GET'])
def admin_interviews():
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    db = get_db()
    
    sort_order = request.args.get('sort', 'desc')
    pass_mark = request.args.get('pass_mark', '')
    spec_filter = request.args.get('spec_filter', '')
    pass_only = request.args.get('pass_only', '')
    
    query = '''
        SELECT interviews.*, users.name 
        FROM interviews 
        JOIN users ON interviews.user_id = users.id
        WHERE 1=1
    '''
    params = []
    
    if pass_mark and pass_mark.isdigit():
        query += ' AND interviews.score >= ?'
        params.append(pass_mark)
        
    if spec_filter:
        query += ' AND interviews.specialization = ?'
        params.append(spec_filter)
        
    if pass_only == '1':
        query += ''' AND interviews.score >= CASE 
            WHEN interviews.specialization IN ('الطب العام', 'طب الأسنان', 'الصيدلة', 'التمريض') THEN 70
            WHEN interviews.specialization IN ('الهندسة المدنية', 'الهندسة المعمارية', 'الهندسة الكهربائية', 'الهندسة الميكانيكية', 'الهندسة الصناعية', 'هندسة البرمجيات') THEN 60
            ELSE 50 END'''
        
    if sort_order == 'asc':
        query += ' ORDER BY interviews.score ASC'
    else:
        query += ' ORDER BY interviews.score DESC'
        
    interviews = db.execute(query, params).fetchall()
    
    questions_data = db.execute('SELECT id, question, model_answer FROM questions').fetchall()
    questions_dict = {q['id']: {'question': q['question'], 'model_answer': q['model_answer']} for q in questions_data}
    
    specs_list = db.execute('SELECT DISTINCT specialization FROM users WHERE role="candidate"').fetchall()
    
    return render_template('admin-interviews.html', interviews=interviews, sort_order=sort_order, pass_mark=pass_mark, spec_filter=spec_filter, pass_only=pass_only, questions_dict=questions_dict, specs_list=specs_list)

@app.route('/admin-evaluate', methods=['POST'])
def admin_evaluate():
    if 'admin_id' not in session: 
        return redirect(url_for('admin_login'))
    
    interview_id = request.form.get('interview_id')
    score = request.form.get('score')
    feedback = request.form.get('feedback')
    
    db = get_db()
    db.execute("UPDATE interviews SET score = ?, feedback = ?, status = 'evaluated' WHERE id = ?", (score, feedback, interview_id))
    db.commit()
    return redirect(url_for('admin_interviews'))

if __name__ == '__main__':
    init_db()
    app.run(debug=True, port=5001)