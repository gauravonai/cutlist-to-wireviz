"""
raw_cutlist_to_wireviz.py

Parses a RAW, space-separated cutlist export (one wire per line, tokens
separated by whitespace, NOT a clean CSV) into WireViz YAML.

Handles the messy real-world structure:
  - Colour can be one or two words ("Yellow", "Bare Wire")
  - Wire part number (NNNN/NNNN pattern) is OPTIONAL — absent for some
    cable references (e.g. -MC02_xxx)
  - Terminal part numbers (also NNNN/NNNN pattern) appear 0, 1, or 2
    times after a pin, depending on the connector
  - Splices are recognized by pin == "S" (a common OEM cutlist convention)

USAGE:
    python raw_cutlist_to_wireviz.py input.txt output.yml

Then render with:
    wireviz output.yml
"""

import re
import sys

WIRE_OR_TERM_PN = re.compile(r"^\d{3,6}/\d{3,6}$")

# WireViz recognizes IEC-standard 2-letter color codes. Map common color
# words to them; anything not in this list is passed through as-is (WireViz
# will still render it, just without the standard color styling/legend).
COLOR_MAP = {
    "YELLOW": "YE", "GREEN": "GN", "RED": "RD", "BLACK": "BK",
    "WHITE": "WH", "BLUE": "BU", "BROWN": "BN", "ORANGE": "OG",
    "VIOLET": "VT", "PURPLE": "VT", "GREY": "GY", "GRAY": "GY", "PINK": "PK",
    "BARE": "CU",  # bare/uninsulated conductor -> WireViz's copper color code
}


def to_wireviz_color(colour_text):
    first_word = colour_text.split()[0].upper() if colour_text else ""
    return COLOR_MAP.get(first_word, colour_text)  # fallback: pass through raw


def parse_record(tokens, i):
    """Parse ONE wire record starting at token index i.
    Returns (record_dict, next_index). Works on a flat token stream —
    does not assume one record per line, since real exports often lose
    line breaks when copied out of a report or PDF."""
    tag = tokens[i]; i += 1

    colour_words = []
    while i < len(tokens) and not re.match(r"^\d", tokens[i]):
        colour_words.append(tokens[i]); i += 1
    colour = " ".join(colour_words)

    csa_value = tokens[i]; i += 1
    csa_unit = ""
    if i < len(tokens) and "mm" in tokens[i]:
        csa_unit = tokens[i]; i += 1
    csa = f"{csa_value} {csa_unit}".strip()

    number = tokens[i]; i += 1
    cable_ref = tokens[i]; i += 1

    wire_pn = None
    if i < len(tokens) and WIRE_OR_TERM_PN.match(tokens[i]):
        wire_pn = tokens[i]; i += 1

    from_desig = tokens[i]; i += 1
    from_pin = tokens[i]; i += 1
    from_terms = []
    while i < len(tokens) and WIRE_OR_TERM_PN.match(tokens[i]):
        from_terms.append(tokens[i]); i += 1

    to_desig = tokens[i]; i += 1
    to_pin = tokens[i]; i += 1
    to_terms = []
    # This loop naturally stops at the length value, since length is a
    # plain integer (no '/') and will never match WIRE_OR_TERM_PN.
    while i < len(tokens) and WIRE_OR_TERM_PN.match(tokens[i]):
        to_terms.append(tokens[i]); i += 1

    length = tokens[i]; i += 1

    record = {
        "tag": tag, "colour": colour, "csa": csa, "number": number,
        "cable_ref": cable_ref, "wire_pn": wire_pn,
        "from_desig": from_desig, "from_pin": from_pin, "from_terms": from_terms,
        "to_desig": to_desig, "to_pin": to_pin, "to_terms": to_terms,
        "length": length,
    }
    return record, i


def normalize_pin(p):
    p = str(p).strip()
    try:
        return int(p)
    except ValueError:
        return p  # keeps 'S', 'A', 'B', etc. as-is


def is_splice(rows_for_designator):
    return any(r["pin"] == "S" for r in rows_for_designator)


def build_and_write(rows, out_path):
    connectors = {}   # designation -> list of {"pin":..., "raw_row":...}
    cable_groups = {}  # (from, to) -> list of parsed rows

    for r in rows:
        connectors.setdefault(r["from_desig"], []).append({"pin": r["from_pin"]})
        connectors.setdefault(r["to_desig"], []).append({"pin": r["to_pin"]})
        # Group by (from, to, gauge) — NOT just (from, to). WireViz requires
        # every wire within one cable object to share the same gauge, so a
        # connector pair carrying mixed gauges becomes multiple parallel
        # cable segments instead of one cable with an invalid blended gauge.
        gauge_key = r["csa"].strip()
        cable_groups.setdefault((r["from_desig"], r["to_desig"], gauge_key), []).append(r)

    lines = ["metadata:", "  title: Auto-generated from raw cutlist", "",
             "connectors:"]
    for desig, entries in connectors.items():
        pins = []
        seen = set()
        for e in entries:
            p = normalize_pin(e["pin"])
            if p not in seen:
                seen.add(p)
                pins.append(p)
        try:
            pins = sorted(pins, key=lambda x: (isinstance(x, str), x))
        except TypeError:
            pass
        lines.append(f"  {desig}:")
        lines.append(f"    pins: {pins!r}")
        if is_splice(entries):
            lines.append("    notes: Splice")

    lines.append("")
    lines.append("cables:")
    cable_names = {}
    for idx, (key, group_rows) in enumerate(cable_groups.items(), start=1):
        cname = f"W{idx}"
        cable_names[key] = cname
        colors = [to_wireviz_color(r["colour"]) for r in group_rows]
        gauge = key[2].replace("mm²", "mm2")  # guaranteed uniform by grouping key
        lengths = [int(r["length"]) for r in group_rows if r["length"].isdigit()]
        length_m = round(max(lengths) / 1000, 2) if lengths else None
        lines.append(f"  {cname}:")
        lines.append(f"    wirecount: {len(group_rows)}")
        lines.append(f"    colors: {colors!r}")
        lines.append(f"    gauge: {gauge}")
        if length_m:
            lines.append(f"    length: {length_m}")

    lines.append("")
    lines.append("connections:")
    for key, group_rows in cable_groups.items():
        frm, to, _gauge = key
        cname = cable_names[key]
        from_pins = [normalize_pin(r["from_pin"]) for r in group_rows]
        to_pins = [normalize_pin(r["to_pin"]) for r in group_rows]
        lines.append("  -")
        lines.append(f"    - {frm}: {from_pins!r}")
        lines.append(f"    - {cname}: {list(range(1, len(group_rows)+1))!r}")
        lines.append(f"    - {to}: {to_pins!r}")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print(f"Wrote {out_path} — {len(connectors)} connectors, "
          f"{len(cable_groups)} cable groups, {len(rows)} wires total.")


def main():
    if len(sys.argv) != 3:
        print("Usage: python raw_cutlist_to_wireviz.py <input.txt> <output.yml>")
        sys.exit(1)

    with open(sys.argv[1], encoding="utf-8") as f:
        content = f.read()

    tokens = content.split()  # ignores line breaks entirely — robust to
                               # pasted text that lost its line structure

    rows = []
    i = 0
    record_num = 0
    try:
        while i < len(tokens):
            record_num += 1
            record, i = parse_record(tokens, i)
            rows.append(record)
    except IndexError:
        print(f"WARNING: ran out of tokens while parsing record #{record_num} "
              f"(starting near token {i}). Everything before this parsed "
              f"successfully — {len(rows)} wire(s) recovered. This usually "
              f"means one record doesn't match the expected token pattern "
              f"(e.g. an extra or missing field). Tell me the record NUMBER "
              f"and I can adjust the parser — no need to paste the actual data.")

    build_and_write(rows, sys.argv[2])


if __name__ == "__main__":
    main()
