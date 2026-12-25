"""Locate or install the official Stockfish 19 Windows engine."""

from __future__ import annotations

import json
import shutil
import urllib.request
import zipfile
from pathlib import Path

APP_ROOT = Path(__file__).resolve().parents[1]
ENGINE_DIR = APP_ROOT / "engines"
STOCKFISH_TAG = "sf_19"
RELEASE_API = f"https://api.github.com/repos/official-stockfish/Stockfish/releases/tags/{STOCKFISH_TAG}"


def find_engine() -> Path | None:
    candidates = [
        ENGINE_DIR / "stockfish.exe",
        ENGINE_DIR / "stockfish-windows-x86-64-avx2.exe",
        APP_ROOT / "stockfish.exe",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    located = shutil.which("stockfish") or shutil.which("stockfish.exe")
    return Path(located) if located else None


def install_stockfish19() -> Path:
    """Download Stockfish 19 for Windows x86-64 from the official GitHub release."""
    ENGINE_DIR.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(
        RELEASE_API,
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Chess-Companion"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        release = json.loads(response.read().decode("utf-8"))

    assets = release.get("assets", [])
    matching = [
        asset for asset in assets
        if asset.get("name", "").lower().endswith(".zip")
        and "windows" in asset.get("name", "").lower()
        and ("x86-64" in asset.get("name", "").lower() or "x86_64" in asset.get("name", "").lower())
    ]
    if not matching:
        matching = [
            asset for asset in assets
            if asset.get("name", "").lower().endswith(".zip")
            and "windows" in asset.get("name", "").lower()
        ]
    if not matching:
        raise RuntimeError("Không tìm thấy gói Windows trong release Stockfish 19 chính thức.")

    asset = matching[0]
    download_url = asset.get("browser_download_url")
    if not download_url:
        raise RuntimeError("GitHub release không cung cấp đường dẫn tải cho asset đã chọn.")

    archive_path = ENGINE_DIR / "stockfish19-windows.zip"
    download_request = urllib.request.Request(download_url, headers={"User-Agent": "Chess-Companion"})
    with urllib.request.urlopen(download_request, timeout=120) as response, archive_path.open("wb") as output:
        shutil.copyfileobj(response, output)

    with zipfile.ZipFile(archive_path) as archive:
        exe_names = [name for name in archive.namelist() if name.lower().endswith(".exe")]
        if not exe_names:
            raise RuntimeError("Gói Stockfish tải về không có file .exe.")
        chosen = next((name for name in exe_names if "stockfish" in Path(name).name.lower()), exe_names[0])
        archive.extract(chosen, ENGINE_DIR)
        extracted_exe = ENGINE_DIR / chosen

    target = ENGINE_DIR / "stockfish.exe"
    if not extracted_exe.exists():
        raise RuntimeError("Không giải nén được Stockfish.")
    if extracted_exe != target:
        shutil.copy2(extracted_exe, target)
    return target
