# ViaFence 2.2.6

Install the ZIP with Plugin and Content Manager → Install from File. Enable the IPC API in KiCad Preferences. Allow KiCad to install Python dependencies. Restart PCB Editor and select the source items before launching ViaFence.

## Choose a mode by selection

- **Copper Fence** surrounds selected tracks, arcs and pads. Selecting a footprint includes its pads. Set the gap between the copper edge and the via annulus.
- **Edge Fence** places vias on the material side of selected Edge.Cuts elements, including cutouts. Select the entire perimeter or individual elements. Set the gap from the cutting centerline to the via annulus. A saved project minimum is used when available. Verify unsaved changes manually.
- **Shape Fence** follows board graphics on Dwgs.User, Eco1.User and Eco2.User only. Offset measures from the graphic centerline to the via center. Stroke width is ignored. Choose On contour or Both sides for any path, Inside or Outside for closed paths, and Left or Right for open paths. Open paths start at the leftmost endpoint, or the upper one for vertical endpoints. Reverse direction swaps the side.

Choose a named net, spacing, diameter and drill. Use mm or mils. Staggered uses alternate positions on closed paths. Open paths keep the endpoints when clearance permits. Source graphics remain on the board.

## Checks and limitations

Edge and Shape modes require a closed, non-intersecting board outline. Join adjacent elements exactly. Select unbranched graphic paths without crossings. Distinct layers are processed separately. Confirmed point-like Edge.Cuts curves are skipped with a warning if the remaining outline is valid. Boards with usable Bézier cuts receive an extra 0.01 mm edge margin.

Refill zones with B, inspect connections and run DRC. The plugin cannot guarantee copper coverage or enforce every project rule. In compatibility mode undo twice to remove the group and vias. If grouping fails, the plugin warns when vias remain ungrouped.

If simultaneous KiCad instances report a token mismatch, close the other instance and relaunch from the intended editor. Settings and last-error.txt are stored under ~/.viafence. Tested by the author on Windows with KiCad 10.0.8 and 11.0.0-rc1 using the same placement code.
