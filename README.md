# ToolSaver

Fewer tool changes on painted multicolour prints, without changing how the outside looks.

ToolSaver is a small patch to OrcaSlicer's multi-material painting code. It answers OrcaSlicer issue [#18303](https://github.com/OrcaSlicer/OrcaSlicer/issues/18303), "Unnecessary tool changes caused by internal color segmentation in painted multicolor models", reported on a Snapmaker U1.

**Status: work in progress.** Two patches: `toolsaver.patch` for upstream OrcaSlicer and `toolsaver-snapmaker.patch` for Snapmaker Orca, the slicer most U1 owners use. Both are built and benchmarked on Windows (numbers below). A ready-to-run Windows build for U1 owners is coming. Nothing has been printed yet: every number here is slicer output.

## The problem

When you paint a model in several colours, the slicer splits each layer by colour. The setting **Maximum width of a segmented region** (`mmu_segmented_region_max_width`) limits each painted colour to a band along the outside and prints the inside of the part in the object's own filament.

That is fine when the object's own filament shows somewhere on that layer. When it does not (the whole outside of the layer is painted), the hidden interior still gets the object's filament, so the printer changes tool once more on that layer for something nobody will ever see. On a tool changer like the U1 that costs time, prime tower filament, and wear on the tool heads.

The stock workaround is to set the width to 0. Then the inside takes the colours of the outside, so there are no extra tool changes, but every colour boundary runs right through the part and each colour region gets its own inner walls. The reporter found that heavier and slower.

## What the patch does

It adds one option, **Fill interior with a visible filament** (`mmu_segmented_region_interior_reuse`), off by default. You find it in the Process settings, Multimaterial tab, Advanced group, next to the band width.

When it is on, for every layer and every separate piece (island) of that layer:

1. If the object's own filament already shows on the outside of that island (an unpainted part of the band, an unpainted top or bottom, or paint in that same filament), nothing changes.
2. Otherwise the interior is given to the painted filament with the most visible area on that island, as long as it is the same material type as the object's filament, not soluble, and not a support filament. If no filament qualifies, nothing changes.
3. The interior is merged into that filament's band, so it becomes one region and gets no new inner walls.

With the option off, the code path is the old one. On all 10 control slices the G-code was identical to stock apart from the timestamp and the new option's line in the config dump.

## Results (Snapmaker Orca, its own U1 settings)

Snapmaker Orca at commit `5e55489` (main, 2026-12-01; its segmentation code is identical to the v2.4.2 release), built with and without `toolsaver-snapmaker.patch`. The projects keep their saved Snapmaker U1 settings and G-code templates unchanged; only the band width and the new option differ (`make_variants.py --native`). Totals and times are the slicer's own figures.

| Model | Setting | Tool changes | Total g | Est. time |
|---|---|---|---|---|
| accordion (from the issue) | 0.8 stock | 147 | 11.89 | 56m 23s |
| | 0 stock | 78 | 8.65 | 42m 15s |
| | **0.8 ToolSaver** | **78** | **8.55** | **41m 15s** |
| banded tower | 0.8 stock | 256 | 26.95 | 1h 46m 1s |
| | 0 stock | 10 | 11.46 | 1h 9m 35s |
| | **0.8 ToolSaver** | **10** | **11.34** | **1h 8m 56s** |
| four-sided box | 0.8 stock | 461 | 34.39 | 2h 37m 22s |
| | 0 stock | 308 | 25.13 | 1h 48m 17s |
| | **0.8 ToolSaver** | **308** | **23.92** | **1h 45m 1s** |
| half-painted tower | 0.8 stock | 93 | 10.96 | 53m 50s |
| | 0 stock | 1 | 6.64 | 45m 16s |
| | **0.8 ToolSaver** | **1** | 6.64 | 45m 16s |
| control (one face painted) | 0.8 stock | 154 | 14.91 | 58m 43s |
| | 0 stock | 154 | 15.90 | 1h 0m 32s |
| | **0.8 ToolSaver** | 154 | 14.91 | 58m 43s |

Same pattern as upstream: with ToolSaver, width 0.8 is never worse than either stock setting. On the bug report's file it saves 69 tool changes, 3.3 g and 15 minutes against width 0.8, and 0.1 g and 1 minute against width 0. As in upstream, the reporter's "width 0 is heavier and slower" did not reproduce for this file.

Checks on the Snapmaker Orca port:
- **Option off.** On 7 of the 10 stock slices the G-code is identical to the unpatched build (apart from the timestamp and the new option's config line). The other 3 (banded tower at both widths, control at width 0) also vary between repeated runs of the *unpatched* build: two stock runs of the banded tower differ by about 7,000 lines with the same totals, and 1 of 8 repeat stock runs of the control differs by 252 lines. Tool change counts never vary; grams vary by at most 0.02 g. With the option off the new step is never called.
- **Outside unchanged.** `exterior_check.py`: four-sided box and control 100% of outer wall and skin samples keep their filament; half-painted tower 0 changed; accordion 7 changed wall samples (the same stray specks as upstream, layers z 4.7 to 12.8), all 260 skin samples kept; banded tower 90 changed samples on two band-boundary layers, where two runs of unpatched Snapmaker Orca also differ from each other by 76 samples.
- **Mixed filaments** (Snapmaker Orca's virtual filaments, numbered after the physical ones): never chosen for the interior, and any island where one shows is left as stock. `models/mixed_box_snapmaker.3mf` (one side painted with a 2+3 mix): with the option on, the G-code is identical to option off.
- The Catch2 test is not ported: Snapmaker Orca's test suite has no segmentation test file. The port was checked by slicing instead.

Same data as CSV: [`results/snapmaker-orca-5e55489.csv`](results/snapmaker-orca-5e55489.csv).

How it was built (Windows, Visual Studio 2022 Build Tools): check out Snapmaker/OrcaSlicer `5e55489`, `git submodule update --init submodules/Profiles`, `git apply toolsaver-snapmaker.patch`. Dependencies: `build_release_vs2022.bat deps`. The slicer: the same `cmake ..` configure line that script uses, then `cmake --build . --config Release --target ALL_BUILD -- -m`, skipping the script's download of Snapmaker's printer-connection bundle and its install step (neither is needed to slice). Running `build_release_vs2022.bat` end to end was not tested. Snapmaker Orca's CMake needs version 3.13 to 3.31 (Visual Studio 2022's bundled CMake 3.31 works), and Strawberry Perl's `c\bin` must not be on PATH (only `perl\bin`, which OpenSSL needs).

## Results (upstream OrcaSlicer)

Three ways of slicing each model: width 0.8 mm stock (the reporter's setting), width 0 stock (the workaround), and width 0.8 mm with the patch. A tool change is a `T` command that selects a different tool; the count matches the slicer's own "total filament change" footer in every file.

| Model | Setting | Tool changes | Model g | Prime tower g | Total g | Est. time |
|---|---|---|---|---|---|---|
| accordion (from the issue) | 0.8 stock | 146 | 1.51 | 8.02 | 9.49 | 51m 37s |
| | 0 stock | 78 | 1.41 | 5.86 | 7.26 | 39m 30s |
| | **0.8 patched** | **78** | **1.29** | **5.86** | **7.15** | **38m 25s** |
| banded tower | 0.8 stock | 253 | 7.51 | 13.79 | 21.10 | 1h 32m 52s |
| | 0 stock | 10 | 5.36 | 5.39 | 10.69 | 54m 12s |
| | **0.8 patched** | **10** | 5.36 | 5.39 | 10.69 | 54m 12s |
| four-sided box | 0.8 stock | 461 | 6.74 | 25.31 | 31.68 | 2h 37m 28s |
| | 0 stock | 309 | 7.07 | 17.03 | 23.82 | 1h 52m 30s |
| | **0.8 patched** | **309** | **5.83** | 17.03 | **22.61** | **1h 49m 13s** |
| half-painted tower | 0.8 stock | 93 | 5.03 | 5.02 | 9.97 | 51m 31s |
| | 0 stock | 1 | 4.23 | 2.09 | 6.30 | 38m 53s |
| | **0.8 patched** | **1** | 4.23 | 2.09 | 6.30 | 38m 53s |
| control (one face painted) | 0.8 stock | 154 | 5.38 | 8.15 | 13.40 | 56m 3s |
| | 0 stock | 154 | 6.39 | 8.15 | 14.39 | 57m 42s |
| | **0.8 patched** | 154 | 5.38 | 8.15 | 13.40 | 56m 3s |

**How to read it.** The honest claim is: **with the patch, width 0.8 is never worse than either stock setting** on any of the five models (fewest tool changes, least filament, shortest estimated time of the three). Today you have to choose per model between width 0.8 (lighter, more tool changes) and width 0 (fewer tool changes, more inner walls). It is not "47% fewer tool changes": width 0 already gets the same tool change count, and the gain over width 0 is in weight and time (0.11 g and 65 s on the accordion, 1.2 g and 3m 17s on the four-sided box). On the control, where the object's filament shows on every layer, the patch changes nothing, as designed.

Same data as CSV: [`results/upstream-orcaslicer-a2a54f2.csv`](results/upstream-orcaslicer-a2a54f2.csv).

**Caveats.**
- Upstream OrcaSlicer at commit `a2a54f2`, Snapmaker U1 0.4 nozzle profile, 0.16 mm layers, PETG in all four slots, prime tower on (the reporter's project settings). The G-code start and end templates are the U1 templates upstream OrcaSlicer ships, because the reporter's project was saved in Snapmaker Orca, whose templates use variables upstream does not know. The reporter's "width 0 is heavier and slower" did not reproduce here, and it did not reproduce in Snapmaker Orca with the project's own templates either (see above), so the template swap is not the reason.
- All weights and times are slicer estimates. Nothing has been printed. Real U1 numbers need U1 owners.
- Gram figures come from extrusion per feature (PETG, 1.75 mm). Their sum is within 0.4 g (under 2%) of the slicer's own total in every file: good for comparing columns, not as exact weights.
- **The painted outside.** On the four synthetic models, 100% of sampled outer wall and top/bottom skin points keep their filament. On the accordion, all 260 top and bottom skin samples and 97.6% of outer wall samples keep their filament, 2.4% shifted slightly and could not be matched, and 8 samples (about 3 mm of wall on 7 of 124 layers) changed. All 8 are places where stock printed a tiny speck of the object's own filament on an otherwise fully painted layer; with the patch they print in the neighbouring painted colour. Our reading, not yet confirmed: these specks sit just outside the simplified outline that segmentation works on. The checker is `bench/exterior_check.py`.

## Tests

A new Catch2 test, "The interior of a painted band takes a filament that shows on the layer" (8 cases: option on and off, all sides painted and two sides painted, same and different material). `[MultiMaterialSegmentation]` (the new test plus the existing one): 47 assertions in 2 test cases, all pass. The existing `[MultiFilament]` suite: 2,129 assertions in 61 test cases, all pass.

## How to apply

```
git clone https://github.com/OrcaSlicer/OrcaSlicer.git
cd OrcaSlicer
git checkout a2a54f2e127d9a4730c9cc8e55f03e26650670e3
git apply ../toolsaver.patch
```

Then build as usual (`build_linux.sh` or `build_win.bat`). Both were tested: Linux in an Ubuntu 24.04 container, and Windows with Visual Studio 2022 Build Tools. They give the same numbers.

On Windows with the MSVC linker, the slicer at that commit also needs a separate one-line upstream fix that has nothing to do with this patch: in `src/slic3r/GUI/CAD/DesignQuotes.hpp`, change `class Camera;` to `struct Camera;`. It is kept out of `toolsaver.patch`.

## How to rerun the benchmark

- `models/` has the four synthetic painted models (generated geometry, no third-party content).
- The accordion is the reporter's file. It is not included here because it has no stated license; download `accordion.3mf` from [issue #18303](https://github.com/OrcaSlicer/OrcaSlicer/issues/18303).
- `bench/make_variants.py <model.3mf> <out dir>` writes the three variants (width 0.8, width 0, width 0.8 with the option on).
- `bench/run_slices.sh <build dir> <tag> <3mf files>` slices them with the OrcaSlicer command line (written for the Linux container; paths under `/work`).
- `bench/count_toolchanges.py <gcode files>` counts tool changes and grams.
- `bench/exterior_check.py <baseline.gcode> <patched.gcode>` checks that outer walls and skins keep their filament.
- `bench/make_models.py <accordion.3mf> <out dir>` rebuilds the synthetic models. It uses the accordion project only as a settings container and keeps none of its geometry, thumbnails (replaced by blank grey images, which Snapmaker Orca needs), or names.
- `bench/make_variants.py --native` changes only the two ToolSaver settings and keeps the project otherwise as saved; use it for Snapmaker Orca.

## Not handled yet

- Objects whose parts are on different filaments (skipped in this version).
- Per-feature filament overrides (`sparse_infill_filament` and similar set away from the object's filament).
- Translucent filaments: the interior colour can now differ from before, which could show through.
- Choosing the interior filament to agree with the layers above and below.

## Prior art

[FOrcaSlicer](https://github.com/jiyang1018/FOrcaSlicer)'s "Color Patch" (a Snapmaker Innovation Fund Phase 1 winner) also prints only the outer shell in the painted filament. Its interior is a **fixed** base filament on every layer, aimed at material pairing (for example a TPU skin over a PETG core). ToolSaver instead **picks the interior filament per layer and per island** from the ones that layer already shows, with the goal of the fewest tool changes and an unchanged outside.

## License

OrcaSlicer is licensed under AGPL-3.0, so this patch and everything in this repository is AGPL-3.0 as well. See [LICENSE](LICENSE).

## Author

Jon Jenkins. Built with AI coding assistance (Claude), and disclosed as such.
