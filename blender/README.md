# Pannotia for Blender

Open a world of a Pannotia release in Blender, step it year by year, and draw any of its 220 layers on the terrain.
Blender 4.2 or later. GPL-3.0-or-later (the file LICENSE).

**Experimental.** The add-on has been tested through Blender's Python module without a screen, not yet clicked through
in the Blender window. If something goes wrong, please open an issue with your Blender version, your system and the
message you got.

## Install

1. Get Pannotia: its folder with `bin/pannotia`, and at least one world from the Releases page, unpacked into
   `worlds/`. Pannotia is a separate download: the add-on runs its program and reads the file the program writes; it
   never loads the Pannotia library into Blender.
2. In Blender: Edit > Preferences > Get Extensions > the menu at the top right > Install from Disk, and pick
   `pannotia_blender-0.1.0.zip` (from the Releases page).
3. In the 3D view, open the sidebar (N) and the tab **Pannotia**.

## Use

- **Release folder**: the Pannotia release folder. **World**: one of its six eras.
- **Open world** builds three objects: *Pannotia terrain* (one point per cell, one Blender unit per cell, every layer
  an attribute with its engine name), *Pannotia water* (the sea at level 0, every lake at its surface) and
  *Pannotia rivers* (a line from every land cell with at least 1e9 m3 of river flow a year to the cell its water goes
  to, wider with more flow). With *Compute its first year* on, it also computes one year so the layers of a year
  (rain, rivers, the climate of the 12 months) are there.
- **Step** computes the next years. The engine computes a whole year at a time; the **Month** slider moves through
  the 12 months of the year just computed.
- **Group** and **Layer** choose what colours the terrain: *Landscape* (land by height, the sea by depth, lakes), or
  any layer of the seven groups. The range shown is the 1st to 99th percentile of the layer (river flow on a log scale;
  temperatures and signed motions around a grey 0). The line under the menus gives the range and the unit.
- **Height exaggeration** and **River width** change the drawing only. The colours are the colour attribute
  `pn_color`, which the material *Pannotia terrain* reads; every layer stays on the terrain as its own attribute for
  your own materials and geometry nodes.
- Vertex (x, y) is cell (x, y): Blender X is the column, Blender Y the row, so the layers "towards the higher column /
  row" point along +X / +Y.

