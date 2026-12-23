"""System clipboard helpers (Windows), with a safe fallback elsewhere.

Text is copied with the terminal escape (OSC 52) by Textual, and also with
PowerShell so it works in terminals that ignore OSC 52. Reading the clipboard
is only done when the user pastes, never in the background.
"""
import base64
import os
import subprocess
import threading


def supported():
    """True when this app can read the system clipboard itself."""
    return os.name == "nt"


def set_text(text):
    """Copy text to the Windows clipboard without blocking the UI."""
    text = str(text or "")
    if not text or os.name != "nt":
        return

    def work():
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", "$input | Set-Clipboard"],
                input=text, text=True, encoding="utf-8", errors="replace",
                timeout=10, creationflags=getattr(subprocess,
                                                  "CREATE_NO_WINDOW", 0))
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


READ_SCRIPT = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$img = [System.Windows.Forms.Clipboard]::GetImage()
if ($img -ne $null) {
    $max = 1280
    if ($img.Width -gt $max) {
        $nh = [int]($img.Height * $max / $img.Width)
        $bmp = New-Object System.Drawing.Bitmap($max, $nh)
        $g = [System.Drawing.Graphics]::FromImage($bmp)
        $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
        $g.DrawImage($img, 0, 0, $max, $nh)
        $img = $bmp
    }
    $path = Join-Path $env:TEMP ('exposure-paste-' + [Guid]::NewGuid().ToString('N') + '.jpg')
    $codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' }
    $params = New-Object System.Drawing.Imaging.EncoderParameters(1)
    $params.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, 85)
    $img.Save($path, $codec, $params)
    [Console]::Out.Write('IMAGE|' + $path)
    exit
}
$text = [System.Windows.Forms.Clipboard]::GetText()
if ($text -ne $null -and $text.Length -gt 0) {
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($text)
    [Console]::Out.Write('TEXT|' + [Convert]::ToBase64String($bytes))
} else {
    [Console]::Out.Write('EMPTY|')
}
"""


def read_clipboard():
    """Return ("image", path), ("text", text), ("empty", "") or ("error", msg)."""
    if os.name != "nt":
        return "empty", ""
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command", READ_SCRIPT],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as error:
        return "error", str(error)
    output = (done.stdout or "").strip()
    if output.startswith("IMAGE|"):
        return "image", output[len("IMAGE|"):].strip()
    if output.startswith("TEXT|"):
        try:
            text = base64.b64decode(output[len("TEXT|"):]).decode("utf-8")
        except Exception:
            return "empty", ""
        return "text", text
    if output.startswith("EMPTY|"):
        return "empty", ""
    return "error", (done.stderr or "clipboard read failed").strip()[:200]


__all__ = ["read_clipboard", "set_text", "supported"]
