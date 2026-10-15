from collections import Counter
from app.platform.maturity_catalog import master_engineering_matrix, professional_maturity_matrix


def test_master_engineering_catalog_is_complete_and_has_exact_statuses():
    rows = master_engineering_matrix()
    assert len(rows) == 145
    assert [r['requirement_id'] for r in rows] == list(range(1,146))
    assert set(r['status'] for r in rows) <= {'IMPLEMENTED','FOUNDATION_ONLY','NOT_IMPLEMENTED'}
    assert all(r['title'] for r in rows)


def test_professional_maturity_catalog_is_complete_and_has_exact_statuses():
    rows = professional_maturity_matrix()
    assert len(rows) == 256
    assert [r['requirement_id'] for r in rows] == list(range(1,257))
    assert set(r['status'] for r in rows) <= {'IMPLEMENTED','FOUNDATION_ONLY','NOT_IMPLEMENTED'}
    assert all(r['title'] for r in rows)
    by_id = {r['requirement_id']: r for r in rows}
    assert by_id[206]['status'] == 'FOUNDATION_ONLY'  # grid studies, no solver
    assert by_id[211]['status'] == 'IMPLEMENTED'      # tested correlated-normal P50/P75/P90
    assert by_id[231]['status'] == 'IMPLEMENTED'      # independent verification
    assert by_id[191]['status'] == 'NOT_IMPLEMENTED'  # Docker execution is environmental, not product feature
