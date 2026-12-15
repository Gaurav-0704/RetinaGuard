# backend/app.py — Flask Application Factory
#
# I use the factory pattern so tests can spin up isolated app instances
# with different configs (in-memory DB, no GPU, etc.) without touching
# the real database or uploads folder.

import os
from flask import Flask, send_from_directory, abort
from flask_login import login_required, current_user
from flask_wtf.csrf import CSRFProtect
from backend.config import config_map
from backend.database import db, login_manager
from backend.models.user import User
from backend.models.scan import Scan
from backend.access import can_view_scan

csrf = CSRFProtect()


def create_app(env="default"):
    app = Flask(
        __name__,
        template_folder=os.path.join(os.path.dirname(__file__), "..", "frontend", "templates"),
        static_folder=os.path.join(os.path.dirname(__file__), "..", "frontend", "static"),
    )
    app.config.from_object(config_map[env])

    db.init_app(app)
    login_manager.init_app(app)
    # CSRF on every POST/PUT/PATCH/DELETE. Forms send a hidden csrf_token;
    # fetch() calls send the X-CSRFToken header (see static/js/main.js).
    csrf.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    from backend.routes.auth import auth_bp
    from backend.routes.patients import patients_bp
    from backend.routes.scans import scans_bp
    from backend.routes.dashboard import dashboard_bp
    from backend.routes.doctor import doctor_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(patients_bp)
    app.register_blueprint(scans_bp)
    app.register_blueprint(dashboard_bp)
    app.register_blueprint(doctor_bp)

    @app.route("/uploads/<path:filename>")
    @login_required
    def uploaded_file(filename):
        # Retinal images are health data: serve one only to someone allowed
        # to see the scan it belongs to. 404 hides whether the file exists.
        scan = Scan.query.filter_by(filename=filename).first()
        if scan is None or not can_view_scan(current_user, scan):
            abort(404)
        response = send_from_directory(app.config["UPLOAD_FOLDER"], scan.filename)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        return response

    return app
