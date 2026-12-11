"""Bill of materials (spec 013): group the 012 per-part data into lines, and write it as CSV.

Plain data only: no build123d import.
"""

import csv
import io
import os
import tempfile
from pathlib import Path

CSV_COLUMNS = ("item", "name", "kind", "qty", "material", "mass_each_g", "mass_g", "parts", "note")


def lines(parts: list, masses: dict | None = None) -> list:
    """R1: parts are the run_model part rows in build order (with the 012 fields and `standard`). masses: optional
    {part: full-precision grams}; when left out the rounded mass_g values are summed."""
    groups: dict = {}
    for p in parts:
        name = p.get("label") or p.get("standard") or p["name"]
        groups.setdefault((p.get("kind"), name, p.get("material")), []).append(p)
    out = []
    for (kind, name, material), members in groups.items():
        known = [m["mass_g"] for m in members if m.get("mass_g") is not None]
        complete = len(known) == len(members)
        raw = [(masses or {}).get(m["name"], m.get("mass_g")) for m in members]
        notes = list(dict.fromkeys(m["note"] for m in members if m.get("note")))
        out.append({
            "name": name, "kind": kind, "qty": len(members), "material": material,
            "parts": [m["name"] for m in members],
            "mass_each_g": known[0] if complete and len(set(known)) == 1 else None,
            "mass_g": round(sum(raw), 1) if complete else None,
            "note": " / ".join(notes) or None,
        })
    out.sort(key=lambda line: (line["kind"] != "printed", line["name"].casefold(), line["name"]))
    return [{"item": i, **line} for i, line in enumerate(out, 1)]


def to_csv(rows: list) -> str:
    """R5: RFC 4180 quoting, \\r\\n line ends, a null as an empty cell, the parts joined with ";"."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow(["" if r[c] is None else ";".join(r[c]) if c == "parts" else r[c] for c in CSV_COLUMNS])
    return buf.getvalue()


def write_csv(rows: list, path: Path) -> None:
    """Atomic: a temp file in the same folder, then os.replace."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".instacad-bom-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(to_csv(rows))
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
