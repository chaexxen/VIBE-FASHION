import os
import secrets
import tempfile

from dotenv import load_dotenv
from flask import Flask
from flask_session import Session
from cachelib.file import FileSystemCache


def create_app():
    """환경 설정을 읽고 쇼핑몰 앱을 만드는 앱 팩토리입니다."""
    load_dotenv()

    app = Flask(__name__)
    app.config["TESTING"] = os.getenv("FLASK_TESTING") == "1"
    app.config["SECRET_KEY"] = (
        os.getenv("SECRET_KEY")
        or os.getenv("FLASK_SECRET_KEY")
        or secrets.token_hex(32)
    )
    site_url = os.getenv("SITE_URL", "http://localhost:5000")
    session_file_dir = os.getenv(
        "SESSION_FILE_DIR",
        os.path.join(tempfile.gettempdir(), "vibe-fashion-sessions"),
    )
    os.makedirs(session_file_dir, mode=0o700, exist_ok=True)
    if os.name != "nt":
        os.chmod(session_file_dir, 0o700)
    app.config.update(
        SESSION_TYPE="cachelib",
        SESSION_CACHELIB=FileSystemCache(
            session_file_dir, threshold=500, mode=0o600
        ),
        SESSION_PERMANENT=False,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=site_url.lower().startswith("https://"),
    )
    Session(app)

    from routes.main import main_bp
    from routes.auth import auth_bp

    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp)
    return app


if __name__ == "__main__":
    app = create_app()
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
