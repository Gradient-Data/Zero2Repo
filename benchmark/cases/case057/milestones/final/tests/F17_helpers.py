# feature: F17
"""Agent process shell using the existing configuration inspection driver."""
import pathlib
import socket

from _helpers import ManagedProcess
from F01_helpers import ConfigServer, config_file


class AgentServer(ConfigServer):
    def __init__(self, directory, config, *, flags=()):
        self.directory = pathlib.Path(directory)
        self.config_path = config_file(self.directory / 'config' / 'main.json', config)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        self.url = f'http://127.0.0.1:{port}'
        self.args = [str(pathlib.Path.cwd() / 'velmora'), '--agent',
                     '--config.file=' + str(self.config_path),
                     '--storage.agent.path=' + str(self.directory / 'agent'),
                     f'--web.listen-address=127.0.0.1:{port}',
                     '--scrape.discovery-reload-interval=100ms', *flags]
        self.process = ManagedProcess(self.args)
