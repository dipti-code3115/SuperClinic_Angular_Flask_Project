CREATE DATABASE IF NOT EXISTS clinic_db
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE clinic_db;

CREATE TABLE IF NOT EXISTS doctors (
    id INT AUTO_INCREMENT PRIMARY KEY,
    name VARCHAR(100) NOT NULL UNIQUE,
    specialty VARCHAR(100) NOT NULL
);

CREATE TABLE IF NOT EXISTS availability (
    id INT AUTO_INCREMENT PRIMARY KEY,
    doctor_id INT NOT NULL,
    weekday TINYINT NOT NULL COMMENT 'Monday=0 ... Sunday=6',
    start_time TIME NOT NULL,
    end_time TIME NOT NULL,
    slot_minutes INT NOT NULL DEFAULT 30,
    CONSTRAINT fk_availability_doctor
      FOREIGN KEY (doctor_id) REFERENCES doctors(id) ON DELETE CASCADE,
    CONSTRAINT chk_weekday CHECK (weekday BETWEEN 0 AND 6),
    CONSTRAINT chk_slot_minutes CHECK (slot_minutes > 0),
    CONSTRAINT chk_time_range CHECK (end_time > start_time),
    UNIQUE KEY uq_doctor_weekday (doctor_id, weekday)
);

CREATE TABLE IF NOT EXISTS appointments (
    id INT AUTO_INCREMENT PRIMARY KEY,
    doctor_id INT NOT NULL,
    patient_name VARCHAR(100) NOT NULL,
    appointment_date DATE NOT NULL,
    appointment_time TIME NOT NULL,
    status ENUM('BOOKED','CANCELLED') NOT NULL DEFAULT 'BOOKED',
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_appointment_doctor
      FOREIGN KEY (doctor_id) REFERENCES doctors(id),
    UNIQUE KEY uq_doctor_date_time (doctor_id, appointment_date, appointment_time),
    INDEX idx_appointment_date (appointment_date)
);

INSERT IGNORE INTO doctors (id, name, specialty) VALUES
(1, 'Dr. X', 'Cardiology'),
(2, 'Dr. Priya Sharma', 'Dermatology'),
(3, 'Dr. Rahul Mehta', 'General Medicine');

-- Example schedule: weekdays 10:00-18:00, 30-minute appointments.
-- Adjust these rows to match actual clinic working hours.
INSERT IGNORE INTO availability (doctor_id, weekday, start_time, end_time, slot_minutes)
SELECT d.id, days.weekday, '10:00:00', '18:00:00', 30
FROM doctors d
CROSS JOIN (
    SELECT 0 AS weekday UNION ALL SELECT 1 UNION ALL SELECT 2
    UNION ALL SELECT 3 UNION ALL SELECT 4
) AS days;
