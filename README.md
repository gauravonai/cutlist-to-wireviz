# cutlist-to-wireviz

Convert a raw, real-world wiring harness cutlist export into a proper
[WireViz](https://github.com/wireviz/WireViz) diagram — automatically
generating a wiring diagram, an interactive HTML view, and a bill of
materials from a plain-text cutlist.

## Why this exists

Most cutlist exports (from CAD tools, reports, or PDFs) are **not** clean,
column-aligned CSV files. They're messy: fields with a variable number of
terminal part numbers, colours that are sometimes one word and sometimes
two ("Yellow" vs "Bare Wire"), wire part numbers that are sometimes
missing entirely, and — very commonly — no reliable line breaks between
records once the text has been copied out of a report or PDF.

This tool parses that mess directly, with no manual reformatting required,
and turns it into valid WireViz YAML.

## ⚠️ Before you use this on real data

**Never commit a real cutlist, real part numbers, or real company/product
names to this repository or any public repository.** This tool is
designed to run entirely on your own machine — your data never needs to
leave it. The `.gitignore` in this repo already excludes common patterns
(`*_real*`, `real_*`, `*.private.*`) as a safety net, but that is not a
substitute for checking yourself before every commit. If you fork this
repo for your own use, keep your real cutlist files **outside** the
repo folder, or in a path covered by `.gitignore`.

## What's in this repo

| File | What it does |
|---|---|
| `cutlist_to_yaml.py` | **Main tool.** Parses a raw cutlist `.txt` and produces WireViz-compatible YAML. |
| `examples/demo_cutlist.txt` | Fully synthetic example cutlist (fake part numbers, fake designators) — safe to run, safe to share. |
| `grid_diagram_experimental.py` | Experimental alternate renderer: places connectors around a perimeter grid with splices in the interior, rendering splice connections as tag-matched labels instead of drawn lines. Works, but layout quality at scale is still a research prototype — read the code comments before relying on it. |

## Installation

You need three things: Python, Graphviz, and the WireViz package.

**1. Python** — [python.org/downloads](https://python.org/downloads). During
install, check **"Add python.exe to PATH."**

**2. Graphviz** — simplest route, if you have `winget` (built into modern
Windows):
```
winget install graphviz
```
Alternative: download the installer directly from
[graphviz.org/download](https://graphviz.org/download/) and make sure to
select **"Add Graphviz to the system PATH"** during setup.

Verify: open a **new** terminal window and run `dot -V` — you should see a
version number.

**3. WireViz**
```
pip install wireviz
```
Verify: `wireviz --version`

## Usage

```
python cutlist_to_yaml.py your_cutlist.txt output.yml
wireviz output.yml
```

That produces `output.html`, `output.png`, `output.svg`, and
`output.bom.tsv` in the same folder. Open the `.html` file in a browser —
it shows the diagram and the bill of materials together.

### Try it on the safe demo data first

```
python cutlist_to_yaml.py examples/demo_cutlist.txt demo_out.yml
wireviz demo_out.yml
```

If that produces four output files without errors, your setup is
confirmed working before you point it at anything real.

## Expected input format

One or more wire records, space-separated, in this token order:

```
TAG COLOUR CSA_VALUE mm² NUMBER CABLE_REF [WIRE_PN] FROM_DESIGNATOR FROM_PIN [FROM_TERMINAL_PN...] TO_DESIGNATOR TO_PIN [TO_TERMINAL_PN...] LENGTH
```

- `COLOUR` can be one word (`Yellow`) or two (`Bare Wire`).
- `WIRE_PN` and terminal part numbers are **optional** and are detected by
  pattern (digits/digits, e.g. `1234/5678`) — the parser figures out
  whether they're present, you don't need to mark this.
- **Line breaks don't matter.** The parser treats the whole file as one
  continuous stream of tokens, so it doesn't matter if your source lost
  its line structure when you copied it out of a report or PDF.
- **Splices** are identified by a pin value of exactly `S` — not by
  naming convention, so this works regardless of what your splices are
  called (`-S1`, `-SPL4`, `-J12`, anything).

## Troubleshooting

This section exists because every one of these was hit and fixed during
real development — not hypothetical edge cases.

**`Cable Wxx gauge=MIXED - Gauge must be a number...`**
Two wires between the same connector pair have different gauges. Fixed
in this version by grouping cables by `(from, to, gauge)` instead of just
`(from, to)` — if you're seeing this, you're on an old version of the
script.

**`Unknown color name: Ba in input: Bare Wire`** (repeated, one per
character pair)
WireViz doesn't have a built-in code for bare/uninsulated wire. This
version maps `"Bare"` → `CU` (WireViz's copper colour code) automatically.
If you see other unmapped colour names, add them to the `COLOR_MAP` dict
near the top of `cutlist_to_yaml.py`.

**`File does not exist: output.yml`**
The conversion step didn't actually run before you ran `wireviz` — most
often because you're in a different folder than you think. Run `dir`
(Windows) to confirm the file is actually present before re-running
`wireviz`.

**`Expected a dict as top-level YAML input, but got: <class 'str'>`**
The `.yml` file doesn't contain valid YAML — almost always because a
*different* script's output got written to that filename (e.g. the
experimental grid-diagram script, which outputs SVG, pointed at a `.yml`
filename by mistake). Check the first few lines with `head` (Mac/Linux) or
`Get-Content file.yml -TotalCount 3` (PowerShell) — valid output starts
with `metadata:`, not `<svg`.

**`UnicodeDecodeError` or similar on Windows**
Cutlists often contain non-ASCII characters (the `mm²` superscript-2
symbol, for instance). This script explicitly opens files with
`encoding="utf-8"` to avoid Windows defaulting to a different locale
encoding — if you've modified the script and removed that, put it back.

**Diagram is an unreadable tangle at real-world scale (50+ wires)**
Expected, not a bug — no automatic layout tool produces a clean single
diagram at that scale, including this one. Split your source cutlist by
functional zone or sub-harness before running the script, and generate
one diagram per zone, the same way multi-sheet CAD drawings work.

## License

MIT — see `LICENSE`.
