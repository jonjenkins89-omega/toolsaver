"""Writes settings variants of a 3MF project for the before/after benchmark.

  w08      mmu_segmented_region_max_width 0.8 (the reporter's setting), stock behaviour
  w0       mmu_segmented_region_max_width 0   (the reporter's workaround)
  w08_fix  width 0.8 with mmu_segmented_region_interior_reuse on (the patch)

usage: python -I make_variants.py [--native] <in.3mf> <out dir>

--native: change only the two keys above and keep everything else as saved. Use it for Snapmaker Orca, which
reads the project's own U1 settings and templates. Without it, the project is adapted for upstream OrcaSlicer.
"""
import json
import os
import sys
import zipfile

VARIANTS = {
    "w08": {"mmu_segmented_region_max_width": "0.8"},
    "w0": {"mmu_segmented_region_max_width": "0"},
    "w08_fix": {"mmu_segmented_region_max_width": "0.8", "mmu_segmented_region_interior_reuse": "1"},
}

NATIVE = "--native" in sys.argv
ARGS = [a for a in sys.argv[1:] if a != "--native"]

PROFILES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "OrcaSlicer", "resources", "profiles", "Snapmaker", "machine")


def load_profile(name):
    with open(os.path.join(PROFILES, name + ".json"), encoding="utf-8") as f:
        d = json.load(f)
    r = load_profile(d["inherits"]) if d.get("inherits") else {}
    r.update(d)
    return r


UPSTREAM_U1_GCODE = {} if NATIVE else {k: v for k, v in load_profile("Snapmaker U1 (0.4 nozzle)").items() if k.endswith("_gcode")}

if __name__ == "__main__":
    src_path, out_dir = ARGS[0], ARGS[1]
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.splitext(os.path.basename(src_path))[0]
    src = zipfile.ZipFile(src_path)
    for tag, overrides in VARIANTS.items():
        cfg = json.loads(src.read("Metadata/project_settings.config"))
        cfg.update(overrides)
        if not NATIVE:
            # Snapmaker Orca writes -1 here; upstream OrcaSlicer rejects it. Rafts are off (raft_layers 0), so it has no effect.
            if cfg.get("raft_first_layer_expansion") == "-1":
                cfg["raft_first_layer_expansion"] = "2"
            # The project was saved by Snapmaker Orca, whose U1 G-code templates use variables upstream doesn't know.
            # Use the U1 templates OrcaSlicer itself ships (resources/profiles/Snapmaker, "Snapmaker U1 (0.4 nozzle)").
            cfg.update(UPSTREAM_U1_GCODE)
            for key in ("time_lapse_gcode", "change_extrusion_role_gcode", "printing_by_object_gcode", "template_custom_gcode"):
                cfg[key] = ""
        out = os.path.join(out_dir, "%s__%s.3mf" % (stem, tag))
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
            for name in src.namelist():
                data = json.dumps(cfg, indent=4, ensure_ascii=False) if name == "Metadata/project_settings.config" else src.read(name)
                dst.writestr(name, data)
        print(out)
