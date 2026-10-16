from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_e_g6_altdss_stays_out_of_main_runtime_requirements():
    main = (ROOT / "requirements.txt").read_text(encoding="utf-8").lower()
    validation = (
        ROOT / "requirements-dss-validation.txt"
    ).read_text(encoding="utf-8").lower()

    assert "altdss" not in main
    assert "dss-python" not in main
    assert "dss_python_backend" not in main
    assert "dss-python-backend" not in main

    assert "altdss==0.2.4" in validation
    assert "dss-python==0.15.7" in validation
    assert "dss-python-backend==0.14.5" in validation


def test_e_g6_validation_script_does_not_import_vida_runtime():
    script = (
        ROOT / "scripts" / "validation" /
        "validate_altdss_distribution_eg6.py"
    ).read_text(encoding="utf-8")

    assert "from app." not in script
    assert "import app." not in script
    assert '"vida_runtime_imported": False' in script
