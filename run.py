import argparse

from app import create_app


def main():
    parser = argparse.ArgumentParser(description="校园活动管理系统")
    parser.add_argument("--mode", choices=("demo", "test"), default="demo")
    app = create_app(parser.parse_args().mode)
    app.run(host=app.config["HOST"], port=app.config["PORT"],
            debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    main()
