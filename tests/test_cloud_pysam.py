from app.services.cloud_pysam import pysam_runtime_status


def test_pysam_probe_reports_truth_without_windows():
    result = pysam_runtime_status()
    assert result["engine"] == "NREL PySAM"
    assert isinstance(result["available"], bool)
    if not result["available"]:
        assert result["reason"] in {"PYSAM_RUNTIME_UNAVAILABLE", "PYSAM_MODEL_UNAVAILABLE"}
