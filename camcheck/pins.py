"""Check the LQFP100 package, functions and broken-out interfaces."""

import csv
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

# LQFP100 positions. A dash is a reserved, power or dedicated pad here.
PACKAGE = """
PE2 PE3 PE4 PE5 PE6 - PC13 PC14 PC15 -   - PH0 PH1 - PC0 PC1 PC2 PC3 - -
- - PA0 PA1 PA2 PA3 - - PA4 PA5          PA6 PA7 PC4 PC5 PB0 PB1 PB2 PE7 PE8 PE9
PE10 PE11 PE12 PE13 PE14 PE15 PB10 PB11 - -    PB12 PB13 PB14 PB15 PD8 PD9 PD10 PD11 PD12 PD13
PD14 PD15 PC6 PC7 PC8 PC9 PA8 PA9 PA10 PA11  PA12 PA13 - - - PA14 PA15 PC10 PC11 PC12
PD0 PD1 PD2 PD3 PD4 PD5 PD6 PD7 PB3 PB4  PB5 PB6 PB7 - PB8 PB9 PE0 PE1 - -
""".split()
# Only routes used by this camera are whitelisted. OD means GPIO open drain.
FUNCTIONS = {
    "ADC1_IN10": ("PC0", "analog"), "USART2_TX": ("PA2", "AF7"),
    "DCMI_HSYNC": ("PA4", "AF13"), "DCMI_VSYNC": ("PB7", "AF13"),
    "DCMI_PIXCLK": ("PA6", "AF13"), "RCC_MCO_1": ("PA8", "AF0"),
    "SPI1_SCK": ("PA5", "AF5"), "SPI1_MOSI": ("PA7", "AF5"),
    "SPI2_SCK": ("PB13", "AF5"), "SPI2_MISO": ("PB14", "AF5"),
    "SPI2_MOSI": ("PB15", "AF5"), "TIM3_CH3": ("PB0", "AF2"),
    "I2C2_SCL": ("PB10", "OD"), "I2C2_SDA": ("PB11", "OD"),
    "SYS_JTMS-SWDIO": ("PA13", "AF0"), "SYS_JTCK-SWCLK": ("PA14", "AF0"),
    "I2S3_WS": ("PA15", "AF6"), "I2S3_CK": ("PC10", "AF6"), "I2S3_SD": ("PC12", "AF6"),
}
DATA = "PC6 PC7 PC8 PC9 PC11 PB6 PB8 PB9".split()
FUNCTIONS.update({f"DCMI_D{i}": (gpio, "AF13") for i, gpio in enumerate(DATA)})
# Validate the signal name as well as the pin so a D0/D1 swap is caught.
CONTRACT = dict(zip(
    "SYS_SENSE TX HREF VSYNC PCLK MCO LCD_SCK LCD_MOSI SD_SCK SD_MISO SD_MOSI LCD_BL "
    "SIOC SIOD SWDIO SWCLK MIC_WS MIC_CK MIC_SD D0 D1 D2 D3 D4 D5 D6 D7".split(),
    FUNCTIONS, strict=True))
DIGITAL = {
    "PG_N": "input", "LCD_RST": "output", "LCD_DC": "output", "LCD_CS": "output",
    "BOOT1": "strap", "SD_CS": "output", "SD_CD": "input", "CAM_RST": "OD",
    "LED_REC": "output", "KEY_REC": "input", "KEY_MODE": "input",
}


def read_io(path):
    with Path(path).open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def st_routes(path):
    root = ET.parse(path).getroot()
    if root.get("Package") != "LQFP100" or not root.get("RefName", "").startswith("STM32F407V"):
        raise ValueError("expected ST STM32F407V LQFP100 pin data")
    return {(pin.get("Name", "").split("-")[0], int(pin.get("Position")), sig.get("Name"))
            for pin in root.findall("{*}Pin") for sig in pin.findall("{*}Signal")}


def inspect(rows, xml=None):
    issues = []
    official = st_routes(xml) if xml else None
    for field in ("net", "gpio", "pin"):
        for value, count in Counter(r[field] for r in rows).items():
            if count > 1:
                issues.append(f"CONFLICT {field}={value} x{count}")
    missing = (set(CONTRACT) | set(DIGITAL)) - {r["net"] for r in rows}
    issues.extend(f"MISSING {n}" for n in sorted(missing))
    for row in rows:
        net, gpio, pin, signal, mode = (row[x] for x in ("net", "gpio", "pin", "signal", "mode"))
        pos = int(pin)
        if not 1 <= pos <= len(PACKAGE) or gpio == "-" or PACKAGE[pos - 1] != gpio:
            issues.append(f"PACKAGE {net}: {gpio} at {pin}")
        if net in DIGITAL:
            valid = signal == "GPIO" and mode == DIGITAL[net] and (net != "BOOT1" or gpio == "PB2")
        else:
            valid = CONTRACT.get(net) == signal and FUNCTIONS.get(signal) == (gpio, mode)
        if not valid:
            issues.append(f"FUNCTION {net}: {gpio} {signal} {mode}")
        if official is not None and (gpio, pos, signal) not in official:
            issues.append(f"ST_XML {net}: {gpio} {signal} {pin}")
    return {"state": "HOLD" if issues else "PASS", "assigned": len(rows),
            "st_xml": official is not None, "issues": issues}
