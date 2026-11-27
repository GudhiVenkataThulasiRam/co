import hashlib
import os
import secrets
import smtplib
import sqlite3
import uuid
from datetime import datetime, timedelta
from email.message import EmailMessage
from functools import wraps
from flask import Flask, jsonify, render_template, request, session, send_from_directory
from flask_cors import CORS
from werkzeug.middleware.proxy_fix import ProxyFix
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv(path, override=False):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            k = key.strip()
            v = val.strip().strip('"').strip("'")
            if override or k not in os.environ:
                os.environ[k] = v


_load_dotenv(os.path.join(BASE_DIR, ".env"))

DB_PATH = os.path.join(BASE_DIR, "construction.db")
UPLOAD_FOLDER = os.path.join(BASE_DIR, "static", "uploads")
ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif", "svg"}

os.makedirs(UPLOAD_FOLDER, exist_ok=True)

app = Flask(__name__, template_folder="templates", static_folder="static")
app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
app.secret_key = os.environ.get("CONSTRUCTION_SECRET_KEY", "gvc-constructions-secret-2026")
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024  # 10 MB
CORS(app)

PORTAL_MODE = (os.environ.get("PORTAL_MODE") or "all").strip().lower()
DEFAULT_OWNER_USERNAME = os.environ.get("OWNER_USERNAME", "gvchowdary")
DEFAULT_OWNER_PASSWORD = os.environ.get("OWNER_PASSWORD", "GVBuild@2026")
AUTHORIZED_RESET_EMAIL = "thulasigv14@gmail.com"
RESET_TOKEN_TTL_MINUTES = 15


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def owner_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("is_owner"):
            return jsonify({"error": "Owner authentication required"}), 401
        return fn(*args, **kwargs)
    return wrapper


def init_db():
    conn = get_db()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            category TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Ongoing',
            location TEXT NOT NULL,
            area_sqft TEXT NOT NULL,
            budget TEXT NOT NULL,
            completion_year TEXT NOT NULL,
            progress INTEGER NOT NULL DEFAULT 0,
            description TEXT NOT NULL,
            highlights TEXT DEFAULT '',
            image_url TEXT NOT NULL,
            featured INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS work_updates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            milestone TEXT NOT NULL,
            notes TEXT NOT NULL,
            progress_at_update INTEGER NOT NULL,
            logged_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS client_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reference_code TEXT NOT NULL UNIQUE,
            client_name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT NOT NULL,
            project_title TEXT NOT NULL,
            category TEXT NOT NULL,
            location TEXT NOT NULL,
            area_sqft TEXT DEFAULT '',
            estimated_budget TEXT NOT NULL,
            timeline TEXT DEFAULT '',
            requirements TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'New',
            owner_notes TEXT DEFAULT '',
            quoted_amount TEXT DEFAULT '',
            converted_project_id INTEGER DEFAULT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS contact_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL,
            phone TEXT DEFAULT '',
            subject TEXT NOT NULL,
            message TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Unread',
            owner_reply_note TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS owner_account (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            username TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            recovery_email TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS password_resets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            token_hash TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            used INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        )
        """
    )

    owner_row = cur.execute("SELECT id FROM owner_account WHERE id = 1").fetchone()
    if not owner_row:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur.execute(
            """
            INSERT INTO owner_account (id, username, password_hash, recovery_email, updated_at)
            VALUES (1, ?, ?, ?, ?)
            """,
            (
                DEFAULT_OWNER_USERNAME,
                generate_password_hash(DEFAULT_OWNER_PASSWORD),
                AUTHORIZED_RESET_EMAIL,
                now,
            ),
        )
    else:
        cur.execute(
            "UPDATE owner_account SET recovery_email = ? WHERE id = 1",
            (AUTHORIZED_RESET_EMAIL,),
        )

    cur.execute(
        "UPDATE client_requests SET reference_code = REPLACE(reference_code, 'APEX-', 'GVC-') WHERE reference_code LIKE 'APEX-%'"
    )

    count = cur.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    if count == 0:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        seed_projects = [
            (
                "Skyline Horizon Residency",
                "Residential",
                "Completed",
                "Whitefield, Bengaluru",
                "42,000 sq.ft",
                "$3.2M",
                "2025",
                100,
                "A 14-unit luxury sustainable apartment complex featuring solar rooftop arrays, rainwater harvesting, and contemporary exposed-concrete balconies.",
                "IGBC Gold Certified, Solar Microgrid, Smart Access",
                "/static/images/project-residential.svg",
                1,
                now,
                now,
            ),
            (
                "Vertex Tech & Commerce Hub",
                "Commercial",
                "Completed",
                "Hitech City, Hyderabad",
                "85,000 sq.ft",
                "$7.8M",
                "2025",
                100,
                "Six-story Grade-A commercial office complex with double-glazed curtain walls, seismic-resistant RCC framing, and multi-level basement parking.",
                "LEED Silver, Double-Glazed Facade, 240 Car Bays",
                "/static/images/project-commercial.svg",
                1,
                now,
                now,
            ),
            (
                "Meridian Logistics & Cold Park",
                "Industrial",
                "Ongoing",
                "Chakan MIDC, Pune",
                "120,000 sq.ft",
                "$5.4M",
                "2026",
                72,
                "High-bay pre-engineered steel warehouse with super-flat laser-screeded industrial flooring, dock levelers, and insulated cold-storage zones.",
                "PEB Clear Span 36m, Laser-Screed Slab, 18 Loading Docks",
                "/static/images/project-industrial.svg",
                1,
                now,
                now,
            ),
            (
                "Heritage Courtyard Villa Restoration",
                "Renovation",
                "Completed",
                "Jayanagar, Bengaluru",
                "6,800 sq.ft",
                "$680K",
                "2024",
                100,
                "Complete structural retrofitting and architectural restoration of a 1970s bungalow into a modern courtyard home with teak louvers and skylight atrium.",
                "Structural Retrofitting, Skylight Atrium, Acoustic Glazing",
                "/static/images/project-renovation.svg",
                1,
                now,
                now,
            ),
            (
                "Greenbridge Civic Overpass & Plaza",
                "Infrastructure",
                "Ongoing",
                "GIFT Corridor, Ahmedabad",
                "1.4 km Span",
                "$11.5M",
                "2026",
                58,
                "Post-tensioned concrete pedestrian and light-transit bridge paired with landscaped urban plaza, storm drainage, and LED architectural lighting.",
                "Post-Tensioned Box Girder, Urban Plaza, Smart Drainage",
                "/static/images/project-infrastructure.svg",
                1,
                now,
                now,
            ),
        ]

        cur.executemany(
            """
            INSERT INTO projects (
                title, category, status, location, area_sqft, budget,
                completion_year, progress, description, highlights, image_url,
                featured, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            seed_projects,
        )

        seed_updates = [
            (1, "Final Handover & Occupancy Certificate", "All 14 apartments handed over after full MEP load testing and municipal OC approval.", 100, "2025-11-18 16:00"),
            (2, "Facade Glazing & HVAC Commissioning", "Completed curtain-wall installation and chilled-water HVAC balancing across floors 1-6.", 100, "2025-09-05 14:30"),
            (3, "Roof Sheeting & Laser-Screed Flooring", "Primary PEB portal frames erected; 75% of FM2 super-flat concrete slab poured and cured.", 72, "2026-11-10 11:15"),
            (5, "Pier Cap Casting & Girder Launching", "12 of 16 piers completed; pre-cast box girder launching underway on the east approach.", 58, "2026-11-19 09:45"),
        ]
        cur.executemany(
            """
            INSERT INTO work_updates (project_id, milestone, notes, progress_at_update, logged_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            seed_updates,
        )

    req_count = cur.execute("SELECT COUNT(*) FROM client_requests").fetchone()[0]
    if req_count == 0:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur.execute(
            """
            INSERT INTO client_requests (
                reference_code, client_name, email, phone, project_title,
                category, location, area_sqft, estimated_budget, timeline,
                requirements, status, owner_notes, quoted_amount, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "GVC-2026-101",
                "Rohan Deshmukh",
                "rohan.deshmukh@example.com",
                "+91 98204 11223",
                "Modern Duplex Residence with Home Office",
                "Residential",
                "Baner, Pune",
                "3,600 sq.ft",
                "$280K - $340K",
                "10 Months",
                "Looking for turnkey G+2 residential construction with rooftop garden, basement parking for 2 cars, and solar water heating.",
                "New",
                "",
                "",
                now,
                now,
            ),
        )

    msg_count = cur.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0]
    if msg_count == 0:
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur.execute(
            """
            INSERT INTO contact_messages (
                name, email, phone, subject, message, status, owner_reply_note, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "Ananya Sharma",
                "ananya.s@example.com",
                "+91 99001 44556",
                "Site Visit Request for Commercial Plot",
                "Hello team, we saw your Vertex Tech Hub project and would like to schedule a site evaluation for our 12,000 sq.ft commercial plot next Tuesday.",
                "Unread",
                "",
                now,
            ),
        )

    conn.commit()
    conn.close()


init_db()


@app.route("/")
def customer_portal():
    if PORTAL_MODE == "owner":
        if not session.get("is_owner"):
            return render_template("owner_login.html")
        return render_template("owner.html")
    return render_template("customer.html")


def _hash_token(raw_token):
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def send_reset_email(recipient_email, reset_link):
    """Send password reset link strictly to the authorized recovery email."""
    if recipient_email.strip().lower() != AUTHORIZED_RESET_EMAIL.lower():
        raise ValueError("Unauthorized recovery email address")

    _load_dotenv(os.path.join(BASE_DIR, ".env"), override=True)

    smtp_user = (os.environ.get("SMTP_USER") or "").strip()
    smtp_password = (os.environ.get("SMTP_PASSWORD") or "").replace(" ", "").strip()
    smtp_host = (os.environ.get("SMTP_HOST") or "smtp.gmail.com").strip()
    smtp_port = int(os.environ.get("SMTP_PORT") or "465")

    if not smtp_user or not smtp_password or smtp_password == "your-16-char-gmail-app-password":
        print(
            f"[PASSWORD RESET] SMTP credentials not configured in .env. "
            f"Reset link for {AUTHORIZED_RESET_EMAIL}: {reset_link}"
        )
        return False

    msg = EmailMessage()
    msg["Subject"] = "Owner Portal Password Reset Link"
    msg["From"] = smtp_user
    msg["To"] = AUTHORIZED_RESET_EMAIL
    msg.set_content(
        f"Hello,\n\n"
        f"We received a request to reset your Owner Portal password.\n"
        f"Click the link below within {RESET_TOKEN_TTL_MINUTES} minutes to set a new password:\n\n"
        f"{reset_link}\n\n"
        f"If you did not request this, you can safely ignore this email.\n"
    )

    if smtp_port == 465:
        with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=15) as server:
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(msg)
    return True


@app.route("/owner")
def owner_portal():
    if PORTAL_MODE == "customer":
        return jsonify({"error": "Not found"}), 404
    if not session.get("is_owner"):
        return render_template("owner_login.html")
    return render_template("owner.html")


@app.route("/owner/reset-password")
def owner_reset_password_page():
    token = (request.args.get("token") or "").strip()
    return render_template("reset_password.html", token=token)


@app.route("/uploads/<path:filename>")
def uploaded_file(filename):
    return send_from_directory(app.config["UPLOAD_FOLDER"], filename)


@app.route("/api/owner/session", methods=["GET"])
def owner_session():
    return jsonify({
        "authenticated": bool(session.get("is_owner")),
        "username": session.get("owner_username") if session.get("is_owner") else None,
    })


@app.route("/api/owner/login", methods=["POST"])
def owner_login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    conn = get_db()
    account = conn.execute("SELECT username, password_hash FROM owner_account WHERE id = 1").fetchone()
    conn.close()

    if account and username == account["username"] and check_password_hash(account["password_hash"], password):
        session["is_owner"] = True
        session["owner_username"] = username
        return jsonify({"authenticated": True, "username": username})
    return jsonify({"error": "Invalid username or password"}), 401


@app.route("/api/owner/forgot-password", methods=["POST"])
def owner_forgot_password():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()

    if email != AUTHORIZED_RESET_EMAIL.lower():
        return jsonify({
            "error": f"Password reset is restricted exclusively to the authorized owner email ({AUTHORIZED_RESET_EMAIL})."
        }), 403

    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    now = datetime.now()
    expires_at = (now + timedelta(minutes=RESET_TOKEN_TTL_MINUTES)).strftime("%Y-%m-%d %H:%M:%S")
    created_at = now.strftime("%Y-%m-%d %H:%M:%S")

    conn = get_db()
    conn.execute("UPDATE password_resets SET used = 1 WHERE used = 0")
    conn.execute(
        """
        INSERT INTO password_resets (token_hash, email, expires_at, used, created_at)
        VALUES (?, ?, ?, 0, ?)
        """,
        (token_hash, AUTHORIZED_RESET_EMAIL, expires_at, created_at),
    )
    conn.commit()
    conn.close()

    base_url = (os.environ.get("PUBLIC_BASE_URL") or request.host_url).rstrip("/")
    reset_link = f"{base_url}/owner/reset-password?token={raw_token}"

    try:
        sent_via_smtp = send_reset_email(AUTHORIZED_RESET_EMAIL, reset_link)
    except smtplib.SMTPAuthenticationError:
        return jsonify({
            "error": (
                "Gmail rejected the login in .env. Gmail requires a 16-character App Password "
                "(not your regular Gmail password). Generate one at myaccount.google.com/apppasswords."
            )
        }), 500
    except smtplib.SMTPServerDisconnected:
        return jsonify({
            "error": (
                "Gmail closed the SMTP connection. Check SMTP_PASSWORD in .env — Gmail requires "
                "a 16-character App Password with 2-Step Verification enabled (not your normal password)."
            )
        }), 500
    except Exception as exc:
        return jsonify({"error": f"Failed to send email via SMTP: {exc}"}), 500

    if sent_via_smtp:
        return jsonify({
            "message": f"A password reset link has been sent to {AUTHORIZED_RESET_EMAIL}. It expires in {RESET_TOKEN_TTL_MINUTES} minutes."
        })

    return jsonify({
        "message": (
            f"Reset link generated for {AUTHORIZED_RESET_EMAIL} and printed in the server terminal "
            f"(configure SMTP_USER & SMTP_PASSWORD in .env to deliver directly to Gmail)."
        ),
        "smtp_configured": False,
    })


@app.route("/api/owner/reset-password", methods=["POST"])
def owner_reset_password():
    data = request.get_json(silent=True) or {}
    raw_token = (data.get("token") or "").strip()
    new_password = data.get("new_password") or ""
    new_username = (data.get("new_username") or "").strip()

    if not raw_token or len(new_password) < 6:
        return jsonify({"error": "A valid reset token and a password of at least 6 characters are required."}), 400

    token_hash = _hash_token(raw_token)
    now_dt = datetime.now()
    now_str = now_dt.strftime("%Y-%m-%d %H:%M")

    conn = get_db()
    row = conn.execute(
        "SELECT * FROM password_resets WHERE token_hash = ? AND used = 0",
        (token_hash,),
    ).fetchone()

    if not row:
        conn.close()
        return jsonify({"error": "Invalid or already used reset link."}), 400

    if row["email"].lower() != AUTHORIZED_RESET_EMAIL.lower():
        conn.close()
        return jsonify({"error": "Unauthorized reset email."}), 403

    expires_dt = datetime.strptime(row["expires_at"], "%Y-%m-%d %H:%M:%S")
    if now_dt > expires_dt:
        conn.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (row["id"],))
        conn.commit()
        conn.close()
        return jsonify({"error": "This reset link has expired. Please request a new one."}), 400

    account = conn.execute("SELECT username FROM owner_account WHERE id = 1").fetchone()
    updated_username = new_username or (account["username"] if account else DEFAULT_OWNER_USERNAME)

    conn.execute(
        "UPDATE owner_account SET username = ?, password_hash = ?, updated_at = ? WHERE id = 1",
        (updated_username, generate_password_hash(new_password), now_str),
    )
    conn.execute("UPDATE password_resets SET used = 1 WHERE id = ?", (row["id"],))
    conn.commit()
    conn.close()

    session.clear()
    return jsonify({
        "message": "Password updated successfully. You can now sign in with your new credentials.",
        "username": updated_username,
    })


@app.route("/api/owner/logout", methods=["POST"])
def owner_logout():
    session.clear()
    return jsonify({"authenticated": False})


@app.route("/api/projects", methods=["GET"])
def list_projects():
    category = request.args.get("category", "All")
    status = request.args.get("status", "All")
    search = (request.args.get("q") or "").strip().lower()

    conn = get_db()
    query = "SELECT * FROM projects WHERE 1=1"
    params = []

    if category and category != "All":
        query += " AND category = ?"
        params.append(category)
    if status and status != "All":
        query += " AND status = ?"
        params.append(status)
    if search:
        query += " AND (LOWER(title) LIKE ? OR LOWER(location) LIKE ? OR LOWER(description) LIKE ?)"
        like = f"%{search}%"
        params.extend([like, like, like])

    query += " ORDER BY CASE status WHEN 'Ongoing' THEN 0 WHEN 'Completed' THEN 1 ELSE 2 END, id DESC"
    rows = conn.execute(query, params).fetchall()

    projects = []
    for row in rows:
        item = dict(row)
        updates = conn.execute(
            "SELECT * FROM work_updates WHERE project_id = ? ORDER BY id DESC",
            (item["id"],),
        ).fetchall()
        item["updates"] = [dict(u) for u in updates]
        projects.append(item)

    conn.close()
    return jsonify({"projects": projects})


@app.route("/api/stats", methods=["GET"])
def public_stats():
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    completed = conn.execute("SELECT COUNT(*) FROM projects WHERE status = 'Completed'").fetchone()[0]
    ongoing = conn.execute("SELECT COUNT(*) FROM projects WHERE status = 'Ongoing'").fetchone()[0]
    accepted_clients = conn.execute(
        "SELECT COUNT(*) FROM client_requests WHERE status IN ('Accepted', 'In Progress')"
    ).fetchone()[0]
    conn.close()
    return jsonify({
        "total_projects": total,
        "completed_projects": completed,
        "ongoing_projects": ongoing,
        "active_client_deals": accepted_clients,
    })


@app.route("/api/client-requests", methods=["POST"])
def create_client_request():
    data = request.get_json(silent=True) or {}
    required = ["client_name", "email", "phone", "project_title", "category", "location", "estimated_budget", "requirements"]
    missing = [f for f in required if not (data.get(f) or "").strip()]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    ref_code = f"GVC-{datetime.now().strftime('%Y')}-{str(uuid.uuid4())[:5].upper()}"

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO client_requests (
            reference_code, client_name, email, phone, project_title,
            category, location, area_sqft, estimated_budget, timeline,
            requirements, status, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'New', ?, ?)
        """,
        (
            ref_code,
            data["client_name"].strip(),
            data["email"].strip(),
            data["phone"].strip(),
            data["project_title"].strip(),
            data["category"].strip(),
            data["location"].strip(),
            (data.get("area_sqft") or "").strip(),
            data["estimated_budget"].strip(),
            (data.get("timeline") or "Flexible").strip(),
            data["requirements"].strip(),
            now,
            now,
        ),
    )
    req_id = cur.lastrowid
    conn.commit()
    row = dict(conn.execute("SELECT * FROM client_requests WHERE id = ?", (req_id,)).fetchone())
    conn.close()

    return jsonify({"message": "Project request submitted successfully", "request": row}), 201


@app.route("/api/client-requests/track", methods=["GET"])
def track_client_request():
    ref = (request.args.get("ref") or "").strip().upper()
    if not ref:
        return jsonify({"error": "Reference code is required"}), 400

    conn = get_db()
    row = conn.execute(
        """
        SELECT reference_code, project_title, category, location, estimated_budget,
               status, owner_notes, quoted_amount, created_at, updated_at
        FROM client_requests WHERE UPPER(reference_code) = ?
        """,
        (ref,),
    ).fetchone()
    conn.close()

    if not row:
        return jsonify({"error": "No project request found with that reference code"}), 404
    return jsonify({"request": dict(row)})


@app.route("/api/contact", methods=["POST"])
def submit_contact():
    data = request.get_json(silent=True) or {}
    required = ["name", "email", "subject", "message"]
    missing = [f for f in required if not (data.get(f) or "").strip()]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO contact_messages (name, email, phone, subject, message, status, created_at)
        VALUES (?, ?, ?, ?, ?, 'Unread', ?)
        """,
        (
            data["name"].strip(),
            data["email"].strip(),
            (data.get("phone") or "").strip(),
            data["subject"].strip(),
            data["message"].strip(),
            now,
        ),
    )
    conn.commit()
    msg_id = cur.lastrowid
    conn.close()

    return jsonify({"message": "Message sent! Our engineering team will reach out shortly.", "id": msg_id}), 201


@app.route("/api/owner/overview", methods=["GET"])
@owner_required
def owner_overview():
    conn = get_db()
    total_projects = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    ongoing_projects = conn.execute("SELECT COUNT(*) FROM projects WHERE status = 'Ongoing'").fetchone()[0]
    completed_projects = conn.execute("SELECT COUNT(*) FROM projects WHERE status = 'Completed'").fetchone()[0]
    new_requests = conn.execute("SELECT COUNT(*) FROM client_requests WHERE status = 'New'").fetchone()[0]
    accepted_requests = conn.execute("SELECT COUNT(*) FROM client_requests WHERE status IN ('Accepted', 'In Progress')").fetchone()[0]
    unread_messages = conn.execute("SELECT COUNT(*) FROM contact_messages WHERE status = 'Unread'").fetchone()[0]
    conn.close()
    return jsonify({
        "total_projects": total_projects,
        "ongoing_projects": ongoing_projects,
        "completed_projects": completed_projects,
        "new_requests": new_requests,
        "accepted_requests": accepted_requests,
        "unread_messages": unread_messages,
    })


@app.route("/api/owner/upload", methods=["POST"])
@owner_required
def upload_project_image():
    if "file" not in request.files:
        return jsonify({"error": "No file part"}), 400
    file = request.files["file"]
    if file.filename == "":
        return jsonify({"error": "No selected file"}), 400
    if not allowed_file(file.filename):
        return jsonify({"error": "Unsupported file type. Use png, jpg, jpeg, webp, gif, or svg."}), 400

    safe_name = secure_filename(file.filename)
    unique_name = f"{uuid.uuid4().hex[:8]}_{safe_name}"
    save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_name)
    file.save(save_path)
    return jsonify({"image_url": f"/uploads/{unique_name}"}), 201


@app.route("/api/owner/projects", methods=["POST"])
@owner_required
def create_project():
    data = request.get_json(silent=True) or {}
    required = ["title", "category", "status", "location", "area_sqft", "budget", "completion_year", "description"]
    missing = [f for f in required if not str(data.get(f) or "").strip()]
    if missing:
        return jsonify({"error": f"Missing required fields: {', '.join(missing)}"}), 400

    progress = max(0, min(100, int(data.get("progress", 100 if data["status"] == "Completed" else 25))))
    if data["status"] == "Completed":
        progress = 100

    default_images = {
        "Residential": "/static/images/project-residential.svg",
        "Commercial": "/static/images/project-commercial.svg",
        "Industrial": "/static/images/project-industrial.svg",
        "Renovation": "/static/images/project-renovation.svg",
        "Infrastructure": "/static/images/project-infrastructure.svg",
    }
    image_url = (data.get("image_url") or "").strip() or default_images.get(data["category"], "/static/images/project-commercial.svg")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    conn = get_db()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO projects (
            title, category, status, location, area_sqft, budget,
            completion_year, progress, description, highlights, image_url,
            featured, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            data["title"].strip(),
            data["category"].strip(),
            data["status"].strip(),
            data["location"].strip(),
            data["area_sqft"].strip(),
            data["budget"].strip(),
            str(data["completion_year"]).strip(),
            progress,
            data["description"].strip(),
            (data.get("highlights") or "").strip(),
            image_url,
            now,
            now,
        ),
    )
    project_id = cur.lastrowid

    initial_note = (data.get("initial_milestone") or "").strip()
    if initial_note:
        cur.execute(
            "INSERT INTO work_updates (project_id, milestone, notes, progress_at_update, logged_at) VALUES (?, ?, ?, ?, ?)",
            (project_id, "Initial Project Entry", initial_note, progress, now),
        )

    conn.commit()
    project = dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
    conn.close()
    return jsonify({"message": "Project added to portfolio", "project": project}), 201


@app.route("/api/owner/projects/<int:project_id>", methods=["PUT"])
@owner_required
def update_project(project_id):
    data = request.get_json(silent=True) or {}
    conn = get_db()
    existing = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Project not found"}), 404

    existing_dict = dict(existing)
    status = (data.get("status") or existing_dict["status"]).strip()
    progress = int(data.get("progress", existing_dict["progress"]))
    progress = max(0, min(100, progress))
    if status == "Completed" and "progress" not in data:
        progress = 100

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    conn.execute(
        """
        UPDATE projects SET
            title = ?, category = ?, status = ?, location = ?,
            area_sqft = ?, budget = ?, completion_year = ?, progress = ?,
            description = ?, highlights = ?, image_url = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            (data.get("title") or existing_dict["title"]).strip(),
            (data.get("category") or existing_dict["category"]).strip(),
            status,
            (data.get("location") or existing_dict["location"]).strip(),
            (data.get("area_sqft") or existing_dict["area_sqft"]).strip(),
            (data.get("budget") or existing_dict["budget"]).strip(),
            str(data.get("completion_year") or existing_dict["completion_year"]).strip(),
            progress,
            (data.get("description") or existing_dict["description"]).strip(),
            (data.get("highlights") if data.get("highlights") is not None else existing_dict["highlights"]).strip(),
            (data.get("image_url") or existing_dict["image_url"]).strip(),
            now,
            project_id,
        ),
    )
    conn.commit()
    updated = dict(conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone())
    conn.close()
    return jsonify({"message": "Project updated", "project": updated})


@app.route("/api/owner/projects/<int:project_id>", methods=["DELETE"])
@owner_required
def delete_project(project_id):
    conn = get_db()
    cur = conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        return jsonify({"error": "Project not found"}), 404
    return jsonify({"message": "Project deleted"})


@app.route("/api/owner/projects/<int:project_id>/updates", methods=["POST"])
@owner_required
def add_work_update(project_id):
    data = request.get_json(silent=True) or {}
    milestone = (data.get("milestone") or "").strip()
    notes = (data.get("notes") or "").strip()
    if not milestone or not notes:
        return jsonify({"error": "Milestone title and work notes are required"}), 400

    conn = get_db()
    project = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    if not project:
        conn.close()
        return jsonify({"error": "Project not found"}), 404

    progress = max(0, min(100, int(data.get("progress", project["progress"]))))
    new_status = "Completed" if progress == 100 else (data.get("status") or project["status"])
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    cur = conn.cursor()
    cur.execute(
        "INSERT INTO work_updates (project_id, milestone, notes, progress_at_update, logged_at) VALUES (?, ?, ?, ?, ?)",
        (project_id, milestone, notes, progress, now),
    )
    cur.execute(
        "UPDATE projects SET progress = ?, status = ?, updated_at = ? WHERE id = ?",
        (progress, new_status, now, project_id),
    )
    conn.commit()
    update_row = dict(conn.execute("SELECT * FROM work_updates WHERE id = ?", (cur.lastrowid,)).fetchone())
    conn.close()
    return jsonify({"message": "Work progress log added", "update": update_row}), 201


@app.route("/api/owner/client-requests", methods=["GET"])
@owner_required
def list_client_requests():
    status = request.args.get("status", "All")
    conn = get_db()
    if status and status != "All":
        rows = conn.execute("SELECT * FROM client_requests WHERE status = ? ORDER BY id DESC", (status,)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM client_requests ORDER BY id DESC").fetchall()
    conn.close()
    return jsonify({"requests": [dict(r) for r in rows]})


@app.route("/api/owner/client-requests/<int:req_id>", methods=["PUT"])
@owner_required
def update_client_request(req_id):
    data = request.get_json(silent=True) or {}
    conn = get_db()
    existing = conn.execute("SELECT * FROM client_requests WHERE id = ?", (req_id,)).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Client request not found"}), 404

    existing_dict = dict(existing)
    new_status = (data.get("status") or existing_dict["status"]).strip()
    owner_notes = (data.get("owner_notes") if data.get("owner_notes") is not None else existing_dict["owner_notes"]).strip()
    quoted_amount = (data.get("quoted_amount") if data.get("quoted_amount") is not None else existing_dict["quoted_amount"]).strip()
    promote_to_portfolio = bool(data.get("promote_to_portfolio", False))
    now = datetime.now().strftime("%Y-%m-%d %H:%M")

    converted_id = existing_dict["converted_project_id"]

    if promote_to_portfolio and not converted_id:
        default_images = {
            "Residential": "/static/images/project-residential.svg",
            "Commercial": "/static/images/project-commercial.svg",
            "Industrial": "/static/images/project-industrial.svg",
            "Renovation": "/static/images/project-renovation.svg",
            "Infrastructure": "/static/images/project-infrastructure.svg",
        }
        img = default_images.get(existing_dict["category"], "/static/images/project-residential.svg")
        cur = conn.cursor()
        cur.execute(
            """
            INSERT INTO projects (
                title, category, status, location, area_sqft, budget,
                completion_year, progress, description, highlights, image_url,
                featured, created_at, updated_at
            ) VALUES (?, ?, 'Ongoing', ?, ?, ?, ?, 10, ?, ?, ?, 1, ?, ?)
            """,
            (
                existing_dict["project_title"],
                existing_dict["category"],
                existing_dict["location"],
                existing_dict["area_sqft"] or "Custom Spec",
                quoted_amount or existing_dict["estimated_budget"],
                str(datetime.now().year),
                existing_dict["requirements"],
                f"Client Project ({existing_dict['reference_code']})",
                img,
                now,
                now,
            ),
        )
        converted_id = cur.lastrowid
        cur.execute(
            "INSERT INTO work_updates (project_id, milestone, notes, progress_at_update, logged_at) VALUES (?, ?, ?, ?, ?)",
            (converted_id, "Project Accepted & Mobilization", f"Accepted from client {existing_dict['client_name']}. Site survey initiated.", 10, now),
        )
        if new_status == "New":
            new_status = "In Progress"

    conn.execute(
        """
        UPDATE client_requests
        SET status = ?, owner_notes = ?, quoted_amount = ?, converted_project_id = ?, updated_at = ?
        WHERE id = ?
        """,
        (new_status, owner_notes, quoted_amount, converted_id, now, req_id),
    )
    conn.commit()
    updated = dict(conn.execute("SELECT * FROM client_requests WHERE id = ?", (req_id,)).fetchone())
    conn.close()
    return jsonify({"message": "Client project request updated", "request": updated})


@app.route("/api/owner/messages", methods=["GET"])
@owner_required
def list_messages():
    conn = get_db()
    rows = conn.execute("SELECT * FROM contact_messages ORDER BY id DESC").fetchall()
    conn.close()
    return jsonify({"messages": [dict(r) for r in rows]})


@app.route("/api/owner/messages/<int:msg_id>", methods=["PUT"])
@owner_required
def update_message(msg_id):
    data = request.get_json(silent=True) or {}
    conn = get_db()
    existing = conn.execute("SELECT * FROM contact_messages WHERE id = ?", (msg_id,)).fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Message not found"}), 404

    status = (data.get("status") or existing["status"]).strip()
    note = (data.get("owner_reply_note") if data.get("owner_reply_note") is not None else existing["owner_reply_note"]).strip()
    conn.execute(
        "UPDATE contact_messages SET status = ?, owner_reply_note = ? WHERE id = ?",
        (status, note, msg_id),
    )
    conn.commit()
    updated = dict(conn.execute("SELECT * FROM contact_messages WHERE id = ?", (msg_id,)).fetchone())
    conn.close()
    return jsonify({"message": "Contact message updated", "contact": updated})


if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", "5050"))
    debug = os.environ.get("FLASK_DEBUG", "false").lower() == "true"
    app.run(host=host, port=port, debug=debug)
