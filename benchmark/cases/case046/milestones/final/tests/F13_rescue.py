# feature: F13
from F13_helpers import check_rescue_snapshot


def test_rescue_detached_snapshot_and_integrity_validation():
    check_rescue_snapshot()


def test_rescue_invalid_historical_mark_order():
    check_rescue_snapshot('historical')
