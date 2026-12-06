"""Reads config/dejavu.yaml (flat `key: value` lines; no YAML library needed)."""

from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "config" / "dejavu.yaml"


def _value(text):
    text = text.strip()
    if "," in text:
        return [_value(x) for x in text.split(",")]
    for cast in (int, float):
        try:
            return cast(text)
        except ValueError:
            pass
    return text


def load(path=PATH):
    out = {}
    for line in Path(path).read_text().splitlines():
        line = line.split("#", 1)[0].rstrip()
        if ":" in line:
            key, val = line.split(":", 1)
            out[key.strip()] = _value(val)
    return out
