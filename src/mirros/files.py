"""Safe Apple File Conduit (AFC) directory listing, download, and upload helpers."""

import posixpath

MAX_TRANSFER_BYTES = 25 * 1024 * 1024  # 25 MB
MAX_LIST_ENTRIES = 250
MAX_FILENAME_LENGTH = 180
ALLOWED_UPLOAD_ROOT = '/Downloads'


class FileTooLargeError(Exception):
    """Raised when an AFC file transfer exceeds MAX_TRANSFER_BYTES."""


def sanitize_afc_path(raw_path: str) -> str:
    """Normalize a POSIX AFC path, rejecting null bytes and '..' traversal segments."""
    if not isinstance(raw_path, str):
        raise ValueError('Path must be a string.')
    if '\x00' in raw_path or '\r' in raw_path or '\n' in raw_path:
        raise ValueError('Invalid control character in path.')
    if '\\' in raw_path:
        raise ValueError('Backslashes are not allowed in AFC paths.')
    if '..' in raw_path.split('/'):
        raise ValueError('Path traversal is not allowed.')
    normalized = posixpath.normpath('/' + raw_path)
    if normalized.startswith('//'):
        normalized = '/' + normalized.lstrip('/')
    return normalized


def sanitize_filename(name: str) -> str:
    """Sanitize a filename by stripping path separators, rejecting '.'/'..'/empty/nulls, and capping at 180 chars."""
    if not isinstance(name, str):
        raise ValueError('Filename must be a string.')
    if '\x00' in name or '\r' in name or '\n' in name:
        raise ValueError('Invalid control character in filename.')
    cleaned = name.replace('\\', '/').split('/')[-1].strip()
    if not cleaned or cleaned in ('.', '..'):
        raise ValueError('Invalid filename.')
    if len(cleaned) > MAX_FILENAME_LENGTH:
        stem, ext = posixpath.splitext(cleaned)
        if ext and len(ext) < 32 and len(ext) < MAX_FILENAME_LENGTH:
            cleaned = stem[:MAX_FILENAME_LENGTH - len(ext)] + ext
        else:
            cleaned = cleaned[:MAX_FILENAME_LENGTH]
    if not cleaned or cleaned in ('.', '..'):
        raise ValueError('Invalid filename.')
    return cleaned


def _is_not_found_error(error: BaseException) -> bool:
    if isinstance(error, FileNotFoundError):
        return True
    return type(error).__name__ == 'AfcFileNotFoundError'


async def list_afc_dir(server, path: str = ALLOWED_UPLOAD_ROOT) -> dict:
    """List entries in an AFC directory, sorted dirs-first then by name, capped at 250 entries."""
    clean_path = sanitize_afc_path(path)
    from pymobiledevice3.services.afc import AfcService

    async with AfcService(server._rsd) as afc:
        try:
            names = await afc.listdir(clean_path)
        except Exception as error:
            if _is_not_found_error(error):
                raise FileNotFoundError(f'Directory not found: {clean_path}') from error
            raise

        entries = []
        for name in names:
            if not name or name in ('.', '..'):
                continue
            entry_path = posixpath.join(clean_path, name)
            is_dir = False
            size = 0
            try:
                info = await afc.stat(entry_path)
                is_dir = info.get('st_ifmt') == 'S_IFDIR'
                size = 0 if is_dir else int(info.get('st_size', 0))
            except Exception:
                pass
            entries.append({
                'name': name,
                'path': entry_path,
                'isDir': is_dir,
                'size': size,
            })

    entries.sort(key=lambda item: (not item['isDir'], item['name'].lower(), item['name']))
    return {
        'status': 'ok',
        'path': clean_path,
        'entries': entries[:MAX_LIST_ENTRIES],
    }


async def read_afc_file(server, path: str) -> tuple[str, bytes]:
    """Read an AFC file into memory, enforcing MAX_TRANSFER_BYTES."""
    clean_path = sanitize_afc_path(path)
    if clean_path == '/':
        raise ValueError('Cannot download a directory.')
    from pymobiledevice3.services.afc import AfcService

    async with AfcService(server._rsd) as afc:
        try:
            info = await afc.stat(clean_path)
        except Exception as error:
            if _is_not_found_error(error):
                raise FileNotFoundError(f'File not found: {clean_path}') from error
            raise

        if info.get('st_ifmt') == 'S_IFDIR':
            raise IsADirectoryError(f'Path is a directory: {clean_path}')

        size = int(info.get('st_size', 0))
        if size > MAX_TRANSFER_BYTES:
            raise FileTooLargeError(f'File exceeds maximum transfer size of {MAX_TRANSFER_BYTES} bytes.')

        data = await afc.get_file_contents(clean_path)
        if len(data) > MAX_TRANSFER_BYTES:
            raise FileTooLargeError(f'File exceeds maximum transfer size of {MAX_TRANSFER_BYTES} bytes.')

    return posixpath.basename(clean_path), data


async def write_afc_file(server, filename: str, data: bytes, directory: str = ALLOWED_UPLOAD_ROOT) -> dict:
    """Write bytes to /Downloads (or a subpath under /Downloads), enforcing MAX_TRANSFER_BYTES."""
    safe_name = sanitize_filename(filename)
    clean_dir = sanitize_afc_path(directory)
    if clean_dir != ALLOWED_UPLOAD_ROOT and not clean_dir.startswith(ALLOWED_UPLOAD_ROOT + '/'):
        raise ValueError('Uploads are restricted to /Downloads.')
    if not isinstance(data, (bytes, bytearray)):
        raise ValueError('Upload payload must be bytes.')
    payload = bytes(data)
    if len(payload) > MAX_TRANSFER_BYTES:
        raise FileTooLargeError(f'File exceeds maximum transfer size of {MAX_TRANSFER_BYTES} bytes.')

    from pymobiledevice3.services.afc import AfcService

    dest_path = posixpath.join(clean_dir, safe_name)
    async with AfcService(server._rsd) as afc:
        try:
            await afc.stat(clean_dir)
        except Exception as error:
            if _is_not_found_error(error):
                await afc.makedirs(clean_dir)
            else:
                raise
        await afc.set_file_contents(dest_path, payload)

    return {
        'status': 'ok',
        'path': dest_path,
        'size': len(payload),
    }
