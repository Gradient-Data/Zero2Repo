# feature: F18
"""Monitoring observations, framed live streams, and a dependency-free Chromium driver."""
import ctypes
import datetime
import http.client
import json
import os
import pathlib
import re
import select
import signal
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

from _helpers import parse_sse, parse_ndjson, wait_for


def assert_build_version(value, fixture=pathlib.Path('/opt/offline/build-fixture.json')):
    selection = json.loads(fixture.read_text())
    assert isinstance(selection, dict) and set(selection) == {'release_version'}, selection
    expected = selection['release_version']
    assert expected is None or (isinstance(expected, str) and
                               re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+_-]*', expected)), selection
    assert isinstance(value, str), value
    if expected is not None:
        assert value == expected, (value, expected)


def log_records(path):
    if not path.exists():
        return []
    raw = path.read_bytes()
    # Only completed NDJSON records are observable while the writer is live.
    return parse_ndjson(raw[:raw.rfind(b'\n') + 1])


def notification_date(record):
    value = datetime.datetime.fromisoformat(record['date'].replace('Z', '+00:00'))
    assert value.tzinfo is not None
    return value.timestamp()


class NotificationStream:
    def __init__(self, server):
        address = urlsplit(server.url)
        self.connection = http.client.HTTPConnection(address.hostname, address.port, timeout=5)
        self.connection.request('GET', '/api/v1/notifications/live')
        self.response = self.connection.getresponse()
        self.status = self.response.status
        if self.status == 200:
            assert self.response.getheader('Content-Type') == 'text/event-stream'

    def event(self):
        assert self.status == 200
        frame = b''
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline:
            try:
                line = self.response.readline()
            except TimeoutError as exc:
                raise AssertionError('No complete live notification arrived within the bounded read') from exc
            assert line, 'Live notification stream ended before a complete event'
            frame += line
            if line in (b'\n', b'\r\n'):
                events = parse_sse(frame)
                if events:
                    assert len(events) == 1
                    return events[0].json()
                frame = b''
        raise AssertionError('No live notification event')

    def close(self):
        self.response.close()
        self.connection.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class MonitoringBrowser:
    """Drive the real served UI over Chromium's public DevTools pipe protocol."""
    def __enter__(self):
        self.profile = self.errors = self.process = None
        self.stderr = ''
        self.pending = None
        self.last_command = None
        self._closed = False
        self.buffer = b''
        self.sequence = 0
        self.session = None
        self.requests = []
        self.contexts = {}
        self._subreaper = None
        try:
            # Adopt orphaned browser descendants so cleanup can reap them too.
            # waitpid below is restricted to this browser's private process group.
            self._libc = ctypes.CDLL(None, use_errno=True)
            previous = ctypes.c_int()
            self._prctl(37, ctypes.byref(previous))  # PR_GET_CHILD_SUBREAPER
            self._subreaper = previous.value
            self._prctl(36, 1)  # PR_SET_CHILD_SUBREAPER
            deadline = time.monotonic() + 30
            self.profile = tempfile.TemporaryDirectory(prefix='f18-browser-')
            self.errors = tempfile.TemporaryFile()
            self.process = subprocess.Popen(
                ['/bin/sh', '-c', 'exec chromium --headless --no-sandbox --disable-dev-shm-usage '
                 '--remote-debugging-pipe --user-data-dir="$1" 3<&0 4>&1', 'chromium', self.profile.name],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.errors,
                start_new_session=True, bufsize=0)
            os.set_blocking(self.process.stdin.fileno(), False)
            target = self.command('Target.createTarget', {'url': 'about:blank'}, deadline=deadline)['targetId']
            self.session = self.command('Target.attachToTarget', {'targetId': target, 'flatten': True},
                                        deadline=deadline)['sessionId']
            for method in ('Page.enable', 'Network.enable', 'Runtime.enable'):
                self.command(method, deadline=deadline)
        except BaseException as error:
            self.__exit__(type(error), error, error.__traceback__)
            raise
        return self

    def _prctl(self, option, value):
        if self._libc.prctl(option, value, 0, 0, 0) != 0:
            errno = ctypes.get_errno()
            raise OSError(errno, os.strerror(errno))

    def _stderr(self):
        if self.errors is not None and not self.errors.closed:
            self.stderr = os.pread(self.errors.fileno(), os.fstat(self.errors.fileno()).st_size, 0).decode(errors='replace')
        return self.stderr

    def _failure(self, reason):
        return AssertionError(f'{reason}; pending={self.pending!r}; '
                              f'last_command={self.last_command!r}; '
                              f'process_status={self.process.poll() if self.process else None}; '
                              f'stderr={self._stderr()}')

    def _remaining(self, deadline):
        if self.process.poll() is not None:
            raise self._failure('Browser exited')
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise self._failure('Browser readiness/command deadline expired')
        return remaining

    def command(self, method, params=None, *, deadline=None):
        # A pending side effect is never replayed on a transport timeout.
        assert self.pending is None, self.pending
        deadline = time.monotonic() + 15 if deadline is None else deadline
        self.sequence += 1
        packet = {'id': self.sequence, 'method': method, 'params': params or {}}
        if self.session:
            packet['sessionId'] = self.session
        self.pending = packet
        self.last_command = packet
        data = json.dumps(packet).encode() + b'\0'
        try:
            while data:
                remaining = self._remaining(deadline)
                _, writable, _ = select.select([], [self.process.stdin], [], min(.1, remaining))
                if writable:
                    try:
                        count = os.write(self.process.stdin.fileno(), data)
                    except BlockingIOError:
                        continue
                    data = data[count:]
            while True:
                remaining = self._remaining(deadline)
                if b'\0' not in self.buffer:
                    readable, _, _ = select.select([self.process.stdout], [], [], min(.1, remaining))
                    if not readable:
                        continue
                    data = os.read(self.process.stdout.fileno(), 1048576)
                    if not data:
                        raise self._failure('Browser pipe closed')
                    self.buffer += data
                    continue
                raw, self.buffer = self.buffer.split(b'\0', 1)
                if not raw:
                    continue
                message = json.loads(raw)
                if message.get('sessionId') == self.session:
                    event, params = message.get('method'), message.get('params', {})
                    if event == 'Network.requestWillBeSent':
                        self.requests.append(params['request'])
                    elif event == 'Runtime.executionContextsCleared':
                        self.contexts.clear()
                    elif event == 'Runtime.executionContextDestroyed':
                        self.contexts.pop(params['executionContextId'], None)
                    elif event == 'Runtime.executionContextCreated':
                        context = params['context']
                        self.contexts[context['id']] = context.get('auxData', {})
                if (message.get('id') == packet['id'] and
                        message.get('sessionId') == packet.get('sessionId')):
                    self.pending = None
                    if 'error' in message:
                        raise BrowserProtocolError(message['error'])
                    return message['result']
        except (OSError, ValueError) as error:
            raise self._failure(f'Browser transport failed: {error!r}') from error

    def evaluate(self, expression, *, deadline=None, context=None):
        params = {'expression': expression, 'returnByValue': True, 'awaitPromise': True}
        if context is not None:
            params['contextId'] = context
        result = self.command('Runtime.evaluate', params, deadline=deadline)
        assert 'exceptionDetails' not in result, result
        return result['result'].get('value')

    def navigate(self, url):
        deadline = time.monotonic() + 20
        navigation = self.command('Page.navigate', {'url': url}, deadline=deadline)
        assert not navigation.get('errorText'), navigation
        while True:
            self._remaining(deadline)
            frame = self.command('Page.getFrameTree', deadline=deadline)['frameTree']['frame']
            # Correlate the destination and loader before touching a document.
            # This also prevents an old, complete document at the same URL from
            # releasing the barrier during a reload.
            if (frame['id'] == navigation['frameId'] and frame['url'] == url and
                    (not navigation.get('loaderId') or frame.get('loaderId') == navigation['loaderId'])):
                contexts = [key for key, aux in self.contexts.items()
                            if aux.get('isDefault') and aux.get('frameId') == frame['id']]
                if contexts:
                    try:
                        ready = self.evaluate('({url: location.href, state: document.readyState})',
                                              deadline=deadline, context=contexts[-1])
                    except BrowserProtocolError as error:
                        # A context can disappear between its event and the read.
                        if error.error.get('code') != -32000 or error.error.get('message') not in (
                                'Cannot find context with specified id', 'Execution context was destroyed.'):
                            raise
                    else:
                        if ready == {'url': url, 'state': 'complete'}:
                            return
            time.sleep(min(.05, self._remaining(deadline)))

    def text(self):
        return self.evaluate('document.body.innerText')

    def contains(self, *values):
        return wait_for(self.text, lambda text: all(v in text for v in values), timeout=20,
                        description=f'browser renders {values}')

    def click(self, label):
        expression = '''(() => {const el = [...document.querySelectorAll('button,[role=tab],[role=menuitem],a')]
          .find(e => (e.getAttribute('aria-label') || e.innerText).trim() === LABEL);
          if (!el) return false; el.click(); return true;})()'''.replace('LABEL', json.dumps(label))
        wait_for(lambda: self.evaluate(expression), timeout=15, description=f'control {label}')

    def expression(self, text):
        wait_for(lambda: self.evaluate('!!document.querySelector("[role=textbox][contenteditable=true]")'), timeout=15)
        self.evaluate('document.querySelector("[role=textbox][contenteditable=true]").focus()')
        self.command('Input.dispatchKeyEvent', {'type': 'keyDown', 'key': 'a', 'code': 'KeyA', 'modifiers': 2, 'windowsVirtualKeyCode': 65})
        self.command('Input.dispatchKeyEvent', {'type': 'keyUp', 'key': 'a', 'code': 'KeyA', 'modifiers': 2, 'windowsVirtualKeyCode': 65})
        self.command('Input.insertText', {'text': text})
        self.click('Execute')

    def table_value(self, expected):
        script = '[...document.querySelectorAll("td")].some(e => e.innerText.trim() !== "" && Number(e.innerText.trim()) === VALUE)'
        wait_for(lambda: self.evaluate(script.replace('VALUE', json.dumps(expected))),
                 timeout=20, description=f'table numeric value {expected}')

    def graph_value(self, expected):
        # A static axis/editor number cannot prove hover. Compare accessibility
        # nodes before, during and after actual pointer movement, regardless of
        # role or extra label text. Only new/changed visible text is eligible.
        token=re.compile(r'(?<![\w.])[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?(?![\w.])')
        def matches(text):
            return any(float(m[0])==expected for m in token.finditer(text))
        def visible():
            return {n['nodeId']:n.get('name',{}).get('value','')
                    for n in self.command('Accessibility.getFullAXTree')['nodes']
                    if not n.get('ignored',False)}
        deadline=time.monotonic()+20
        def move(x,y):
            self.command('Input.dispatchMouseEvent',{'type':'mouseMoved','x':x,'y':y},deadline=deadline)
        while time.monotonic()<deadline:
            box=self.evaluate("(() => {const tab=document.querySelector('[role=tab][aria-selected=true]');const panel=tab&&document.getElementById(tab.getAttribute('aria-controls'));return panel&&JSON.parse(JSON.stringify(panel.getBoundingClientRect()));})()",deadline=deadline)
            if not box:continue
            move(max(0,box['x']-3),max(0,box['y']-3));baseline=visible()
            for xf in [n/24 for n in range(1,24)]:
                for yf in [.5,.25,.75,.1,.9]:
                    assert time.monotonic()<deadline,'No causal hover value '+str(expected)
                    move(box['x']+box['width']*xf,box['y']+box['height']*yf)
                    active=visible()
                    candidates={k:v for k,v in active.items() if baseline.get(k)!=v and matches(v)}
                    if candidates:
                        # The caller requests a second distinct value next;
                        # changing hover content supplies the causal control.
                        # A UI may retain its last hover text after pointer exit.
                        return
            time.sleep(.05)
        raise AssertionError('No causal hover value '+str(expected))

    def __exit__(self, exc_type=None, error=None, traceback=None):
        if self._closed:
            return
        failures = []

        def attempt(action):
            try:
                action()
            except BaseException as cleanup_error:
                failures.append(cleanup_error)

        attempt(self._stderr)
        if self.process is not None:
            group = self.process.pid

            def signal_group(sig):
                try:
                    os.killpg(group, sig)
                except ProcessLookupError:
                    pass

            attempt(lambda: signal_group(signal.SIGTERM))
            def stop_leader():
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    signal_group(signal.SIGKILL)
                    self.process.wait(timeout=5)
            attempt(stop_leader)
            # The leader may already have exited with surviving children.
            attempt(lambda: signal_group(signal.SIGKILL))

            def reap():
                deadline = time.monotonic() + 5
                while True:
                    try:
                        pid, _ = os.waitpid(-group, os.WNOHANG)
                    except ChildProcessError:
                        return
                    if pid == 0:
                        if time.monotonic() >= deadline:
                            raise self._failure('Browser descendants did not exit')
                        time.sleep(.01)
            attempt(reap)
            attempt(self._stderr)
            for pipe in (self.process.stdin, self.process.stdout):
                attempt(pipe.close)
        if self.errors is not None:
            attempt(self.errors.close)
        if self.profile is not None:
            attempt(self.profile.cleanup)
        if self._subreaper is not None:
            attempt(lambda: self._prctl(36, self._subreaper))
            self._subreaper = None
        self._closed = True
        if error is not None:
            error.add_note(f'Browser final status={self.process.returncode if self.process else None}; '
                           f'pending={self.pending!r}; stderr={self.stderr}')
        if failures:
            if error is not None:
                error.add_note(f'Browser cleanup failures: {failures!r}')
            else:
                raise BaseExceptionGroup('Browser cleanup failed', failures)


class BrowserProtocolError(AssertionError):
    def __init__(self, error):
        self.error = error
        super().__init__(error)
