from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from app.services.whop_postgres import tls_diagnostic
from app.services.whop_postgres import billing_storage_diagnostic
import psycopg


def test_tls_reports_client_socket_with_pooler(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://example/db?sslmode=require")
    conn = MagicMock()
    conn.__enter__.return_value = conn
    conn.pgconn = SimpleNamespace(ssl_in_use=True)
    cur = conn.cursor.return_value.__enter__.return_value
    cur.fetchone.return_value = (1,)
    with patch("app.services.whop_postgres._connect", return_value=conn):
        result = tls_diagnostic()
    assert result["connected"] and result["tls"] and result["ok"]
    cur.execute.assert_called_once_with("SELECT 1")


def test_plain_socket_not_reported_as_tls(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://example/db?sslmode=require")
    conn = MagicMock(); conn.__enter__.return_value = conn
    conn.pgconn = SimpleNamespace(ssl_in_use=False)
    conn.cursor.return_value.__enter__.return_value.fetchone.return_value = (1,)
    with patch("app.services.whop_postgres._connect", return_value=conn):
        assert not tls_diagnostic()["ok"]


def test_storage_probe_always_rolls_back():
    conn = MagicMock(); conn.__enter__.return_value = conn
    cur = conn.cursor.return_value.__enter__.return_value
    with patch("app.services.whop_postgres._connect", return_value=conn):
        assert billing_storage_diagnostic()["rolled_back"]
    conn.rollback.assert_called_once()


def test_storage_probe_rolls_back_on_error():
    conn = MagicMock(); conn.__enter__.return_value = conn
    conn.cursor.return_value.__enter__.return_value.execute.side_effect = psycopg.OperationalError
    with patch("app.services.whop_postgres._connect", return_value=conn):
        assert not billing_storage_diagnostic()["identity_write_ok"]
    conn.rollback.assert_called_once()
