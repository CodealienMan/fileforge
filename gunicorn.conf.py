bind = "0.0.0.0:8088"
workers = 2
threads = 4
timeout = 300
graceful_timeout = 30
max_requests = 200
max_requests_jitter = 20
worker_tmp_dir = "/dev/shm"


def post_fork(server, worker):
    """
    每个 worker 进程 fork 后执行。
    启动后台清理守护线程，确保即使没有请求也能定时清理文件。
    多个 worker 各自有线程，但通过 fcntl 锁协调，只有一个会真正执行清理。
    """
    from utils.cleanup import start_cleanup_scheduler
    start_cleanup_scheduler()
