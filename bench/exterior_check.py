"""Checks that the patch leaves the painted outside alone: compares the outer-wall extrusions of two G-code files.

For every layer, every point on an "Outer wall" extrusion in the baseline is looked up in the patched file (within
TOL mm, any tool). A match with the same tool means that bit of outside kept its filament. A match with a different
tool is a changed colour, and is what this check exists to catch. Baseline points with no match are walls that are
gone; with the patch those should only be the inner borders between a band and the old interior, which never show.

usage: python3 exterior_check.py <baseline.gcode> <patched.gcode>
"""
import math
import re
import sys
from collections import defaultdict

TOL = float(sys.argv[3]) if len(sys.argv) > 3 else 0.05
STEP = 0.4  # sample extrusion moves every STEP mm
MOVE = re.compile(r"^G[01]\s")
# Walls on the outside of the part, plus top and bottom skins, which are always visible.
WALLS = ("Outer wall", "Overhang wall")
SKINS = ("Top surface", "Bottom surface")


def walls(path, all_out=None, step=STEP):
    """{layer_z: [(x, y, tool, dx, dy, skin)]} sampled along outside walls and top/bottom skins (dx, dy: unit move direction).
    With all_out, also fills {layer_z: [(x, y, tool)]} for every extrusion of any feature."""
    out = defaultdict(list)
    tool, feature, x, y, z = None, "", 0.0, 0.0, 0.0
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.startswith(";TYPE:"):
                feature = line[6:].strip()
            elif line.startswith(";Z:"):
                z = round(float(line.split(":")[1]), 3)
            elif re.match(r"^T\d+\b", line):
                tool = int(line[1:].split()[0])
            elif MOVE.match(line):
                nx, ny, e = x, y, None
                for tok in line.split(";")[0].split()[1:]:
                    if tok[0] == "X":
                        nx = float(tok[1:])
                    elif tok[0] == "Y":
                        ny = float(tok[1:])
                    elif tok[0] == "E":
                        e = float(tok[1:])
                length = math.hypot(nx - x, ny - y)
                if e is not None and e > 0 and length > 0 and feature != "Custom":
                    n = max(1, int(length / step))
                    for i in range(1, n + 1):
                        px, py = x + (nx - x) * i / n, y + (ny - y) * i / n
                        if feature in WALLS or feature in SKINS:
                            out[z].append((px, py, tool, (nx - x) / length, (ny - y) / length, feature in SKINS))
                        if all_out is not None:
                            all_out[z].append((px, py, tool))
                x, y = nx, ny
    return out


def grid(points, cell=TOL):
    g = defaultdict(list)
    for p in points:
        g[(int(p[0] // cell), int(p[1] // cell))].append(p)
    return g


def nearest_tools(g, x, y, r=TOL):
    cx, cy = int(x // r), int(y // r)
    tools = set()
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            for p in g.get((cx + dx, cy + dy), ()):
                if (p[0] - x) ** 2 + (p[1] - y) ** 2 <= r * r:
                    tools.add(p[2])
    return tools


# An outer-wall sample is on the model's outside when, 0.6 mm to one side of the wall, nothing is printed within 0.3 mm.
SIDE, CLEAR = 0.6, 0.3


def is_exterior(g_all, x, y, dx, dy):
    nx, ny = -dy, dx
    return any(not nearest_tools(g_all, x + s * SIDE * nx, y + s * SIDE * ny, CLEAR) for s in (1, -1))


if __name__ == "__main__":
    base_all = defaultdict(list)
    # The patched side is sampled 10x finer, so a baseline sample on an unchanged path always finds a neighbour.
    base, fix = walls(sys.argv[1], base_all), walls(sys.argv[2], step=STEP / 10)
    same = changed = gone = interior = 0
    skin = [0, 0, 0]  # same, changed, no match
    changed_layers = set()
    for z, pts in base.items():
        g = grid(fix.get(z, []))
        g_all = grid(base_all[z], CLEAR)
        for x, y, t, dx, dy, is_skin in pts:
            if is_skin:
                tools = nearest_tools(g, x, y)
                skin[0 if t in tools else (1 if tools else 2)] += 1
                if tools and t not in tools:
                    changed_layers.add(z)
                continue
            if not is_exterior(g_all, x, y, dx, dy):
                interior += 1  # a border between regions inside the part; never visible
                continue
            tools = nearest_tools(g, x, y)
            if not tools:
                gone += 1
            elif t in tools:
                same += 1
            else:
                changed += 1
                changed_layers.add(z)
    total = same + changed + gone
    print("outside walls: %d samples  same tool %d (%.2f%%)  different tool %d  no match %d  (inside borders skipped %d) | "
          "top/bottom skin: %d samples  same tool %d  different tool %d  no match %d | layers with any different tool: %d %s"
          % (total, same, 100.0 * same / max(total, 1), changed, gone, interior, sum(skin), skin[0], skin[1], skin[2],
             len(changed_layers), sorted(changed_layers)[:8]))
