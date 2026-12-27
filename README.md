# ViaFence

![KiCad](https://img.shields.io/badge/KiCad-10%20%7C%2011%20RC1-blue)
![Version](https://img.shields.io/badge/version-2.2.6-green)
![API](https://img.shields.io/badge/API-IPC-blue)
![License](https://img.shields.io/badge/license-GPL--3.0-blue)

**ViaFence** places rows of through vias in KiCad PCB Editor for RF grounding, shielding and return-current control. Select copper, a board edge or a drawing to choose how the fence follows your layout.

[Download a release](https://github.com/ozzysv/ViaFence/releases) · [Installation](#installation) · [Report an issue](https://github.com/ozzysv/ViaFence/issues)

## What's new in 2.2.6

ViaFence now uses KiCad's **IPC API**. The 2.x series adds two ways to place vias without drawing temporary copper tracks. The plugin chooses the mode automatically and remembers settings separately for each mode.

| Mode | Select in PCB Editor | Result |
| --- | --- | --- |
| [Copper Fence](#copper-fence) | Tracks, copper arcs, pads or footprints | Vias follow the combined copper boundary. |
| [Edge Fence](#edge-fence) | All or part of the board outline on `Edge.Cuts` | Vias stay on the board side of the selected edges, including around internal cutouts. |
| [Shape Fence](#shape-fence) | Graphics on `User.Drawings`, `User.Eco1` or `User.Eco2` | Vias follow the drawing itself, an offset path or both sides. |

This release also improves spacing around track-to-pad transitions, handles confirmed zero-length curves on `Edge.Cuts`, and checks the launching KiCad instance before editing the board.

## Installation

The IPC package targets KiCad 10 and 11. The placement code was tested on Windows with **KiCad 10.0.8** and **KiCad 11.0.0-rc1**. For KiCad 9, use the earlier SWIG-based 1.x release.

1. Download the packaged **ViaFence-2.2.6-IPC.zip** asset from [Releases](https://github.com/ozzysv/ViaFence/releases). GitHub's automatic source archives have a different directory layout.
2. Open **Plugin and Content Manager → Install from File** and select the ZIP without extracting it.
3. Enable the IPC API in KiCad Preferences and check the configured Python interpreter.
4. Allow KiCad to install the dependencies, then restart PCB Editor.

The package lists `kicad-python==0.9.3`, `shapely>=2.0,<3` and, on Windows, `wxPython>=4.2`. If wxPython is unavailable, the dialog uses Tkinter. On Linux, make sure Tkinter is available to the selected Python interpreter.

## Quick start

1. Open a board and select objects from **one mode** in the table above.
2. Click **ViaFence** on the PCB Editor toolbar.
3. Select the destination net, usually `GND`. Set the pitch, diameter, drill and gap or offset.
4. Click **OK**. Review the generated vias and any skipped positions.
5. Press **B** to refill copper zones. Check connectivity and run KiCad's **Design Rules Checker**.

> **Example:** To stitch the PCB perimeter, select the outer `Edge.Cuts` contour and run ViaFence. With a 0.6 mm via and a 0.5 mm edge gap, the via centers follow a path approximately 0.8 mm inside the board. No temporary track or cleanup of outside vias is needed.

## Copper Fence

Select a single trace, a route made of straight segments and arcs, a pad, or a combination of connected copper items. Selecting a footprint includes its pads.

ViaFence combines the selected copper first, then distributes vias around the resulting boundary. Spacing continues across segment joins, bends and track-to-pad transitions. The same approach handles T-junctions, branches, independent routes and closed loops. A closed copper loop can produce both an inner and an outer row where space permits.

**Track to via gap** measures the distance from the selected copper boundary to the outer edge of the via annulus. For a pad ring, select the pad alone. To continue the ring along a trace, select the pad and the connected trace together.

### Placement examples

![ViaFence copper placement example 1](doc/test_n1.gif)

![ViaFence copper placement example 2](doc/test_n3.gif)

![ViaFence copper placement example 3](doc/test_n2.gif)

## Edge Fence

Select the full perimeter, a cutout, or individual lines and arcs on `Edge.Cuts`. ViaFence uses the entire outline to identify board material and places vias only along the selected portions. Around a cutout, the row follows the outside of the opening.

- Supported geometry includes lines, arcs, circles, rectangles, polygons and cubic Bézier curves.
- **Board edge to via gap** is measured from the cut centerline to the via copper edge. Drawing stroke width does not affect the gap.
- When available, ViaFence reads the minimum copper-to-edge clearance from the saved project. Check unsaved changes manually.
- A single rectangle is one selectable object. To fence just one side, that side must be a separate segment.

The board outline must form closed, non-touching loops. Endpoints must match exactly. A short selected segment may contain no via position because the pitch is calculated around the complete offset contour.

## Shape Fence

Draw a guide with the PCB Editor graphics tools, select it and run ViaFence. The original drawing stays on the board. Only these three layers activate Shape Fence.

| KiCad display name | Internal layer name |
| --- | --- |
| User.Drawings | `Dwgs.User` |
| User.Eco1 | `Eco1.User` |
| User.Eco2 | `Eco2.User` |

Lines, arcs, circles, rectangles, polygons and cubic Bézier curves are supported. Adjacent elements with matching endpoints on the same layer form a continuous path. Guides on different layers are processed independently.

| Placement | Open paths | Closed paths |
| --- | --- | --- |
| **On contour** | Centers on the guide | Centers on the outline |
| **Left / Right** | One side of the path | — |
| **Inside / Outside** | — | One side of the outline |
| **Both sides** | Two parallel rows | Inner and outer rows |

**Offset** measures from the graphic centerline to the **via center**. Stroke width is ignored. **On contour** disables Offset. With **Both sides**, an offset of 0.8 mm places the two rows 1.6 mm apart along a straight guide.

Open paths start at the leftmost endpoint, or the upper endpoint when both have the same X coordinate. **Reverse direction** swaps the side for Left or Right. When open and closed guides are selected together, the available choices are On contour and Both sides.

Use separate, unbranched paths. Crossings, overlaps and T/X junctions on the same graphic layer are unsupported. Unlike Copper Fence, Shape Fence requires a valid board outline so that vias can be checked against the board perimeter and cutouts.

## Placement settings

| Setting | Meaning |
| --- | --- |
| Via spacing | Target center-to-center pitch measured along the path. |
| Via diameter | Outside diameter of the via copper. |
| Via drill | Hole diameter. Must be positive and smaller than the via diameter. |
| Net | Named board net assigned to generated vias. |
| Units | Millimeters or mils. Switching units converts the displayed values. |
| Staggered pattern | Keeps alternate positions on closed paths. On open guides, approximately doubles the pitch while retaining endpoints where possible. |
| Show statistics | Displays placement and skipped-position counts after generation. |

For a first test, try **1.0 mm spacing**, **0.6 mm diameter** and **0.3 mm drill**. Choose the gap or offset for the selected mode. Adapt these values to your stackup, electrical requirements and fabrication limits.

On closed paths, ViaFence chooses an integer number of positions and distributes them evenly around the perimeter, including the closing interval. It prefers a pitch within ±5% of the requested value when possible. Obstacles can leave gaps. Skipping a blocked position does not shift the remaining pattern.

## Groups and Undo

Group names include the mode, destination net and requested spacing. Examples include `ViaFence (GND) 1 mm`, `ViaFence Edge (GND) 1 mm` and `ViaFence Shape (GND) 1 mm`.

Normally, **Undo** removes the entire result in one step. If KiCad requires separate operations for via creation and grouping, ViaFence displays **Compatibility mode**. Use **Undo twice** in that case. If grouping fails and the vias remain ungrouped, ViaFence displays a warning.

## Clearance checks and limitations

ViaFence checks candidate positions against nearby tracks, arcs, pads, existing vias and vias created during the current run. Edge Fence and Shape Fence also check the board boundary, internal cutouts and via keepouts returned by IPC.

- Assigning a net does not guarantee that each via connects to copper. Refill zones and inspect the result.
- ViaFence does not evaluate every custom DRC rule or verify RF performance. Run DRC before fabrication.
- When the saved edge minimum is unavailable, Edge Fence starts at 0.5 mm and Shape Fence uses a 0.5 mm fallback.
- Boards with usable Bézier cuts receive an additional 0.01 mm edge margin. If the live board text confirms that all four points of a Bézier coincide, ViaFence can skip it with a warning when the remaining outline is valid. The source object is preserved.

## Settings and troubleshooting

Settings are stored in `~/.viafence/` on Linux and macOS, or `%USERPROFILE%\.viafence` on Windows. KiCad versions running under the same user account share these files.

| File | Contents |
| --- | --- |
| `via_fence_cfg.json` | Copper Fence settings |
| `edge_fence_cfg.json` | Edge Fence settings |
| `shape_fence_cfg.json` | Shape Fence settings |
| `last-error.txt` | Most recent plugin error, when available |

**The plugin does not appear.** Check that you installed the packaged release ZIP, enabled IPC and allowed Python dependencies to finish installing. Restart PCB Editor.

**Connection refused or token mismatch.** If multiple KiCad instances are running, close the other instances and launch ViaFence again from the intended PCB Editor. ViaFence stops if it cannot verify the launching session.

**No vias or an incomplete row.** Check the selection, spacing, gap, existing vias and nearby copper. For Edge Fence and Shape Fence, also inspect the full board outline for gaps, duplicates or crossings. A problem in an unselected cutout can prevent placement.

**Reporting a problem.** Include the KiCad build, operating system, ViaFence version, selected objects and layers, placement settings and a minimal example board when possible. Review `last-error.txt` for personal paths before sharing it.

## Release history

| Version | Highlights |
| --- | --- |
| **2.2.6** | Stable IPC package with Shape Fence, improved graphic recovery and handling of zero-length Edge.Cuts curves. |
| **2.1.x** | Edge Fence for board perimeters, partial selections and internal cutouts. |
| **2.0.x** | Migration to the KiCad IPC API, session checks and grouped via placement. |
| **1.1.0** | Reworked copper placement around joined tracks, arcs, pads and branches. |
| **1.0.3** | Continuous spacing across connected tracks and arcs. |


## ☕ Support the project

ViaFence is a free and open-source project. If you find it useful and would like to support continued development, new features and improvements, consider buying me a coffee.

[☕ Buy me a coffee](https://buymeacoffee.com/ozzysv)

## License

[GNU General Public License v3.0](https://www.gnu.org/licenses/gpl-3.0.html) · [Sergiy Ozymok](https://github.com/ozzysv)
