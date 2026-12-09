import os
from flask import Flask, request, jsonify, render_template, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from functools import wraps
import sqlite3
from pathlib import Path

app = Flask(__name__)
app.secret_key = os.environ.get(
    "SECRET_KEY",
    "local-development-only-key"
)

# Database file
DATABASE = Path(__file__).parent / "edutrack.db"


# 1. DATABASE CONNECTION
def get_db():

    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row

    return conn


# 2. CREATE DATABASE TABLE
def init_db():

    conn = get_db()

    conn.execute("""
        CREATE TABLE IF NOT EXISTS students (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            roll_no TEXT UNIQUE NOT NULL,
            student_class TEXT NOT NULL,
            email TEXT UNIQUE
        )
    """)


    # CREATE ATTENDANCE TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            attendance_date TEXT NOT NULL,
            status TEXT NOT NULL
                CHECK(status IN ('Present', 'Absent', 'Leave')),
            FOREIGN KEY (student_id) REFERENCES students(id),
            UNIQUE(student_id, attendance_date)
        )
    """)
       

    # CREATE MARKS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS marks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            student_id INTEGER NOT NULL,
            subject TEXT NOT NULL,
            marks_obtained REAL NOT NULL
                CHECK(marks_obtained >= 0 AND marks_obtained <= 100),
            FOREIGN KEY (student_id) REFERENCES students(id),
            UNIQUE(student_id, subject)
        )
    """)

        # CREATE USERS TABLE
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL
        )
    """)


    # Add role column if it does not exist
    columns = [
        row["name"]
        for row in conn.execute("PRAGMA table_info(users)").fetchall()
    ]

    if "role" not in columns:
        conn.execute(
            "ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'"
        )

    if "student_id" not in columns:
        conn.execute(
            "ALTER TABLE users ADD COLUMN student_id INTEGER"
        )


    # CREATE DEFAULT ADMIN
    admin = conn.execute(
        "SELECT id FROM users WHERE username = ?",
        ("admin",)
    ).fetchone()

    if not admin:
        password_hash = generate_password_hash("EduTrack@123")

        conn.execute("""
            INSERT INTO users (username, password)
            VALUES (?, ?)
        """, ("admin", password_hash))


    conn.commit()
    conn.close()


# LOGIN REQUIRED DECORATOR
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))

        if session.get("role") != "admin":
            return "Access Denied: Admin only", 403

        return f(*args, **kwargs)

    return decorated_function



# LOGIN PAGE



@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        if session.get("role") == "student":
            return redirect(url_for("student_dashboard"))
        return redirect(url_for("home"))

    error = None

    if request.method == "POST":
        username = request.form.get("username")
        password = request.form.get("password")

        conn = get_db()
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?",
            (username,)
        ).fetchone()
        conn.close()

        if user and check_password_hash(user["password"], password):
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            session["student_id"] = user["student_id"]

            if user["role"] == "student":
                return redirect(url_for("student_dashboard"))

            return redirect(url_for("home"))

        error = "Invalid username or password"

    return render_template("login.html", error=error)




# STUDENT DASHBOARD
@app.route("/student-dashboard")
@login_required
def student_dashboard():

    if session.get("role") != "student":
        return "Access Denied", 403

    student_id = session.get("student_id")

    conn = get_db()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (student_id,)
    ).fetchone()

    marks = conn.execute(
        "SELECT subject, marks_obtained FROM marks WHERE student_id = ?",
        (student_id,)
    ).fetchall()

    attendance = conn.execute("""
        SELECT
            COUNT(*) AS total_days,
            SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present_days
        FROM attendance
        WHERE student_id = ?
    """, (student_id,)).fetchone()

    conn.close()

    if not student:
        return "Student record not found", 404

    total_days = attendance["total_days"] or 0
    present_days = attendance["present_days"] or 0

    attendance_percentage = (
        round((present_days / total_days) * 100, 2)
        if total_days else 0
    )

    return render_template(
        "student_dashboard.html",
        student=student,
        marks=marks,
        attendance_percentage=attendance_percentage
    )


# HOME PAGE / DASHBOARD
@app.route("/")
@admin_required
def home():
    return render_template("index.html")


# LOGOUT
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


# PROTECT APIs
@app.before_request
def protect_api():

    if request.path.startswith("/api/"):
        if request.path == "/api/health":
            return None

        if "user_id" not in session:
            return jsonify({
                "status": "error",
                "message": "Please login first"
            }), 401



# STUDENTS PAGE
@app.route("/students")
@admin_required
def students_page():
    return render_template("students.html")

    # STUDENT PROFILE PAGE
@app.route("/student-profile/<int:student_id>")
@login_required
def student_profile(student_id):
    if session.get("role") == "student" and session.get("student_id") != student_id:
        return "Access Denied", 403
    conn = get_db()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (student_id,)
    ).fetchone()

    if not student:
        conn.close()
        return "Student not found", 404

    marks = conn.execute(
        "SELECT subject, marks_obtained FROM marks WHERE student_id = ?",
        (student_id,)
    ).fetchall()

    attendance = conn.execute("""
        SELECT
            COUNT(*) AS total_days,
            SUM(CASE WHEN status = 'Present' THEN 1 ELSE 0 END) AS present_days
        FROM attendance
        WHERE student_id = ?
    """, (student_id,)).fetchone()

    conn.close()

    total_days = attendance["total_days"] or 0
    present_days = attendance["present_days"] or 0

    attendance_percentage = round(
        (present_days / total_days) * 100, 2
    ) if total_days else 0

    return render_template(
        "student_profile.html",
        student=student,
        marks=marks,
        attendance_percentage=attendance_percentage
    )


# ATTENDANCE PAGE
@app.route("/attendance")
@login_required
def attendance_page():
    return render_template("attendance.html")

    # MARKS PAGE
@app.route("/marks")
@login_required
def marks_page():
    return render_template("marks.html")

    # REPORT PAGE
@app.route("/reports")
@login_required
@admin_required
def reports_page():
    return render_template("reports.html")


# 4. API HEALTH CHECK
@app.route("/api/health", methods=["GET"])
def health():
    return jsonify({
        "status": "success",
        "message": "EduTrack API is working"
    })



# 5. GET ALL STUDENTS API
@app.route("/api/students", methods=["GET"])
@admin_required
def get_students():

    conn = get_db()

    students = conn.execute(
        "SELECT * FROM students"
    ).fetchall()

    conn.close()

    student_list = [dict(student) for student in students]

    return jsonify({
        "status": "success",
        "total_students": len(student_list),
        "students": student_list
    })


# 6. ADD STUDENT API
@app.route("/api/students", methods=["POST"])
@admin_required
def add_student():

    data = request.get_json(silent=True)

    if not data:
        return jsonify({
            "status": "error",
            "message": "Please send JSON data"
        }), 400

    name = data.get("name")
    roll_no = data.get("roll_no")
    student_class = data.get("student_class")
    email = data.get("email")

    if not name or not roll_no or not student_class:

        return jsonify({
            "status": "error",
            "message": "Name, roll number and class are required"
        }), 400

    conn = get_db()

    try:

        conn.execute("""
            INSERT INTO students
            (name, roll_no, student_class, email)
            VALUES (?, ?, ?, ?)
        """, (name, roll_no, student_class, email))

        conn.commit()

        return jsonify({
            "status": "success",
            "message": "Student added successfully"
        }), 201

    except sqlite3.IntegrityError:

        return jsonify({
            "status": "error",
            "message": "Roll number or email already exists"
        }), 409

    finally:
        conn.close()


# CREATE STUDENT LOGIN ACCOUNT API
@app.route("/api/student-accounts", methods=["POST"])
@admin_required
def create_student_account():

    data = request.get_json(silent=True)

    if not data:
        return jsonify({
            "status": "error",
            "message": "JSON data required"
        }), 400

    student_id = data.get("student_id")
    username = data.get("username")
    password = data.get("password")

    if not student_id or not username or not password:
        return jsonify({
            "status": "error",
            "message": "Student ID, username and password are required"
        }), 400

    if len(password) < 8:
        return jsonify({
            "status": "error",
            "message": "Password must be at least 8 characters"
        }), 400

    conn = get_db()

    try:
        student = conn.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if not student:
            return jsonify({
                "status": "error",
                "message": "Student not found"
            }), 404

        existing = conn.execute(
            "SELECT id FROM users WHERE student_id = ?",
            (student_id,)
        ).fetchone()

        if existing:
            return jsonify({
                "status": "error",
                "message": "This student already has a login account"
            }), 409

        conn.execute("""
            INSERT INTO users (username, password, role, student_id)
            VALUES (?, ?, 'student', ?)
        """, (
            username,
            generate_password_hash(password),
            student_id
        ))

        conn.commit()

        return jsonify({
            "status": "success",
            "message": "Student login account created successfully"
        }), 201

    except sqlite3.IntegrityError:
        return jsonify({
            "status": "error",
            "message": "Username already exists"
        }), 409

    finally:
        conn.close()

  

# UPDATE STUDENT API
@app.route("/api/students/<int:student_id>", methods=["PUT"])
@admin_required
def update_student(student_id):

    data = request.get_json(silent=True)

    if not data:
        return jsonify({
            "status": "error",
            "message": "JSON data required"
        }), 400

    conn = get_db()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (student_id,)
    ).fetchone()

    if not student:
        conn.close()
        return jsonify({
            "status": "error",
            "message": "Student not found"
        }), 404

    name = data.get("name", student["name"])
    roll_no = data.get("roll_no", student["roll_no"])
    student_class = data.get(
        "student_class", student["student_class"]
    )
    email = data.get("email", student["email"])

    try:
        conn.execute("""
            UPDATE students
            SET name = ?, roll_no = ?,
                student_class = ?, email = ?
            WHERE id = ?
        """, (name, roll_no, student_class, email, student_id))

        conn.commit()

        return jsonify({
            "status": "success",
            "message": "Student updated successfully"
        })

    except sqlite3.IntegrityError:
        return jsonify({
            "status": "error",
            "message": "Roll number or email already exists"
        }), 409

    finally:
        conn.close()

   
# DELETE STUDENT API
@app.route("/api/students/<int:student_id>", methods=["DELETE"])
@admin_required
def delete_student(student_id):

    conn = get_db()

    student = conn.execute(
        "SELECT * FROM students WHERE id = ?",
        (student_id,)
    ).fetchone()

    if not student:
        conn.close()
        return jsonify({
            "status": "error",
            "message": "Student not found"
        }), 404

    conn.execute(
        "DELETE FROM students WHERE id = ?",
        (student_id,)
    )



    conn.commit()
    conn.close()

    return jsonify({
        "status": "success",
        "message": "Student deleted successfully"
    })


# 8. ADD ATTENDANCE API
@app.route("/api/attendance", methods=["POST"])
def add_attendance():

    data = request.get_json(silent=True)

    if not data:
        return jsonify({
            "status": "error",
            "message": "Please send JSON data"
        }), 400

    student_id = data.get("student_id")
    attendance_date = data.get("attendance_date")
    status = data.get("status")

    if not student_id or not attendance_date or not status:
        return jsonify({
            "status": "error",
            "message": "Student ID, date and status are required"
        }), 400

    if status not in ["Present", "Absent", "Leave"]:
        return jsonify({
            "status": "error",
            "message": "Status must be Present, Absent or Leave"
        }), 400

    conn = get_db()

    try:
        student = conn.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if not student:
            return jsonify({
                "status": "error",
                "message": "Student not found"
            }), 404

        conn.execute("""
            INSERT INTO attendance
            (student_id, attendance_date, status)
            VALUES (?, ?, ?)
        """, (student_id, attendance_date, status))

        conn.commit()

        return jsonify({
            "status": "success",
            "message": "Attendance marked successfully"
        }), 201

    except sqlite3.IntegrityError:
        return jsonify({
            "status": "error",
            "message": "Attendance already marked for this date"
        }), 409

    finally:
        conn.close()



# GET ALL ATTENDANCE API
@app.route("/api/attendance", methods=["GET"])
@login_required
@admin_required
def get_attendance():
    conn = sqlite3.connect("edutrack.db")
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM attendance")
    records = cursor.fetchall()

    attendance_list = []

    for record in records:
        attendance_list.append(dict(record))

    conn.close()

    return jsonify(attendance_list)

# UPDATE ATTENDANCE API
@app.route("/api/attendance/<int:attendance_id>", methods=["PUT"])
@login_required
@admin_required
def update_attendance(attendance_id):
    data = request.get_json(silent=True) or {}
    status = data.get("status")

    if status not in ["Present", "Absent", "Leave"]:
        return jsonify({
            "status": "error",
            "message": "Invalid attendance status"
        }), 400

    conn = get_db()

    try:
        cursor = conn.execute(
            "UPDATE attendance SET status = ? WHERE id = ?",
            (status, attendance_id)
        )
        conn.commit()

        if cursor.rowcount == 0:
            return jsonify({
                "status": "error",
                "message": "Attendance record not found"
            }), 404

        return jsonify({
            "status": "success",
            "message": "Attendance updated successfully"
        })

    finally:
        conn.close()


# DELETE ATTENDANCE API
@app.route("/api/attendance/<int:attendance_id>", methods=["DELETE"])
@login_required
@admin_required
def delete_attendance(attendance_id):
    conn = get_db()

    try:
        cursor = conn.execute(
            "DELETE FROM attendance WHERE id = ?",
            (attendance_id,)
        )
        conn.commit()

        if cursor.rowcount == 0:
            return jsonify({
                "status": "error",
                "message": "Attendance record not found"
            }), 404

        return jsonify({
            "status": "success",
            "message": "Attendance deleted successfully"
        })

    finally:
        conn.close()


# STUDENT ATTENDANCE SUMMARY API
@app.route("/api/attendance/summary", methods=["GET"])
@login_required
@admin_required
def attendance_summary():
    conn = get_db()

    try:
        records = conn.execute("""
            SELECT
                students.id AS student_id,
                students.name,
                students.roll_no,
                COUNT(attendance.id) AS total_days,
                SUM(CASE WHEN attendance.status = 'Present'
                    THEN 1 ELSE 0 END) AS present_days,
                SUM(CASE WHEN attendance.status = 'Absent'
                    THEN 1 ELSE 0 END) AS absent_days,
                SUM(CASE WHEN attendance.status = 'Leave'
                    THEN 1 ELSE 0 END) AS leave_days
            FROM students
            LEFT JOIN attendance
                ON students.id = attendance.student_id
            GROUP BY students.id
            ORDER BY students.name
        """).fetchall()

        summary = []

        for record in records:
            item = dict(record)
            total = item["total_days"]
            item["percentage"] = round(
                (item["present_days"] / total) * 100, 2
            ) if total else 0
            summary.append(item)

        return jsonify({
            "status": "success",
            "summary": summary
        })

    finally:
        conn.close()


   

# ADD MARKS API
@app.route("/api/marks", methods=["POST"])
def add_marks():

    data = request.get_json(silent=True)

    if not data:
        return jsonify({
            "status": "error",
            "message": "Please send JSON data"
        }), 400

    student_id = data.get("student_id")
    subject = data.get("subject")
    marks_obtained = data.get("marks_obtained")

    if student_id is None or not subject or marks_obtained is None:
        return jsonify({
            "status": "error",
            "message": "Student ID, subject and marks are required"
        }), 400

    try:
        marks_obtained = float(marks_obtained)
    except (ValueError, TypeError):
        return jsonify({
            "status": "error",
            "message": "Marks must be a number"
        }), 400

    if not 0 <= marks_obtained <= 100:
        return jsonify({
            "status": "error",
            "message": "Marks must be between 0 and 100"
        }), 400

    conn = get_db()

    try:
        student = conn.execute(
            "SELECT id FROM students WHERE id = ?",
            (student_id,)
        ).fetchone()

        if not student:
            return jsonify({
                "status": "error",
                "message": "Student not found"
            }), 404

        conn.execute("""
            INSERT INTO marks
            (student_id, subject, marks_obtained)
            VALUES (?, ?, ?)
        """, (student_id, subject, marks_obtained))

        conn.commit()

        return jsonify({
            "status": "success",
            "message": "Marks added successfully"
        }), 201

    except sqlite3.IntegrityError:
        return jsonify({
            "status": "error",
            "message": "Marks for this subject already exist"
        }), 409

    finally:
        conn.close()


# GET ALL MARKS API
@app.route("/api/marks", methods=["GET"])
@login_required
@admin_required
def get_marks():

    conn = get_db()

    marks = conn.execute("""
        SELECT
            marks.id,
            marks.student_id,
            students.name,
            students.roll_no,
            marks.subject,
            marks.marks_obtained
        FROM marks
        JOIN students
        ON marks.student_id = students.id
        ORDER BY students.name
    """).fetchall()

    conn.close()

    marks_list = [
        dict(record) for record in marks
    ]

    return jsonify({
        "status": "success",
        "total_records": len(marks_list),
        "marks": marks_list
    })

    
# UPDATE MARKS API
@app.route("/api/marks/<int:mark_id>", methods=["PUT"])
@login_required
@admin_required
def update_marks(mark_id):

    data = request.get_json(silent=True)

    if not data or "marks_obtained" not in data:
        return jsonify({
            "status": "error",
            "message": "Please provide marks_obtained"
        }), 400

    try:
        marks_obtained = float(data["marks_obtained"])
    except (ValueError, TypeError):
        return jsonify({
            "status": "error",
            "message": "Marks must be a number"
        }), 400

    if not 0 <= marks_obtained <= 100:
        return jsonify({
            "status": "error",
            "message": "Marks must be between 0 and 100"
        }), 400

    conn = get_db()

    mark = conn.execute(
        "SELECT id FROM marks WHERE id = ?",
        (mark_id,)
    ).fetchone()

    if not mark:
        conn.close()
        return jsonify({
            "status": "error",
            "message": "Marks record not found"
        }), 404

    conn.execute(
        "UPDATE marks SET marks_obtained = ? WHERE id = ?",
        (marks_obtained, mark_id)
    )

    conn.commit()
    conn.close()

    return jsonify({
        "status": "success",
        "message": "Marks updated successfully"
    })

# DELETE MARKS API

@app.route("/api/marks/<int:mark_id>", methods=["DELETE"])
@login_required
@admin_required
def delete_marks(mark_id):
    conn = get_db()

    mark = conn.execute(
        "SELECT id FROM marks WHERE id = ?", (mark_id,)
    ).fetchone()

    if not mark:
        conn.close()
        return jsonify({
            "status": "error",
            "message": "Marks record not found"
        }), 404

    conn.execute("DELETE FROM marks WHERE id = ?", (mark_id,))
    conn.commit()
    conn.close()

    return jsonify({
        "status": "success",
        "message": "Marks deleted successfully"
    })


      

    

# DASHBOARD API
@app.route("/api/dashboard", methods=["GET"])
@login_required
@admin_required
def dashboard():

    conn = get_db()

    total_students = conn.execute(
        "SELECT COUNT(*) FROM students"
    ).fetchone()[0]

    total_attendance = conn.execute(
        "SELECT COUNT(*) FROM attendance"
    ).fetchone()[0]

    total_marks = conn.execute(
        "SELECT COUNT(*) FROM marks"
    ).fetchone()[0]

    average_marks = conn.execute(
        "SELECT AVG(marks_obtained) FROM marks"
    ).fetchone()[0]

    students_above_75 = conn.execute("""
        SELECT COUNT(*)
        FROM (
            SELECT student_id
            FROM marks
            GROUP BY student_id
            HAVING AVG(marks_obtained) > 75
        )
    """).fetchone()[0]

    conn.close()

    return jsonify({
        "status": "success",
        "dashboard": {
            "total_students": total_students,
            "total_attendance_records": total_attendance,
            "total_marks_records": total_marks,
            "average_marks": round(average_marks, 2)
                if average_marks is not None else 0,
            "students_above_75": students_above_75
        }
    })



# 8. START SERVER
if __name__ == "__main__":

    init_db()

    app.run(debug=True)
