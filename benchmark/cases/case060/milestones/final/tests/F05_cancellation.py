# feature: F05
from F01_helpers import f01_run
from F05_helpers import f05_client

def test_f05_t01(f05_client):
    f01_run(f05_client, "local_checks")

def test_f05_t02(f05_client):
    f01_run(f05_client, "local_isolation")

def test_f05_t03(f05_client):
    f01_run(f05_client, "pending_changes")

def test_f05_t04(f05_client):
    f01_run(f05_client, "application_failure")

def test_f05_t05(f05_client):
    f01_run(f05_client, "retry")
