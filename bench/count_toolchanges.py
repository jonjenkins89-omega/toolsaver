"""Counts tool changes and reads the slicer's own totals from G-code files.

A tool change is a T<n> command (at line start) that selects a different tool from the one active before it.
The first tool selection of the print is not counted. Also reports how many layers use 2+ tools and the
footer statistics the slicer writes (filament weight, estimated time, change count when present).

usage: python -I count_toolchanges.py <file.gcode> [...]   (prints one tab-separated row per file)
"""
import re
import sys

T_RE = re.compile(r"^T(\d+)\b")
LAYER_RE = re.compile(r"^;\s*(LAYER_CHANGE|CHANGE_LAYER)\b")


E_RE = re.compile(r"^G[01]\b[^;]*\bE(-?[0-9.]+)")
# 1.75 mm filament cross-section (mm2) times PETG density (g/mm3): grams per mm of filament.
G_PER_MM = 3.14159265 * 0.875 ** 2 * 1.27e-3


def analyse(path):
    current, changes, t_lines = None, 0, 0
    layer_tools, layers_multi, layers = set(), 0, 0
    footer = {}
    relative, last_e, feature = True, 0.0, ""
    extruded = {"model": 0.0, "tower": 0.0}
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith(";TYPE:"):
                feature = line[6:].strip()
                continue
            if line.startswith("M83"):
                relative = True
            elif line.startswith("M82"):
                relative = False
            elif line.startswith("G92") and " E" in line:
                last_e = float(line.split(" E", 1)[1].split()[0])
            em = E_RE.match(line)
            if em:
                e = float(em.group(1))
                d = e if relative else e - last_e
                last_e = e if not relative else last_e
                if feature not in ("Custom", ""):  # net, so retract + unretract cancel
                    extruded["tower" if feature == "Prime tower" else "model"] += d
                continue
            if LAYER_RE.match(line):
                if len(layer_tools) > 1:
                    layers_multi += 1
                layers += 1
                layer_tools = {current} if current is not None else set()
                continue
            m = T_RE.match(line)
            if m:
                t_lines += 1
                tool = int(m.group(1))
                if current is not None and tool != current:
                    changes += 1
                current = tool
                layer_tools.add(tool)
                continue
            if line.startswith(";"):
                low = line.lower()
                for key in ("total filament change", "total toolchanges", "filament used [g]", "total filament used [g]",
                            "estimated printing time (normal mode)", "model printing time", "total estimated time"):
                    if low.startswith("; " + key) and "=" in line:
                        footer[key] = line.split("=", 1)[1].strip()
    if len(layer_tools) > 1:
        layers_multi += 1
    return {"tool_changes": changes, "t_lines": t_lines, "layers": layers, "layers_multi_tool": layers_multi,
            "model_g": round(extruded["model"] * G_PER_MM, 2), "tower_g": round(extruded["tower"] * G_PER_MM, 2), **footer}


if __name__ == "__main__":
    for p in sys.argv[1:]:
        r = analyse(p)
        print(p + "\t" + "\t".join("%s=%s" % kv for kv in r.items()))
