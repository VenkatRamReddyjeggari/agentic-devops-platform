import json
import logging

import boto3
import pytest
from botocore.exceptions import ClientError
from moto import mock_aws

import app as app_module
from app import app
from logjson import JsonFormatter

TABLE = "orders-test"


@pytest.fixture()
def table(monkeypatch):
    """A fresh mocked DynamoDB table per test; no real AWS calls are made."""
    for var in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN"):
        monkeypatch.setenv(var, "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("ORDERS_TABLE", TABLE)
    with mock_aws():
        boto3.client("dynamodb").create_table(
            TableName=TABLE,
            AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
            BillingMode="PAY_PER_REQUEST",
        )
        app_module.store.cache_clear()
        yield
        app_module.store.cache_clear()


@pytest.fixture()
def client(table):
    app.config["TESTING"] = True
    with app.test_client() as c:
        yield c


def test_health(client):
    assert client.get("/healthz").json == {"status": "ok"}


def test_ready(client):
    body = client.get("/readyz").json
    assert body["status"] == "ready"
    assert "version" in body


def test_not_ready_without_table(client, monkeypatch):
    monkeypatch.delenv("ORDERS_TABLE")
    assert client.get("/readyz").status_code == 503


def test_create_and_get_order(client):
    resp = client.post("/orders", json={"item": "widget", "quantity": 3})
    assert resp.status_code == 201
    order = resp.json
    assert order["item"] == "widget" and order["quantity"] == 3
    assert order["status"] == "created" and order["created_at"]
    assert client.get(f"/orders/{order['id']}").json == order


def test_order_is_persisted_in_dynamodb(client):
    order = client.post("/orders", json={"item": "  gadget "}).json
    item = boto3.client("dynamodb").get_item(
        TableName=TABLE, Key={"id": {"S": order["id"]}}
    )
    assert item["Item"]["item"] == {"S": "gadget"}
    assert item["Item"]["quantity"] == {"N": "1"}


def test_orders_survive_a_new_store(client):
    """The point of the change: data outlives the process that wrote it."""
    order = client.post("/orders", json={"item": "widget"}).json
    app_module.store.cache_clear()  # as if the pod restarted
    assert client.get(f"/orders/{order['id']}").json == order


def test_list_orders_oldest_first(client):
    ids = [
        client.post("/orders", json={"item": f"item-{i}"}).json["id"] for i in range(3)
    ]
    assert [o["id"] for o in client.get("/orders").json] == ids


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"item": ""},
        {"item": "   "},
        {"item": "x" * 201},
        {"item": "x", "quantity": 0},
        {"item": "x", "quantity": "2"},
        {"item": "x", "quantity": True},
    ],
)
def test_create_order_validation(client, payload):
    assert client.post("/orders", json=payload).status_code == 400


@pytest.mark.parametrize(
    "order_id", ["00000000-0000-4000-8000-000000000000", "not-a-uuid", "1"]
)
def test_missing_order(client, order_id):
    assert client.get(f"/orders/{order_id}").status_code == 404


def test_region_comes_from_aws_region(table, monkeypatch):
    """boto3 ignores AWS_REGION on its own; the app must honour it (found by the live tests)."""
    monkeypatch.delenv("AWS_DEFAULT_REGION")
    monkeypatch.setenv("AWS_REGION", "eu-west-1")
    assert app_module.OrderStore("t").client.meta.region_name == "eu-west-1"


def test_region_falls_back_to_aws_default_region(table, monkeypatch):
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    assert app_module.OrderStore("t").client.meta.region_name == "ap-south-1"


def test_storage_error_returns_503(client, monkeypatch):
    def boom(*_args, **_kwargs):
        raise ClientError({"Error": {"Code": "ThrottlingException"}}, "Scan")

    monkeypatch.setattr(app_module.store(), "list", boom)
    resp = client.get("/orders")
    assert resp.status_code == 503
    assert resp.json == {"error": "storage unavailable"}


def test_concurrent_creates_get_unique_ids(client):
    from concurrent.futures import ThreadPoolExecutor

    def create(i: int) -> str:
        with app.test_client() as c:
            return c.post("/orders", json={"item": f"item-{i}"}).json["id"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(create, range(50)))
    assert len(set(ids)) == 50
    listed = {o["id"] for o in client.get("/orders").json}
    assert set(ids) <= listed


def _sample(name: str, **labels: str) -> float:
    return app_module.REGISTRY.get_sample_value(name, labels) or 0.0


def test_metrics_count_requests_by_route_not_path(client):
    before = _sample(
        "http_requests_total", method="GET", route="/orders/<order_id>", status="404"
    )
    client.get("/orders/not-a-uuid")
    client.get("/orders/also-not-a-uuid")
    after = _sample(
        "http_requests_total", method="GET", route="/orders/<order_id>", status="404"
    )
    assert after - before == 2

    body = client.get("/metrics").get_data(as_text=True)
    assert 'route="/orders/<order_id>"' in body
    assert "not-a-uuid" not in body  # raw ids never become label values
    assert "http_request_duration_seconds_bucket" in body


def test_metrics_endpoint_is_not_counted(client):
    before = _sample(
        "http_requests_total", method="GET", route="/metrics", status="200"
    )
    client.get("/metrics")
    assert (
        _sample("http_requests_total", method="GET", route="/metrics", status="200")
        == before
    )


def test_metrics_count_created_orders_and_errors(client, monkeypatch):
    before = _sample("orders_created_total")
    client.post("/orders", json={"item": "widget"})
    assert _sample("orders_created_total") - before == 1

    def boom(*_a, **_k):
        raise ClientError(
            {"Error": {"Code": "InternalServerError", "Message": "x"}}, "Scan"
        )

    monkeypatch.setattr(app_module.store(), "list", boom)
    errors = _sample("http_requests_total", method="GET", route="/orders", status="503")
    client.get("/orders")
    assert (
        _sample("http_requests_total", method="GET", route="/orders", status="503")
        - errors
        == 1
    )


def test_request_is_logged_as_json_with_request_id(client, caplog):
    caplog.set_level("INFO", logger="orders_api")
    resp = client.get("/orders/not-a-uuid", headers={"X-Request-ID": "abc123"})
    assert resp.headers["X-Request-ID"] == "abc123"
    record = next(r for r in caplog.records if r.getMessage() == "request")
    line = json.loads(JsonFormatter().format(record))
    assert line["request_id"] == "abc123"
    assert (
        line["route"] == "/orders/<order_id>" and line["path"] == "/orders/not-a-uuid"
    )
    assert line["status"] == 404 and line["level"] == "info"
    assert isinstance(line["duration_ms"], float)


def test_probes_are_not_logged(client, caplog):
    caplog.set_level("INFO", logger="orders_api")
    client.get("/healthz")
    client.get("/readyz")
    assert not [r for r in caplog.records if r.getMessage() == "request"]


def test_request_id_is_generated_when_missing(client):
    assert len(client.get("/healthz").headers["X-Request-ID"]) == 32


def test_unknown_methods_and_paths_share_one_label(client):
    before = _sample(
        "http_requests_total", method="other", route="unmatched", status="404"
    )
    client.open("/nope", method="FOO")
    client.open("/nope", method="BAR")
    after = _sample(
        "http_requests_total", method="other", route="unmatched", status="404"
    )
    assert after - before == 2
    assert 'method="FOO"' not in client.get("/metrics").get_data(as_text=True)


def test_bad_request_id_is_replaced(client):
    for bad in ("x" * 129, "has space", 'a"b'):
        rid = client.get("/healthz", headers={"X-Request-ID": bad}).headers[
            "X-Request-ID"
        ]
        assert rid != bad and len(rid) == 32


def test_invalid_log_level_falls_back_to_info(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    app_module._configure_logging()
    assert logging.getLogger().level == logging.INFO
