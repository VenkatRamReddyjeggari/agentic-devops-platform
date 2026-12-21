"""Gunicorn settings. Gunicorn reads ./gunicorn.conf.py on its own, so the Dockerfile CMD
needs no extra flag.

Metrics: each worker is a separate process, so prometheus_client writes its values to
files in PROMETHEUS_MULTIPROC_DIR and /metrics adds them up across workers. The variable
must be set before any worker imports prometheus_client, which is why it is set here.
"""

import os
import shutil

_METRICS_DIR = os.environ.setdefault(
    "PROMETHEUS_MULTIPROC_DIR", "/tmp/prometheus-metrics"
)


def on_starting(server):
    # Start from an empty directory: files left by an earlier run would be counted again.
    shutil.rmtree(_METRICS_DIR, ignore_errors=True)
    os.makedirs(_METRICS_DIR, exist_ok=True)


def child_exit(server, worker):
    from prometheus_client import multiprocess

    multiprocess.mark_process_dead(worker.pid)


# Gunicorn's own messages (start, worker boot, errors) in the same JSON shape as the app's.
logconfig_dict = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "logjson.JsonFormatter"}},
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "stream": "ext://sys.stdout",
        }
    },
    "loggers": {
        "gunicorn.error": {
            "handlers": ["console"],
            "level": "INFO",
            "propagate": False,
        },
    },
}
