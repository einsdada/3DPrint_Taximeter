"""Build the Windows executable with PyInstaller.

Run from the repository root:
    python packaging/build_exe.py
"""

from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
ENTRY = ROOT / "src" / "main.py"
OUTPUT_DIR = ROOT / "3DPrintTaximeterAPP"
OUTPUT_DATA_DIR = OUTPUT_DIR / "data"
OUTPUT_EXE = OUTPUT_DIR / "3DPrintTaximeter.exe"
REQUIRED_DATA_FILES = (
    ROOT / "data" / "app_settings.json",
    ROOT / "data" / "material_profiles.template.jsonc",
)


def main() -> int:
    if OUTPUT_EXE.exists():
        OUTPUT_EXE.unlink()

    command = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--clean",
        "--onefile",
        "--windowed",
        "--icon",
        str(ROOT / "assets" / "app_icon.ico"),
        "--name",
        "3DPrintTaximeter",
        "--distpath",
        str(OUTPUT_DIR),
        "--workpath",
        str(ROOT / "build"),
        "--add-data",
        f"{ROOT / 'data' / 'material_profiles.template.jsonc'};data",
        "--add-data",
        f"{ROOT / 'data' / 'app_settings.json'};data",
        "--add-data",
        f"{ROOT / 'assets' / 'app_icon_final.png'};assets",
        "--add-data",
        f"{ROOT / 'assets' / 'app_icon.ico'};assets",
        str(ENTRY),
    ]
    result = subprocess.call(command, cwd=ROOT)
    if result != 0:
        return result

    OUTPUT_DATA_DIR.mkdir(parents=True, exist_ok=True)
    for source in REQUIRED_DATA_FILES:
        shutil.copy2(source, OUTPUT_DATA_DIR / source.name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
