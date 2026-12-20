import os
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify
from werkzeug.utils import secure_filename

from database import init_db
from models import User, HealthParameter, AlertLog
from prediction_model import HealthPredictor
from thingspeak_client import ThingSpeakClient, DEFAULT_CHANNEL_ID, DEFAULT_WRITE_API_KEY
from alert_service import dispatch_health_alert

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "dev-secret-key-change-in-production")
app.config["UPLOAD_FOLDER"] = os.path.join("static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024  # 16MB max file size

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "gif"}


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def create_upload_folder():
    """Create upload folder if it doesn't exist."""
    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)


# Initialize database, upload folder, and AI model
init_db()
create_upload_folder()
predictor = HealthPredictor()


def login_required(view_func):
    """Redirect unauthenticated users to the login page."""
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to access your health dashboard.", "warning")
            return redirect(url_for("login"))
        return view_func(*args, **kwargs)
    return wrapped


def get_current_user():
    user_id = session.get("user_id")
    if not user_id:
        return None
    return User.get_by_id(user_id)


def get_user_thingspeak_client(user):
    return ThingSpeakClient(
        channel_id=user.get("thingspeak_channel_id") or DEFAULT_CHANNEL_ID,
        read_api_key=user.get("thingspeak_read_key") or "",
        write_api_key=user.get("thingspeak_write_key") or DEFAULT_WRITE_API_KEY,
    )


@app.route("/")
def index():
    """Home page - redirect to profile if logged in, otherwise login."""
    if "user_id" in session:
        return redirect(url_for("profile"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    """User login page."""
    if "user_id" in session:
        return redirect(url_for("profile"))

    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter both email and password.", "danger")
            return render_template("login.html", email=email)

        user = User.get_by_email(email)
        if not user:
            flash("User account not found. Please register to create an account.", "warning")
            return render_template("login.html", email=email, suggest_register=True)

        if not User.verify_password(user, password):
            flash("Incorrect password. Please try again.", "danger")
            return render_template("login.html", email=email)

        session["user_id"] = user["id"]
        session["user_name"] = user["name"]
        flash("Login successful!", "success")
        return redirect(url_for("profile"))

    return render_template("login.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    """User registration page."""
    if "user_id" in session:
        return redirect(url_for("profile"))

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        dob = request.form.get("dob", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        age = request.form.get("age", "").strip()
        gender = request.form.get("gender", "").strip()
        password = request.form.get("password", "")
        guardian_phone = request.form.get("guardian_phone", "").strip()
        ts_channel_id = request.form.get("thingspeak_channel_id", "").strip() or DEFAULT_CHANNEL_ID
        ts_read_key = request.form.get("thingspeak_read_key", "").strip()
        ts_write_key = request.form.get("thingspeak_write_key", "").strip() or DEFAULT_WRITE_API_KEY

        if not all([name, dob, email, phone, age, gender, password]):
            flash("Please fill in all required fields.", "danger")
            return render_template("register.html", form_data=request.form)

        if User.get_by_email(email):
            flash("An account with this email already exists. Please login.", "warning")
            return redirect(url_for("login"))

        try:
            age_int = int(age)
            if age_int <= 0 or age_int > 130:
                raise ValueError
        except ValueError:
            flash("Please enter a valid age.", "danger")
            return render_template("register.html", form_data=request.form)

        profile_pic_filename = None
        file = request.files.get("profile_pic")
        if file and file.filename:
            if allowed_file(file.filename):
                safe_name = secure_filename(file.filename)
                unique_name = f"{email.replace('@', '_').replace('.', '_')}_{safe_name}"
                file.save(os.path.join(app.config["UPLOAD_FOLDER"], unique_name))
                profile_pic_filename = unique_name
            else:
                flash("Invalid image format. Allowed: png, jpg, jpeg, gif.", "danger")
                return render_template("register.html", form_data=request.form)

        User.create(
            name=name,
            dob=dob,
            email=email,
            phone=phone,
            age=age_int,
            gender=gender,
            password=password,
            profile_pic=profile_pic_filename,
            guardian_phone=guardian_phone,
            thingspeak_channel_id=ts_channel_id,
            thingspeak_read_key=ts_read_key,
            thingspeak_write_key=ts_write_key,
        )
        flash("Registration successful! Please login with your credentials.", "success")
        return redirect(url_for("login"))

    return render_template(
        "register.html",
        default_channel_id=DEFAULT_CHANNEL_ID,
    )


@app.route("/logout")
def logout():
    """Clear user session and redirect to login."""
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route("/profile")
@login_required
def profile():
    """Health Check Dashboard showing user profile, health history, suggestions, and alerts."""
    user = get_current_user()
    if not user:
        session.clear()
        return redirect(url_for("login"))

    history = HealthParameter.get_by_user(user["id"], limit=30)
    latest_record = history[0] if history else None
    alerts = AlertLog.get_by_user(user["id"], limit=5)

    return render_template(
        "profile.html",
        user=user,
        history=history,
        latest_record=latest_record,
        alerts=alerts,
    )


@app.route("/health-check", methods=["GET", "POST"])
@login_required
def health_check():
    """Manual Health Parameter Input & AI Prediction page."""
    user = get_current_user()
    prediction_output = None
    alert_info = None
    cloud_sync_msg = None

    if request.method == "POST":
        try:
            temperature = float(request.form.get("temperature", ""))
            spo2 = float(request.form.get("spo2", ""))
            heart_rate = float(request.form.get("heart_rate", ""))
            ecg_value = float(request.form.get("ecg_value", ""))
        except ValueError:
            flash("Please enter valid numeric values for all health parameters.", "danger")
            return render_template("health_check.html", user=user, form_data=request.form)

        sync_to_cloud = request.form.get("sync_thingspeak") == "on"
        prediction_output = predictor.predict(temperature, spo2, heart_rate, ecg_value)

        reading = {
            "temperature": temperature,
            "spo2": spo2,
            "heart_rate": heart_rate,
            "ecg_value": ecg_value,
        }
        alert_info = dispatch_health_alert(user, reading, prediction_output)

        ts_entry_id = None
        if sync_to_cloud and prediction_output["severity"] != "error":
            ts_client = get_user_thingspeak_client(user)
            ts_res = ts_client.upload_patient_record(
                temperature=temperature,
                spo2=spo2,
                heart_rate=heart_rate,
                ecg_value=ecg_value,
                patient_email=user["email"],
                prediction_label=prediction_output["label"],
            )
            if ts_res["ok"]:
                ts_entry_id = ts_res["entry_id"]
                cloud_sync_msg = f"Synced to ThingSpeak Cloud (Entry #{ts_entry_id})."
            else:
                cloud_sync_msg = f"Local prediction saved. ThingSpeak notice: {ts_res['error']}"

        HealthParameter.create(
            user_id=user["id"],
            temperature=temperature,
            spo2=spo2,
            heart_rate=heart_rate,
            ecg_value=ecg_value,
            prediction_result=prediction_output["label"],
            severity=prediction_output["severity"],
            suggestions=prediction_output["suggestion"],
            source="manual",
            thingspeak_entry_id=ts_entry_id,
            alert_sent=bool(alert_info),
        )

    return render_template(
        "health_check.html",
        user=user,
        prediction=prediction_output,
        alert_info=alert_info,
        cloud_sync_msg=cloud_sync_msg,
        form_data=request.form if request.method == "POST" else {},
    )


@app.route("/live-prediction", methods=["POST", "GET"])
@login_required
def live_prediction():
    """Fetch latest vital parameters from ThingSpeak Cloud and run AI prediction."""
    user = get_current_user()
    ts_client = get_user_thingspeak_client(user)
    ts_result = ts_client.fetch_latest_reading()

    if not ts_result["ok"]:
        flash(f"ThingSpeak Fetch Failed: {ts_result['error']}", "danger")
        return redirect(url_for("profile"))

    reading = ts_result["reading"]
    prediction_output = predictor.predict(
        reading["temperature"],
        reading["spo2"],
        reading["heart_rate"],
        reading["ecg_value"],
    )
    alert_info = dispatch_health_alert(user, reading, prediction_output)

    HealthParameter.create(
        user_id=user["id"],
        temperature=reading["temperature"],
        spo2=reading["spo2"],
        heart_rate=reading["heart_rate"],
        ecg_value=reading["ecg_value"],
        prediction_result=prediction_output["label"],
        severity=prediction_output["severity"],
        suggestions=prediction_output["suggestion"],
        source="thingspeak",
        thingspeak_entry_id=reading.get("entry_id"),
        alert_sent=bool(alert_info),
    )

    if prediction_output["severity"] == "normal":
        flash(
            f"Live ThingSpeak Prediction (Entry #{reading.get('entry_id')}): "
            f"{prediction_output['label']} — {prediction_output['suggestion']}",
            "success",
        )
    elif prediction_output["severity"] == "error":
        flash(
            f"Live ThingSpeak Check (Entry #{reading.get('entry_id')}): {prediction_output['suggestion']}",
            "warning",
        )
    else:
        alert_note = (
            f" Alert sent to {alert_info['recipient']}." if alert_info else ""
        )
        flash(
            f"Live ThingSpeak Alert ({prediction_output['label']}): "
            f"{prediction_output['suggestion']}{alert_note}",
            "danger" if prediction_output["severity"] == "critical" else "warning",
        )

    return redirect(url_for("profile"))


@app.route("/thingspeak", methods=["GET", "POST"])
@login_required
def thingspeak_dashboard():
    """ThingSpeak Cloud integration settings and live channel feed viewer."""
    user = get_current_user()

    if request.method == "POST":
        channel_id = request.form.get("channel_id", "").strip()
        read_key = request.form.get("read_key", "").strip()
        write_key = request.form.get("write_key", "").strip()
        guardian_phone = request.form.get("guardian_phone", "").strip()

        User.update_thingspeak_config(
            user_id=user["id"],
            channel_id=channel_id,
            read_key=read_key,
            write_key=write_key,
            guardian_phone=guardian_phone,
        )
        flash("ThingSpeak Cloud & Alert settings updated!", "success")
        return redirect(url_for("thingspeak_dashboard"))

    ts_client = get_user_thingspeak_client(user)
    feed_result = ts_client.fetch_recent_feeds(results=15)

    return render_template(
        "thingspeak.html",
        user=user,
        channel_id=ts_client.channel_id,
        read_key=ts_client.read_api_key,
        write_key=ts_client.write_api_key,
        feed_result=feed_result,
    )


@app.route("/api/predict", methods=["POST"])
@login_required
def api_predict():
    """JSON API endpoint for programmatic predictions."""
    data = request.get_json(silent=True) or {}
    try:
        temp = float(data["temperature"])
        spo2 = float(data["spo2"])
        hr = float(data["heart_rate"])
        ecg = float(data["ecg_value"])
    except (KeyError, TypeError, ValueError):
        return jsonify({"error": "Provide numeric temperature, spo2, heart_rate, ecg_value"}), 400

    result = predictor.predict(temp, spo2, hr, ecg)
    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=5000)
