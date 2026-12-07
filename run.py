import argparse
import sqlite3
import time
from threading import Thread

from app import create_app


def reminders(app):
    from app.inbox.reminders import scan
    while True:
        try:
            with app.app_context():
                interval = scan()
        except sqlite3.OperationalError:
            app.logger.exception("提醒扫描失败，稍后重试")
            interval = 5
        time.sleep(interval)


def main():
    parser = argparse.ArgumentParser(description="校园活动管理系统")
    parser.add_argument("--mode", choices=("demo", "test"), default="demo")
    app = create_app(parser.parse_args().mode)
    if app.config["MODE"] == "demo":
        Thread(target=reminders, args=(app,), daemon=True, name="activity-reminders").start()
    app.run(host=app.config["HOST"], port=app.config["PORT"],
            debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()
