"""Own one app-server process group and acknowledge scoped shutdown over a socket."""
import os
import signal
import socket
import subprocess
import sys


def socket_path(session):
    if len(session) != 32 or any(c not in '0123456789abcdef' for c in session):
        raise ValueError('Invalid process session')
    return '/tmp/platform-codex-' + session + '.sock'


def stop_group(process):
    # The launcher remains outside the group, so escalation cannot kill its ACK.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=0.5)
    except subprocess.TimeoutExpired:
        pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    process.wait(timeout=2)


def run(session, command):
    path = socket_path(session)
    process = None
    with socket.socket(socket.AF_UNIX) as control:
        control.bind(path)
        os.chmod(path, 0o600)
        control.listen(1)
        control.settimeout(0.1)
        try:
            process = subprocess.Popen(command, start_new_session=True)
            while process.poll() is None:
                try:
                    connection, _ = control.accept()
                except socket.timeout:
                    continue
                with connection:
                    connection.settimeout(1)
                    if connection.recv(4) != b'stop':
                        continue
                    stop_group(process)
                    connection.sendall(b'stopped')
            return process.returncode
        finally:
            if process is not None:
                stop_group(process)
            os.unlink(path)


def stop(session):
    with socket.socket(socket.AF_UNIX) as control:
        control.settimeout(4)
        try:
            control.connect(socket_path(session))
        except FileNotFoundError:
            # The launcher removes its socket only after reaping its child.
            return
        control.sendall(b'stop')
        if control.recv(32) != b'stopped':
            raise RuntimeError('Process shutdown was not acknowledged')


if __name__ == '__main__':
    if sys.argv[1] == 'stop':
        stop(sys.argv[2])
    else:
        sys.exit(run(sys.argv[2], sys.argv[3:]))
