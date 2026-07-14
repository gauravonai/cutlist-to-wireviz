"""
cutlist_to_grid_diagram.py

Reads a raw OEM-style cutlist (.txt, space-separated tokens, no reliable
line breaks) and produces a perimeter-grid SVG diagram:
  - regular connectors placed around the 4 sides
  - splices (pin == "S") placed in the interior as amber diamonds
  - direct connector-to-connector wires drawn as orthogonal lines with
    lane-resolved routing (avoids parallel-overlap where possible)
  - splice connections rendered as tag-labeled stubs, not drawn across
    the page

USAGE:
    python cutlist_to_grid_diagram.py real_cutlist.txt real_output.svg

Then open real_output.svg directly in any web browser.
"""

import re
import sys
import math

# ---------------------------------------------------------------------
# PART 1: cutlist parsing (same token-stream parser as before)
# ---------------------------------------------------------------------

WIRE_OR_TERM_PN = re.compile(r"^\d{3,6}/\d{3,6}$")


def parse_record(tokens, i):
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
    while i < len(tokens) and WIRE_OR_TERM_PN.match(tokens[i]):
        i += 1  # skip from-terminal part numbers

    to_desig = tokens[i]; i += 1
    to_pin = tokens[i]; i += 1
    while i < len(tokens) and WIRE_OR_TERM_PN.match(tokens[i]):
        i += 1  # skip to-terminal part numbers

    length = tokens[i]; i += 1

    record = {
        "tag": tag, "colour": colour, "csa": csa,
        "from_desig": from_desig, "from_pin": from_pin,
        "to_desig": to_desig, "to_pin": to_pin, "length": length,
    }
    return record, i


def parse_cutlist(path):
    with open(path, encoding="utf-8") as f:
        content = f.read()
    tokens = content.split()
    rows = []
    i = 0
    record_num = 0
    try:
        while i < len(tokens):
            record_num += 1
            record, i = parse_record(tokens, i)
            rows.append(record)
    except IndexError:
        print(f"WARNING: stopped at record #{record_num} (token {i}) -- "
              f"{len(rows)} wire(s) parsed successfully before that. "
              f"Tell me the record number, not the data, if this happens.")
    return rows


# ---------------------------------------------------------------------
# PART 2: convert parsed rows into grid-layout inputs
# ---------------------------------------------------------------------

def build_grid_inputs(rows):
    splice_desigs = set()
    for r in rows:
        if r["from_pin"] == "S":
            splice_desigs.add(r["from_desig"])
        if r["to_pin"] == "S":
            splice_desigs.add(r["to_desig"])

    regular_set = set()
    direct_wires, splice_wires, splice_to_splice_wires = [], [], []

    for r in rows:
        frm, to = r["from_desig"], r["to_desig"]
        frm_is_splice = frm in splice_desigs
        to_is_splice = to in splice_desigs

        if not frm_is_splice:
            regular_set.add(frm)
        if not to_is_splice:
            regular_set.add(to)

        if frm_is_splice and to_is_splice:
            splice_to_splice_wires.append((r["tag"], frm, to, r["colour"], r["csa"]))
        elif frm_is_splice and not to_is_splice:
            splice_wires.append((r["tag"], frm, to, r["colour"], r["csa"]))
        elif to_is_splice and not frm_is_splice:
            splice_wires.append((r["tag"], to, frm, r["colour"], r["csa"]))
        else:
            direct_wires.append((r["tag"], frm, to, r["colour"], r["csa"]))

    return sorted(regular_set), sorted(splice_desigs), direct_wires, splice_wires, splice_to_splice_wires


# ---------------------------------------------------------------------
# PART 3: grid layout engine (same as grid_layout_v2.py)
# ---------------------------------------------------------------------

def disp(name):
    return name.replace("_DEMO", "").lstrip("-")


def order_by_adjacency(connectors, direct_wires):
    adj = {c: [] for c in connectors}
    for tag, frm, to, color, gauge in direct_wires:
        adj[frm].append(to)
        adj[to].append(frm)
    ordered, remaining, placed = [], connectors[:], set()
    while remaining:
        start = max(remaining, key=lambda c: len(adj[c]))
        chain = [start]; placed.add(start); remaining.remove(start)
        cur = start
        while True:
            nxt = next((n for n in adj[cur] if n not in placed), None)
            if nxt is None:
                break
            chain.append(nxt); placed.add(nxt); remaining.remove(nxt)
            cur = nxt
        ordered.extend(chain)
    return ordered


def assign_perimeter_positions(ordered, margin, box_w, box_h, gap):
    n = len(ordered)
    per_side = math.ceil(n / 4) if n else 1
    sides = [ordered[i:i + per_side] for i in range(0, n, per_side)]
    while len(sides) < 4:
        sides.append([])
    top, right, bottom, left = sides[0], sides[1], sides[2], sides[3]

    corner_x = box_w + gap
    corner_y = box_h + gap
    row_span = max(len(top), len(bottom), 1) * (box_w + gap)
    col_span = max(len(left), len(right), 1) * (box_h + gap)
    canvas_w = margin * 2 + 2 * corner_x + row_span
    canvas_h = margin * 2 + 2 * corner_y + col_span

    pos, side_of = {}, {}
    x0 = margin + corner_x
    y0 = margin + corner_y
    for i, c in enumerate(top):
        pos[c] = (x0 + i * (box_w + gap), margin); side_of[c] = "top"
    for i, c in enumerate(right):
        pos[c] = (canvas_w - margin - box_w, y0 + i * (box_h + gap)); side_of[c] = "right"
    for i, c in enumerate(reversed(bottom)):
        pos[c] = (x0 + i * (box_w + gap), canvas_h - margin - box_h); side_of[c] = "bottom"
    for i, c in enumerate(reversed(left)):
        pos[c] = (margin, canvas_h - margin - corner_y - box_h - i * (box_h + gap)); side_of[c] = "left"
    return pos, side_of, canvas_w, canvas_h


def assign_splice_positions(splices, canvas_w, canvas_h, box_w, box_h, perimeter_margin, perimeter_box_h):
    clearance = perimeter_margin + perimeter_box_h + 40
    inner_w = canvas_w - 2 * clearance
    inner_h = canvas_h - 2 * clearance
    n = max(len(splices), 1)
    cols = max(1, math.ceil(math.sqrt(n)))
    rows = math.ceil(n / cols)
    spacing_x = min(160, inner_w / max(cols, 1))
    spacing_y = min(110, inner_h / max(rows, 1))
    start_x = canvas_w / 2 - (cols - 1) * spacing_x / 2
    start_y = canvas_h / 2 - (rows - 1) * spacing_y / 2
    pos = {}
    for i, s in enumerate(splices):
        row, col = divmod(i, cols)
        pos[s] = (start_x + col * spacing_x - box_w / 2, start_y + row * spacing_y - box_h / 2)
    return pos


def exit_point(x, y, w, h, side):
    return {"top": (x + w / 2, y), "bottom": (x + w / 2, y + h),
            "left": (x, y + h / 2), "right": (x + w, y + h / 2)}[side]


def resolve_trunk_lanes(trunk_candidates, fixed_obstacles=None, min_separation=14, lane_pitch=16):
    placed = [(o["coord"], o["start"], o["end"]) for o in (fixed_obstacles or [])]
    resolved = {}
    for t in sorted(trunk_candidates, key=lambda t: t["coord"]):
        attempt = t["coord"]
        while True:
            conflict = any(not (t["end"] < s2 or t["start"] > e2) and abs(attempt - c2) < min_separation
                            for (c2, s2, e2) in placed)
            if not conflict:
                break
            attempt += lane_pitch
        placed.append((attempt, t["start"], t["end"]))
        resolved[t["key"]] = attempt
    return resolved


def build_svg(regular_connectors, splices, direct_wires, splice_wires, splice_to_splice_wires,
              box_w=140, box_h=60, gap=45, margin=110):
    ordered = order_by_adjacency(regular_connectors, direct_wires)
    pos, side_of, canvas_w, canvas_h = assign_perimeter_positions(ordered, margin, box_w, box_h, gap)
    splice_pos = assign_splice_positions(splices, canvas_w, canvas_h, 80, 44, margin, box_h)

    wire_geometry = []
    h_trunk_candidates, v_trunk_candidates = [], []
    for idx, (tag, frm, to, color, gauge) in enumerate(direct_wires):
        x1, y1 = pos[frm]; x2, y2 = pos[to]
        p1 = exit_point(x1, y1, box_w, box_h, side_of[frm])
        p2 = exit_point(x2, y2, box_w, box_h, side_of[to])
        s1, s2 = side_of[frm], side_of[to]
        if s1 in ("top", "bottom") and s2 in ("top", "bottom"):
            orientation = "h"
            h_trunk_candidates.append({"coord": (p1[1] + p2[1]) / 2,
                                        "start": min(p1[0], p2[0]), "end": max(p1[0], p2[0]), "key": idx})
        elif s1 in ("left", "right") and s2 in ("left", "right"):
            orientation = "v"
            v_trunk_candidates.append({"coord": (p1[0] + p2[0]) / 2,
                                        "start": min(p1[1], p2[1]), "end": max(p1[1], p2[1]), "key": idx})
        else:
            orientation = "mixed"
            v_trunk_candidates.append({"coord": p1[0],
                                        "start": min(p1[1], p2[1]), "end": max(p1[1], p2[1]), "key": idx})
        wire_geometry.append((tag, p1, p2, s1, s2, orientation))

    h_resolved = {t["key"]: t["coord"] for t in h_trunk_candidates}
    v_resolved = {t["key"]: t["coord"] for t in v_trunk_candidates}
    for _ in range(6):
        v_leg_obstacles = []
        for idx, (tag, p1, p2, s1, s2, orientation) in enumerate(wire_geometry):
            if orientation in ("v", "mixed"):
                lane = v_resolved[idx]
                v_leg_obstacles.append({"coord": p1[1], "start": min(p1[0], lane), "end": max(p1[0], lane)})
                v_leg_obstacles.append({"coord": p2[1], "start": min(p2[0], lane), "end": max(p2[0], lane)})
        new_h_resolved = resolve_trunk_lanes(h_trunk_candidates, fixed_obstacles=v_leg_obstacles)

        h_leg_obstacles = []
        for idx, (tag, p1, p2, s1, s2, orientation) in enumerate(wire_geometry):
            if orientation == "h":
                my = new_h_resolved[idx]
                h_leg_obstacles.append({"coord": p1[0], "start": min(p1[1], my), "end": max(p1[1], my)})
                h_leg_obstacles.append({"coord": p2[0], "start": min(p2[1], my), "end": max(p2[1], my)})
        new_v_resolved = resolve_trunk_lanes(v_trunk_candidates, fixed_obstacles=h_leg_obstacles)

        if new_h_resolved == h_resolved and new_v_resolved == v_resolved:
            h_resolved, v_resolved = new_h_resolved, new_v_resolved
            break
        h_resolved, v_resolved = new_h_resolved, new_v_resolved

    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {canvas_w} {canvas_h}" '
           f'font-family="Arial" font-size="11">',
           f'<rect width="{canvas_w}" height="{canvas_h}" fill="white"/>',
           '<g font-size="10">'
           '<line x1="20" y1="20" x2="50" y2="20" stroke="#444" stroke-width="1.5"/>'
           '<text x="56" y="24">Direct wire (drawn)</text>'
           '<line x1="20" y1="38" x2="50" y2="38" stroke="#a33" stroke-width="1.5"/>'
           '<text x="56" y="42">Splice connection (tag-matched, not drawn)</text></g>']

    for idx, (tag, p1, p2, s1, s2, orientation) in enumerate(wire_geometry):
        x1, y1 = p1; x2, y2 = p2
        if orientation == "h":
            my = h_resolved[idx]
            path = f"M {x1},{y1} L {x1},{my} L {x2},{my} L {x2},{y2}"
        elif orientation == "v":
            mx = v_resolved[idx]
            path = f"M {x1},{y1} L {mx},{y1} L {mx},{y2} L {x2},{y2}"
        else:
            lane_x = v_resolved[idx]
            path = f"M {x1},{y1} L {lane_x},{y1} L {lane_x},{y2} L {x2},{y2}"
        svg.append(f'<path d="{path}" stroke="#444" stroke-width="1.5" fill="none"/>')
        svg.append(f'<circle cx="{x1}" cy="{y1}" r="2.5" fill="#444"/>')
        svg.append(f'<circle cx="{x2}" cy="{y2}" r="2.5" fill="#444"/>')
        mx_lbl, my_lbl = (x1 + x2) / 2, (y1 + y2) / 2
        label_dy = -8 if s1 in ("top",) else 12
        svg.append(f'<rect x="{mx_lbl-16}" y="{my_lbl+label_dy-10}" width="32" height="12" fill="white" opacity="0.85"/>')
        svg.append(f'<text x="{mx_lbl}" y="{my_lbl+label_dy}" font-size="9" fill="#444" text-anchor="middle">{tag}</text>')

    splice_tags = {s: [] for s in splices}
    for tag, splice, conn, color, gauge in splice_wires:
        splice_tags[splice].append(tag)
        x, y = pos[conn]
        side = side_of[conn]
        stub_x, stub_y = exit_point(x, y, box_w, box_h, side)
        dx, dy = {"top": (0, -18), "bottom": (0, 18), "left": (-18, 0), "right": (18, 0)}[side]
        lx, ly = stub_x + dx, stub_y + dy
        svg.append(f'<line x1="{stub_x}" y1="{stub_y}" x2="{lx}" y2="{ly}" stroke="#a33" stroke-width="1.5"/>')
        svg.append(f'<circle cx="{stub_x}" cy="{stub_y}" r="2.5" fill="#a33"/>')
        anchor = {"top": "middle", "bottom": "middle", "left": "end", "right": "start"}[side]
        text_y = ly + (10 if side == "bottom" else (-4 if side == "top" else 3))
        svg.append(f'<text x="{lx}" y="{text_y}" font-size="8" fill="#a33" text-anchor="{anchor}">{tag}->{disp(splice)}</text>')

    for tag, s1n, s2n, color, gauge in splice_to_splice_wires:
        x1, y1 = splice_pos[s1n]; x2, y2 = splice_pos[s2n]
        cx1, cy1 = x1 + 40, y1 + 22
        cx2, cy2 = x2 + 40, y2 + 22
        svg.append(f'<line x1="{cx1}" y1="{cy1}" x2="{cx2}" y2="{cy2}" '
                    f'stroke="#a33" stroke-width="1.5" stroke-dasharray="4,3"/>')
        mx, my = (cx1 + cx2) / 2, (cy1 + cy2) / 2
        svg.append(f'<rect x="{mx-16}" y="{my-10}" width="32" height="12" fill="white" opacity="0.85"/>')
        svg.append(f'<text x="{mx}" y="{my}" font-size="8" fill="#a33" text-anchor="middle">{tag}</text>')

    for c in regular_connectors:
        x, y = pos[c]
        svg.append(f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" fill="#fff" stroke="black" stroke-width="1.2"/>')
        svg.append(f'<text x="{x+box_w/2}" y="{y+box_h/2}" text-anchor="middle" dominant-baseline="middle" font-weight="bold">{disp(c)}</text>')

    for s in splices:
        x, y = splice_pos[s]
        w, h = 80, 44
        cx, cy = x + w / 2, y + h / 2
        points = f"{cx},{y} {x+w},{cy} {cx},{y+h} {x},{cy}"
        svg.append(f'<polygon points="{points}" fill="#ffe9b3" stroke="#a33" stroke-width="1.5"/>')
        svg.append(f'<text x="{cx}" y="{cy-3}" text-anchor="middle" font-weight="bold" fill="#a33">{disp(s)}</text>')
        svg.append(f'<text x="{cx}" y="{cy+11}" text-anchor="middle" font-size="8" fill="#a33">({len(splice_tags[s])} tags)</text>')

    svg.append('</svg>')
    return "\n".join(svg), canvas_w, canvas_h


# ---------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------

def main():
    if len(sys.argv) != 3:
        print("USAGE: python grid_diagram_experimental.py <input.txt> <output.svg>")
        sys.exit(1)

    rows = parse_cutlist(sys.argv[1])
    regular, splices, direct_wires, splice_wires, splice_to_splice_wires = build_grid_inputs(rows)
    print(f"Parsed {len(rows)} wires -> {len(regular)} regular connectors, "
          f"{len(splices)} splices, {len(direct_wires)} direct wires, "
          f"{len(splice_wires)} splice-stub wires, "
          f"{len(splice_to_splice_wires)} splice-to-splice wires.")

    svg, w, h = build_svg(regular, splices, direct_wires, splice_wires, splice_to_splice_wires)
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        f.write(svg)
    print(f"Wrote {sys.argv[2]} (canvas {w:.0f}x{h:.0f}px)")
    print(f"Open it in any web browser to view.")


if __name__ == "__main__":
    main()
