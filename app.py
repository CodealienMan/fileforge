import os

from flask import Flask

from config import MAX_CONTENT_LENGTH
from routes.convert import bp as convert_bp
from utils.cleanup import run_cleanup, start_cleanup_scheduler

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH

app.register_blueprint(convert_bp)

# 启动时强制执行一次清理，然后启动后台定时调度器
# gunicorn 模式下由 post_fork 钩子负责启动调度器；直接运行时在这里启动
run_cleanup(force=True)
start_cleanup_scheduler()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8088"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)
