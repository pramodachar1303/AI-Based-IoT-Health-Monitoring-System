import os
import sqlite3

DB_PATH = os.environ.get("HEALTHCARE_DB_PATH", "healthcare.db")


def get_db_connection():
    """Return a SQLite connection with row dictionary access enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Initialize SQLite tables for users, health parameters, and alerts."""
    conn = get_db_connection()
    cursor = conn.cursor()

    # Users table (stores registered login and profile details)
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            dob DATE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            phone TEXT NOT NULL,
            age INTEGER NOT NULL,
            gender TEXT NOT NULL,
            profile_pic TEXT,
            password TEXT NOT NULL,
            guardian_phone TEXT,
            thingspeak_channel_id TEXT,
            thingspeak_read_key TEXT,
            thingspeak_write_key TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )

    # Health parameters table (stores sensor/manual checks & AI results)
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS health_parameters (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            temperature REAL NOT NULL,
            spo2 REAL NOT NULL,
            heart_rate INTEGER NOT NULL,
            ecg_value REAL NOT NULL,
            prediction_result TEXT,
            severity TEXT DEFAULT 'normal',
            suggestions TEXT,
            source TEXT DEFAULT 'manual',
            thingspeak_entry_id TEXT,
            alert_sent INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
        """
    )

    # Alert logs table (records GSM / simulated emergency SMS notifications)
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS alert_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            recipient_phone TEXT NOT NULL,
            status_level TEXT NOT NULL,
            message TEXT NOT NULL,
            delivery_mode TEXT DEFAULT 'simulated',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users (id)
        )
        """
    )

    conn.commit()
    conn.close()
