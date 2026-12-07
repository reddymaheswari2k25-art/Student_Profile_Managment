import csv
import io
import re
import sqlite3
from datetime import datetime, date
from functools import wraps
from pathlib import Path

from flask import (Flask, render_template, request, redirect, url_for, session,
                   flash, g, abort, Response)
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.config["SECRET_KEY"] = "replace-this-with-a-long-random-secret-before-deployment"
BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "student_profile.db"

DEFAULT_STUDENT_PASSWORD = "student123"
DEFAULT_FACULTY_PASSWORD = "faculty123"
YEARS = ["1st Year", "2nd Year", "3rd Year", "4th Year"]
SECTIONS = ["A", "B", "C", "D"]
GENDERS = ["Female", "Male", "Other"]


# ---------------------------------------------------------------- database
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE, timeout=15)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DATABASE)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL CHECK(role IN ('admin','faculty','hod','student'))
    );
    CREATE TABLE IF NOT EXISTS departments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        code TEXT UNIQUE NOT NULL,
        name TEXT UNIQUE NOT NULL
    );
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        department_id INTEGER NOT NULL,
        duration_years INTEGER NOT NULL DEFAULT 4,
        UNIQUE(name, department_id),
        FOREIGN KEY(department_id) REFERENCES departments(id)
    );
    CREATE TABLE IF NOT EXISTS faculty (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE,
        name TEXT NOT NULL,
        email TEXT,
        phone TEXT,
        designation TEXT,
        department_id INTEGER NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY(department_id) REFERENCES departments(id)
    );
    CREATE TABLE IF NOT EXISTS students (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE,
        student_id TEXT UNIQUE NOT NULL,
        name TEXT NOT NULL,
        gender TEXT,
        dob TEXT,
        email TEXT,
        phone TEXT,
        address TEXT,
        guardian_name TEXT,
        guardian_phone TEXT,
        department_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        year TEXT NOT NULL,
        section TEXT,
        academic_year TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL,
        FOREIGN KEY(department_id) REFERENCES departments(id),
        FOREIGN KEY(course_id) REFERENCES courses(id)
    );
    """)

    if db.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        db.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,?)",
                   ("admin", generate_password_hash("admin123"), "admin"))

        db.executemany("INSERT INTO departments(code,name) VALUES (?,?)", [
            ("CSE", "Computer Science & Engineering"),
            ("ECE", "Electronics & Communication Engineering"),
            ("MECH", "Mechanical Engineering"),
        ])
        db.executemany("INSERT INTO courses(name,department_id,duration_years) VALUES (?,?,?)", [
            ("B.Tech", 1, 4), ("M.Tech", 1, 2),
            ("B.Tech", 2, 4), ("B.Tech", 3, 4),
        ])

        def add_user(username, password, role):
            return db.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,?)",
                              (username, generate_password_hash(password), role)).lastrowid

        db.execute("""INSERT INTO faculty(user_id,name,email,phone,designation,department_id)
                      VALUES (?,?,?,?,?,?)""",
                   (add_user("faculty1", "faculty123", "faculty"), "Dr. Meera Nair",
                    "meera.nair@college.edu", "9811122233", "Associate Professor", 1))
        db.execute("""INSERT INTO faculty(user_id,name,email,phone,designation,department_id)
                      VALUES (?,?,?,?,?,?)""",
                   (add_user("hod1", "hod123", "hod"), "Dr. Rajesh Kumar",
                    "rajesh.kumar@college.edu", "9899988877", "Head of Department", 1))

        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        students = [
            ("101", "ABC", "Female", "2006-05-15", "abc@gmail.com", "9876543210",
             "12 Lake View Road, Hyderabad", "Mr. Suresh", "9876500001", 1, 1, "2nd Year", "A", "2026-2027"),
            ("102", "Rahul Sharma", "Male", "2005-11-02", "rahul.s@gmail.com", "9876543211",
             "45 MG Road, Pune", "Mrs. Anita Sharma", "9876500002", 1, 1, "2nd Year", "A", "2026-2027"),
            ("103", "Priya Patel", "Female", "2005-03-21", "priya.p@gmail.com", "9876543212",
             "8 Park Street, Ahmedabad", "Mr. Kiran Patel", "9876500003", 1, 1, "3rd Year", "B", "2026-2027"),
            ("201", "Arjun Reddy", "Male", "2006-01-09", "arjun.r@gmail.com", "9876543213",
             "21 Jubilee Hills, Hyderabad", "Mr. Venkat Reddy", "9876500004", 2, 3, "1st Year", "A", "2026-2027"),
            ("301", "Sneha Iyer", "Female", "2004-08-30", "sneha.i@gmail.com", "9876543214",
             "3 Anna Nagar, Chennai", "Mr. Ramesh Iyer", "9876500005", 3, 4, "4th Year", "A", "2026-2027"),
        ]
        for s in students:
            uid = add_user(s[0], DEFAULT_STUDENT_PASSWORD, "student")
            db.execute("""INSERT INTO students(user_id,student_id,name,gender,dob,email,phone,address,
                          guardian_name,guardian_phone,department_id,course_id,year,section,
                          academic_year,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                       (uid,) + s + (now,))
    db.commit()
    db.close()


# ------------------------------------------------------------ auth helpers
def current_user():
    return session.get("user_id")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def roles_required(*roles):
    """Role-based access control. Wrong role -> 403 Access Denied (TC10)."""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") not in roles:
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.errorhandler(403)
def forbidden(error):
    return render_template("denied.html"), 403


@app.errorhandler(404)
def not_found(error):
    return render_template("denied.html", not_found=True), 404


def staff_department_id():
    """HOD is scoped to their own department; admin/faculty see all."""
    if session.get("role") != "hod":
        return None
    row = get_db().execute("SELECT department_id FROM faculty WHERE user_id = ?",
                           (current_user(),)).fetchone()
    return row["department_id"] if row else None


STUDENT_SELECT = """
    SELECT s.*, d.code AS dept_code, d.name AS dept_name, c.name AS course_name
    FROM students s
    JOIN departments d ON d.id = s.department_id
    JOIN courses c ON c.id = s.course_id
"""


# ---------------------------------------------------------------- validation
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_student(form, db, editing_id=None):
    errors = []
    data = {k: form.get(k, "").strip() for k in (
        "student_id", "name", "gender", "dob", "email", "phone", "address",
        "guardian_name", "guardian_phone", "year", "section", "academic_year")}
    try:
        data["department_id"] = int(form.get("department_id", ""))
        data["course_id"] = int(form.get("course_id", ""))
    except ValueError:
        errors.append("Select a department and course.")
        data["department_id"] = data["course_id"] = None

    if editing_id is None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{2,20}", data["student_id"]):
            errors.append("Student ID must be 2-20 letters/numbers.")
        elif db.execute("SELECT 1 FROM students WHERE student_id = ?",
                        (data["student_id"],)).fetchone():
            errors.append(f"Student ID {data['student_id']} already exists (duplicate).")  # TC08
    if len(data["name"]) < 2:
        errors.append("Student name is required.")
    if data["gender"] not in GENDERS:
        errors.append("Select a gender.")
    try:
        dob = datetime.strptime(data["dob"], "%Y-%m-%d").date()
        if dob >= date.today():
            errors.append("Date of birth must be in the past.")
    except ValueError:
        errors.append("Enter a valid date of birth.")
    if data["email"] and not EMAIL_RE.match(data["email"]):
        errors.append("Enter a valid email address.")
    if not re.fullmatch(r"\d{10}", data["phone"]):
        errors.append("Phone number must be exactly 10 digits.")
    if data["guardian_phone"] and not re.fullmatch(r"\d{10}", data["guardian_phone"]):
        errors.append("Guardian phone must be exactly 10 digits.")
    if data["year"] not in YEARS:
        errors.append("Select a valid year.")
    if not re.fullmatch(r"\d{4}-\d{4}", data["academic_year"]):
        errors.append("Academic year must look like 2026-2027.")
    if data["course_id"] and data["department_id"]:
        ok = db.execute("SELECT 1 FROM courses WHERE id=? AND department_id=?",
                        (data["course_id"], data["department_id"])).fetchone()
        if not ok:
            errors.append("The selected course does not belong to the selected department.")
    return data, errors


# ------------------------------------------------------------ authentication
@app.route("/")
def index():
    return redirect(url_for("dashboard" if current_user() else "login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            row = None
            if user["role"] == "student":
                row = get_db().execute("SELECT name FROM students WHERE user_id=?", (user["id"],)).fetchone()
            elif user["role"] in ("faculty", "hod"):
                row = get_db().execute("SELECT name FROM faculty WHERE user_id=?", (user["id"],)).fetchone()
            session["display_name"] = row["name"] if row else "Administrator"
            flash("Login successful.", "success")  # TC01
            return redirect(url_for("dashboard"))
        flash("Invalid username or password.", "danger")  # TC02
    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("login"))


@app.route("/change-password", methods=["GET", "POST"])
@login_required
def change_password():
    if request.method == "POST":
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE id=?", (current_user(),)).fetchone()
        current = request.form.get("current_password", "")
        new = request.form.get("new_password", "")
        confirm = request.form.get("confirm_password", "")
        if not check_password_hash(user["password_hash"], current):
            flash("Current password is incorrect.", "danger")
        elif len(new) < 6:
            flash("New password must be at least 6 characters.", "danger")
        elif new != confirm:
            flash("New passwords do not match.", "danger")
        elif new == current:
            flash("New password must be different from the current one.", "danger")
        else:
            db.execute("UPDATE users SET password_hash=? WHERE id=?",
                       (generate_password_hash(new), current_user()))
            db.commit()
            flash("Password changed successfully.", "success")
            return redirect(url_for("dashboard"))
    return render_template("change_password.html")


# ---------------------------------------------------------------- dashboard
@app.route("/dashboard")
@login_required
def dashboard():
    db = get_db()
    role = session["role"]
    if role == "student":
        return redirect(url_for("my_profile"))
    dept_id = staff_department_id()
    where, params = ("WHERE s.department_id = ?", (dept_id,)) if dept_id else ("", ())
    stats = {
        "students": db.execute(f"SELECT COUNT(*) FROM students s {where}", params).fetchone()[0],
        "faculty": db.execute("SELECT COUNT(*) FROM faculty").fetchone()[0],
        "departments": db.execute("SELECT COUNT(*) FROM departments").fetchone()[0],
        "courses": db.execute("SELECT COUNT(*) FROM courses").fetchone()[0],
    }
    by_dept = db.execute("""
        SELECT d.code, d.name, COUNT(s.id) AS total
        FROM departments d LEFT JOIN students s ON s.department_id = d.id
        GROUP BY d.id ORDER BY d.code""").fetchall()
    by_year = db.execute(f"""
        SELECT s.year, COUNT(*) AS total FROM students s {where}
        GROUP BY s.year ORDER BY s.year""", params).fetchall()
    recent = db.execute(STUDENT_SELECT + (" WHERE s.department_id = ?" if dept_id else "") +
                        " ORDER BY s.id DESC LIMIT 5", params).fetchall()
    dept_name = None
    if dept_id:
        dept_name = db.execute("SELECT name FROM departments WHERE id=?", (dept_id,)).fetchone()["name"]
    return render_template("dashboard.html", stats=stats, by_dept=by_dept, by_year=by_year,
                           recent=recent, dept_name=dept_name)


# ------------------------------------------------------- student self-service
def my_student_row():
    return get_db().execute(STUDENT_SELECT + " WHERE s.user_id = ?", (current_user(),)).fetchone()


@app.route("/profile")
@roles_required("student")
def my_profile():
    student = my_student_row()
    if not student:
        abort(404)
    return render_template("profile.html", s=student, own=True)


@app.route("/profile/edit", methods=["GET", "POST"])
@roles_required("student")
def edit_my_profile():
    """Students can only update personal/contact information (not academic data)."""
    student = my_student_row()
    if not student:
        abort(404)
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        address = request.form.get("address", "").strip()
        g_name = request.form.get("guardian_name", "").strip()
        g_phone = request.form.get("guardian_phone", "").strip()
        errors = []
        if email and not EMAIL_RE.match(email):
            errors.append("Enter a valid email address.")
        if not re.fullmatch(r"\d{10}", phone):
            errors.append("Phone number must be exactly 10 digits.")
        if g_phone and not re.fullmatch(r"\d{10}", g_phone):
            errors.append("Guardian phone must be exactly 10 digits.")
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            db = get_db()
            db.execute("""UPDATE students SET email=?, phone=?, address=?, guardian_name=?,
                          guardian_phone=? WHERE id=?""",
                       (email, phone, address, g_name, g_phone, student["id"]))
            db.commit()
            flash("Your profile has been updated.", "success")
            return redirect(url_for("my_profile"))
    return render_template("edit_profile.html", s=student)


# --------------------------------------------------- student records (staff)
@app.route("/students")
@roles_required("admin", "faculty", "hod")
def students():
    db = get_db()
    q = request.args.get("q", "").strip()
    dept = request.args.get("dept", "").strip()
    course = request.args.get("course", "").strip()
    year = request.args.get("year", "").strip()

    sql, params = STUDENT_SELECT + " WHERE 1=1", []
    hod_dept = staff_department_id()
    if hod_dept:
        sql += " AND s.department_id = ?"
        params.append(hod_dept)
    if q:
        sql += " AND (s.student_id LIKE ? OR s.name LIKE ? OR s.email LIKE ? OR s.phone LIKE ?)"
        params += [f"%{q}%"] * 4
    if dept.isdigit():
        sql += " AND s.department_id = ?"
        params.append(int(dept))
    if course.isdigit():
        sql += " AND s.course_id = ?"
        params.append(int(course))
    if year in YEARS:
        sql += " AND s.year = ?"
        params.append(year)
    rows = db.execute(sql + " ORDER BY s.student_id", params).fetchall()
    return render_template("students.html", students=rows, q=q, dept=dept, course=course,
                           year=year, **lookups())


def lookups():
    db = get_db()
    return dict(
        departments=db.execute("SELECT * FROM departments ORDER BY code").fetchall(),
        courses=db.execute("""SELECT c.*, d.code AS dept_code FROM courses c
                              JOIN departments d ON d.id=c.department_id
                              ORDER BY d.code, c.name""").fetchall(),
        years=YEARS, sections=SECTIONS, genders=GENDERS)


@app.route("/students/<int:sid>")
@roles_required("admin", "faculty", "hod")
def student_detail(sid):
    s = get_db().execute(STUDENT_SELECT + " WHERE s.id = ?", (sid,)).fetchone()
    if not s:
        abort(404)
    hod_dept = staff_department_id()
    if hod_dept and s["department_id"] != hod_dept:
        abort(403)
    return render_template("profile.html", s=s, own=False)


@app.route("/students/add", methods=["GET", "POST"])
@roles_required("admin")
def add_student():
    db = get_db()
    form = {}
    if request.method == "POST":
        data, errors = validate_student(request.form, db)
        form = request.form
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            try:
                db.execute("BEGIN")
                uid = db.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,'student')",
                                 (data["student_id"], generate_password_hash(DEFAULT_STUDENT_PASSWORD))).lastrowid
                db.execute("""INSERT INTO students(user_id,student_id,name,gender,dob,email,phone,address,
                              guardian_name,guardian_phone,department_id,course_id,year,section,
                              academic_year,created_at)
                              VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                           (uid, data["student_id"], data["name"], data["gender"], data["dob"],
                            data["email"], data["phone"], data["address"], data["guardian_name"],
                            data["guardian_phone"], data["department_id"], data["course_id"],
                            data["year"], data["section"], data["academic_year"],
                            datetime.now().strftime("%Y-%m-%d %H:%M")))
                db.commit()
                flash(f"Student profile created. Login: {data['student_id']} / {DEFAULT_STUDENT_PASSWORD}", "success")  # TC03
                return redirect(url_for("students"))
            except sqlite3.IntegrityError:
                db.rollback()
                flash("Student ID already exists (duplicate).", "danger")
    return render_template("student_form.html", s=form, editing=False, **lookups())


@app.route("/students/<int:sid>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit_student(sid):
    db = get_db()
    s = db.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
    if not s:
        abort(404)
    form = s
    if request.method == "POST":
        data, errors = validate_student(request.form, db, editing_id=sid)
        form = {**request.form, "student_id": s["student_id"], "id": sid}
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            db.execute("""UPDATE students SET name=?,gender=?,dob=?,email=?,phone=?,address=?,
                          guardian_name=?,guardian_phone=?,department_id=?,course_id=?,year=?,
                          section=?,academic_year=? WHERE id=?""",
                       (data["name"], data["gender"], data["dob"], data["email"], data["phone"],
                        data["address"], data["guardian_name"], data["guardian_phone"],
                        data["department_id"], data["course_id"], data["year"], data["section"],
                        data["academic_year"], sid))
            db.commit()
            flash("Student information updated.", "success")  # TC04
            return redirect(url_for("student_detail", sid=sid))
    return render_template("student_form.html", s=form, editing=True, **lookups())


@app.route("/students/<int:sid>/delete", methods=["POST"])
@roles_required("admin")
def delete_student(sid):
    db = get_db()
    s = db.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
    if not s:
        abort(404)
    db.execute("DELETE FROM students WHERE id=?", (sid,))
    if s["user_id"]:
        db.execute("DELETE FROM users WHERE id=?", (s["user_id"],))
    db.commit()
    flash(f"Student {s['student_id']} deleted.", "success")  # TC05
    return redirect(url_for("students"))


@app.route("/students/<int:sid>/reset-password", methods=["POST"])
@roles_required("admin")
def reset_student_password(sid):
    db = get_db()
    s = db.execute("SELECT * FROM students WHERE id=?", (sid,)).fetchone()
    if not s or not s["user_id"]:
        abort(404)
    db.execute("UPDATE users SET password_hash=? WHERE id=?",
               (generate_password_hash(DEFAULT_STUDENT_PASSWORD), s["user_id"]))
    db.commit()
    flash(f"Password for {s['student_id']} reset to {DEFAULT_STUDENT_PASSWORD}.", "success")
    return redirect(url_for("student_detail", sid=sid))


# ------------------------------------------------------------ faculty (admin)
@app.route("/faculty")
@roles_required("admin")
def faculty_list():
    rows = get_db().execute("""
        SELECT f.*, d.code AS dept_code, u.username, u.role
        FROM faculty f JOIN departments d ON d.id=f.department_id
        LEFT JOIN users u ON u.id=f.user_id ORDER BY f.name""").fetchall()
    return render_template("faculty.html", faculty=rows)


@app.route("/faculty/add", methods=["GET", "POST"])
@roles_required("admin")
def add_faculty():
    db = get_db()
    form = {}
    if request.method == "POST":
        form = request.form
        f = {k: request.form.get(k, "").strip() for k in
             ("username", "name", "email", "phone", "designation", "role")}
        errors = []
        if len(f["name"]) < 2:
            errors.append("Faculty name is required.")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,20}", f["username"]):
            errors.append("Username must be 3-20 letters/numbers.")
        elif db.execute("SELECT 1 FROM users WHERE username=?", (f["username"],)).fetchone():
            errors.append("That username is already taken.")
        if f["role"] not in ("faculty", "hod"):
            errors.append("Select a role.")
        if f["email"] and not EMAIL_RE.match(f["email"]):
            errors.append("Enter a valid email address.")
        if f["phone"] and not re.fullmatch(r"\d{10}", f["phone"]):
            errors.append("Phone must be exactly 10 digits.")
        try:
            dept_id = int(request.form.get("department_id", ""))
        except ValueError:
            dept_id = None
            errors.append("Select a department.")
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            uid = db.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,?)",
                             (f["username"], generate_password_hash(DEFAULT_FACULTY_PASSWORD), f["role"])).lastrowid
            db.execute("""INSERT INTO faculty(user_id,name,email,phone,designation,department_id)
                          VALUES (?,?,?,?,?,?)""",
                       (uid, f["name"], f["email"], f["phone"], f["designation"], dept_id))
            db.commit()
            flash(f"Faculty added. Login: {f['username']} / {DEFAULT_FACULTY_PASSWORD}", "success")
            return redirect(url_for("faculty_list"))
    return render_template("faculty_form.html", f=form, editing=False, **lookups())


@app.route("/faculty/<int:fid>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit_faculty(fid):
    db = get_db()
    row = db.execute("""SELECT f.*, u.username, u.role FROM faculty f
                        LEFT JOIN users u ON u.id=f.user_id WHERE f.id=?""", (fid,)).fetchone()
    if not row:
        abort(404)
    form = row
    if request.method == "POST":
        form = {**request.form, "username": row["username"]}
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        phone = request.form.get("phone", "").strip()
        role = request.form.get("role", "")
        errors = []
        if len(name) < 2:
            errors.append("Faculty name is required.")
        if email and not EMAIL_RE.match(email):
            errors.append("Enter a valid email address.")
        if phone and not re.fullmatch(r"\d{10}", phone):
            errors.append("Phone must be exactly 10 digits.")
        if role not in ("faculty", "hod"):
            errors.append("Select a role.")
        try:
            dept_id = int(request.form.get("department_id", ""))
        except ValueError:
            dept_id = None
            errors.append("Select a department.")
        if errors:
            for e in errors:
                flash(e, "danger")
        else:
            db.execute("""UPDATE faculty SET name=?,email=?,phone=?,designation=?,department_id=?
                          WHERE id=?""",
                       (name, email, phone, request.form.get("designation", "").strip(), dept_id, fid))
            if row["user_id"]:
                db.execute("UPDATE users SET role=? WHERE id=?", (role, row["user_id"]))
            db.commit()
            flash("Faculty details updated.", "success")
            return redirect(url_for("faculty_list"))
    return render_template("faculty_form.html", f=form, editing=True, **lookups())


@app.route("/faculty/<int:fid>/delete", methods=["POST"])
@roles_required("admin")
def delete_faculty(fid):
    db = get_db()
    row = db.execute("SELECT * FROM faculty WHERE id=?", (fid,)).fetchone()
    if not row:
        abort(404)
    db.execute("DELETE FROM faculty WHERE id=?", (fid,))
    if row["user_id"]:
        db.execute("DELETE FROM users WHERE id=?", (row["user_id"],))
    db.commit()
    flash("Faculty member deleted.", "success")
    return redirect(url_for("faculty_list"))


# ------------------------------------------------- courses & departments
@app.route("/academics")
@roles_required("admin")
def academics():
    db = get_db()
    depts = db.execute("""SELECT d.*, (SELECT COUNT(*) FROM students s WHERE s.department_id=d.id) AS students,
                          (SELECT COUNT(*) FROM courses c WHERE c.department_id=d.id) AS courses
                          FROM departments d ORDER BY d.code""").fetchall()
    courses = db.execute("""SELECT c.*, d.code AS dept_code,
                            (SELECT COUNT(*) FROM students s WHERE s.course_id=c.id) AS students
                            FROM courses c JOIN departments d ON d.id=c.department_id
                            ORDER BY d.code, c.name""").fetchall()
    return render_template("academics.html", depts=depts, courses=courses)


@app.route("/departments/add", methods=["POST"])
@roles_required("admin")
def add_department():
    code = request.form.get("code", "").strip().upper()
    name = request.form.get("name", "").strip()
    if not code or not name:
        flash("Department code and name are required.", "danger")
    else:
        try:
            db = get_db()
            db.execute("INSERT INTO departments(code,name) VALUES (?,?)", (code, name))
            db.commit()
            flash("Department added.", "success")
        except sqlite3.IntegrityError:
            flash("A department with that code or name already exists.", "danger")
    return redirect(url_for("academics"))


@app.route("/departments/<int:did>/delete", methods=["POST"])
@roles_required("admin")
def delete_department(did):
    db = get_db()
    try:
        db.execute("DELETE FROM departments WHERE id=?", (did,))
        db.commit()
        flash("Department deleted.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Cannot delete: students, faculty or courses still belong to this department.", "danger")
    return redirect(url_for("academics"))


@app.route("/courses/add", methods=["POST"])
@roles_required("admin")
def add_course():
    name = request.form.get("name", "").strip()
    try:
        dept = int(request.form.get("department_id", ""))
        years = int(request.form.get("duration_years", "4"))
        if not name or not 1 <= years <= 6:
            raise ValueError
        db = get_db()
        db.execute("INSERT INTO courses(name,department_id,duration_years) VALUES (?,?,?)",
                   (name, dept, years))
        db.commit()
        flash("Course added.", "success")
    except ValueError:
        flash("Enter a course name, department and a duration of 1-6 years.", "danger")
    except sqlite3.IntegrityError:
        flash("That course already exists in this department.", "danger")
    return redirect(url_for("academics"))


@app.route("/courses/<int:cid>/delete", methods=["POST"])
@roles_required("admin")
def delete_course(cid):
    db = get_db()
    try:
        db.execute("DELETE FROM courses WHERE id=?", (cid,))
        db.commit()
        flash("Course deleted.", "success")
    except sqlite3.IntegrityError:
        db.rollback()
        flash("Cannot delete: students are enrolled in this course.", "danger")
    return redirect(url_for("academics"))


# ------------------------------------------------------------------ reports
def report_rows(args):
    sql, params = STUDENT_SELECT + " WHERE 1=1", []
    hod_dept = staff_department_id()
    dept = args.get("dept", "")
    if hod_dept:
        sql += " AND s.department_id=?"
        params.append(hod_dept)
    elif dept.isdigit():
        sql += " AND s.department_id=?"
        params.append(int(dept))
    if args.get("year") in YEARS:
        sql += " AND s.year=?"
        params.append(args["year"])
    if args.get("academic_year", "").strip():
        sql += " AND s.academic_year=?"
        params.append(args["academic_year"].strip())
    return get_db().execute(sql + " ORDER BY d.code, s.year, s.student_id", params).fetchall()


@app.route("/reports")
@roles_required("admin", "hod")
def reports():
    rows = report_rows(request.args)
    summary = {}
    for r in rows:
        key = (r["dept_code"], r["course_name"], r["year"])
        summary[key] = summary.get(key, 0) + 1
    summary = [dict(dept=k[0], course=k[1], year=k[2], total=v) for k, v in sorted(summary.items())]
    gender = {}
    for r in rows:
        gender[r["gender"]] = gender.get(r["gender"], 0) + 1
    return render_template("reports.html", rows=rows, summary=summary, gender=gender,
                           args=request.args, generated=datetime.now().strftime("%d-%m-%Y %H:%M"),
                           **lookups())


@app.route("/reports/export.csv")
@roles_required("admin", "hod")
def export_report():
    rows = report_rows(request.args)
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Student ID", "Name", "Gender", "DOB", "Email", "Phone", "Department",
                "Course", "Year", "Section", "Academic Year"])
    for r in rows:
        w.writerow([r["student_id"], r["name"], r["gender"], r["dob"], r["email"], r["phone"],
                    r["dept_code"], r["course_name"], r["year"], r["section"], r["academic_year"]])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=student_report.csv"})


@app.template_filter("dmy")
def dmy(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return value or "—"


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
