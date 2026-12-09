"""演示和测试各自使用独立端口、密钥、Cookie 与数据文件。"""
import os
import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent
INSTANCE = ROOT / "instance"
PORTS = {"demo": 5000, "test": 5001}


def configuration(mode, overrides=None):
    if mode not in PORTS:
        raise ValueError("未知运行环境")
    settings = {
        "RELEASE": "3.0", "DEMO_INBOX": mode == "demo",
        "MODE": mode, "TESTING": mode == "test",
        "DATABASE": str(INSTANCE / f"{mode}.db"),
        "PORT": PORTS[mode], "HOST": "127.0.0.1",
        "SECRET_KEY": os.getenv(f"CAMPUS_{mode.upper()}_KEY") or secrets.token_hex(32),
        "SESSION_COOKIE_NAME": f"campus_{mode}",
        "SESSION_COOKIE_HTTPONLY": True, "SESSION_COOKIE_SAMESITE": "Lax",
        "MAX_CONTENT_LENGTH": 6 * 1024 * 1024,
        "BODY_LIMIT": 128 * 1024,
    }
    settings.update(overrides or {})
    db = Path(settings["DATABASE"]).resolve()
    if (settings["MODE"] != mode or settings["TESTING"] != (mode == "test")
            or settings["HOST"] != "127.0.0.1" or settings["PORT"] != PORTS[mode]
            or db.name != f"{mode}.db" or (mode == "demo" and settings.get("CLOCK"))):
        raise ValueError("运行环境、监听地址或数据库路径不匹配")
    settings["DATABASE"] = str(db)
    media = (db.parent / "media" / mode).resolve()
    if (Path(settings.get("MEDIA_ROOT", media)).resolve() != media
            or not media.is_relative_to(db.parent) or media.name != mode):
        raise ValueError("媒体目录与环境不匹配")
    settings["MEDIA_ROOT"] = media
    return settings
