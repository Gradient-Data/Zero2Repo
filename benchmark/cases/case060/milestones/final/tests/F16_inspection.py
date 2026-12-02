# feature: F16
"""Acceptance checks for observable inspection reports."""
from F01_helpers import f01_run
from F16_helpers import f16_client

def test_f16_t01(f16_client):
    f01_run(f16_client, "evaluation_and_reuse")

def test_f16_t02(f16_client):
    f01_run(f16_client, "waiting_event")

def test_f16_t03(f16_client):
    f01_run(f16_client, "cancellation_events")

def test_f16_t04(f16_client):
    f01_run(f16_client, "retirement_events")

def test_f16_t05(f16_client):
    f01_run(f16_client, "cycle_events")

def test_f16_t06(f16_client):
    f01_run(f16_client, "inspect_values")

def test_f16_t07(f16_client):
    f01_run(f16_client, "debug_is_untracked")

def test_f16_t08(f16_client):
    f01_run(f16_client, "call_chain")

def test_f16_t09(f16_client):
    f01_run(f16_client, "counts")
    f01_run(f16_client, "byte_totals")

def test_f16_t10(f16_client):
    f01_run(f16_client, "estimates")
