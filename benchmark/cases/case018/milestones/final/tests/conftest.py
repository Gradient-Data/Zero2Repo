# feature: F00
"""Isolate native library state between complete pytest nodes on Linux."""
import json
import os
import tempfile
import traceback

import pytest
from _pytest.runner import runtestprotocol


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    hook = item.ihook
    hook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    with tempfile.TemporaryFile(mode="w+") as stream:
        pid = os.fork()
        if pid == 0:
            try:
                reports = runtestprotocol(item, log=False, nextitem=None)
                json.dump([hook.pytest_report_to_serializable(config=item.config, report=r)
                           for r in reports], stream)
                stream.flush()
            except BaseException:
                traceback.print_exc()
                os._exit(1)
            os._exit(0)
        _, status = os.waitpid(pid, 0)
        if status:
            raise RuntimeError(f"{item.nodeid}: worker exit {os.waitstatus_to_exitcode(status)}")
        stream.seek(0)
        for data in json.load(stream):
            report = hook.pytest_report_from_serializable(config=item.config, data=data)
            hook.pytest_runtest_logreport(report=report)
    hook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
    return True
