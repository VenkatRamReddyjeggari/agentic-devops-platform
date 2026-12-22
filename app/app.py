"""orders-api: a small service that gives the platform something real to deploy."""

from __future__ import annotations

import logging
import os
import re
import time
import uuid
from datetime import UTC, datetime
from functools import lru_cache

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from flask import Flask, Response, g, jsonify, request
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    REGISTRY,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
    multiprocess,
)

from logjson import JsonFormatter

app = Flask(__name__)
log = logging.getLogger("orders_api")


def _configure_logging() -> None:
    """JSON lines on stdout unless LOG_FORMAT=text (handy when reading logs by eye)."""
    handler = logging.StreamHandler()
    if os.getenv("LOG_FORMAT", "json") == "json":
        handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    level = os.getenv("LOG_LEVEL", "INFO").upper()
    # A typo in LOG_LEVEL should not crash-loop the pod.
    root.setLevel(level if level in logging.getLevelNamesMapping() else logging.INFO)


_configure_logging()

# Request metrics. `route` is the URL rule (/orders/<order_id>), never the raw path, so
# the number of series stays small whatever ids clients send.
REQUESTS = Counter(
    "http_requests_total", "HTTP requests handled", ["method", "route", "status"]
)
LATENCY = Histogram(
    "http_request_duration_seconds",
    "Time to handle an HTTP request",
    ["method", "route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)
ORDERS_CREATED = Counter("orders_created_total", "Orders written to DynamoDB")

_STARTED = time.time()
VERSION = os.getenv("APP_VERSION", "dev")
MAX_ITEM_LEN = 200

# Fail fast instead of hanging a request thread on a slow or unreachable AWS API.
_BOTO_CONFIG = Config(
    connect_timeout=2, read_timeout=5, retries={"mode": "standard", "max_attempts": 3}
)


class OrderStore:
    """Orders in a DynamoDB table keyed by a string `id` (UUID).

    Credentials come from the default chain: IRSA in EKS, your profile locally.
    Set AWS_ENDPOINT_URL to point at DynamoDB Local.
    """

    def __init__(self, table: str, client=None) -> None:
        self.table = table
        # boto3 clients are thread-safe; resources are not, so use the client.
        # boto3 reads only AWS_DEFAULT_REGION, but the chart (ordersTable.region) and
        # most runtimes set AWS_REGION, so honour it explicitly. None falls back to
        # boto3's normal lookup (AWS_DEFAULT_REGION, profile config).
        self.client = client or boto3.client(
            "dynamodb", config=_BOTO_CONFIG, region_name=os.getenv("AWS_REGION") or None
        )

    @staticmethod
    def _to_order(item: dict) -> dict:
        return {
            "id": item["id"]["S"],
            "item": item["item"]["S"],
            "quantity": int(item["quantity"]["N"]),
            "status": item["status"]["S"],
            "created_at": item["created_at"]["S"],
        }

    def create(self, item: str, quantity: int) -> dict:
        order = {
            "id": str(uuid.uuid4()),
            "item": item,
            "quantity": quantity,
            "status": "created",
            "created_at": datetime.now(UTC).isoformat(),
        }
        self.client.put_item(
            TableName=self.table,
            Item={
                "id": {"S": order["id"]},
                "item": {"S": order["item"]},
                "quantity": {"N": str(order["quantity"])},
                "status": {"S": order["status"]},
                "created_at": {"S": order["created_at"]},
            },
            # Never overwrite an existing order, however unlikely a UUID clash is.
            ConditionExpression="attribute_not_exists(id)",
        )
        return order

    def get(self, order_id: str) -> dict | None:
        resp = self.client.get_item(
            TableName=self.table, Key={"id": {"S": order_id}}, ConsistentRead=True
        )
        item = resp.get("Item")
        return self._to_order(item) if item else None

    def list(self) -> list[dict]:
        # Full scan, oldest first: fine at demo scale. Add pagination params and a
        # GSI on created_at before this table holds more than a few thousand orders.
        orders: list[dict] = []
        for page in self.client.get_paginator("scan").paginate(TableName=self.table):
            orders.extend(self._to_order(i) for i in page["Items"])
        return sorted(orders, key=lambda o: o["created_at"])


@lru_cache(maxsize=1)
def store() -> OrderStore:
    table = os.getenv("ORDERS_TABLE")
    if not table:
        raise RuntimeError("ORDERS_TABLE is not set")
    return OrderStore(table)


# Clients choose the method and the request id, so both are bounded: any method becomes
# one of a fixed set of label values, and an id that is too long or odd is replaced.
KNOWN_METHODS = frozenset({"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"})
REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")


def _method_label(method: str) -> str:
    return method if method in KNOWN_METHODS else "other"


@app.before_request
def start_timer() -> None:
    g.start = time.perf_counter()
    # Reuse the caller's id so one request can be followed across services.
    given = request.headers.get("X-Request-ID", "")
    g.request_id = given if REQUEST_ID_RE.fullmatch(given) else uuid.uuid4().hex


@app.after_request
def record_request(response: Response) -> Response:
    route = request.url_rule.rule if request.url_rule else "unmatched"
    if route == "/metrics":
        return response
    elapsed = time.perf_counter() - g.get("start", time.perf_counter())
    method = _method_label(request.method)
    REQUESTS.labels(method, route, str(response.status_code)).inc()
    LATENCY.labels(method, route).observe(elapsed)
    response.headers["X-Request-ID"] = g.get("request_id", "")
    if route not in ("/healthz", "/readyz"):  # probes would drown the useful lines
        log.info(
            "request",
            extra={
                "fields": {
                    "request_id": g.get("request_id"),
                    "method": request.method,
                    "path": request.path,
                    "route": route,
                    "status": response.status_code,
                    "duration_ms": round(elapsed * 1000, 1),
                }
            },
        )
    return response


@app.errorhandler(BotoCoreError)
@app.errorhandler(ClientError)
def storage_error(err: Exception):
    log.exception(
        "DynamoDB call failed: %s",
        err,
        extra={"fields": {"request_id": g.get("request_id")}},
    )
    return jsonify(error="storage unavailable"), 503


@app.get("/healthz")
def healthz():
    """Liveness: the process is up."""
    return jsonify(status="ok")


@app.get("/readyz")
def readyz():
    """Readiness: the service is configured to take traffic.

    Deliberately does not call DynamoDB, so a brief AWS blip does not pull every
    pod out of the Service at once; request errors surface as 503s instead.
    """
    if not os.getenv("ORDERS_TABLE"):
        return jsonify(status="not ready", reason="ORDERS_TABLE is not set"), 503
    return jsonify(
        status="ready", version=VERSION, uptime_s=round(time.time() - _STARTED, 1)
    )


@app.get("/metrics")
def metrics():
    """Prometheus scrape endpoint. Under gunicorn it adds up every worker's values."""
    if os.getenv("PROMETHEUS_MULTIPROC_DIR"):
        registry = CollectorRegistry()
        multiprocess.MultiProcessCollector(registry)
    else:
        registry = REGISTRY
    return Response(
        generate_latest(registry), headers={"Content-Type": CONTENT_TYPE_LATEST}
    )


@app.get("/orders")
def list_orders():
    return jsonify(store().list())


@app.post("/orders")
def create_order():
    body = request.get_json(silent=True) or {}
    item = body.get("item")
    qty = body.get("quantity", 1)
    if not isinstance(item, str) or not item.strip():
        return jsonify(error="'item' is required"), 400
    if len(item.strip()) > MAX_ITEM_LEN:
        return jsonify(error=f"'item' must be at most {MAX_ITEM_LEN} characters"), 400
    # bool is a subclass of int; reject `true` as a quantity.
    if not isinstance(qty, int) or isinstance(qty, bool) or qty < 1:
        return jsonify(error="'quantity' must be a positive integer"), 400
    order = store().create(item.strip(), qty)
    ORDERS_CREATED.inc()
    return jsonify(order), 201


@app.get("/orders/<order_id>")
def get_order(order_id: str):
    try:
        uuid.UUID(order_id)
    except ValueError:
        return jsonify(error="not found"), 404
    order = store().get(order_id)
    if order is None:
        return jsonify(error="not found"), 404
    return jsonify(order)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "8080")))
