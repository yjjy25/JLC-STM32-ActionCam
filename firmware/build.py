"""Build only, never connect to any board. Python 3.10+, Arm GNU, CubeF4."""
import argparse
import os
import shutil
import struct
import subprocess
from pathlib import Path
from hexcheck import read_hex

ROOT = Path(__file__).resolve().parent
CUBE = Path.home() / "STM32Cube/Repository/STM32Cube_FW_F4_V1.28.3"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--cube", type=Path, default=os.getenv("CUBE_F4", CUBE))
parser.add_argument("--bin", type=Path, default=os.getenv("ARM_GCC_BIN"))
parser.add_argument("--vsync-high", type=int, choices=(0, 1), default=1)
parser.add_argument("--pclk-rising", type=int, choices=(0, 1), default=1)
parser.add_argument("--inserted-level", type=int, choices=(0, 1), default=0)
parser.add_argument("--vdda-mv", type=int, default=3300)
parser.add_argument("--package", action="store_true", help="Refresh the checked-in default images")
args = parser.parse_args()
if args.package and (args.vsync_high, args.pclk_rising, args.inserted_level, args.vdda_mv) != (1,1,0,3300):
    parser.error("Only publish default pin polarity and VDDA builds")
if not 3000 <= args.vdda_mv <= 3600:
    parser.error("VDDA calibration must be in 3000..3600 mV")
cmsis = args.cube.resolve() / "Drivers/CMSIS"
dev = cmsis / "Device/ST/STM32F4xx"
startup = dev / "Source/Templates/gcc/startup_stm32f407xx.s"
if not startup.is_file():
    parser.error("Install STM32CubeF4 1.28.3 with CMSIS and specify --cube")
bin_dir = str(args.bin.resolve()) if args.bin else None


def tool(name, *args):
    cmd = shutil.which("arm-none-eabi-" + name, path=bin_dir)
    if not cmd:
        parser.error("Add Arm GNU to PATH or specify --bin")
    subprocess.run([cmd, *args], cwd=ROOT, check=True)


def build(target, sources):
    base = "build/" + target
    flags = [
        "-mcpu=cortex-m4", "-mthumb", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard",
        "-Os", "-g1", "-Wall", "-Wextra", "-Werror", "-std=c11",
        "-fdata-sections", "-ffunction-sections", "-fno-common", "-DSTM32F407xx",
        "-ffile-prefix-map=" + str(ROOT) + "=.", "-ffile-prefix-map=" + str(cmsis) + "=CMSIS",
        "-DVSYNC_HIGH=" + str(args.vsync_high), "-DPCLK_RISING=" + str(args.pclk_rising),
        "-DCARD_INSERTED_LEVEL=" + str(args.inserted_level), "-DVDDA_MV=" + str(args.vdda_mv),
        "-I" + str(cmsis/"Include"), "-I" + str(dev/"Include"),
        "-Iinclude", "-Ithird_party/ov2640", "-Ithird_party/fatfs",
        "src/board.c", "src/recorder.c", *sources,
        str(dev/"Source/Templates/system_stm32f4xx.c"), str(startup),
        "-Tf407.ld", "-Wl,--gc-sections,--print-memory-usage,-Map=" + base + ".map",
        "-nostdlib", "-Wl,--start-group", "-lc", "-lgcc", "-Wl,--end-group",
        "-o", base + ".elf",
    ]
    tool("gcc", *flags)
    tool("size", base + ".elf")
    for fmt, ext in [("ihex", ".hex"), ("binary", ".bin")]:
        tool("objcopy", "-O", fmt, base + ".elf", base + ext)
    raw = (ROOT/(base+".bin")).read_bytes()
    if read_hex(ROOT/(base+".hex")) != raw:
        raise SystemExit("Intel HEX differs from BIN")
    sp, reset = struct.unpack_from("<II", raw)
    if sp != 0x20020000 or not (0x08000001 <= reset < 0x08000000+len(raw)) or not reset & 1:
        raise SystemExit("Invalid startup vectors")
    if args.package:
        path = ROOT.parent/"outputs"/"firmware"
        path.mkdir(parents=True, exist_ok=True)
        compact = f"build/{target}-release.elf"
        tool("objcopy", "--strip-debug", base+".elf", compact)
        tool("objcopy", "-O", "binary", compact, compact+".bin")
        if (ROOT/(compact+".bin")).read_bytes() != raw:
            raise SystemExit("Packaging changed the flash image")
        shutil.copyfile(ROOT/compact, path/(target+".elf"))
        shutil.copyfile(ROOT/(base+".hex"), path/(target+".hex"))
    print(f"PASS {target}: SP=0x{sp:08x}, Reset=0x{reset:08x}, HEX=BIN {len(raw)} bytes", flush=True)


(ROOT/"build").mkdir(exist_ok=True)
tool("gcc", "-dumpfullversion")
build("sensor-probe", ["src/probe.c", "src/camera.c"])

SD = ["src/sd.c", "src/storage.c", "third_party/fatfs/ff.c"]
build("card-probe", ["src/card_probe.c", *SD])
LCD = ["-Ithird_party/tjpgd", "src/lcd.c", "src/view.c", "third_party/tjpgd/tjpgd.c"]
build("view-probe", ["-DWITH_VIEW", "src/probe.c", "src/camera.c", *LCD])
build("trail407", ["-DTRAIL_APP", "src/main.c", "src/app.c", "src/camera.c", *SD, *LCD])
