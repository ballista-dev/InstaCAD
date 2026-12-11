"""Material densities for the weight estimate (spec 012 R2). Plain data: no build123d import.

Each density is (g/cm³, source_id). The sources are listed in SOURCES and in docs/MODEL_FORMAT.md.
"""

DEFAULT = "PLA"

DENSITY = {
    "PLA": (1.24, "M1"),
    "PETG": (1.27, "M2"),
    "ABS": (1.04, "M3"),
    "ASA": (1.07, "M4"),
    "TPU": (1.25, "M5"),
    "PA12": (1.01, "M6"),
    "PC": (1.19, "M7"),
    "aluminium": (2.70, "M8"),
    "steel": (7.85, "M9"),
}

# Read 2026-10-24. M8 and M9 are secondary sources (no handbook page could be reached).
SOURCES = {
    "M1": "Prusament PLA TDS, Density 1.24 g/cm3 (ISO 1183)",
    "M2": "Prusament PETG TDS, Density 1.27 g/cm3 (ISO 1183)",
    "M3": "Polymaker PolyLite ABS TDS V5.6, 1.04 g/cm3 at 23 C (ISO 1183)",
    "M4": "Prusament ASA TDS 2024, Density 1.07 g/cm3 (ISO 1183)",
    "M5": "Prusament TPU 95A TDS, Density 1.25 g/cm3 (ISO 1183)",
    "M6": "Arkema Rilsamid AMNO MED TDS (PA12 resin), 1.01 g/cm3 (ISO 1183-1)",
    "M7": "Polymaker PolyLite PC TDS, 1.19 g/cm3 at 23 C (ISO 1183)",
    "M8": "Protolabs aluminium 6061-T651/T6 data sheet, 2.70 Mg/m3 (secondary)",
    "M9": "eurocodeapplied.com, EN 1993-1-1 3.2.6 steel 7850 kg/m3 (secondary)",
}


def resolve_default(value) -> tuple[str, str | None]:
    """The default material from printer.json `default_material`: (name, warning or None).
    Missing gives PLA; a value that is not a name in DENSITY (case-sensitive) gives PLA and a warning."""
    if value is None:
        return DEFAULT, None
    if isinstance(value, str) and value in DENSITY:
        return value, None
    return DEFAULT, (f"default_material {value!r} is not one of {', '.join(DENSITY)}; using {DEFAULT}")
