bind = "0.0.0.0:8000"
workers = 2
worker_class = "gevent"
worker_connections = 1000
max_requests = 1000
max_requests_jitter = 100
keepalive = 30
timeout = 60
graceful_timeout = 30
preload_app = True
capture_output = True
enable_stdio_inheritance = True
reload = False
daemon = False
pidfile = "/tmp/gunicorn.pid"
user = "www-data"
group = "www-data"
tmp_upload_dir = None
secure_scheme_headers = {"X-FORWARDED-PROTOCOL": "ssl", "X-FORWARDED-PROTO": "https", "X-FORWARDED-SSL": "on"}
forwarded_allow_ips = "*"

def post_fork(server, worker):
    server.log.info("Worker spawned (pid: %s)", worker.pid)

def pre_fork(server, worker):
    pass

def when_ready(server):
    server.log.info("Server is ready. Spawning workers")

def worker_int(worker):
    worker.log.info("worker received INT or QUIT signal")

def pre_exec(server):
    server.log.info("Forked child, re-executing.")