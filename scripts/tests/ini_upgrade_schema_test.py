#!/usr/bin/env python3
"""Check the canonical INI against the runtime persistence contract."""

from __future__ import annotations

import configparser
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CURRENT_INI = ROOT / "config" / "wsprrypi.ini"


def require(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def parse_ini(text: str) -> configparser.ConfigParser:
    data = configparser.ConfigParser(interpolation=None, inline_comment_prefixes=(";", "#"))
    data.optionxform = str
    data.read_string(text)
    return data


def check_persistent_schema(current: str) -> None:
    """Use the runtime persistence allowlist, including its dynamic key sets."""
    source = (ROOT / "src/config_handler.cpp").read_text(encoding="utf-8")
    allowlist = source.split("const bool persist_key =", 1)[1].split("if (!persist_key)", 1)[0]
    sections = list(re.finditer(r'section_name == "([^"]+)"', allowlist))
    required = {}
    for index, section in enumerate(sections):
        end = sections[index + 1].start() if index + 1 < len(sections) else len(allowlist)
        required[section[1]] = set(re.findall(r'key == "([^"]+)"', allowlist[section.end():end]))
    bands = source.split("kHamBandJsonKeys =", 1)[1].split("}};", 1)[0]
    required["Band GPIO"] = {key for band in re.findall(r'"([^"]+)"', bands)
                            for key in (band, f"{band} Active High")}
    stock = parse_ini(current)
    missing = [(section, key) for section, keys in required.items() for key in sorted(keys)
               if not stock.has_option(section, key)]
    require(not missing, f"stock INI omits runtime-persisted settings: {missing}")


def main() -> None:
    current = CURRENT_INI.read_text(encoding="utf-8")
    check_persistent_schema(current)
    require("\n22m =" not in current, "current INI still contains 22m")
    require(
        "\n22m Active High =" not in current,
        "current INI still contains 22m Active High",
    )
    require(
        current.count("RP1 Drive mA = 2") == 1,
        "current INI must declare the canonical RP1 drive default exactly once",
    )

    print("Canonical INI schema: PASS")


if __name__ == "__main__":
    main()
