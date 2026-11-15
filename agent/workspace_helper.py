"""Single-request binary workspace protocol; all traversal is descriptor-relative."""
import codecs
import errno
import json
import os
import stat
import sys
import uuid

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
UPLOAD_MARKER = 'user.personal_assistant_partial_upload'
UPLOAD_MARKER_VALUE = b'partial-v1'
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW


def path_parts(path):
    if not isinstance(path, str) or not path or any(c in path for c in ('\x00', '\\')):
        raise ValueError('Invalid workspace path.')
    path.encode('utf-8')
    if path.startswith('/') or path.endswith('/') or '//' in path or '..' in path.split('/'):
        raise ValueError('Invalid workspace path.')
    return [part for part in path.split('/') if part != '.']


def resolve_workspace_path(root_fd, input_path):
    parts = path_parts(input_path)
    current = os.dup(root_fd)
    try:
        for part in parts[:-1]:
            reject_symlink(current, part)
            child = os.open(part, DIRECTORY_FLAGS, dir_fd=current)
            os.close(current)
            current = child
        return current, parts[-1] if parts else '.'
    except BaseException:
        os.close(current)
        raise


def reject_symlink(parent_fd, name):
    try:
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return
    if stat.S_ISLNK(info.st_mode):
        raise ValueError('Symlinks are not allowed.')


def list_entries(dir_fd):
    entries = []
    for name in sorted(os.listdir(dir_fd)):
        info = os.stat(name, dir_fd=dir_fd, follow_symlinks=False)
        kind = ('symlink' if stat.S_ISLNK(info.st_mode) else
                'directory' if stat.S_ISDIR(info.st_mode) else
                'file' if stat.S_ISREG(info.st_mode) else 'unsupported')
        try:
            name.encode('utf-8')
        except UnicodeError:
            kind = 'unsupported'
        entries.append(dict(name=name, kind=kind, size=info.st_size))
    return entries


def open_file(parent_fd, name):
    reject_symlink(parent_fd, name)
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    if not stat.S_ISREG(os.fstat(fd).st_mode):
        os.close(fd)
        raise ValueError('Only regular files can be opened.')
    return os.fdopen(fd, 'rb')


def remove_partial_upload(parent_fd, name):
    os.unlink(name, dir_fd=parent_fd)


def write_file(parent_fd, name, input_stream, byte_count):
    if type(byte_count) is not int or not 0 <= byte_count <= MAX_UPLOAD_BYTES:
        raise ValueError('File exceeds the 10 MiB upload limit.')
    reject_symlink(parent_fd, name)
    try:
        destination = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        destination = None
    if destination is not None and not stat.S_ISREG(destination.st_mode):
        raise ValueError('Only regular files can be replaced.')
    temporary = '.upload-' + uuid.uuid4().hex + '.tmp'
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent_fd)
    try:
        with os.fdopen(fd, 'wb') as output:
            os.setxattr(output.fileno(), UPLOAD_MARKER, UPLOAD_MARKER_VALUE)
            remaining = byte_count
            while remaining:
                chunk = input_stream.read(min(65536, remaining))
                if not chunk:
                    raise ValueError('Incomplete upload.')
                output.write(chunk)
                remaining -= len(chunk)
        reject_symlink(parent_fd, name)
        # Published user files must never be mistaken for interrupted transfers.
        with open_file(parent_fd, temporary) as completed:
            os.removexattr(completed.fileno(), UPLOAD_MARKER)
        os.rename(temporary, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
    finally:
        try:
            remove_partial_upload(parent_fd, temporary)
        except FileNotFoundError:
            pass


def snapshot_paths(root_fd, prefix=''):
    entries = []
    for entry in list_entries(root_fd):
        name = entry['name']
        path = prefix + name
        if entry['kind'] == 'directory':
            child = os.open(name, DIRECTORY_FLAGS, dir_fd=root_fd)
            try:
                entries.extend(snapshot_paths(child, path + '/'))
            finally:
                os.close(child)
        elif entry['kind'] == 'file':
            info = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
            entries.append(dict(path=path, size=info.st_size, mtime_ns=info.st_mtime_ns))
    return entries


def cleanup_stale_uploads(root_fd):
    for entry in list_entries(root_fd):
        name = entry['name']
        if entry['kind'] == 'directory':
            child = os.open(name, DIRECTORY_FLAGS, dir_fd=root_fd)
            try:
                cleanup_stale_uploads(child)
            finally:
                os.close(child)
        elif entry['kind'] == 'file' and name.startswith('.upload-') and name.endswith('.tmp'):
            # Names are user-controlled; only our marked temporary files are disposable.
            with open_file(root_fd, name) as partial:
                try:
                    marked = os.getxattr(partial.fileno(), UPLOAD_MARKER) == UPLOAD_MARKER_VALUE
                except OSError as exc:
                    if exc.errno not in (errno.ENODATA, errno.ENOTSUP):
                        raise
                    marked = False
            if marked:
                remove_partial_upload(root_fd, name)


def header(value):
    sys.stdout.buffer.write(json.dumps(value, ensure_ascii=True).encode() + b'\n')
    sys.stdout.buffer.flush()


def main():
    root = os.open('/workspace', DIRECTORY_FLAGS)
    request_id = None
    response_started = False
    try:
        if sys.argv[1:] == ['--cleanup']:
            cleanup_stale_uploads(root)
            return
        line = sys.stdin.buffer.readline(65537)
        if len(line) > 65536:
            raise ValueError('Invalid workspace request.')
        request = json.loads(line)
        request_id = request['id']
        op = request['op']
        if op == 'snapshot':
            header(dict(id=request_id, ok=True, result=dict(entries=snapshot_paths(root))))
            return
        path = request['path']
        parent, name = resolve_workspace_path(root, path)
        try:
            if op == 'list':
                reject_symlink(parent, name)
                directory = os.open(name, DIRECTORY_FLAGS, dir_fd=parent)
                try:
                    result = dict(path=path, entries=list_entries(directory))
                finally:
                    os.close(directory)
            elif name == '.':
                raise ValueError('Invalid workspace path.')
            elif op == 'upload':
                write_file(parent, name, sys.stdin.buffer, request['byte_count'])
                result = dict(path=path, size=request['byte_count'])
            elif op in ('open', 'download'):
                with open_file(parent, name) as source:
                    size = os.fstat(source.fileno()).st_size
                    # Validate text incrementally without buffering the file.
                    decoder = codecs.getincrementaldecoder('utf-8')()
                    content_type = 'text/plain; charset=utf-8'
                    try:
                        while chunk := source.read(65536):
                            decoder.decode(chunk)
                        decoder.decode(b'', final=True)
                    except UnicodeError:
                        content_type = 'application/octet-stream'
                    source.seek(0)
                    header(dict(id=request_id, ok=True, result=dict(byte_count=size, content_type=content_type)))
                    response_started = True
                    remaining = size
                    while remaining:
                        chunk = source.read(min(65536, remaining))
                        if not chunk:
                            return
                        sys.stdout.buffer.write(chunk)
                        remaining -= len(chunk)
                    sys.stdout.buffer.flush()
                return
            else:
                raise ValueError('Invalid workspace request.')
            header(dict(id=request_id, ok=True, result=result))
        finally:
            os.close(parent)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        # Once a binary header is sent, a short stream signals failure to the caller.
        if response_started:
            return
        code = 'invalid'
        message = str(exc) if isinstance(exc, ValueError) else 'The file operation could not be completed.'
        if isinstance(exc, FileNotFoundError):
            code, message = 'not_found', 'Not found.'
        elif isinstance(exc, OSError) and exc.errno in (errno.ELOOP, errno.ENOTDIR):
            message = 'Symlinks are not allowed or the path is not a directory.'
        header(dict(id=request_id, ok=False, error=dict(code=code, message=message)))
    finally:
        os.close(root)


if __name__ == '__main__':
    main()
