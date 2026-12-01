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
        "MODE": mode, "TESTING": mode == "test",
        "DATABASE": str(INSTANCE / f"{mode}.db"),
        "PORT": PORTS[mode], "HOST": "127.0.0.1",
        "SECRET_KEY": os.getenv(f"CAMPUS_{mode.upper()}_KEY") or secrets.token_hex(32),
        "SESSION_COOKIE_NAME": f"campus_{mode}",
        "SESSION_COOKIE_HTTPONLY": True, "SESSION_COOKIE_SAMESITE": "Lax",
        "MAX_CONTENT_LENGTH": 128 * 1024,
    }
    settings.update(overrides or {})
    db = Path(settings["DATABASE"]).resolve()
    if (settings["MODE"] != mode or settings["TESTING"] != (mode == "test")
            or settings["HOST"] != "127.0.0.1" or settings["PORT"] != PORTS[mode]
            or db.name != f"{mode}.db" or (mode == "demo" and settings.get("CLOCK"))):
        raise ValueError("运行环境、监听地址或数据库路径不匹配")
    settings["DATABASE"] = str(db)
    return settings
