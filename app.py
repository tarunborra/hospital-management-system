import os
import re
import secrets
import smtplib
import sqlite3
import uuid
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from functools import wraps

from flask import (
    Flask,
    abort,
    flash,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from config import Config

app = Flask(__name__)
app.config.from_object(Config)

# Ensure the upload directory exists on startup
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)


# ---------------------------------------------------------------------------
# Database Helper Functions & Auto-Initialization (SQLite)
# ---------------------------------------------------------------------------

def get_db_connection():
    """Create and return a SQLite database connection with foreign keys enabled."""
    conn = sqlite3.connect(app.config["DATABASE_PATH"], timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _row_to_dict(row):
    """Convert a sqlite3.Row to a dict and parse timestamp columns into datetime."""
    if row is None:
        return None
    data = dict(row)
    for col in ("created_at", "uploaded_at"):
        val = data.get(col)
        if isinstance(val, str) and val:
            try:
                data[col] = datetime.fromisoformat(val)
            except ValueError:
                pass
    return data


def fetch_one(query, params=()):
    """Execute a SELECT query and return a single row as a dict."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(query, params)
        return _row_to_dict(cursor.fetchone())
    finally:
        conn.close()


def fetch_all(query, params=()):
    """Execute a SELECT query and return all rows as a list of dicts."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(query, params)
        return [_row_to_dict(r) for r in cursor.fetchall()]
    finally:
        conn.close()


def execute_query(query, params=()):
    """Execute an INSERT, UPDATE, or DELETE query and commit."""
    conn = get_db_connection()
    try:
        cursor = conn.execute(query, params)
        conn.commit()
        return cursor.lastrowid
    except sqlite3.Error:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create SQLite tables if missing and seed sample data on first run."""
    conn = get_db_connection()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                email TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('admin', 'doctor', 'patient', 'laboratory')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS patients (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                age INTEGER NOT NULL,
                gender TEXT NOT NULL CHECK (gender IN ('Male', 'Female', 'Other')),
                phone TEXT NOT NULL,
                address TEXT NOT NULL,
                blood_group TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE
            );

            CREATE TABLE IF NOT EXISTS doctors (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                specialization TEXT NOT NULL,
                phone TEXT NOT NULL,
                qualification TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE
            );

            CREATE TABLE IF NOT EXISTS laboratory_staff (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE
            );

            CREATE TABLE IF NOT EXISTS appointments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER NOT NULL,
                appointment_date TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Approved', 'Rejected', 'Completed')),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE ON UPDATE CASCADE,
                FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE ON UPDATE CASCADE
            );

            CREATE TABLE IF NOT EXISTS health_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                uploaded_by INTEGER NOT NULL,
                report_title TEXT NOT NULL,
                description TEXT,
                file_path TEXT NOT NULL,
                report_status TEXT NOT NULL DEFAULT 'Pending' CHECK (report_status IN ('Pending', 'Processing', 'Completed')),
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE ON UPDATE CASCADE,
                FOREIGN KEY (uploaded_by) REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE
            );

            CREATE TABLE IF NOT EXISTS prescriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id INTEGER NOT NULL,
                doctor_id INTEGER NOT NULL,
                diagnosis TEXT NOT NULL,
                prescription_details TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (patient_id) REFERENCES patients(id) ON DELETE CASCADE ON UPDATE CASCADE,
                FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE ON UPDATE CASCADE
            );

            CREATE TABLE IF NOT EXISTS password_reset_otps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                email TEXT NOT NULL,
                phone TEXT NOT NULL,
                otp_hash TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                is_used INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE ON UPDATE CASCADE
            );
            """
        )

        # Seed sample records only if no users exist yet
        existing_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if existing_count == 0:
            admin_pw = generate_password_hash("admin123", method="pbkdf2:sha256")
            doc_pw = generate_password_hash("doctor123", method="pbkdf2:sha256")
            lab_pw = generate_password_hash("lab123", method="pbkdf2:sha256")
            pat_pw = generate_password_hash("patient123", method="pbkdf2:sha256")

            conn.executemany(
                "INSERT OR IGNORE INTO users (id, username, email, password, role) VALUES (?, ?, ?, ?, ?)",
                [
                    (1, "admin", "admin@hospital.com", admin_pw, "admin"),
                    (2, "dr_sharma", "sharma@hospital.com", doc_pw, "doctor"),
                    (3, "dr_patel", "patel@hospital.com", doc_pw, "doctor"),
                    (4, "lab_kumar", "lab@hospital.com", lab_pw, "laboratory"),
                    (5, "patient_ananya", "ananya@example.com", pat_pw, "patient"),
                    (6, "patient_rahul", "rahul@example.com", pat_pw, "patient"),
                ],
            )

            conn.executemany(
                "INSERT OR IGNORE INTO doctors (id, user_id, full_name, specialization, phone, qualification) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (1, 2, "Dr. Aarav Sharma", "Cardiology", "9876543210", "MD, DM (Cardiology)"),
                    (2, 3, "Dr. Priya Patel", "General Medicine", "9876543211", "MBBS, MD (Medicine)"),
                ],
            )

            conn.execute(
                "INSERT OR IGNORE INTO laboratory_staff (id, user_id, full_name, phone) VALUES (?, ?, ?, ?)",
                (1, 4, "Rohan Kumar", "9876543220"),
            )

            conn.executemany(
                "INSERT OR IGNORE INTO patients (id, user_id, full_name, age, gender, phone, address, blood_group) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                [
                    (1, 5, "Ananya Verma", 28, "Female", "9876543230", "12 MG Road, Bengaluru", "O+"),
                    (2, 6, "Rahul Nair", 35, "Male", "9876543231", "45 Park Street, Kolkata", "A+"),
                ],
            )

            today = date.today()
            conn.executemany(
                "INSERT OR IGNORE INTO appointments (id, patient_id, doctor_id, appointment_date, reason, status) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (1, 1, 1, (today + timedelta(days=2)).isoformat(), "Routine cardiac checkup and ECG review", "Approved"),
                    (2, 1, 2, (today - timedelta(days=5)).isoformat(), "Seasonal fever and fatigue consultation", "Completed"),
                    (3, 2, 1, (today + timedelta(days=4)).isoformat(), "Blood pressure follow-up and cholesterol review", "Pending"),
                ],
            )

            conn.executemany(
                "INSERT OR IGNORE INTO health_reports (id, patient_id, uploaded_by, report_title, description, file_path, report_status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (1, 1, 4, "Complete Blood Count (CBC)", "Routine hematology blood panel requested by General Medicine.", "sample_cbc_report.pdf", "Completed"),
                    (2, 2, 4, "Lipid Profile & Cholesterol Panel", "Fasting lipid panel for cardiovascular risk evaluation.", "sample_lipid_profile.pdf", "Completed"),
                    (3, 1, 4, "Thyroid Function Test (TSH, T3, T4)", "Sample received; laboratory verification in progress.", "sample_thyroid_panel.pdf", "Processing"),
                ],
            )

            conn.executemany(
                "INSERT OR IGNORE INTO prescriptions (id, patient_id, doctor_id, diagnosis, prescription_details) VALUES (?, ?, ?, ?, ?)",
                [
                    (
                        1,
                        1,
                        2,
                        "Mild viral fever and dehydration",
                        "1. Paracetamol 500mg - 1 tablet twice daily after meals for 3 days.\n"
                        "2. Oral Rehydration Salts (ORS) - 1 sachet in 1L water daily.\n"
                        "3. Adequate rest and warm fluids.",
                    ),
                    (
                        2,
                        2,
                        1,
                        "Borderline elevated LDL cholesterol",
                        "1. Dietary modification: low saturated fat and high fiber.\n"
                        "2. Brisk walking 30 minutes daily.\n"
                        "3. Repeat lipid profile after 3 months.",
                    ),
                ],
            )

        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Security & Utility Helpers
# ---------------------------------------------------------------------------

def allowed_file(filename):
    """Validate that the uploaded file has an allowed extension (.pdf)."""
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in app.config["ALLOWED_EXTENSIONS"]
    )


def is_valid_pdf_stream(file_storage):
    """Verify the uploaded file begins with the standard PDF signature."""
    header = file_storage.stream.read(5)
    file_storage.stream.seek(0)
    return header == b"%PDF-"


def is_valid_email(email):
    """Basic email format validation."""
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email))


def redirect_by_role(role):
    """Return the dashboard redirect URL for a given user role."""
    role_routes = {
        "admin": "admin_dashboard",
        "doctor": "doctor_dashboard",
        "patient": "patient_dashboard",
        "laboratory": "laboratory_dashboard",
    }
    endpoint = role_routes.get(role, "index")
    return redirect(url_for(endpoint))


def get_display_name(user):
    """Fetch the user's full display name from their role profile table."""
    role = user["role"]
    user_id = user["id"]
    if role == "admin":
        return "Administrator"
    table_map = {
        "doctor": "doctors",
        "patient": "patients",
        "laboratory": "laboratory_staff",
    }
    table = table_map.get(role)
    if table:
        row = fetch_one(f"SELECT full_name FROM {table} WHERE user_id = ?", (user_id,))
        if row:
            return row["full_name"]
    return user["username"]


def login_required(f):
    """Decorator to require an authenticated session."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access this page.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated_function


def role_required(*roles):
    """Decorator to restrict route access to specific user roles."""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login"))
            if session.get("role") not in roles:
                flash("Access denied. You do not have permission to view that page.", "danger")
                return redirect_by_role(session.get("role"))
            return f(*args, **kwargs)
        return decorated_function
    return decorator


@app.before_request
def block_direct_upload_access():
    """Prevent unrestricted public URL access to uploaded health reports."""
    if request.path.startswith("/static/uploads/"):
        abort(403)


@app.errorhandler(403)
def forbidden_error(error):
    return render_template("error.html", code=403, title="Access Forbidden",
                           message="You are not authorized to access this resource."), 403


@app.errorhandler(404)
def not_found_error(error):
    return render_template("error.html", code=404, title="Page Not Found",
                           message="The page you are looking for does not exist."), 404


@app.errorhandler(413)
def file_too_large(error):
    flash("Uploaded file is too large. Maximum allowed size is 16 MB.", "danger")
    return redirect(request.referrer or url_for("index"))


# ---------------------------------------------------------------------------
# Public & Authentication Routes
# ---------------------------------------------------------------------------

@app.route("/")
def index():
    """Render the Hospital Management System home page."""
    stats = {
        "doctors": fetch_one("SELECT COUNT(*) AS count FROM doctors")["count"],
        "patients": fetch_one("SELECT COUNT(*) AS count FROM patients")["count"],
        "reports": fetch_one("SELECT COUNT(*) AS count FROM health_reports")["count"],
    }
    return render_template("index.html", stats=stats)


def _authenticate_and_sign_in(identifier, password, selected_role, patient_only=False):
    """Validate credentials and role, populate session on success, or return an error message."""
    if not identifier or not password:
        return False, "Please enter both username/email and password."

    user = fetch_one(
        "SELECT * FROM users WHERE username = ? OR email = ?",
        (identifier, identifier),
    )

    if not user or not check_password_hash(user["password"], password):
        return False, "Invalid username/email or password."

    if patient_only and user["role"] != "patient":
        return False, "Only patient accounts can sign in here to make an appointment."

    if selected_role and user["role"] != selected_role:
        return (
            False,
            f"Role mismatch: this account is registered as '{user['role'].title()}', "
            f"not '{selected_role.title()}'.",
        )

    session.clear()
    session["user_id"] = user["id"]
    session["username"] = user["username"]
    session["email"] = user["email"]
    session["role"] = user["role"]
    session["full_name"] = get_display_name(user)
    return True, user["role"]


@app.route("/login", methods=["GET", "POST"])
def login():
    """Authenticate user with role-based verification."""
    if "user_id" in session:
        return redirect_by_role(session.get("role"))

    if request.method == "POST":
        identifier = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        selected_role = request.form.get("role", "").strip()

        if selected_role not in ("admin", "doctor", "patient", "laboratory"):
            flash("Please select a valid user role.", "danger")
            return render_template("login.html", patient_only=False)

        ok, result = _authenticate_and_sign_in(identifier, password, selected_role)
        if not ok:
            flash(result, "danger")
            return render_template("login.html", patient_only=False)

        flash(f"Welcome back, {session['full_name']}!", "success")
        return redirect_by_role(result)

    return render_template("login.html", patient_only=False)


@app.route("/patient/login", methods=["GET", "POST"])
def patient_login():
    """Patient-only sign-in entry point used by 'Make an Appointment'."""
    if "user_id" in session:
        if session.get("role") == "patient":
            return redirect(url_for("patient_book_appointment"))
        return redirect_by_role(session.get("role"))

    if request.method == "POST":
        identifier = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        ok, result = _authenticate_and_sign_in(
            identifier, password, "patient", patient_only=True
        )
        if not ok:
            flash(result, "danger")
            return render_template("login.html", patient_only=True)

        flash(f"Welcome back, {session['full_name']}!", "success")
        return redirect(url_for("patient_book_appointment"))

    return render_template("login.html", patient_only=True)


def _normalize_phone(phone):
    """Strip formatting characters from a phone number for comparison."""
    return re.sub(r"[\s\-()]+", "", phone or "").strip()


def _mask_email(email):
    """Mask an email address for safe display on OTP verification screens."""
    if "@" not in (email or ""):
        return "***"
    local, domain = email.split("@", 1)
    prefix = local[:2] if len(local) >= 2 else local[:1]
    return f"{prefix}***@{domain}"


def _mask_phone(phone):
    """Mask all but the last 4 digits of a phone number."""
    cleaned = _normalize_phone(phone)
    if len(cleaned) <= 4:
        return "*" * len(cleaned)
    return "*" * (len(cleaned) - 4) + cleaned[-4:]


def _send_otp_email_if_configured(to_email, full_name, otp):
    """Send OTP email via SMTP when configured; returns True only if delivered."""
    smtp_host = os.environ.get("SMTP_HOST", "").strip()
    smtp_user = os.environ.get("SMTP_USER", "").strip()
    smtp_pass = os.environ.get("SMTP_PASS", "").strip()
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    if not all([smtp_host, smtp_user, smtp_pass]):
        return False

    msg = EmailMessage()
    msg["Subject"] = "MedTrack CarePlus - Patient Password Reset OTP"
    msg["From"] = os.environ.get("SMTP_FROM", smtp_user)
    msg["To"] = to_email
    msg.set_content(
        f"Hello {full_name},\n\n"
        f"Your 6-digit OTP to reset your MedTrack CarePlus patient password is: {otp}\n"
        "This code is valid for 10 minutes.\n\n"
        "If you did not request this, please ignore this email."
    )
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=10) as server:
            server.starttls()
            server.login(smtp_user, smtp_pass)
            server.send_message(msg)
        return True
    except Exception as exc:
        app.logger.warning("SMTP OTP delivery failed: %s", exc)
        return False


def _issue_patient_otp(patient, channel="email"):
    """Invalidate old OTPs, store a new hashed 6-digit OTP, and trigger delivery."""
    execute_query(
        "UPDATE password_reset_otps SET is_used = 1 WHERE user_id = ? AND is_used = 0",
        (patient["user_id"],),
    )
    otp = f"{secrets.randbelow(900000) + 100000}"
    otp_hash = generate_password_hash(otp, method="pbkdf2:sha256")
    expires_at = (datetime.utcnow() + timedelta(minutes=10)).isoformat()

    otp_id = execute_query(
        """
        INSERT INTO password_reset_otps (user_id, email, phone, otp_hash, expires_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (patient["user_id"], patient["email"], patient["phone"], otp_hash, expires_at),
    )
    email_sent = (
        _send_otp_email_if_configured(patient["email"], patient["full_name"], otp)
        if channel == "email"
        else False
    )
    target_masked = (
        _mask_email(patient["email"]) if channel == "email" else _mask_phone(patient["phone"])
    )
    app.logger.info(
        "Patient OTP issued for user_id=%s via %s (%s): %s",
        patient["user_id"],
        channel,
        target_masked,
        otp,
    )
    return otp_id, otp, email_sent


def _clear_password_reset_session():
    """Remove temporary OTP password reset keys from the user session."""
    for key in (
        "reset_user_id",
        "reset_otp_id",
        "reset_channel",
        "reset_target",
        "reset_demo_otp",
    ):
        session.pop(key, None)


def _find_patient_by_identifier(identifier):
    """Look up a patient account using either an email address or a phone number."""
    if "@" in identifier:
        if not is_valid_email(identifier):
            return None, None, "Please enter a valid email address or phone number."
        patient = fetch_one(
            """
            SELECT u.id AS user_id, u.email, u.role, p.full_name, p.phone
            FROM users u
            JOIN patients p ON p.user_id = u.id
            WHERE LOWER(u.email) = LOWER(?) AND u.role = 'patient'
            """,
            (identifier,),
        )
        return patient, "email", None

    normalized = _normalize_phone(identifier)
    if len(re.sub(r"\D", "", normalized)) < 6:
        return None, None, "Please enter a valid email address or phone number."

    patients = fetch_all(
        """
        SELECT u.id AS user_id, u.email, u.role, p.full_name, p.phone
        FROM users u
        JOIN patients p ON p.user_id = u.id
        WHERE u.role = 'patient'
        """
    )
    for patient in patients:
        if _normalize_phone(patient["phone"]) == normalized:
            return patient, "phone", None
    return None, "phone", None


@app.route("/patient/forgot-password", methods=["GET", "POST"])
def patient_forgot_password():
    """Patient-only forgot password flow verified by registered email or phone."""
    if "user_id" in session:
        return redirect_by_role(session.get("role"))

    if request.method == "POST":
        identifier = request.form.get("identifier", "").strip()
        if not identifier:
            flash("Please enter your registered phone number or email address.", "danger")
            return render_template("patient_forgot_password.html", step="request")

        patient, channel, validation_err = _find_patient_by_identifier(identifier)
        if validation_err:
            flash(validation_err, "danger")
            return render_template("patient_forgot_password.html", step="request")

        if not patient:
            flash(
                "No patient account matched that phone number or email. "
                "OTP password reset is available for patients only.",
                "danger",
            )
            return render_template("patient_forgot_password.html", step="request")

        otp_id, otp, email_sent = _issue_patient_otp(patient, channel=channel)
        target_masked = (
            _mask_email(patient["email"]) if channel == "email" else _mask_phone(patient["phone"])
        )
        session["reset_user_id"] = patient["user_id"]
        session["reset_otp_id"] = otp_id
        session["reset_channel"] = channel
        session["reset_target"] = target_masked
        session["reset_demo_otp"] = None if email_sent else otp

        flash(f"A 6-digit OTP has been sent to {target_masked}.", "success")
        return redirect(url_for("patient_reset_password"))

    return render_template("patient_forgot_password.html", step="request")


@app.route("/patient/reset-password", methods=["GET", "POST"])
def patient_reset_password():
    """Verify the 6-digit OTP and reset the patient's password."""
    if "user_id" in session:
        return redirect_by_role(session.get("role"))

    reset_user_id = session.get("reset_user_id")
    reset_otp_id = session.get("reset_otp_id")
    if not reset_user_id or not reset_otp_id:
        flash("Please enter your registered phone number or email to request an OTP.", "warning")
        return redirect(url_for("patient_forgot_password"))

    context = {
        "step": "verify",
        "reset_target": session.get("reset_target", ""),
        "demo_otp": session.get("reset_demo_otp"),
    }

    if request.method == "POST":
        otp = request.form.get("otp", "").strip()
        new_password = request.form.get("new_password", "")
        confirm_password = request.form.get("confirm_password", "")

        otp_row = fetch_one(
            "SELECT * FROM password_reset_otps WHERE id = ? AND user_id = ?",
            (reset_otp_id, reset_user_id),
        )

        if not otp_row or otp_row["is_used"]:
            _clear_password_reset_session()
            flash("This OTP is no longer valid. Please request a new OTP.", "danger")
            return redirect(url_for("patient_forgot_password"))

        if datetime.utcnow() > datetime.fromisoformat(otp_row["expires_at"]):
            execute_query("UPDATE password_reset_otps SET is_used = 1 WHERE id = ?", (reset_otp_id,))
            _clear_password_reset_session()
            flash("Your OTP has expired. Please request a new OTP.", "danger")
            return redirect(url_for("patient_forgot_password"))

        if otp_row["attempts"] >= 5:
            execute_query("UPDATE password_reset_otps SET is_used = 1 WHERE id = ?", (reset_otp_id,))
            _clear_password_reset_session()
            flash("Too many incorrect OTP attempts. Please request a new OTP.", "danger")
            return redirect(url_for("patient_forgot_password"))

        if not re.fullmatch(r"\d{6}", otp) or not check_password_hash(otp_row["otp_hash"], otp):
            next_attempts = otp_row["attempts"] + 1
            if next_attempts >= 5:
                execute_query(
                    "UPDATE password_reset_otps SET attempts = ?, is_used = 1 WHERE id = ?",
                    (next_attempts, reset_otp_id),
                )
                _clear_password_reset_session()
                flash("Too many incorrect OTP attempts. Please request a new OTP.", "danger")
                return redirect(url_for("patient_forgot_password"))
            execute_query(
                "UPDATE password_reset_otps SET attempts = ? WHERE id = ?",
                (next_attempts, reset_otp_id),
            )
            flash(f"Invalid OTP. {5 - next_attempts} attempt(s) remaining.", "danger")
            return render_template("patient_forgot_password.html", **context)

        if len(new_password) < 6:
            flash("New password must be at least 6 characters long.", "danger")
            return render_template("patient_forgot_password.html", **context)

        if new_password != confirm_password:
            flash("New passwords do not match.", "danger")
            return render_template("patient_forgot_password.html", **context)

        patient_user = fetch_one(
            "SELECT id FROM users WHERE id = ? AND role = 'patient'",
            (reset_user_id,),
        )
        if not patient_user:
            _clear_password_reset_session()
            flash("Only patient accounts can reset passwords here.", "danger")
            return redirect(url_for("patient_forgot_password"))

        hashed_pw = generate_password_hash(new_password, method="pbkdf2:sha256")
        execute_query("UPDATE users SET password = ? WHERE id = ?", (hashed_pw, reset_user_id))
        execute_query("UPDATE password_reset_otps SET is_used = 1 WHERE id = ?", (reset_otp_id,))
        _clear_password_reset_session()

        flash("Password reset successful! You can now sign in with your new password.", "success")
        return redirect(url_for("patient_login"))

    return render_template("patient_forgot_password.html", **context)


@app.route("/patient/resend-otp", methods=["POST"])
def patient_resend_otp():
    """Issue a fresh 6-digit OTP for the patient currently in the reset flow."""
    if "user_id" in session:
        return redirect_by_role(session.get("role"))

    reset_user_id = session.get("reset_user_id")
    if not reset_user_id:
        return redirect(url_for("patient_forgot_password"))

    patient = fetch_one(
        """
        SELECT u.id AS user_id, u.email, p.full_name, p.phone
        FROM users u
        JOIN patients p ON p.user_id = u.id
        WHERE u.id = ? AND u.role = 'patient'
        """,
        (reset_user_id,),
    )
    if not patient:
        _clear_password_reset_session()
        return redirect(url_for("patient_forgot_password"))

    channel = session.get("reset_channel", "email")
    otp_id, otp, email_sent = _issue_patient_otp(patient, channel=channel)
    session["reset_otp_id"] = otp_id
    session["reset_demo_otp"] = None if email_sent else otp
    flash(
        f"A new 6-digit OTP has been sent to {session.get('reset_target')}.",
        "info",
    )
    return redirect(url_for("patient_reset_password"))


@app.route("/register", methods=["GET", "POST"])
def register():
    """Register a new patient account with hashed password."""
    if "user_id" in session:
        return redirect_by_role(session.get("role"))

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        age_raw = request.form.get("age", "").strip()
        gender = request.form.get("gender", "").strip()
        phone = request.form.get("phone", "").strip()
        blood_group = request.form.get("blood_group", "").strip()
        address = request.form.get("address", "").strip()

        if not all([full_name, username, email, password, age_raw, gender, phone, blood_group, address]):
            flash("All fields are required for patient registration.", "danger")
            return render_template("register.html")

        if not is_valid_email(email):
            flash("Please provide a valid email address.", "danger")
            return render_template("register.html")

        if len(password) < 6:
            flash("Password must be at least 6 characters long.", "danger")
            return render_template("register.html")

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return render_template("register.html")

        try:
            age = int(age_raw)
            if age < 1 or age > 120:
                raise ValueError
        except ValueError:
            flash("Please enter a valid age between 1 and 120.", "danger")
            return render_template("register.html")

        if gender not in ("Male", "Female", "Other"):
            flash("Please select a valid gender.", "danger")
            return render_template("register.html")

        existing = fetch_one(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (username, email),
        )
        if existing:
            flash("Username or email is already registered. Please choose another.", "danger")
            return render_template("register.html")

        conn = get_db_connection()
        try:
            hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")
            cursor = conn.execute(
                "INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, 'patient')",
                (username, email, hashed_pw),
            )
            user_id = cursor.lastrowid
            conn.execute(
                """
                INSERT INTO patients (user_id, full_name, age, gender, phone, address, blood_group)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_id, full_name, age, gender, phone, address, blood_group),
            )
            conn.commit()
            flash("Registration successful! You can now log in as a patient.", "success")
            return redirect(url_for("login"))
        except sqlite3.Error as exc:
            conn.rollback()
            flash(f"Registration failed: {exc}", "danger")
        finally:
            conn.close()

    return render_template("register.html")


@app.route("/logout")
def logout():
    """Destroy the current user session and redirect to login."""
    session.clear()
    flash("You have been logged out successfully.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Admin Routes
# ---------------------------------------------------------------------------

@app.route("/admin/dashboard")
@role_required("admin")
def admin_dashboard():
    """Display live hospital statistics from SQLite for administrators."""
    stats = {
        "total_patients": fetch_one("SELECT COUNT(*) AS count FROM patients")["count"],
        "total_doctors": fetch_one("SELECT COUNT(*) AS count FROM doctors")["count"],
        "total_lab_staff": fetch_one("SELECT COUNT(*) AS count FROM laboratory_staff")["count"],
        "total_appointments": fetch_one("SELECT COUNT(*) AS count FROM appointments")["count"],
        "total_reports": fetch_one("SELECT COUNT(*) AS count FROM health_reports")["count"],
        "pending_appointments": fetch_one(
            "SELECT COUNT(*) AS count FROM appointments WHERE status = 'Pending'"
        )["count"],
        "pending_reports": fetch_one(
            "SELECT COUNT(*) AS count FROM health_reports WHERE report_status != 'Completed'"
        )["count"],
    }

    recent_appointments = fetch_all(
        """
        SELECT a.id, a.appointment_date, a.status, a.reason,
               p.full_name AS patient_name, d.full_name AS doctor_name
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN doctors d ON a.doctor_id = d.id
        ORDER BY a.created_at DESC
        LIMIT 5
        """
    )

    recent_reports = fetch_all(
        """
        SELECT r.id, r.report_title, r.report_status, r.uploaded_at,
               p.full_name AS patient_name, u.username AS uploaded_by_name
        FROM health_reports r
        JOIN patients p ON r.patient_id = p.id
        JOIN users u ON r.uploaded_by = u.id
        ORDER BY r.uploaded_at DESC
        LIMIT 5
        """
    )

    return render_template(
        "admin/dashboard.html",
        stats=stats,
        recent_appointments=recent_appointments,
        recent_reports=recent_reports,
    )


@app.route("/admin/doctors", methods=["GET", "POST"])
@role_required("admin")
def admin_doctors():
    """View all doctors and add a new doctor."""
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        specialization = request.form.get("specialization", "").strip()
        qualification = request.form.get("qualification", "").strip()
        phone = request.form.get("phone", "").strip()

        if not all([full_name, username, email, password, specialization, qualification, phone]):
            flash("Please complete all doctor fields.", "danger")
            return redirect(url_for("admin_doctors"))

        if not is_valid_email(email):
            flash("Please enter a valid email address.", "danger")
            return redirect(url_for("admin_doctors"))

        if len(password) < 6:
            flash("Password must be at least 6 characters.", "danger")
            return redirect(url_for("admin_doctors"))

        existing = fetch_one(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (username, email),
        )
        if existing:
            flash("Username or email already exists.", "danger")
            return redirect(url_for("admin_doctors"))

        conn = get_db_connection()
        try:
            hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")
            cursor = conn.execute(
                "INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, 'doctor')",
                (username, email, hashed_pw),
            )
            user_id = cursor.lastrowid
            conn.execute(
                """
                INSERT INTO doctors (user_id, full_name, specialization, phone, qualification)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, full_name, specialization, phone, qualification),
            )
            conn.commit()
            flash(f"Doctor '{full_name}' added successfully.", "success")
        except sqlite3.Error as exc:
            conn.rollback()
            flash(f"Error adding doctor: {exc}", "danger")
        finally:
            conn.close()

        return redirect(url_for("admin_doctors"))

    doctors = fetch_all(
        """
        SELECT d.*, u.username, u.email, u.created_at
        FROM doctors d
        JOIN users u ON d.user_id = u.id
        ORDER BY d.id DESC
        """
    )
    return render_template("admin/doctors.html", doctors=doctors)


@app.route("/admin/doctors/edit/<int:doctor_id>", methods=["POST"])
@role_required("admin")
def admin_edit_doctor(doctor_id):
    """Update an existing doctor's profile and email."""
    doctor = fetch_one("SELECT * FROM doctors WHERE id = ?", (doctor_id,))
    if not doctor:
        flash("Doctor record not found.", "danger")
        return redirect(url_for("admin_doctors"))

    full_name = request.form.get("full_name", "").strip()
    email = request.form.get("email", "").strip().lower()
    specialization = request.form.get("specialization", "").strip()
    qualification = request.form.get("qualification", "").strip()
    phone = request.form.get("phone", "").strip()
    new_password = request.form.get("password", "").strip()

    if not all([full_name, email, specialization, qualification, phone]):
        flash("All required doctor fields must be filled.", "danger")
        return redirect(url_for("admin_doctors"))

    duplicate = fetch_one(
        "SELECT id FROM users WHERE email = ? AND id != ?",
        (email, doctor["user_id"]),
    )
    if duplicate:
        flash("Another account is already using that email.", "danger")
        return redirect(url_for("admin_doctors"))

    conn = get_db_connection()
    try:
        conn.execute(
            """
            UPDATE doctors
            SET full_name = ?, specialization = ?, phone = ?, qualification = ?
            WHERE id = ?
            """,
            (full_name, specialization, phone, qualification, doctor_id),
        )
        if new_password:
            if len(new_password) < 6:
                flash("New password must be at least 6 characters.", "danger")
                return redirect(url_for("admin_doctors"))
            hashed_pw = generate_password_hash(new_password, method="pbkdf2:sha256")
            conn.execute(
                "UPDATE users SET email = ?, password = ? WHERE id = ?",
                (email, hashed_pw, doctor["user_id"]),
            )
        else:
            conn.execute(
                "UPDATE users SET email = ? WHERE id = ?",
                (email, doctor["user_id"]),
            )
        conn.commit()
        flash(f"Doctor '{full_name}' updated successfully.", "success")
    except sqlite3.Error as exc:
        conn.rollback()
        flash(f"Failed to update doctor: {exc}", "danger")
    finally:
        conn.close()

    return redirect(url_for("admin_doctors"))


@app.route("/admin/doctors/delete/<int:doctor_id>", methods=["POST"])
@role_required("admin")
def admin_delete_doctor(doctor_id):
    """Delete a doctor and their associated user account."""
    doctor = fetch_one("SELECT user_id, full_name FROM doctors WHERE id = ?", (doctor_id,))
    if not doctor:
        flash("Doctor not found.", "danger")
        return redirect(url_for("admin_doctors"))

    execute_query("DELETE FROM users WHERE id = ?", (doctor["user_id"],))
    flash(f"Doctor '{doctor['full_name']}' deleted.", "success")
    return redirect(url_for("admin_doctors"))


@app.route("/admin/patients")
@role_required("admin")
def admin_patients():
    """View all registered patients."""
    search = request.args.get("q", "").strip()
    if search:
        like_term = f"%{search}%"
        patients = fetch_all(
            """
            SELECT p.*, u.username, u.email, u.created_at
            FROM patients p
            JOIN users u ON p.user_id = u.id
            WHERE p.full_name LIKE ? OR u.email LIKE ? OR p.phone LIKE ? OR p.blood_group LIKE ?
            ORDER BY p.id DESC
            """,
            (like_term, like_term, like_term, like_term),
        )
    else:
        patients = fetch_all(
            """
            SELECT p.*, u.username, u.email, u.created_at
            FROM patients p
            JOIN users u ON p.user_id = u.id
            ORDER BY p.id DESC
            """
        )
    return render_template("admin/patients.html", patients=patients, search=search)


@app.route("/admin/patients/delete/<int:patient_id>", methods=["POST"])
@role_required("admin")
def admin_delete_patient(patient_id):
    """Delete a patient account."""
    patient = fetch_one("SELECT user_id, full_name FROM patients WHERE id = ?", (patient_id,))
    if not patient:
        flash("Patient not found.", "danger")
        return redirect(url_for("admin_patients"))

    execute_query("DELETE FROM users WHERE id = ?", (patient["user_id"],))
    flash(f"Patient '{patient['full_name']}' deleted.", "success")
    return redirect(url_for("admin_patients"))


@app.route("/admin/laboratory", methods=["GET", "POST"])
@role_required("admin")
def admin_laboratory():
    """View and add laboratory staff accounts."""
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        phone = request.form.get("phone", "").strip()

        if not all([full_name, username, email, password, phone]):
            flash("All laboratory staff fields are required.", "danger")
            return redirect(url_for("admin_laboratory"))

        if not is_valid_email(email) or len(password) < 6:
            flash("Provide a valid email and a password of at least 6 characters.", "danger")
            return redirect(url_for("admin_laboratory"))

        existing = fetch_one(
            "SELECT id FROM users WHERE username = ? OR email = ?",
            (username, email),
        )
        if existing:
            flash("Username or email already exists.", "danger")
            return redirect(url_for("admin_laboratory"))

        conn = get_db_connection()
        try:
            hashed_pw = generate_password_hash(password, method="pbkdf2:sha256")
            cursor = conn.execute(
                "INSERT INTO users (username, email, password, role) VALUES (?, ?, ?, 'laboratory')",
                (username, email, hashed_pw),
            )
            user_id = cursor.lastrowid
            conn.execute(
                "INSERT INTO laboratory_staff (user_id, full_name, phone) VALUES (?, ?, ?)",
                (user_id, full_name, phone),
            )
            conn.commit()
            flash(f"Laboratory staff '{full_name}' added successfully.", "success")
        except sqlite3.Error as exc:
            conn.rollback()
            flash(f"Error adding laboratory staff: {exc}", "danger")
        finally:
            conn.close()

        return redirect(url_for("admin_laboratory"))

    staff_list = fetch_all(
        """
        SELECT l.*, u.username, u.email, u.created_at
        FROM laboratory_staff l
        JOIN users u ON l.user_id = u.id
        ORDER BY l.id DESC
        """
    )
    return render_template("admin/laboratory.html", staff_list=staff_list)


@app.route("/admin/laboratory/delete/<int:staff_id>", methods=["POST"])
@role_required("admin")
def admin_delete_laboratory(staff_id):
    """Delete a laboratory staff member."""
    staff = fetch_one("SELECT user_id, full_name FROM laboratory_staff WHERE id = ?", (staff_id,))
    if not staff:
        flash("Laboratory staff record not found.", "danger")
        return redirect(url_for("admin_laboratory"))

    execute_query("DELETE FROM users WHERE id = ?", (staff["user_id"],))
    flash(f"Laboratory staff '{staff['full_name']}' deleted.", "success")
    return redirect(url_for("admin_laboratory"))


@app.route("/admin/users")
@role_required("admin")
def admin_users():
    """View and manage all registered user accounts."""
    role_filter = request.args.get("role", "").strip()
    if role_filter in ("admin", "doctor", "patient", "laboratory"):
        users = fetch_all(
            "SELECT id, username, email, role, created_at FROM users WHERE role = ? ORDER BY id DESC",
            (role_filter,),
        )
    else:
        users = fetch_all(
            "SELECT id, username, email, role, created_at FROM users ORDER BY id DESC"
        )
    return render_template("admin/users.html", users=users, role_filter=role_filter)


@app.route("/admin/users/delete/<int:user_id>", methods=["POST"])
@role_required("admin")
def admin_delete_user(user_id):
    """Delete a user account (excluding the active admin)."""
    if user_id == session["user_id"]:
        flash("You cannot delete your own active administrator account.", "warning")
        return redirect(url_for("admin_users"))

    user = fetch_one("SELECT id, username FROM users WHERE id = ?", (user_id,))
    if not user:
        flash("User not found.", "danger")
        return redirect(url_for("admin_users"))

    execute_query("DELETE FROM users WHERE id = ?", (user_id,))
    flash(f"User account '{user['username']}' deleted.", "success")
    return redirect(url_for("admin_users"))


@app.route("/admin/appointments")
@role_required("admin")
def admin_appointments():
    """View and manage all hospital appointments."""
    status_filter = request.args.get("status", "").strip()
    base_query = """
        SELECT a.*, p.full_name AS patient_name, p.phone AS patient_phone,
               d.full_name AS doctor_name, d.specialization
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        JOIN doctors d ON a.doctor_id = d.id
    """
    if status_filter in ("Pending", "Approved", "Rejected", "Completed"):
        appointments = fetch_all(
            base_query + " WHERE a.status = ? ORDER BY a.appointment_date DESC, a.id DESC",
            (status_filter,),
        )
    else:
        appointments = fetch_all(
            base_query + " ORDER BY a.appointment_date DESC, a.id DESC"
        )
    return render_template(
        "admin/appointments.html",
        appointments=appointments,
        status_filter=status_filter,
    )


@app.route("/admin/appointments/update/<int:appointment_id>", methods=["POST"])
@role_required("admin")
def admin_update_appointment(appointment_id):
    """Update the status of an appointment."""
    new_status = request.form.get("status", "").strip()
    if new_status not in ("Pending", "Approved", "Rejected", "Completed"):
        flash("Invalid appointment status.", "danger")
        return redirect(url_for("admin_appointments"))

    execute_query(
        "UPDATE appointments SET status = ? WHERE id = ?",
        (new_status, appointment_id),
    )
    flash(f"Appointment #{appointment_id} updated to '{new_status}'.", "success")
    return redirect(url_for("admin_appointments"))


@app.route("/admin/reports")
@role_required("admin")
def admin_reports():
    """View all uploaded medical health reports."""
    reports = fetch_all(
        """
        SELECT r.*, p.full_name AS patient_name, u.username AS uploaded_by_name
        FROM health_reports r
        JOIN patients p ON r.patient_id = p.id
        JOIN users u ON r.uploaded_by = u.id
        ORDER BY r.uploaded_at DESC
        """
    )
    return render_template("admin/reports.html", reports=reports)


# ---------------------------------------------------------------------------
# Doctor Routes
# ---------------------------------------------------------------------------

def _get_doctor_profile():
    """Return the logged-in doctor's profile record."""
    return fetch_one("SELECT * FROM doctors WHERE user_id = ?", (session["user_id"],))


@app.route("/doctor/dashboard")
@role_required("doctor")
def doctor_dashboard():
    """Display doctor profile, assigned patients, appointments, and recent reports."""
    doctor = _get_doctor_profile()
    if not doctor:
        flash("Doctor profile not found.", "danger")
        return redirect(url_for("logout"))

    assigned_patients = fetch_all(
        """
        SELECT DISTINCT p.*, u.email
        FROM patients p
        JOIN users u ON p.user_id = u.id
        WHERE p.id IN (
            SELECT patient_id FROM appointments WHERE doctor_id = ?
            UNION
            SELECT patient_id FROM prescriptions WHERE doctor_id = ?
        )
        ORDER BY p.full_name
        """,
        (doctor["id"], doctor["id"]),
    )

    upcoming_appointments = fetch_all(
        """
        SELECT a.*, p.full_name AS patient_name, p.phone AS patient_phone
        FROM appointments a
        JOIN patients p ON a.patient_id = p.id
        WHERE a.doctor_id = ?
        ORDER BY a.appointment_date ASC, a.id DESC
        """,
        (doctor["id"],),
    )

    recent_reports = fetch_all(
        """
        SELECT r.*, p.full_name AS patient_name
        FROM health_reports r
        JOIN patients p ON r.patient_id = p.id
        WHERE r.patient_id IN (
            SELECT patient_id FROM appointments WHERE doctor_id = ?
            UNION
            SELECT patient_id FROM prescriptions WHERE doctor_id = ?
        )
        ORDER BY r.uploaded_at DESC
        LIMIT 6
        """,
        (doctor["id"], doctor["id"]),
    )

    return render_template(
        "doctor/dashboard.html",
        doctor=doctor,
        assigned_patients=assigned_patients,
        upcoming_appointments=upcoming_appointments,
        recent_reports=recent_reports,
    )


@app.route("/doctor/patients")
@role_required("doctor")
def doctor_patients():
    """List patients assigned to the logged-in doctor."""
    doctor = _get_doctor_profile()
    patients = fetch_all(
        """
        SELECT DISTINCT p.*, u.email
        FROM patients p
        JOIN users u ON p.user_id = u.id
        WHERE p.id IN (
            SELECT patient_id FROM appointments WHERE doctor_id = ?
            UNION
            SELECT patient_id FROM prescriptions WHERE doctor_id = ?
        )
        ORDER BY p.full_name
        """,
        (doctor["id"], doctor["id"]),
    )
    return render_template("doctor/patients.html", doctor=doctor, patients=patients)


@app.route("/doctor/patients/<int:patient_id>")
@role_required("doctor")
def doctor_patient_detail(patient_id):
    """View detailed patient profile, appointments, prescriptions, and reports."""
    doctor = _get_doctor_profile()
    is_assigned = fetch_one(
        """
        SELECT 1 AS found FROM appointments WHERE doctor_id = ? AND patient_id = ?
        UNION
        SELECT 1 AS found FROM prescriptions WHERE doctor_id = ? AND patient_id = ?
        LIMIT 1
        """,
        (doctor["id"], patient_id, doctor["id"], patient_id),
    )
    if not is_assigned:
        flash("You can only view details of patients assigned to you.", "danger")
        return redirect(url_for("doctor_patients"))

    patient = fetch_one(
        """
        SELECT p.*, u.email, u.username
        FROM patients p
        JOIN users u ON p.user_id = u.id
        WHERE p.id = ?
        """,
        (patient_id,),
    )
    if not patient:
        flash("Patient not found.", "danger")
        return redirect(url_for("doctor_patients"))

    appointments = fetch_all(
        """
        SELECT * FROM appointments
        WHERE patient_id = ? AND doctor_id = ?
        ORDER BY appointment_date DESC
        """,
        (patient_id, doctor["id"]),
    )

    reports = fetch_all(
        """
        SELECT r.*, u.username AS uploaded_by_name
        FROM health_reports r
        JOIN users u ON r.uploaded_by = u.id
        WHERE r.patient_id = ?
        ORDER BY r.uploaded_at DESC
        """,
        (patient_id,),
    )

    prescriptions = fetch_all(
        """
        SELECT pr.*, d.full_name AS doctor_name
        FROM prescriptions pr
        JOIN doctors d ON pr.doctor_id = d.id
        WHERE pr.patient_id = ?
        ORDER BY pr.created_at DESC
        """,
        (patient_id,),
    )

    return render_template(
        "doctor/patient_detail.html",
        doctor=doctor,
        patient=patient,
        appointments=appointments,
        reports=reports,
        prescriptions=prescriptions,
    )


@app.route("/doctor/appointments/update/<int:appointment_id>", methods=["POST"])
@role_required("doctor")
def doctor_update_appointment(appointment_id):
    """Allow doctors to update status of their own appointments."""
    doctor = _get_doctor_profile()
    new_status = request.form.get("status", "").strip()
    if new_status not in ("Pending", "Approved", "Rejected", "Completed"):
        flash("Invalid status selected.", "danger")
        return redirect(url_for("doctor_dashboard"))

    appointment = fetch_one(
        "SELECT id FROM appointments WHERE id = ? AND doctor_id = ?",
        (appointment_id, doctor["id"]),
    )
    if not appointment:
        flash("Appointment not found or not assigned to you.", "danger")
        return redirect(url_for("doctor_dashboard"))

    execute_query(
        "UPDATE appointments SET status = ? WHERE id = ?",
        (new_status, appointment_id),
    )
    flash(f"Appointment #{appointment_id} marked as '{new_status}'.", "success")
    return redirect(url_for("doctor_dashboard"))


@app.route("/doctor/prescriptions", methods=["GET", "POST"])
@role_required("doctor")
def doctor_prescriptions():
    """Add new diagnosis/prescription and list doctor's prescriptions."""
    doctor = _get_doctor_profile()

    if request.method == "POST":
        patient_id = request.form.get("patient_id", "").strip()
        diagnosis = request.form.get("diagnosis", "").strip()
        prescription_details = request.form.get("prescription_details", "").strip()

        if not all([patient_id, diagnosis, prescription_details]):
            flash("Patient, diagnosis, and prescription details are required.", "danger")
            return redirect(url_for("doctor_prescriptions"))

        patient = fetch_one("SELECT id FROM patients WHERE id = ?", (patient_id,))
        if not patient:
            flash("Selected patient does not exist.", "danger")
            return redirect(url_for("doctor_prescriptions"))

        execute_query(
            """
            INSERT INTO prescriptions (patient_id, doctor_id, diagnosis, prescription_details)
            VALUES (?, ?, ?, ?)
            """,
            (patient_id, doctor["id"], diagnosis, prescription_details),
        )
        flash("Diagnosis and prescription saved successfully.", "success")
        return redirect(request.form.get("next") or url_for("doctor_prescriptions"))

    patients = fetch_all("SELECT id, full_name, age, gender FROM patients ORDER BY full_name")
    prescriptions = fetch_all(
        """
        SELECT pr.*, p.full_name AS patient_name, p.age, p.gender
        FROM prescriptions pr
        JOIN patients p ON pr.patient_id = p.id
        WHERE pr.doctor_id = ?
        ORDER BY pr.created_at DESC
        """,
        (doctor["id"],),
    )
    return render_template(
        "doctor/prescriptions.html",
        doctor=doctor,
        patients=patients,
        prescriptions=prescriptions,
    )


# ---------------------------------------------------------------------------
# Patient Routes
# ---------------------------------------------------------------------------

def _get_patient_profile():
    """Return the logged-in patient's profile record."""
    return fetch_one(
        """
        SELECT p.*, u.username, u.email
        FROM patients p
        JOIN users u ON p.user_id = u.id
        WHERE p.user_id = ?
        """,
        (session["user_id"],),
    )


@app.route("/patient/dashboard")
@role_required("patient")
def patient_dashboard():
    """Display patient profile summary, appointments, reports, and prescriptions."""
    patient = _get_patient_profile()
    if not patient:
        flash("Patient profile not found.", "danger")
        return redirect(url_for("logout"))

    appointments = fetch_all(
        """
        SELECT a.*, d.full_name AS doctor_name, d.specialization
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        WHERE a.patient_id = ?
        ORDER BY a.appointment_date DESC
        LIMIT 5
        """,
        (patient["id"],),
    )

    reports = fetch_all(
        """
        SELECT r.*, u.username AS uploaded_by_name
        FROM health_reports r
        JOIN users u ON r.uploaded_by = u.id
        WHERE r.patient_id = ?
        ORDER BY r.uploaded_at DESC
        LIMIT 5
        """,
        (patient["id"],),
    )

    prescriptions = fetch_all(
        """
        SELECT pr.*, d.full_name AS doctor_name, d.specialization
        FROM prescriptions pr
        JOIN doctors d ON pr.doctor_id = d.id
        WHERE pr.patient_id = ?
        ORDER BY pr.created_at DESC
        LIMIT 5
        """,
        (patient["id"],),
    )

    return render_template(
        "patient/dashboard.html",
        patient=patient,
        appointments=appointments,
        reports=reports,
        prescriptions=prescriptions,
    )


@app.route("/patient/profile", methods=["GET", "POST"])
@role_required("patient")
def patient_profile():
    """View and update personal patient profile."""
    patient = _get_patient_profile()

    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        age_raw = request.form.get("age", "").strip()
        gender = request.form.get("gender", "").strip()
        phone = request.form.get("phone", "").strip()
        blood_group = request.form.get("blood_group", "").strip()
        address = request.form.get("address", "").strip()

        if not all([full_name, age_raw, gender, phone, blood_group, address]):
            flash("All profile fields are required.", "danger")
            return redirect(url_for("patient_profile"))

        try:
            age = int(age_raw)
            if age < 1 or age > 120:
                raise ValueError
        except ValueError:
            flash("Age must be between 1 and 120.", "danger")
            return redirect(url_for("patient_profile"))

        execute_query(
            """
            UPDATE patients
            SET full_name = ?, age = ?, gender = ?, phone = ?, blood_group = ?, address = ?
            WHERE id = ?
            """,
            (full_name, age, gender, phone, blood_group, address, patient["id"]),
        )
        session["full_name"] = full_name
        flash("Your profile has been updated.", "success")
        return redirect(url_for("patient_profile"))

    return render_template("patient/profile.html", patient=patient)


@app.route("/patient/appointments")
@role_required("patient")
def patient_appointments():
    """View personal appointments and their approval statuses."""
    patient = _get_patient_profile()
    appointments = fetch_all(
        """
        SELECT a.*, d.full_name AS doctor_name, d.specialization, d.qualification
        FROM appointments a
        JOIN doctors d ON a.doctor_id = d.id
        WHERE a.patient_id = ?
        ORDER BY a.appointment_date DESC, a.id DESC
        """,
        (patient["id"],),
    )
    return render_template(
        "patient/appointments.html",
        patient=patient,
        appointments=appointments,
    )


@app.route("/patient/book-appointment", methods=["GET", "POST"])
@role_required("patient")
def patient_book_appointment():
    """Allow patients to request an appointment with a doctor."""
    patient = _get_patient_profile()
    doctors = fetch_all("SELECT * FROM doctors ORDER BY full_name")

    if request.method == "POST":
        doctor_id = request.form.get("doctor_id", "").strip()
        appointment_date = request.form.get("appointment_date", "").strip()
        reason = request.form.get("reason", "").strip()

        if not all([doctor_id, appointment_date, reason]):
            flash("Please select a doctor, date, and reason for visit.", "danger")
            return render_template(
                "patient/book_appointment.html",
                doctors=doctors,
                today=date.today().isoformat(),
            )

        doctor = fetch_one("SELECT id FROM doctors WHERE id = ?", (doctor_id,))
        if not doctor:
            flash("Selected doctor was not found.", "danger")
            return redirect(url_for("patient_book_appointment"))

        try:
            chosen_date = date.fromisoformat(appointment_date)
            if chosen_date < date.today():
                flash("Appointment date cannot be in the past.", "danger")
                return render_template(
                    "patient/book_appointment.html",
                    doctors=doctors,
                    today=date.today().isoformat(),
                )
        except ValueError:
            flash("Please select a valid date.", "danger")
            return redirect(url_for("patient_book_appointment"))

        execute_query(
            """
            INSERT INTO appointments (patient_id, doctor_id, appointment_date, reason, status)
            VALUES (?, ?, ?, ?, 'Pending')
            """,
            (patient["id"], doctor_id, appointment_date, reason),
        )
        flash("Appointment request submitted successfully (Status: Pending).", "success")
        return redirect(url_for("patient_appointments"))

    return render_template(
        "patient/book_appointment.html",
        doctors=doctors,
        today=date.today().isoformat(),
    )


@app.route("/patient/reports")
@role_required("patient")
def patient_reports():
    """View patient's own health reports and download completed ones."""
    patient = _get_patient_profile()
    reports = fetch_all(
        """
        SELECT r.*, COALESCE(l.full_name, u.username) AS uploaded_by_name
        FROM health_reports r
        JOIN users u ON r.uploaded_by = u.id
        LEFT JOIN laboratory_staff l ON l.user_id = u.id
        WHERE r.patient_id = ?
        ORDER BY r.uploaded_at DESC
        """,
        (patient["id"],),
    )
    return render_template("patient/reports.html", patient=patient, reports=reports)


@app.route("/patient/prescriptions")
@role_required("patient")
def patient_prescriptions():
    """View patient's medical history and prescriptions."""
    patient = _get_patient_profile()
    prescriptions = fetch_all(
        """
        SELECT pr.*, d.full_name AS doctor_name, d.specialization, d.qualification
        FROM prescriptions pr
        JOIN doctors d ON pr.doctor_id = d.id
        WHERE pr.patient_id = ?
        ORDER BY pr.created_at DESC
        """,
        (patient["id"],),
    )
    return render_template(
        "patient/prescriptions.html",
        patient=patient,
        prescriptions=prescriptions,
    )


# ---------------------------------------------------------------------------
# Laboratory Staff Routes
# ---------------------------------------------------------------------------

@app.route("/laboratory/dashboard")
@role_required("laboratory")
def laboratory_dashboard():
    """Display laboratory summary statistics and recent reports."""
    staff = fetch_one(
        "SELECT * FROM laboratory_staff WHERE user_id = ?",
        (session["user_id"],),
    )
    stats = {
        "total_reports": fetch_one("SELECT COUNT(*) AS count FROM health_reports")["count"],
        "pending_reports": fetch_one(
            "SELECT COUNT(*) AS count FROM health_reports WHERE report_status = 'Pending'"
        )["count"],
        "processing_reports": fetch_one(
            "SELECT COUNT(*) AS count FROM health_reports WHERE report_status = 'Processing'"
        )["count"],
        "completed_reports": fetch_one(
            "SELECT COUNT(*) AS count FROM health_reports WHERE report_status = 'Completed'"
        )["count"],
        "total_patients": fetch_one("SELECT COUNT(*) AS count FROM patients")["count"],
    }
    recent_reports = fetch_all(
        """
        SELECT r.*, p.full_name AS patient_name
        FROM health_reports r
        JOIN patients p ON r.patient_id = p.id
        ORDER BY r.uploaded_at DESC
        LIMIT 8
        """
    )
    return render_template(
        "laboratory/dashboard.html",
        staff=staff,
        stats=stats,
        recent_reports=recent_reports,
    )


@app.route("/laboratory/reports")
@role_required("laboratory")
def laboratory_reports():
    """View all uploaded reports and update their tracking status."""
    status_filter = request.args.get("status", "").strip()
    base_query = """
        SELECT r.*, p.full_name AS patient_name, p.phone AS patient_phone,
               COALESCE(l.full_name, u.username) AS uploaded_by_name
        FROM health_reports r
        JOIN patients p ON r.patient_id = p.id
        JOIN users u ON r.uploaded_by = u.id
        LEFT JOIN laboratory_staff l ON l.user_id = u.id
    """
    if status_filter in ("Pending", "Processing", "Completed"):
        reports = fetch_all(
            base_query + " WHERE r.report_status = ? ORDER BY r.uploaded_at DESC",
            (status_filter,),
        )
    else:
        reports = fetch_all(base_query + " ORDER BY r.uploaded_at DESC")

    patients = fetch_all("SELECT id, full_name, age, gender, phone, blood_group FROM patients ORDER BY full_name")
    return render_template(
        "laboratory/reports.html",
        reports=reports,
        patients=patients,
        status_filter=status_filter,
    )


@app.route("/laboratory/reports/update/<int:report_id>", methods=["POST"])
@role_required("laboratory")
def laboratory_update_report_status(report_id):
    """Update the tracking status of a health report."""
    new_status = request.form.get("report_status", "").strip()
    if new_status not in ("Pending", "Processing", "Completed"):
        flash("Invalid report status.", "danger")
        return redirect(url_for("laboratory_reports"))

    execute_query(
        "UPDATE health_reports SET report_status = ? WHERE id = ?",
        (new_status, report_id),
    )
    flash(f"Report #{report_id} status updated to '{new_status}'.", "success")
    return redirect(url_for("laboratory_reports"))


@app.route("/laboratory/upload-report", methods=["GET", "POST"])
@role_required("laboratory")
def laboratory_upload_report():
    """Upload a PDF health report for a patient."""
    patients = fetch_all("SELECT id, full_name, age, gender, blood_group FROM patients ORDER BY full_name")

    if request.method == "POST":
        patient_id = request.form.get("patient_id", "").strip()
        report_title = request.form.get("report_title", "").strip()
        description = request.form.get("description", "").strip()
        report_status = request.form.get("report_status", "Pending").strip()
        file = request.files.get("report_file")

        if not patient_id or not report_title:
            flash("Patient and report title are required.", "danger")
            return render_template("laboratory/upload_report.html", patients=patients)

        if report_status not in ("Pending", "Processing", "Completed"):
            flash("Please select a valid report status.", "danger")
            return render_template("laboratory/upload_report.html", patients=patients)

        patient = fetch_one("SELECT id FROM patients WHERE id = ?", (patient_id,))
        if not patient:
            flash("Selected patient does not exist.", "danger")
            return render_template("laboratory/upload_report.html", patients=patients)

        if not file or file.filename == "":
            flash("Please choose a PDF file to upload.", "danger")
            return render_template("laboratory/upload_report.html", patients=patients)

        if not allowed_file(file.filename) or not is_valid_pdf_stream(file):
            flash("Invalid file format. Only valid PDF (.pdf) files are allowed.", "danger")
            return render_template("laboratory/upload_report.html", patients=patients)

        safe_name = secure_filename(file.filename)
        unique_filename = f"{uuid.uuid4().hex}_{safe_name}"
        save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_filename)
        file.save(save_path)

        try:
            execute_query(
                """
                INSERT INTO health_reports (patient_id, uploaded_by, report_title, description, file_path, report_status)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (patient_id, session["user_id"], report_title, description, unique_filename, report_status),
            )
            flash("Health report uploaded successfully.", "success")
            return redirect(url_for("laboratory_reports"))
        except sqlite3.Error as exc:
            if os.path.exists(save_path):
                os.remove(save_path)
            flash(f"Database error while saving report: {exc}", "danger")

    return render_template("laboratory/upload_report.html", patients=patients)


# ---------------------------------------------------------------------------
# Secured Health Report Download Route
# ---------------------------------------------------------------------------

@app.route("/reports/download/<int:report_id>")
@login_required
def download_report(report_id):
    """Serve a PDF health report only to authorized users."""
    report = fetch_one("SELECT * FROM health_reports WHERE id = ?", (report_id,))
    if not report:
        abort(404)

    role = session.get("role")
    user_id = session.get("user_id")

    if role == "patient":
        patient = fetch_one("SELECT id FROM patients WHERE user_id = ?", (user_id,))
        if not patient or report["patient_id"] != patient["id"]:
            abort(403)
        if report["report_status"] != "Completed":
            flash(
                f"Report '{report['report_title']}' is currently '{report['report_status']}'. "
                "Download is enabled once it is Completed.",
                "warning",
            )
            return redirect(url_for("patient_reports"))
    elif role == "doctor":
        doctor = fetch_one("SELECT id FROM doctors WHERE user_id = ?", (user_id,))
        assigned = False
        if doctor:
            assigned = bool(
                fetch_one(
                    """
                    SELECT 1 AS ok FROM appointments WHERE doctor_id = ? AND patient_id = ?
                    UNION
                    SELECT 1 AS ok FROM prescriptions WHERE doctor_id = ? AND patient_id = ?
                    LIMIT 1
                    """,
                    (doctor["id"], report["patient_id"], doctor["id"], report["patient_id"]),
                )
            )
        if not assigned:
            abort(403)
    elif role not in ("admin", "laboratory"):
        abort(403)

    filename = os.path.basename(report["file_path"])
    full_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
    if not os.path.isfile(full_path):
        flash("Report PDF file could not be found on the server.", "danger")
        return redirect(request.referrer or url_for("index"))

    download_title = secure_filename(report["report_title"]) or f"report_{report_id}"
    return send_from_directory(
        app.config["UPLOAD_FOLDER"],
        filename,
        as_attachment=True,
        download_name=f"{download_title}.pdf",
    )


# Ensure SQLite database and sample records exist whenever app starts
init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_DEBUG", "true").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)
