"""Optional in-memory Screen OCR via local tesseract binary."""

import asyncio
import contextlib
import re
import shutil

_LANG_RE = re.compile(r'^[A-Za-z0-9_]+(?:\+[A-Za-z0-9_]+)*$')


def detect_tesseract() -> str | None:
    """Return the path to the local tesseract executable, or None if unavailable."""
    return shutil.which('tesseract')


def _is_missing_language_error(stderr_text: str) -> bool:
    lower = stderr_text.lower()
    return (
        'failed loading language' in lower
        or 'error opening data file' in lower
        or 'traineddata' in lower
    )


async def _run_tesseract(binary: str, image_bytes: bytes, lang: str, timeout: float) -> tuple[int, bytes, bytes]:
    proc = await asyncio.create_subprocess_exec(
        binary,
        'stdin',
        'stdout',
        '-l',
        lang,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(input=image_bytes), timeout=timeout)
    except asyncio.TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            proc.kill()
        with contextlib.suppress(Exception):
            await proc.wait()
        raise
    return proc.returncode or 0, stdout, stderr


async def extract_text_from_image_bytes(image_bytes: bytes, lang: str = 'eng+spa', timeout: float = 8.0) -> dict:
    """Run local tesseract over in-memory image bytes without touching disk."""
    binary = detect_tesseract()
    if not binary:
        return {
            'status': 'error',
            'reason': 'tesseract_missing',
            'message': 'Install tesseract-ocr to enable Screen OCR.',
        }
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        return {
            'status': 'error',
            'reason': 'empty_image',
            'message': 'No image data provided for OCR.',
        }
    effective_lang = lang if isinstance(lang, str) and _LANG_RE.match(lang) else 'eng+spa'
    payload = bytes(image_bytes)

    try:
        code, stdout, stderr = await _run_tesseract(binary, payload, effective_lang, timeout)
    except asyncio.TimeoutError:
        return {
            'status': 'error',
            'reason': 'ocr_timeout',
            'message': 'Screen OCR timed out.',
        }
    except Exception as error:
        return {
            'status': 'error',
            'reason': 'ocr_failed',
            'message': f'Failed to run tesseract: {type(error).__name__}',
        }

    if code != 0:
        stderr_text = stderr.decode('utf-8', errors='replace')
        if effective_lang != 'eng' and _is_missing_language_error(stderr_text):
            try:
                code, stdout, stderr = await _run_tesseract(binary, payload, 'eng', timeout)
            except asyncio.TimeoutError:
                return {
                    'status': 'error',
                    'reason': 'ocr_timeout',
                    'message': 'Screen OCR timed out.',
                }
            except Exception as error:
                return {
                    'status': 'error',
                    'reason': 'ocr_failed',
                    'message': f'Failed to run tesseract: {type(error).__name__}',
                }
            if code != 0:
                stderr_text = stderr.decode('utf-8', errors='replace')
                return {
                    'status': 'error',
                    'reason': 'ocr_failed',
                    'message': stderr_text.strip() or 'Tesseract OCR failed.',
                }
        else:
            return {
                'status': 'error',
                'reason': 'ocr_failed',
                'message': stderr_text.strip() or 'Tesseract OCR failed.',
            }

    text = stdout.decode('utf-8', errors='replace').strip()
    return {'status': 'ok', 'text': text}


async def capture_screen_ocr(server, lang: str = 'eng+spa') -> dict:
    """Capture device screen PNG in memory via ScreenCaptureService and run local OCR."""
    if not detect_tesseract():
        return {
            'status': 'error',
            'reason': 'tesseract_missing',
            'message': 'Install tesseract-ocr to enable Screen OCR.',
        }
    from pymobiledevice3.remote.core_device.screen_capture_service import ScreenCaptureService

    try:
        async with ScreenCaptureService(server._rsd) as capture:
            result = await asyncio.wait_for(capture.capture_screenshot(requested_format='png'), timeout=8.0)
    except Exception as error:
        return {
            'status': 'error',
            'reason': 'capture_failed',
            'message': f'Could not capture device screen: {type(error).__name__}',
        }

    image_bytes = result.get('image') if isinstance(result, dict) else result
    if not isinstance(image_bytes, (bytes, bytearray)) or not image_bytes:
        return {
            'status': 'error',
            'reason': 'capture_failed',
            'message': 'Device returned an empty screenshot.',
        }

    return await extract_text_from_image_bytes(bytes(image_bytes), lang=lang)
