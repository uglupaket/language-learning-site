import os
import json
import sqlite3
from datetime import datetime
from functools import wraps
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import urlopen

from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash


app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "lingua-kz-dev-secret")
DATABASE = os.path.join(app.root_path, "lingua.db")

ROLES = ["Admin", "Manager", "Employee", "Moderator", "Client"]
LEVELS = ["Beginner", "Elementary", "Intermediate", "Advanced"]
STATUSES = ["Pending", "Approved", "Archived"]


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


def write_log(action, detail, user_id=None):
    with get_db() as conn:
        conn.execute(
            "INSERT INTO system_logs (user_id, action, detail) VALUES (?, ?, ?)",
            (user_id or session.get("user_id"), action, detail),
        )
        conn.commit()


def init_db():
    with get_db() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL,
                full_name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS courses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                language TEXT NOT NULL,
                level TEXT NOT NULL,
                description TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending',
                created_by INTEGER,
                assigned_employee_id INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(created_by) REFERENCES users(id),
                FOREIGN KEY(assigned_employee_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS enrollments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'New',
                note TEXT DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id),
                FOREIGN KEY(course_id) REFERENCES courses(id)
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                employee_id INTEGER NOT NULL,
                course_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Open',
                due_date TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(employee_id) REFERENCES users(id),
                FOREIGN KEY(course_id) REFERENCES courses(id)
            );

            CREATE TABLE IF NOT EXISTS materials (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                course_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                body TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Review',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(course_id) REFERENCES courses(id)
            );

            CREATE TABLE IF NOT EXISTS system_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                action TEXT NOT NULL,
                detail TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
            """
        )

        admin_exists = conn.execute("SELECT id FROM users WHERE role = 'Admin' LIMIT 1").fetchone()
        if not admin_exists:
            seed_users = [
                ("admin", "admin123", "Admin", "Aigerim Admin", "admin@lingua.kz"),
                ("manager", "manager123", "Manager", "Dias Manager", "manager@lingua.kz"),
                ("employee", "employee123", "Employee", "Miras Employee", "employee@lingua.kz"),
                ("moderator", "moderator123", "Moderator", "Dana Moderator", "moderator@lingua.kz"),
                ("client", "client123", "Client", "Aru Client", "client@lingua.kz"),
            ]
            conn.executemany(
                """
                INSERT INTO users (username, password_hash, role, full_name, email)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(u, generate_password_hash(p), r, n, e) for u, p, r, n, e in seed_users],
            )

        course_exists = conn.execute("SELECT id FROM courses LIMIT 1").fetchone()
        if not course_exists:
            employee_id = conn.execute("SELECT id FROM users WHERE role = 'Employee'").fetchone()["id"]
            admin_id = conn.execute("SELECT id FROM users WHERE role = 'Admin'").fetchone()["id"]
            conn.executemany(
                """
                INSERT INTO courses (title, language, level, description, status, created_by, assigned_employee_id)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        "English Speaking Sprint",
                        "English",
                        "Beginner",
                        "Күнделікті диалог, айтылым және тыңдалымға арналған қысқа сабақтар.",
                        "Approved",
                        admin_id,
                        employee_id,
                    ),
                    (
                        "Kazakh Grammar Lab",
                        "Kazakh",
                        "Intermediate",
                        "Қазақ тіліндегі сөйлем құрылымы, септік және жазылым дағдылары.",
                        "Pending",
                        admin_id,
                        employee_id,
                    ),
                    (
                        "IELTS Vocabulary Builder",
                        "English",
                        "Advanced",
                        "Академиялық сөздік қор, мысалдар және шағын тест тапсырмалары.",
                        "Approved",
                        admin_id,
                        employee_id,
                    ),
                ],
            )
            first_course = conn.execute("SELECT id FROM courses ORDER BY id LIMIT 1").fetchone()["id"]
            conn.execute(
                "INSERT INTO tasks (employee_id, course_id, title, due_date) VALUES (?, ?, ?, ?)",
                (employee_id, first_course, "Speaking сабағына 10 жаңа карточка дайындау", "2026-07-05"),
            )
            conn.execute(
                "INSERT INTO materials (course_id, title, body) VALUES (?, ?, ?)",
                (first_course, "Lesson 1: Greetings", "Hello, how are you? Nice to meet you."),
            )
        conn.commit()


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Алдымен жүйеге кіріңіз.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if session.get("role") not in allowed_roles:
                flash("Бұл әрекет сіздің рөліңізге рұқсат етілмеген.", "danger")
                return redirect(url_for("dashboard"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


@app.context_processor
def inject_globals():
    return {"roles": ROLES, "levels": LEVELS, "statuses": STATUSES}


@app.route("/")
def home():
    with get_db() as conn:
        courses = conn.execute(
            "SELECT * FROM courses WHERE status = 'Approved' ORDER BY created_at DESC LIMIT 6"
        ).fetchall()
    return render_template("index.html", courses=courses)


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"].strip()
        full_name = request.form["full_name"].strip()
        email = request.form["email"].strip().lower()
        password = request.form["password"]

        try:
            with get_db() as conn:
                conn.execute(
                    """
                    INSERT INTO users (username, password_hash, role, full_name, email)
                    VALUES (?, ?, 'Client', ?, ?)
                    """,
                    (username, generate_password_hash(password), full_name, email),
                )
                conn.commit()
            flash("Тіркелу сәтті өтті. Енді жүйеге кіріңіз.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            flash("Бұл логин немесе email бұрын тіркелген.", "danger")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()

        if user and check_password_hash(user["password_hash"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["full_name"] = user["full_name"]
            write_log("login", f"{user['username']} жүйеге кірді", user["id"])
            return redirect(url_for("dashboard"))

        flash("Логин немесе құпия сөз қате.", "danger")
    return render_template("login.html")


@app.route("/dashboard")
@login_required
def dashboard():
    q = request.args.get("q", "").strip()
    level = request.args.get("level", "").strip()
    role = session["role"]
    user_id = session["user_id"]

    course_sql = "SELECT c.*, u.full_name AS employee_name FROM courses c LEFT JOIN users u ON c.assigned_employee_id = u.id WHERE 1=1"
    params = []
    if q:
        course_sql += " AND (c.title LIKE ? OR c.language LIKE ? OR c.description LIKE ?)"
        params.extend([f"%{q}%", f"%{q}%", f"%{q}%"])
    if level:
        course_sql += " AND c.level = ?"
        params.append(level)
    if role == "Employee":
        course_sql += " AND c.assigned_employee_id = ?"
        params.append(user_id)
    elif role == "Client":
        course_sql += " AND c.status = 'Approved'"
    course_sql += " ORDER BY c.created_at DESC"

    with get_db() as conn:
        courses = conn.execute(course_sql, params).fetchall()
        users = conn.execute("SELECT id, username, full_name, email, role, created_at FROM users ORDER BY role, username").fetchall()
        employees = conn.execute("SELECT id, full_name FROM users WHERE role = 'Employee' ORDER BY full_name").fetchall()
        enrollments = conn.execute(
            """
            SELECT e.*, u.full_name, u.email, c.title AS course_title
            FROM enrollments e
            JOIN users u ON e.user_id = u.id
            JOIN courses c ON e.course_id = c.id
            WHERE (? != 'Client' OR e.user_id = ?)
            ORDER BY e.created_at DESC
            """,
            (role, user_id),
        ).fetchall()
        tasks = conn.execute(
            """
            SELECT t.*, c.title AS course_title, u.full_name AS employee_name
            FROM tasks t
            JOIN courses c ON t.course_id = c.id
            JOIN users u ON t.employee_id = u.id
            WHERE (? != 'Employee' OR t.employee_id = ?)
            ORDER BY t.due_date ASC
            """,
            (role, user_id),
        ).fetchall()
        materials = conn.execute(
            """
            SELECT m.*, c.title AS course_title
            FROM materials m
            JOIN courses c ON m.course_id = c.id
            ORDER BY m.created_at DESC
            """
        ).fetchall()
        logs = conn.execute(
            """
            SELECT l.*, u.username
            FROM system_logs l
            LEFT JOIN users u ON l.user_id = u.id
            ORDER BY l.created_at DESC
            LIMIT 12
            """
        ).fetchall()

    stats = {
        "courses": len(courses),
        "users": len(users),
        "enrollments": len(enrollments),
        "tasks": len(tasks),
    }
    return render_template(
        "dashboard.html",
        courses=courses,
        users=users,
        employees=employees,
        enrollments=enrollments,
        tasks=tasks,
        materials=materials,
        logs=logs,
        stats=stats,
        q=q,
        selected_level=level,
    )


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user_id = session["user_id"]
    if request.method == "POST":
        full_name = request.form["full_name"].strip()
        email = request.form["email"].strip().lower()
        with get_db() as conn:
            conn.execute("UPDATE users SET full_name = ?, email = ? WHERE id = ?", (full_name, email, user_id))
            conn.commit()
        session["full_name"] = full_name
        write_log("profile_update", "Профиль жаңартылды")
        flash("Профиль сақталды.", "success")
        return redirect(url_for("profile"))

    with get_db() as conn:
        user = conn.execute("SELECT id, username, full_name, email, role, created_at FROM users WHERE id = ?", (user_id,)).fetchone()
    return render_template("profile.html", user=user)


@app.route("/courses", methods=["POST"])
@login_required
@roles_required("Admin", "Manager")
def create_course():
    assigned_employee_id = request.form.get("assigned_employee_id") or None
    with get_db() as conn:
        conn.execute(
            """
            INSERT INTO courses (title, language, level, description, status, created_by, assigned_employee_id)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                request.form["title"].strip(),
                request.form["language"].strip(),
                request.form["level"],
                request.form["description"].strip(),
                request.form["status"],
                session["user_id"],
                assigned_employee_id,
            ),
        )
        conn.commit()
    write_log("course_create", request.form["title"].strip())
    flash("Курс қосылды.", "success")
    return redirect(url_for("dashboard"))


@app.route("/courses/<int:course_id>/status", methods=["POST"])
@login_required
@roles_required("Admin", "Moderator")
def update_course_status(course_id):
    status = request.form["status"]
    with get_db() as conn:
        conn.execute("UPDATE courses SET status = ? WHERE id = ?", (status, course_id))
        conn.commit()
    write_log("course_status", f"Курс #{course_id}: {status}")
    flash("Курс мәртебесі жаңартылды.", "success")
    return redirect(url_for("dashboard"))


@app.route("/courses/<int:course_id>/delete", methods=["POST"])
@login_required
@roles_required("Admin")
def delete_course(course_id):
    with get_db() as conn:
        conn.execute("DELETE FROM materials WHERE course_id = ?", (course_id,))
        conn.execute("DELETE FROM tasks WHERE course_id = ?", (course_id,))
        conn.execute("DELETE FROM enrollments WHERE course_id = ?", (course_id,))
        conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))
        conn.commit()
    write_log("course_delete", f"Курс #{course_id} өшірілді")
    flash("Курс өшірілді.", "warning")
    return redirect(url_for("dashboard"))


@app.route("/users/<int:user_id>/role", methods=["POST"])
@login_required
@roles_required("Admin")
def update_user_role(user_id):
    new_role = request.form["role"]
    if new_role not in ROLES:
        flash("Рөл дұрыс таңдалмаған.", "danger")
        return redirect(url_for("dashboard"))
    with get_db() as conn:
        conn.execute("UPDATE users SET role = ? WHERE id = ?", (new_role, user_id))
        conn.commit()
    write_log("role_update", f"User #{user_id}: {new_role}")
    flash("Пайдаланушы рөлі жаңартылды.", "success")
    return redirect(url_for("dashboard"))


@app.route("/enroll/<int:course_id>", methods=["POST"])
@login_required
@roles_required("Client")
def enroll(course_id):
    note = request.form.get("note", "").strip()
    with get_db() as conn:
        conn.execute(
            "INSERT INTO enrollments (user_id, course_id, note) VALUES (?, ?, ?)",
            (session["user_id"], course_id, note),
        )
        conn.commit()
    write_log("enrollment_create", f"Курс #{course_id} өтінімі")
    flash("Өтінім жіберілді.", "success")
    return redirect(url_for("dashboard"))


@app.route("/enrollments/<int:enrollment_id>/status", methods=["POST"])
@login_required
@roles_required("Manager", "Admin")
def update_enrollment(enrollment_id):
    status = request.form["status"]
    with get_db() as conn:
        conn.execute("UPDATE enrollments SET status = ? WHERE id = ?", (status, enrollment_id))
        conn.commit()
    write_log("enrollment_status", f"Өтінім #{enrollment_id}: {status}")
    flash("Өтінім мәртебесі жаңартылды.", "success")
    return redirect(url_for("dashboard"))


@app.route("/tasks", methods=["POST"])
@login_required
@roles_required("Manager", "Admin")
def create_task():
    with get_db() as conn:
        conn.execute(
            "INSERT INTO tasks (employee_id, course_id, title, due_date) VALUES (?, ?, ?, ?)",
            (
                request.form["employee_id"],
                request.form["course_id"],
                request.form["title"].strip(),
                request.form["due_date"],
            ),
        )
        conn.commit()
    write_log("task_create", request.form["title"].strip())
    flash("Тапсырма қызметкерге бекітілді.", "success")
    return redirect(url_for("dashboard"))


@app.route("/tasks/<int:task_id>/status", methods=["POST"])
@login_required
@roles_required("Employee", "Manager", "Admin")
def update_task(task_id):
    status = request.form["status"]
    with get_db() as conn:
        if session["role"] == "Employee":
            conn.execute(
                "UPDATE tasks SET status = ? WHERE id = ? AND employee_id = ?",
                (status, task_id, session["user_id"]),
            )
        else:
            conn.execute("UPDATE tasks SET status = ? WHERE id = ?", (status, task_id))
        conn.commit()
    write_log("task_status", f"Тапсырма #{task_id}: {status}")
    flash("Тапсырма жаңартылды.", "success")
    return redirect(url_for("dashboard"))


@app.route("/materials", methods=["POST"])
@login_required
@roles_required("Employee", "Admin")
def create_material():
    with get_db() as conn:
        conn.execute(
            "INSERT INTO materials (course_id, title, body) VALUES (?, ?, ?)",
            (request.form["course_id"], request.form["title"].strip(), request.form["body"].strip()),
        )
        conn.commit()
    write_log("material_create", request.form["title"].strip())
    flash("Материал модерацияға жіберілді.", "success")
    return redirect(url_for("dashboard"))


@app.route("/materials/<int:material_id>/status", methods=["POST"])
@login_required
@roles_required("Moderator", "Admin")
def update_material(material_id):
    status = request.form["status"]
    with get_db() as conn:
        conn.execute("UPDATE materials SET status = ? WHERE id = ?", (status, material_id))
        conn.commit()
    write_log("material_status", f"Материал #{material_id}: {status}")
    flash("Материал мәртебесі жаңартылды.", "success")
    return redirect(url_for("dashboard"))


@app.route("/api/dictionary")
def dictionary_api():
    word = request.args.get("word", "").strip()
    if not word:
        return jsonify({"error": "Сөз енгізіңіз."}), 400
    try:
        api_url = f"https://api.dictionaryapi.dev/api/v2/entries/en/{quote(word)}"
        with urlopen(api_url, timeout=5) as response:
            data = json.loads(response.read().decode("utf-8"))[0]
        meaning = data["meanings"][0]
        definition = meaning["definitions"][0]["definition"]
        example = meaning["definitions"][0].get("example", "")
        return jsonify(
            {
                "word": data.get("word", word),
                "partOfSpeech": meaning.get("partOfSpeech", ""),
                "definition": definition,
                "example": example,
                "source": "dictionaryapi.dev",
            }
        )
    except (HTTPError, URLError, TimeoutError, KeyError, IndexError, json.JSONDecodeError):
        fallback = {
            "learn": "gain knowledge or skill by studying, practicing, or being taught",
            "language": "a system of communication used by people",
            "speak": "say something in order to convey information",
        }
        if word.lower() in fallback:
            return jsonify(
                {
                    "word": word,
                    "partOfSpeech": "verb/noun",
                    "definition": fallback[word.lower()],
                    "example": "",
                    "source": "local fallback",
                }
            )
        return jsonify({"error": "Сөз табылмады немесе сыртқы API уақытша қолжетімсіз."}), 404


@app.route("/api/courses")
def courses_api():
    with get_db() as conn:
        courses = conn.execute("SELECT id, title, language, level, status FROM courses ORDER BY title").fetchall()
    return jsonify([dict(course) for course in courses])


@app.route("/logout")
@login_required
def logout():
    write_log("logout", f"{session.get('username')} жүйеден шықты")
    session.clear()
    return redirect(url_for("home"))


init_db()


if __name__ == "__main__":
    app.run(debug=True)
