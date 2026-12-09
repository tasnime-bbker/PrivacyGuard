"""Cross-platform image OCR helper for Fraud Inspector screenshot analysis.

Primary engine on Windows 10/11: built-in WinRT ``Windows.Media.Ocr.OcrEngine``
executed in an isolated PowerShell process via ``-EncodedCommand`` so no
additional native dependencies (Tesseract/EasyOCR) are required.
Falls back to ``pytesseract`` if installed on non-Windows hosts.
"""
from __future__ import annotations

import base64
import binascii
import os
import platform
import subprocess
import tempfile
from pathlib import Path

_WINRT_OCR_SCRIPT_TEMPLATE = r"""
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Storage.StorageFile, Windows.Storage, ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.IRandomAccessStream, Windows.Storage.Streams, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.SoftwareBitmap, Windows.Graphics.Imaging, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType=WindowsRuntime]
$null = [Windows.Media.Ocr.OcrResult, Windows.Media.Ocr, ContentType=WindowsRuntime]
$null = [Windows.Globalization.Language, Windows.Globalization, ContentType=WindowsRuntime]
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq "AsTask" -and $_.IsGenericMethodDefinition -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -like "IAsyncOperation*"
}) | Select-Object -First 1
if ($null -eq $asTaskGeneric) {
    throw "AsTask generic method not found"
}
function Invoke-WinRtAwait($op, $type) {
    $m = $asTaskGeneric.MakeGenericMethod($type)
    $t = $m.Invoke($null, @($op))
    $t.Wait()
    return $t.Result
}
$file = Invoke-WinRtAwait ([Windows.Storage.StorageFile]::GetFileFromPathAsync($ImgPath)) ([Windows.Storage.StorageFile])
$stream = Invoke-WinRtAwait ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Invoke-WinRtAwait ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Invoke-WinRtAwait ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    $enLang = [Windows.Globalization.Language]::new("en-US")
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($enLang)
}
if ($null -eq $engine) {
    $langs = [Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages
    if ($langs.Count -gt 0) {
        $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage($langs[0])
    }
}
if ($null -eq $engine) {
    throw "No Windows OCR language pack available"
}
$res = Invoke-WinRtAwait ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$lines = @()
foreach ($line in $res.Lines) {
    $lines += $line.Text
}
Write-Output ($lines -join "`n")
"""


def _decode_data_url_or_b64(image_b64: str) -> tuple[bytes, str]:
    raw = image_b64.strip()
    ext = ".png"
    if raw.startswith("data:"):
        header, _, b64_part = raw.partition(",")
        if "jpeg" in header.lower() or "jpg" in header.lower():
            ext = ".jpg"
        elif "webp" in header.lower():
            ext = ".webp"
        elif "bmp" in header.lower():
            ext = ".bmp"
        raw = b64_part.strip()
    try:
        data = base64.b64decode(raw, validate=True)
    except (binascii.Error, ValueError):
        data = base64.b64decode(raw)
    if len(data) > 12 * 1024 * 1024:
        raise ValueError("Image exceeds 12 MB limit")
    return data, ext


def extract_text_from_image_file(image_path: str | Path) -> str:
    """Run OCR on a local image file path and return extracted UTF-8 text."""
    path = Path(image_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Image not found: {path}")

    if platform.system() == "Windows":
        safe_path = str(path).replace('"', '`"')
        ps_script = f'$ImgPath = "{safe_path}"\n' + _WINRT_OCR_SCRIPT_TEMPLATE
        encoded = base64.b64encode(ps_script.encode("utf-16le")).decode("ascii")
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip()

    try:
        import pytesseract  # type: ignore
        from PIL import Image  # type: ignore

        with Image.open(path) as img:
            return pytesseract.image_to_string(img).strip()
    except Exception:
        pass

    return ""


def extract_text_from_image_base64(image_b64: str) -> str:
    """Decode base64/data-URL image to a secure temporary file and extract text via OCR."""
    if not image_b64 or not image_b64.strip():
        return ""
    data, ext = _decode_data_url_or_b64(image_b64)
    fd, tmp_name = tempfile.mkstemp(prefix="pg_ocr_", suffix=ext)
    try:
        os.close(fd)
        Path(tmp_name).write_bytes(data)
        return extract_text_from_image_file(tmp_name)
    finally:
        try:
            Path(tmp_name).unlink(missing_ok=True)
        except Exception:
            pass
