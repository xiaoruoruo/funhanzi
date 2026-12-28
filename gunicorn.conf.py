import os

# Gunicorn config variables
loglevel = os.environ.get("LOG_LEVEL", "info")
workers = os.environ.get("WORKERS", "2")
bind = os.environ.get("BIND", "0.0.0.0:8000")
accesslog = os.environ.get("ACCESS_LOG", "-")
errorlog = os.environ.get("ERROR_LOG", "-")
capture_output = True

# Keep the deployment on its HTTP listener without a separate control socket.
control_socket_disable = True

# Disable timeout for long running LLM calls.
timeout = 0
