# Pannotia

**Every mountain has a reason, every river has a source.**

Pannotia grows a world from a seed through millions of years of moving plates, and keeps it living year by year: climate,
rain, rivers, lakes, ground water, snow and ice, vegetation, and an energy field. Nothing is painted by hand; every number
on the map comes out of the world's own history. This free version holds one sample world at six eras that you can open,
step year by year and month by month, and read for drawing: 220 layers in seven groups.
This repository holds a compiled library and its C header; the engine's source is not part of it.

## What is here

| Path | What |
|---|---|
| `include/pannotia.h` | the C interface, the only header you need |
| `lib/libpannotia.so` | the library, for Linux on x86-64 |
| `bin/pannotia` | a command-line program on the same library |
| `worlds/` | where the world files go: download them from the Releases page (see `worlds/README.md`) |
| `examples/c/pannotia_tool.c` | the source of `bin/pannotia`: every function of the interface in use |
| `examples/python/pannotia_demo.py` | the library from Python (ctypes) |
| `blender/` | the Blender add-on (experimental) |
| `docs/` | the demo page: the whole history in 3D, and a year of weather at each era (online through GitHub Pages) |
| `LICENSE` | the licence of the library, the program, the header, the world files and the demo page |
| `SHA256SUMS` | checksums of the files here |

## Getting started

Pannotia needs Linux on x86-64 with glibc 2.34 or newer (Ubuntu 22.04, Debian 12, Fedora 35 or newer).

1. Download this repository (Code > Download ZIP, or `git clone`).
2. From the Releases page, download a world (for example `w1-500.pnw.gz`) into `worlds/` and unpack it:
   `gunzip worlds/w1-500.pnw.gz`.
3. Run `bin/pannotia --world worlds/w1-500.pnw --years 1 --out year1.fields`.

## The six eras: one continent, changing ecosystems

The six world files are one world, saved every 500,000 years from 5 million years on. The continents and mountain ranges
barely move between eras; what changes is the water and life on them: coasts shift with the sea level, rivers change
course and mouths, lakes come and go, rain moves, vegetation follows.

| Era | Age | Land | Lake cells |
|---|---|---|---|
| `w1-500` | 5.0 million years | 51.5% | 1,854 |
| `w1-550` | 5.5 million years | 51.7% | 2,110 |
| `w1-600` | 6.0 million years | 52.8% | 2,115 |
| `w1-650` | 6.5 million years | 51.6% | 1,501 |
| `w1-700` | 7.0 million years | 52.2% | 1,810 |
| `w1-748` | 7.48 million years | 54.3% | 2,424 |

Measured on this world (450 x 450 cells of 50 km), in the first year of each era:
- between two eras side by side, the year's rain changes by more than 20% on 21-36% of the land, and the leaf cover by
  more than 20% on 12-22% of it;
- the mean land temperature stays within 11.6-12.3 C, the mean land rain within 708-728 mm a year.

## The seven groups

| Group | What |
|---|---|
| terrain | ground height and the sea |
| water | lakes, the filled surface, flow directions, rivers, rain, snowfall, evaporation, runoff, ground water |
| vegetation | leaves, wood, water debt |
| ice | snow and ice |
| climate | the year's temperatures and light, and the 12 months: temperature, soil wetness, humidity, wind, rain, evaporation, light |
| energy | the energy field: air, veins, sea, crystals, springs |
| geology | rock layers, plates and the traces of the deep history |

`bin/pannotia --list` prints every layer with its unit. The 12-month layers end in `_m00` .. `_m11` (month 0 starts at
the summer solstice).

## Using it

```
bin/pannotia --list
bin/pannotia --world worlds/w1-500.pnw --years 1 --out year1.fields
bin/pannotia --world worlds/w1-500.pnw --years 1 --save w500-y1.save
bin/pannotia --world worlds/w1-500.pnw --load w500-y1.save --months 3 --out month3.fields
python3 examples/python/pannotia_demo.py worlds/w1-500.pnw 1
```

- Opening a world takes about 18 seconds, a year about 3.5 seconds, reading every layer about half a second (one core of
  a 2026 cloud machine).
- A year computes everything; a month moves through the 12 months of the year just computed.
- Layers that belong to a year (rain, rivers, the year's climate) are there after the first year step.
- The fields file written by `--out`: "PNFIELD1", int32 nx, ny, float64 cell size (m), int32 count, then for every layer a
  32-byte name and nx * ny float32 values, cell (x, y) at y * nx + x.

**Demo page:** `docs/index.html` plays the history in 3D in a browser (WebGL2); this repository's GitHub Pages serves it
online. To open your own copy, serve the folder rather than opening the file, since the page loads its data with `fetch`:
`cd docs && python3 -m http.server`, then open `http://localhost:8000`.

**Blender:** the add-on is in `blender/`, and ready to install as `pannotia_blender-0.1.0.zip` on the Releases page. It is
experimental. Add-ons are GPL; the Blender developers accept a closed program run beside the add-on (as the add-on runs
`bin/pannotia`), not a closed library loaded into Blender's Python. This is not legal advice.

## Licence

- The library, the program, the header, the world files and the demo page: PolyForm Noncommercial License 1.0.0 (the
  file `LICENSE`). They are free to use for noncommercial purposes as that licence defines them: personal projects,
  study, research, hobby, teaching, and noncommercial organisations.
- The examples in `examples/`: MIT (`examples/LICENSE`), so you can copy their code into your own work.
- The Blender add-on in `blender/`: GPL-3.0-or-later (`blender/pannotia_blender/LICENSE`).

For commercial use (a game or product you sell, or work done for a company), ask for a commercial licence: open an issue
on this repository with the title "Commercial licence".

## Limits of this version

- Built for Linux on x86-64 only; Windows, macOS and Android (Termux) builds are not there yet.
- The world files are about 91 MB each unpacked (about 16 MB each, compressed, on the Releases page).
- The detailed terrain inside a cell (56 hexagons per 50 km cell) is not in this version.
- The same steps and the same world file give the same numbers, bit for bit, on the same build.
