# feature: F15
from F15_helpers import (f15_client, f15_roundtrip, f15_operation, f15_check_failure,
                         F15_QUERIES)
from _helpers import parse_json

CUSTOM = {"number": -17, "text": "payload λ \"\\\n",
          "received": [["application-v1", -17, "payload λ \"\\\n"]]}


def test_f15_t01(f15_client):
    for number, text in ((7, "input payload"), (-12, "другой текст")):
        report = f15_roundtrip(f15_client, 'entities', number, text)
        assert report["name"] == "persistent name"
        assert report["name_equal"] is True and report["name_distinct"] is True
        assert (report["row_text"], report["row_number"]) == (text, 2 * number)
        assert report["direct"] == F15_QUERIES["direct"](number)
        assert report["executions"] == {"saved_name": 0, "saved_row": 0, "direct": 0}


def _restored_query(client, graph):
    query = F15_QUERIES[graph]
    for number in (7, 31):
        report = f15_roundtrip(client, graph, number, "input payload")
        assert report["restored"] == query(number), report
        assert report["restored_executions"] == 0, report
        assert report["updated"] == [[n, query(n)] for n in (-4, 13)], report


def test_f15_t02(f15_client):
    _restored_query(f15_client, 'direct')


def test_f15_t03(f15_client):
    _restored_query(f15_client, 'partial')


def test_f15_t04(f15_client):
    report = f15_operation(f15_client, 'entities_error')
    assert report == {"good_direct": 23, "good_saved": True,
                      "computed": [13, 13], "refused": [True, True]}, report


def test_f15_t05(f15_client):
    report = f15_operation(f15_client, 'owner_error')
    assert report == {"good": 71, "restored": 71, "bad": 71, "refused": True}, report


def test_f15_t06(f15_client):
    project, executable = f15_client
    saved = project.run(executable, args=('custom_save',)).require_success()
    parse_json(saved.stdout)
    assert f15_operation(f15_client, 'custom_restore', saved.stdout) == CUSTOM


def test_f15_t07(f15_client):
    report = f15_operation(f15_client, 'load_errors')
    assert report["good"] == CUSTOM, report
    f15_check_failure(report["reader"], io=True, cause="reader-origin-cause")
    f15_check_failure(report["conversion"], io=False, cause="application-load-cause")


def test_f15_t08(f15_client):
    report = f15_operation(f15_client, 'save_errors')
    assert report["good"] == CUSTOM, report
    f15_check_failure(report["writer"], io=True, cause="writer-origin-cause")
    f15_check_failure(report["conversion"], io=False, cause="application-save-cause")
