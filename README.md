# Hospital Management and Health Report Tracking System

A beginner-friendly, full-stack web application built with **Python (Flask)**, **SQLite** (built into Python — zero database server installation required), **HTML5**, **CSS3**, **JavaScript**, and **Bootstrap 5**. It enables **Administrators**, **Doctors**, **Patients**, and **Laboratory Staff** to manage hospital operations, appointments, prescriptions, and trackable PDF health reports.

---

## Key Features

### 1. Administrator
- Role-based login and live database dashboard statistics (patients, doctors, lab staff, appointments, reports).
- Add, view, edit, and delete doctors.
- View and manage registered patients and laboratory staff.
- Manage all user accounts across roles.
- Approve, reject, or complete appointments.
- View and download all uploaded health reports.

### 2. Doctor
- View personal doctor dashboard, assigned patients, and upcoming appointments.
- Update appointment statuses (`Pending`, `Approved`, `Rejected`, `Completed`).
- View patient details, medical history, and uploaded laboratory reports.
- Add diagnoses and prescription records.

### 3. Patient
- Self-registration and role-based login.
- View and update personal profile.
- Book appointments by selecting a doctor, date, and reason.
- Track appointment statuses and view medical history / prescriptions.
- Track health report statuses (`Pending` -> `Processing` -> `Completed`) and download completed PDF reports.

### 4. Laboratory Staff
- View laboratory dashboard and hospital patient directory.
- Upload patient health reports in PDF format (`.pdf` validated, max 16 MB).
- Update report tracking statuses (`Pending`, `Processing`, `Completed`).

---

## Setup & Running Instructions (VS Code — Zero Database Install)

### Step 1: Install Python
- Install **Python 3.10+** from https://www.python.org/downloads/ (on Windows, check **"Add python.exe to PATH"**).

### Step 2: Open in VS Code & Install Dependencies
1. Open the `hospital_management_system` folder in **VS Code**.
2. Open the integrated terminal (`Ctrl + ~`).
3. Create and activate a Python virtual environment, then install dependencies:

**On Windows (PowerShell):**
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
*(If PowerShell blocks `Activate.ps1`, run `Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser` once.)*

**On macOS / Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

### Step 3: Run the Application
```bash
python app.py
```
On first run, `app.py` automatically creates `hospital_management.db` (SQLite) with all 7 tables and seeds the sample accounts, doctors, appointments, prescriptions, and sample PDF reports!

Open your browser and visit:
```text
http://127.0.0.1:5000/
```

*(Note: `database.sql` is also included in the project folder as the MySQL-compatible SQL schema reference.)*

---

## Sample Login Credentials

| Role | Username | Email | Password |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin` | `admin@hospital.com` | `admin123` |
| **Doctor** | `dr_sharma` | `sharma@hospital.com` | `doctor123` |
| **Doctor** | `dr_patel` | `patel@hospital.com` | `doctor123` |
| **Laboratory Staff** | `lab_kumar` | `lab@hospital.com` | `lab123` |
| **Patient** | `patient_ananya` | `ananya@example.com` | `patient123` |
| **Patient** | `patient_rahul` | `rahul@example.com` | `patient123` |

> **Tip:** The Login page includes quick-fill buttons for each role to speed up classroom demonstrations.

---

## Security Practices Implemented
- Passwords hashed with **Werkzeug** (`pbkdf2:sha256`).
- Parameterized SQL queries across all database operations.
- Session-based authentication with role-checking decorators (`@login_required`, `@role_required`).
- PDF-only file upload validation (extension + `%PDF-` magic header check) and 16 MB upload size cap.
- Direct HTTP access to `/static/uploads/` is blocked (`403 Forbidden`); files are only downloadable through `/reports/download/<report_id>` after role and ownership checks.

---

## Deploying Live on Render (Free Tier)

1. Push the `hospital_management_system` project to a **GitHub** repository (the included `.gitignore` excludes `venv/`, `__pycache__/`, and `*.db`).
2. Sign in to https://render.com/ and click **New +** &rarr; **Blueprint** (or **Web Service**):
   - **If using Blueprint:** Select your GitHub repository; Render reads `render.yaml` automatically (`pip install -r requirements.txt` and `gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT app:app`) and generates a secure `SECRET_KEY`.
   - **If configuring Web Service manually:**
     - **Runtime:** `Python 3`
     - **Build Command:** `pip install -r requirements.txt`
     - **Start Command:** `gunicorn --workers 1 --threads 4 --bind 0.0.0.0:$PORT app:app`
     - **Environment Variable:** `SECRET_KEY` = any long random string.
3. Click **Deploy** and open your live `https://<your-service>.onrender.com` URL.

> **Important Note for Render Free Plan:** Render's free tier uses an ephemeral filesystem, so newly registered accounts or uploaded PDFs created live will reset back to the seeded sample data whenever the service restarts or sleeps.
