"""Controller + FatFs + AVI with synthetic clock, sensor, keys and SD media."""
from media import OUT, compile_host
from pathlib import Path
import subprocess
import sys

if not __debug__:
    raise SystemExit("Enable Python assertions")
subprocess.run([sys.executable, str(Path(__file__).with_name("view.py"))], check=True)
exe = compile_host("controller", ["tests/controller.c", "src/app.c", "src/recorder.c",
                                  "src/storage.c", "third_party/fatfs/ff.c"],
                   ["-Ithird_party/fatfs"])
subprocess.run([str(exe)], cwd=OUT, check=True)
