from werkzeug.security import generate_password_hash, check_password_hash
from database import get_db_connection


class User:
    """Data access helpers for patient/user accounts."""

    @staticmethod
    def create(
        name,
        dob,
        email,
        phone,
        age,
        gender,
        password,
        profile_pic=None,
        guardian_phone=None,
        thingspeak_channel_id=None,
        thingspeak_read_key=None,
        thingspeak_write_key=None,
    ):
        conn = get_db_connection()
        cursor = conn.cursor()
        hashed_password = generate_password_hash(password)
        cursor.execute(
            """
            INSERT INTO users (
                name, dob, email, phone, age, gender, profile_pic, password,
                guardian_phone, thingspeak_channel_id, thingspeak_read_key, thingspeak_write_key
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                name.strip(),
                dob,
                email.strip().lower(),
                phone.strip(),
                int(age),
                gender,
                profile_pic,
                hashed_password,
                guardian_phone.strip() if guardian_phone else None,
                thingspeak_channel_id.strip() if thingspeak_channel_id else None,
                thingspeak_read_key.strip() if thingspeak_read_key else None,
                thingspeak_write_key.strip() if thingspeak_write_key else None,
            ),
        )
        user_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return user_id

    @staticmethod
    def get_by_email(email):
        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM users WHERE LOWER(email) = ?",
            (email.strip().lower(),),
        ).fetchone()
        conn.close()
        return dict(user) if user else None

    @staticmethod
    def get_by_id(user_id):
        conn = get_db_connection()
        user = conn.execute(
            "SELECT * FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        conn.close()
        return dict(user) if user else None

    @staticmethod
    def verify_password(user_row, plain_password):
        if not user_row:
            return False
        return check_password_hash(user_row["password"], plain_password)

    @staticmethod
    def update_thingspeak_config(user_id, channel_id, read_key, write_key, guardian_phone=None):
        conn = get_db_connection()
        conn.execute(
            """
            UPDATE users
            SET thingspeak_channel_id = ?,
                thingspeak_read_key = ?,
                thingspeak_write_key = ?,
                guardian_phone = COALESCE(?, guardian_phone)
            WHERE id = ?
            """,
            (
                channel_id.strip() if channel_id else None,
                read_key.strip() if read_key else None,
                write_key.strip() if write_key else None,
                guardian_phone.strip() if guardian_phone else None,
                user_id,
            ),
        )
        conn.commit()
        conn.close()


class HealthParameter:
    """Data access helpers for patient health readings and predictions."""

    @staticmethod
    def create(
        user_id,
        temperature,
        spo2,
        heart_rate,
        ecg_value,
        prediction_result,
        suggestions,
        severity="normal",
        source="manual",
        thingspeak_entry_id=None,
        alert_sent=False,
    ):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO health_parameters (
                user_id, temperature, spo2, heart_rate, ecg_value,
                prediction_result, severity, suggestions, source,
                thingspeak_entry_id, alert_sent
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                float(temperature),
                float(spo2),
                int(round(float(heart_rate))),
                float(ecg_value),
                prediction_result,
                severity,
                suggestions,
                source,
                str(thingspeak_entry_id) if thingspeak_entry_id is not None else None,
                1 if alert_sent else 0,
            ),
        )
        record_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return record_id

    @staticmethod
    def get_by_user(user_id, limit=50):
        conn = get_db_connection()
        rows = conn.execute(
            """
            SELECT * FROM health_parameters
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]

    @staticmethod
    def get_latest_by_user(user_id):
        conn = get_db_connection()
        row = conn.execute(
            """
            SELECT * FROM health_parameters
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT 1
            """,
            (user_id,),
        ).fetchone()
        conn.close()
        return dict(row) if row else None


class AlertLog:
    """Data access helpers for emergency alert history."""

    @staticmethod
    def create(user_id, recipient_phone, status_level, message, delivery_mode="simulated"):
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute(
            """
            INSERT INTO alert_logs (user_id, recipient_phone, status_level, message, delivery_mode)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, recipient_phone, status_level, message, delivery_mode),
        )
        alert_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return alert_id

    @staticmethod
    def get_by_user(user_id, limit=20):
        conn = get_db_connection()
        rows = conn.execute(
            """
            SELECT * FROM alert_logs
            WHERE user_id = ?
            ORDER BY created_at DESC, id DESC
            LIMIT ?
            """,
            (user_id, limit),
        ).fetchall()
        conn.close()
        return [dict(row) for row in rows]
