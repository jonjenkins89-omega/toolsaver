"""Builds synthetic painted test models as 3MF projects, using the issue's accordion.3mf as the container
(so they carry the reporter's Snapmaker U1 project settings). All geometry here is generated. Nothing of the
reporter's model is kept: the thumbnails are replaced by blank grey images of the same size (Snapmaker Orca's
command line crashes when they are missing), the plate preview data is dropped, and the object is renamed.
Get accordion.3mf from https://github.com/OrcaSlicer/OrcaSlicer/issues/18303 (it is not included here).

usage: python -I make_models.py <template accordion.3mf> <out dir>
"""
import math
import os
import re
import struct
import sys
import zipfile
import zlib

# Paint codes for whole (unsplit) triangles, from TriangleSelector::serialize: state 1 "4", 2 "8", 3 "0C", 4 "1C".
CODE = {0: None, 1: "4", 2: "8", 3: "0C", 4: "1C"}


def cylinder(radius, height, segments=96, dz=0.5):
    """Closed cylinder, side split into rings every dz so paint bands follow z. Returns verts, tris (with z centroid)."""
    verts, tris = [], []
    rings = int(round(height / dz))
    for r in range(rings + 1):
        z = r * height / rings
        for s in range(segments):
            a = 2 * math.pi * s / segments
            verts.append((radius * math.cos(a), radius * math.sin(a), z))
    def vid(r, s):
        return r * segments + (s % segments)
    for r in range(rings):
        for s in range(segments):
            a, b, c, d = vid(r, s), vid(r, s + 1), vid(r + 1, s + 1), vid(r + 1, s)
            tris.append(((a, b, c), "side"))
            tris.append(((a, c, d), "side"))
    bot = len(verts); verts.append((0, 0, 0))
    top = len(verts); verts.append((0, 0, height))
    for s in range(segments):
        tris.append(((bot, vid(0, s + 1), vid(0, s)), "bottom"))
        tris.append(((top, vid(rings, s), vid(rings, s + 1)), "top"))
    return verts, tris


def box(sx, sy, sz, n=24):
    """Closed box with each face gridded n x n, so faces can be painted separately."""
    verts, tris, index = [], [], {}
    def v(p):
        key = tuple(round(c, 6) for c in p)
        if key not in index:
            index[key] = len(verts); verts.append(key)
        return index[key]
    faces = [  # origin, u, v, name (outward winding)
        ((0, 0, 0), (0, sy, 0), (sx, 0, 0), "bottom"),
        ((0, 0, sz), (sx, 0, 0), (0, sy, 0), "top"),
        ((0, 0, 0), (sx, 0, 0), (0, 0, sz), "-y"),
        ((sx, sy, 0), (-sx, 0, 0), (0, 0, sz), "+y"),
        ((0, sy, 0), (0, -sy, 0), (0, 0, sz), "-x"),
        ((sx, 0, 0), (0, sy, 0), (0, 0, sz), "+x"),
    ]
    for o, u, w, name in faces:
        for i in range(n):
            for j in range(n):
                p = lambda a, b: tuple(o[k] + u[k] * a / n + w[k] * b / n for k in range(3))
                a, b, c, d = v(p(i, j)), v(p(i + 1, j)), v(p(i + 1, j + 1)), v(p(i, j + 1))
                tris.append(((a, b, c), name))
                tris.append(((a, c, d), name))
    return verts, tris


def zc(verts, t):
    return sum(verts[i][2] for i in t) / 3


def models():
    out = {}
    # 1. Banded tower: horizontal bands of filaments 2, 3, 4 every 5 mm, top and bottom painted too.
    #    The object's own filament (1) shows nowhere. Best case for the patch.
    v, t = cylinder(12, 40)
    def banded(tri):
        (ix, kind) = tri
        if kind == "bottom":
            return 2
        if kind == "top":
            return 4
        return [2, 3, 4][int(zc(v, ix) // 5) % 3]
    out["banded_tower"] = (v, [(ix, banded((ix, k))) for ix, k in t])
    # 2. Four-sided box: each side a different painted filament (2, 3, 4, 2), top 3, bottom 4.
    v, t = box(25, 25, 25)
    side = {"+x": 2, "+y": 3, "-x": 4, "-y": 2, "top": 3, "bottom": 4}
    out["four_sided_box"] = (v, [(ix, side[k]) for ix, k in t])
    # 3. Control: a box painted only on its +x face with filament 2. The object's filament shows on every layer,
    #    so the patch must change nothing.
    v, t = box(25, 25, 25)
    out["control_one_face"] = (v, [(ix, 2 if k == "+x" else 0) for ix, k in t])
    # 4. Lower half painted 2 all round, upper half unpainted. Patch should act only on the lower half.
    v, t = cylinder(12, 30)
    out["half_painted_tower"] = (v, [(ix, 2 if (k == "bottom" or (k == "side" and zc(v, ix) < 15)) else 0) for ix, k in t])
    return out


def blank_png(png):
    """A plain light grey PNG the same size as `png`."""
    w, h = struct.unpack(">II", png[16:24])
    raw = b"".join(b"\x00" + b"\xdd\xdd\xdd" * w for _ in range(h))
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def write(template, path, verts, tris):
    src = zipfile.ZipFile(template)
    obj_name = next(n for n in src.namelist() if n.startswith("3D/Objects/"))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02" '
             'xmlns:p="http://schemas.microsoft.com/3dmanufacturing/production/2015/06" requiredextensions="p">',
             ' <metadata name="Snapmaker_Orca:3mfVersion">1</metadata>',
             ' <resources>',
             '  <object id="1" p:UUID="00010000-81cb-4c03-9d28-80fed5dfa1dc" type="model">',
             '   <mesh>', '    <vertices>']
    lines += ['     <vertex x="%.5f" y="%.5f" z="%.5f"/>' % p for p in verts]
    lines += ['    </vertices>', '    <triangles>']
    for (a, b, c), state in tris:
        paint = ' paint_color="%s"' % CODE[state] if CODE[state] else ""
        lines.append('     <triangle v1="%d" v2="%d" v3="%d"%s/>' % (a, b, c, paint))
    lines += ['    </triangles>', '   </mesh>', '  </object>', ' </resources>', ' <build/>', '</model>', '']
    root = src.read("3D/3dmodel.model").decode()
    # Identity transform, centred on the U1's 270 x 270 bed.
    root = re.sub(r'(<item objectid="2"[^>]*transform=")[^"]*"', r'\g<1>1 0 0 0 1 0 0 0 1 135 135 0"', root)
    settings = src.read("Metadata/model_settings.config").decode()
    settings = re.sub(r'<assemble_item object_id="2" instance_id="0" transform="[^"]*"',
                      '<assemble_item object_id="2" instance_id="0" transform="1 0 0 0 1 0 0 0 1 135 135 0"', settings)
    settings = re.sub(r'<metadata key="source_[a-z_]+" value="[^"]*"/>\s*', "", settings)
    # Blank the accordion's thumbnails and rename its object.
    old_stem = obj_name[len("3D/Objects/"):].split(".stl")[0]
    new_stem = os.path.splitext(os.path.basename(path))[0]
    new_obj = obj_name.replace(old_stem, new_stem)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as dst:
        for name in src.namelist():
            if name == "Metadata/plate_1.json":
                continue
            if name.endswith(".png"):
                dst.writestr(name, blank_png(src.read(name)))
                continue
            if name == obj_name:
                data = "\n".join(lines)
            elif name == "3D/3dmodel.model":
                data = root
            elif name == "Metadata/model_settings.config":
                data = settings
            else:
                data = src.read(name).decode("utf-8")
            data = data.replace(old_stem, new_stem)
            dst.writestr(new_obj if name == obj_name else name, data)


if __name__ == "__main__":
    template, out_dir = sys.argv[1], sys.argv[2]
    os.makedirs(out_dir, exist_ok=True)
    for name, (verts, tris) in models().items():
        write(template, os.path.join(out_dir, name + ".3mf"), verts, tris)
        print(name, len(verts), "verts", len(tris), "tris")
