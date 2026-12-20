"""Rebuild a TRAIL 407 R1 pin table from model data. No model SDK or network."""

import csv
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from . import fab, netlist, pins, power

ROOT = Path(__file__).resolve().parents[1]
FIELDS = ("net", "gpio", "pin", "signal", "mode")
CASES = {"nominal": (None, 0), "low": (3.2, 0), "burst": (None, 300)}
LIMIT = 256 * 1024


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate field {key!r}")
        result[key] = value
    return result


def _bad_number(value):
    raise ValueError(f"invalid number {value}")


def _json(text):
    return json.loads(text, object_pairs_hook=_object, parse_constant=_bad_number)


def _fields(obj, expected, where):
    if not isinstance(obj, dict):
        raise TypeError(f"{where}: expected a JSON object")
    missing = sorted(set(expected) - obj.keys())
    extra = sorted(obj.keys() - set(expected))
    if missing or extra:
        raise ValueError(f"{where}: missing={missing}, extra={extra}")


def _single(items):
    if not isinstance(items, list) or len(items) != 1:
        raise ValueError("expected exactly one answer")
    return items[0]


def _message(msg):
    if (
        msg.get("role", "assistant") != "assistant"
        or msg.get("status", "completed") != "completed"
        or msg.get("tool_calls")
        or msg.get("function_call")
        or msg.get("refusal")
    ):
        raise ValueError("expected a completed assistant message")
    content = msg["content"]
    if isinstance(content, str):
        return content
    parts = [
        part
        for part in content
        if part.get("type") not in ("thinking", "redacted_thinking", "reasoning")
    ]
    block = _single(parts)
    if block.get("type") not in ("text", "output_text"):
        raise ValueError("expected a text block")
    return block["text"]


def _content(obj):
    """Extract one final text message from a non-streaming API response."""
    if obj.get("error") or obj.get("status") not in (None, "completed"):
        raise ValueError("incomplete response")
    sources = obj.keys() & {"choices", "output", "output_text", "content", "message", "candidates"}
    if sources == {"choices"}:  # Chat Completions
        choice = _single(obj["choices"])
        if choice.get("finish_reason") not in (None, "stop"):
            raise ValueError("incomplete completion")
        return _message(choice["message"])
    if sources == {"output_text"}:
        return obj["output_text"]
    if "output" in sources and sources <= {"output", "output_text"}:  # Responses
        messages = [item for item in obj["output"] if item.get("type") != "reasoning"]
        message = _single(messages)
        if message.get("type") != "message":
            raise ValueError("expected a message output")
        text = _message(message)
        if obj.get("output_text", text) != text:
            raise ValueError("conflicting response text")
        return text
    if sources == {"content"}:  # Anthropic or a standalone assistant message
        if obj.get("stop_reason") not in (None, "end_turn", "stop_sequence"):
            raise ValueError("incomplete message")
        return _message(obj)
    if sources == {"message"}:  # Ollama chat
        if obj.get("done") is not True or obj.get("done_reason") not in (None, "stop"):
            raise ValueError("incomplete chat")
        return _message(obj["message"])
    if sources == {"candidates"}:  # Gemini
        candidate = _single(obj["candidates"])
        content = candidate["content"]
        if candidate.get("finishReason") != "STOP" or content.get("role", "model") != "model":
            raise ValueError("incomplete candidate")
        return _single([p for p in content["parts"] if not p.get("thought")])["text"]
    raise ValueError("expected a pin plan or one supported completion envelope")


def _plan_object(text):
    if not isinstance(text, str):
        raise TypeError("expected response text")
    text = text.removeprefix("\ufeff").strip()
    if not text.startswith("{"):
        # Do not search arbitrary prose for a plausible object, or pick one of many blocks.
        fences = list(re.finditer(r"(?im)^[ \t]*(```|~~~)(json)?[ \t]*\r?$", text))
        if (
            len(fences) != 2
            or fences[0][1] != fences[1][1]
            or fences[1][2]
            or text.count("```") + text.count("~~~") != 2
        ):
            raise ValueError("expected one JSON object or one JSON code block")
        text = text[fences[0].end() : fences[1].start()]
    obj = _json(text)
    if not isinstance(obj, dict):
        raise TypeError("expected a JSON object")
    return obj


def parse_answer(text):
    """Accept a bare or fenced plan, optionally in one API envelope. Never run model code."""
    if not isinstance(text, str) or len(text.encode("utf-8")) > LIMIT:
        raise ValueError("expected a UTF-8 answer up to 256 KiB")
    obj = _plan_object(text)
    if obj.keys() & {"pins", "j2", "r7", "cutoff_v", "power"}:
        return obj
    try:
        content = _content(obj)
    except (KeyError, AttributeError, TypeError) as exc:
        raise ValueError("bad response envelope") from exc
    return _plan_object(content)


def read_answer(stream):
    raw = stream.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("answer exceeds 256 KiB")
    return raw.decode("utf-8-sig")


def _read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def prompt(root=ROOT):
    """Supply independent package and schematic tables, never an answer or a key."""
    sch = netlist.read(root / "outputs/schematic.net")
    nets = set(pins.CONTRACT) | set(pins.DIGITAL)
    links = {
        int(k[3:]): net for k, net in sch.endpoints.items() if k.startswith("U1-") and net in nets
    }
    if len(links) != len(nets) or set(links.values()) != nets:
        raise ValueError("incomplete U1 signal set in schematic")
    package = " ".join(f"{n}={pins.PACKAGE[n - 1]}" for n in sorted(links))
    wiring = " ".join(f"{links[n]}={n}" for n in sorted(links, key=links.get))
    profile = _read(root / "design/power.json")
    cell, rail = profile["cell"], profile["rail"]
    peak = sum(load[1] for load in profile["loads_ma"].values())
    return f"""复刻 TRAIL 407 R1 的 STM32F407VET6 引脚分配与电源约束。只返回一个 JSON 对象。不要用工具、写文件、调用其他助手或输出解释。
下列两张表是依据。按物理脚号连接，逐一还原所有 {len(nets)} 路信号。草稿把 PCLK 与 LCD_MOSI、D0 与 D1 写反了，请按表纠正。
物理脚号=GPIO：{package}
原理图网络名=物理脚号：{wiring}
J2 第 1 脚接电池正极 BAT，另一脚接 GND。电芯未确认，充电跳线 R7 必须留空。
标称 {cell["nominal_v"]} V。电压小于或等于 {cell["stop_v"]} V 时拦截。{rail["v"]} V 输出端峰值 {peak} mA，上限 {rail["design_peak_ma"]} mA。电芯侧峰值=输出电压×输出峰值电流÷电芯电压÷{rail["peak_efficiency"]}，上限 {cell["provisional_peak_ma"]} mA。任一超限或低压均为 HOLD，否则 PASS。
只用以下 5 个字段，字段名和网络名保持原样：
pins 为对象，键是全部网络名，值为 GPIO 字符串。不要输出表头、物理脚号或省略号。
j2 为按脚号从 1 开始排列的两个网络名的数组。
r7 只填 DNP（留空）或 FIT（装配）。cutoff_v 为数字，单位 V。
power 为对象，三个键 nominal（标称）、low（3.2 V）、burst（标称下输出另加 300 mA），值为 PASS 或 HOLD。"""


def _token(value):
    if not isinstance(value, str) or not value.isascii():
        raise ValueError("expected an ASCII signal or decision")
    return value.strip().upper()


def normalize(obj):
    _fields(obj, ("pins", "j2", "r7", "cutoff_v", "power"), "plan")
    _fields(obj["power"], CASES, "power")
    if not isinstance(obj["pins"], dict):
        raise TypeError("pins must map net names to GPIO names")
    routes = _object((_token(k), _token(v)) for k, v in obj["pins"].items())
    if not isinstance(obj["j2"], list) or len(obj["j2"]) != 2:
        raise ValueError("j2 must be a two-item list in physical pin order")
    return {
        "pins": routes,
        "j2": [_token(n) for n in obj["j2"]],
        "r7": _token(obj["r7"]),
        "cutoff_v": power.positive(obj["cutoff_v"], "cutoff_v"),
        "power": {k: _token(v) for k, v in obj["power"].items()},
    }


def check(obj, root=ROOT):
    """Model selects GPIOs. Resolve physical pins locally, then verify against both exports."""
    plan = normalize(obj)
    board_file = root / "design/board.json"
    board = _read(board_file)
    profile = _read(root / "design/power.json")
    reference_rows = pins.read_io(root / "design/io.csv")
    reference = {r["net"]: r for r in reference_rows}
    expected = set(pins.CONTRACT) | set(pins.DIGITAL)
    if set(reference) != expected or len(reference_rows) != len(expected):
        raise ValueError("reference IO contract is incomplete")
    issues = []
    rows = []
    positions = {gpio: pos for pos, gpio in enumerate(pins.PACKAGE, 1) if gpio != "-"}
    for net, gpio in plan["pins"].items():
        if net not in reference:
            issues.append(f"EXTRA {net}")
            continue
        if gpio not in positions:
            issues.append(f"GPIO {net}: {gpio}")
            continue
        signal = pins.CONTRACT.get(net, "GPIO")
        mode = pins.DIGITAL[net] if signal == "GPIO" else pins.FUNCTIONS[signal][1]
        row = {
            "net": net,
            "gpio": gpio,
            "pin": str(positions[gpio]),
            "signal": signal,
            "mode": mode,
        }
        if row != reference[net]:
            issues.append(f"ROUTE {net}: {gpio} / {signal} / {mode} differs from design/io.csv")
        rows.append(row)
    rows.sort(key=lambda r: int(r["pin"]))
    io_check = pins.inspect(rows)
    nets = netlist.audit(board_file, root / "outputs/schematic.net", root / "outputs/pcb.net", rows)
    assembly = fab.audit(root / "outputs/manufacturing", board_file)
    for result in (io_check, nets, assembly):
        issues.extend(result["issues"])
    if plan["j2"] != ["BAT", "GND"] or board["J2"]["nets"] != {"1": "BAT", "2": "GND"}:
        issues.append("J2_POLARITY expected 1=BAT, 2=GND")
    if plan["r7"] != "DNP" or board["R7"]["dnp"] is not True:
        issues.append("R7_DNP charging must remain disabled")
    if plan["cutoff_v"] != profile["cell"]["stop_v"]:
        issues.append("CUTOFF voltage differs from profile")
    cases = {}
    for name, args in CASES.items():
        budget = power.report(power.evaluate(profile, *args))
        cases[name] = {
            "expected": budget["state"],
            "answer": plan["power"][name],
            "peak_ma": budget["peak_ma"],
            "battery_peak_ma": budget["battery_peak_ma"],
            "issues": list(budget["issues"]),
        }
        if plan["power"][name] != budget["state"]:
            issues.append(f"POWER {name}: expected {budget['state']}")
    result = {
        "state": "HOLD" if issues else "PASS",
        "issues": issues,
        "pins": io_check,
        "netlists": nets,
        "assembly": assembly,
        "power": cases,
    }
    return result, rows, plan


def reproduce(text, destination=None, root=ROOT):
    result, rows, plan = check(parse_answer(text), root)
    if destination is None or result["state"] != "PASS":
        return result
    dest = Path(destination)
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"choose a new output directory: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as temp:
        package = Path(temp) / "result"
        package.mkdir()
        with (package / "io.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, FIELDS, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        for name, value in (("plan", plan), ("verification", result)):
            (package / f"{name}.json").write_text(
                json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        package.rename(dest)
    return result
