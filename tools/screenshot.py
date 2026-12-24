"""Take a screenshot of the main screen (Windows) for the vision model."""
import os
import subprocess
import tempfile
from datetime import datetime

from tools import ToolError

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
$graphics = [System.Drawing.Graphics]::FromImage($bmp)
$graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$bmp.Save('{path}', [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bmp.Dispose()
"""


def capture(path=None):
    """Save a PNG of the screen and return its path. Raises ToolError."""
    if os.name != "nt":
        raise ToolError("Screenshot is only supported on Windows.")
    if not path:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        path = os.path.join(tempfile.gettempdir(),
                            f"exposure-screen-{stamp}.png")
    path = os.path.abspath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    safe = path.replace("'", "''")
    try:
        done = subprocess.run(
            ["powershell", "-NoProfile", "-STA", "-Command",
             SCRIPT.replace("{path}", safe)],
            capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=30)
    except Exception as error:
        raise ToolError(f"Screenshot failed: {error}")
    if not os.path.isfile(path) or os.path.getsize(path) == 0:
        reason = (done.stderr or done.stdout or "").strip().splitlines()
        detail = reason[-1][:120] if reason else "no image was saved"
        raise ToolError(f"Screenshot failed: {detail}")
    return path


__all__ = ["capture"]
