"""Safety checks for isolated VIDA PostgreSQL schema test runner."""
import unittest
from unittest.mock import patch
from scripts.render_test_migration import validate_target, schema_files

class MigrationSafetyTests(unittest.TestCase):
    def test_rejects_missing_url(self):
        with self.assertRaises(ValueError):
            validate_target("")
    def test_rejects_production_database(self):
        with patch("scripts.render_test_migration.psycopg.connect") as connect:
            with self.assertRaises(ValueError):
                validate_target("postgresql://u:p@host/vida_prod")
            connect.assert_not_called()
    def test_accepts_only_test_database_name(self):
        with patch("scripts.render_test_migration.psycopg.connect") as connect:
            validate_target("postgresql://u:p@host/vida_postgres_test")
            connect.assert_not_called()
    def test_schema_files_are_present(self):
        self.assertTrue(any(p.name == "001_vida_core_generated.sql" for p in schema_files()))

if __name__ == "__main__":
    unittest.main()
