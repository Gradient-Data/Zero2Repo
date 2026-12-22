# feature: F11
from F01_helpers import f01_run
from F11_helpers import f11_client


def test_f11_t01(f11_client):
    f01_run(f11_client, "typed_current")


def test_f11_t02(f11_client):
    f01_run(f11_client, "ordering")


def test_f11_t03(f11_client):
    f01_run(f11_client, "duplicates")


def test_f11_t04(f11_client):
    f01_run(f11_client, "replacement_and_reuse")


def test_f11_t05(f11_client):
    f01_run(f11_client, "accumulated_dependency")


def test_f11_t06(f11_client):
    f01_run(f11_client, "missing_producer")
