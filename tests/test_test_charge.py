"""Analyse des tests de charge (scripts/test_charge.py)."""
import pytest

import test_charge


@pytest.mark.parametrize("ligne, attendu", [
    ("running (1m02.0s), 020/020 VUs, 35 complete", 62.0),
    ("running (1h00m05.5s), 001/200 VUs", 3605.5),
    ("running (09.1s), 01/01 VUs", 9.1),
    ("default ✓ [ 100% ]", None),
])
def test_secondes_k6(ligne, attendu):
    assert test_charge.secondes_k6(ligne) == attendu
