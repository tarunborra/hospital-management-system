-- ============================================================================
-- Hospital Management and Health Report Tracking System
-- MySQL Database Schema & Sample Data Script
-- ============================================================================

CREATE DATABASE IF NOT EXISTS hospital_management
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE hospital_management;

-- Disable foreign key checks temporarily for clean re-import
SET FOREIGN_KEY_CHECKS = 0;

DROP TABLE IF EXISTS prescriptions;
DROP TABLE IF EXISTS health_reports;
DROP TABLE IF EXISTS appointments;
DROP TABLE IF EXISTS laboratory_staff;
DROP TABLE IF EXISTS doctors;
DROP TABLE IF EXISTS patients;
DROP TABLE IF EXISTS users;

SET FOREIGN_KEY_CHECKS = 1;

-- ============================================================================
-- 1. Users Table (Authentication & Role Management)
-- ============================================================================
CREATE TABLE users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) NOT NULL UNIQUE,
    email VARCHAR(100) NOT NULL UNIQUE,
    password VARCHAR(255) NOT NULL,
    role ENUM('admin', 'doctor', 'patient', 'laboratory') NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- ============================================================================
-- 2. Patients Table
-- ============================================================================
CREATE TABLE patients (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    full_name VARCHAR(100) NOT NULL,
    age INT NOT NULL,
    gender ENUM('Male', 'Female', 'Other') NOT NULL,
    phone VARCHAR(20) NOT NULL,
    address TEXT NOT NULL,
    blood_group VARCHAR(10) NOT NULL,
    CONSTRAINT fk_patient_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- 3. Doctors Table
-- ============================================================================
CREATE TABLE doctors (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    full_name VARCHAR(100) NOT NULL,
    specialization VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    qualification VARCHAR(150) NOT NULL,
    CONSTRAINT fk_doctor_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- 4. Laboratory Staff Table
-- ============================================================================
CREATE TABLE laboratory_staff (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    full_name VARCHAR(100) NOT NULL,
    phone VARCHAR(20) NOT NULL,
    CONSTRAINT fk_lab_user
        FOREIGN KEY (user_id) REFERENCES users(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- 5. Appointments Table
-- ============================================================================
CREATE TABLE appointments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id INT NOT NULL,
    doctor_id INT NOT NULL,
    appointment_date DATE NOT NULL,
    reason TEXT NOT NULL,
    status ENUM('Pending', 'Approved', 'Rejected', 'Completed') NOT NULL DEFAULT 'Pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_appointment_patient
        FOREIGN KEY (patient_id) REFERENCES patients(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_appointment_doctor
        FOREIGN KEY (doctor_id) REFERENCES doctors(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- 6. Health Reports Table
-- ============================================================================
CREATE TABLE health_reports (
    id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id INT NOT NULL,
    uploaded_by INT NOT NULL,
    report_title VARCHAR(150) NOT NULL,
    description TEXT,
    file_path VARCHAR(255) NOT NULL,
    report_status ENUM('Pending', 'Processing', 'Completed') NOT NULL DEFAULT 'Pending',
    uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_report_patient
        FOREIGN KEY (patient_id) REFERENCES patients(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_report_uploader
        FOREIGN KEY (uploaded_by) REFERENCES users(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- 7. Prescriptions Table
-- ============================================================================
CREATE TABLE prescriptions (
    id INT AUTO_INCREMENT PRIMARY KEY,
    patient_id INT NOT NULL,
    doctor_id INT NOT NULL,
    diagnosis TEXT NOT NULL,
    prescription_details TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_prescription_patient
        FOREIGN KEY (patient_id) REFERENCES patients(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    CONSTRAINT fk_prescription_doctor
        FOREIGN KEY (doctor_id) REFERENCES doctors(id)
        ON DELETE CASCADE
        ON UPDATE CASCADE
) ENGINE=InnoDB;

-- ============================================================================
-- Sample Seed Data (Passwords hashed using Werkzeug pbkdf2:sha256:600000)
-- Sample Login Passwords:
--   admin          -> admin123
--   dr_sharma      -> doctor123
--   dr_patel       -> doctor123
--   lab_kumar      -> lab123
--   patient_ananya -> patient123
--   patient_rahul  -> patient123
-- ============================================================================

INSERT INTO users (id, username, email, password, role) VALUES
(1, 'admin', 'admin@hospital.com', 'pbkdf2:sha256:600000$HospitalAdmSalt1$6054caf7b2fedac0ca73ccf6ebe4c2624091ad10db659e453558b182a4cb5015', 'admin'),
(2, 'dr_sharma', 'sharma@hospital.com', 'pbkdf2:sha256:600000$HospitalDocSalt1$0c677059c62e4b67e216369d712060d6b9f67691c2a1efdf420db2be4e369a8c', 'doctor'),
(3, 'dr_patel', 'patel@hospital.com', 'pbkdf2:sha256:600000$HospitalDocSalt1$0c677059c62e4b67e216369d712060d6b9f67691c2a1efdf420db2be4e369a8c', 'doctor'),
(4, 'lab_kumar', 'lab@hospital.com', 'pbkdf2:sha256:600000$HospitalLabSalt1$9f331df60769b6c2b19dc9cd24c39242efe49a8ee38cb14e6ae0a074adb43262', 'laboratory'),
(5, 'patient_ananya', 'ananya@example.com', 'pbkdf2:sha256:600000$HospitalPatSalt1$70ee5ba78685b3459977c082f026b35d6b0e534dfe3040a9f997a76bd549a3f6', 'patient'),
(6, 'patient_rahul', 'rahul@example.com', 'pbkdf2:sha256:600000$HospitalPatSalt1$70ee5ba78685b3459977c082f026b35d6b0e534dfe3040a9f997a76bd549a3f6', 'patient');

INSERT INTO doctors (id, user_id, full_name, specialization, phone, qualification) VALUES
(1, 2, 'Dr. Aarav Sharma', 'Cardiology', '9876543210', 'MD, DM (Cardiology)'),
(2, 3, 'Dr. Priya Patel', 'General Medicine', '9876543211', 'MBBS, MD (Medicine)');

INSERT INTO laboratory_staff (id, user_id, full_name, phone) VALUES
(1, 4, 'Rohan Kumar', '9876543220');

INSERT INTO patients (id, user_id, full_name, age, gender, phone, address, blood_group) VALUES
(1, 5, 'Ananya Verma', 28, 'Female', '9876543230', '12 MG Road, Bengaluru', 'O+'),
(2, 6, 'Rahul Nair', 35, 'Male', '9876543231', '45 Park Street, Kolkata', 'A+');

INSERT INTO appointments (id, patient_id, doctor_id, appointment_date, reason, status) VALUES
(1, 1, 1, DATE_ADD(CURDATE(), INTERVAL 2 DAY), 'Routine cardiac checkup and ECG review', 'Approved'),
(2, 1, 2, DATE_SUB(CURDATE(), INTERVAL 5 DAY), 'Seasonal fever and fatigue consultation', 'Completed'),
(3, 2, 1, DATE_ADD(CURDATE(), INTERVAL 4 DAY), 'Blood pressure follow-up and cholesterol review', 'Pending');

INSERT INTO health_reports (id, patient_id, uploaded_by, report_title, description, file_path, report_status) VALUES
(1, 1, 4, 'Complete Blood Count (CBC)', 'Routine hematology blood panel requested by General Medicine.', 'sample_cbc_report.pdf', 'Completed'),
(2, 2, 4, 'Lipid Profile & Cholesterol Panel', 'Fasting lipid panel for cardiovascular risk evaluation.', 'sample_lipid_profile.pdf', 'Completed'),
(3, 1, 4, 'Thyroid Function Test (TSH, T3, T4)', 'Sample received; laboratory verification in progress.', 'sample_thyroid_panel.pdf', 'Processing');

INSERT INTO prescriptions (id, patient_id, doctor_id, diagnosis, prescription_details) VALUES
(1, 1, 2, 'Mild viral fever and dehydration', '1. Paracetamol 500mg - 1 tablet twice daily after meals for 3 days.\n2. Oral Rehydration Salts (ORS) - 1 sachet in 1L water daily.\n3. Adequate rest and warm fluids.'),
(2, 2, 1, 'Borderline elevated LDL cholesterol', '1. Dietary modification: low saturated fat and high fiber.\n2. Brisk walking 30 minutes daily.\n3. Repeat lipid profile after 3 months.');
