#!/usr/bin/env python3
# Copyright 2026 the authors of Pannotia. SPDX-License-Identifier: MIT (the file LICENSE of examples).
"""The Pannotia library from Python, through ctypes (examples/python of the release).

    python3 pannotia_demo.py WORLD_FILE [YEARS]

Opens a world, steps it, and prints a few numbers of the year: the land temperature, the rain, the largest river.
Needs only the Python standard library; numpy is used if it is there.

A note for Blender add-ons: an add-on is GPL, and loading this closed library into Blender's Python is the form the
Blender developers call a problem; running bin/pannotia as a separate program and reading the file it writes is the form
they accept. This is not legal advice.
"""
import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = {"linux": "libpannotia.so", "android": "libpannotia.so", "darwin": "libpannotia.dylib", "win32": "pannotia.dll"}
lib_name = NAMES.get("android" if "ANDROID_ROOT" in os.environ else sys.platform, "libpannotia.so")
lib = ctypes.CDLL(os.path.join(HERE, "..", "..", "lib", lib_name))

W = ctypes.c_void_p
lib.pannotia_api_version.restype = ctypes.c_int
lib.pannotia_create.argtypes = [ctypes.POINTER(W)]
lib.pannotia_destroy.argtypes = [W]
lib.pannotia_last_error.argtypes = [W]
lib.pannotia_last_error.restype = ctypes.c_char_p
lib.pannotia_open.argtypes = [W, ctypes.c_char_p]
lib.pannotia_step_year.argtypes = [W]
lib.pannotia_size.argtypes = [W, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_double)]
lib.pannotia_time.argtypes = [W, ctypes.POINTER(ctypes.c_int64), ctypes.POINTER(ctypes.c_int)]
lib.pannotia_get_layer.argtypes = [W, ctypes.c_char_p, ctypes.POINTER(ctypes.c_float), ctypes.c_size_t]
PANNOTIA_OK = 0


def check(r, what):
    if r != PANNOTIA_OK:
        raise SystemExit("%s: %s" % (what, lib.pannotia_last_error(w).decode()))


world_file = sys.argv[1]
years = int(sys.argv[2]) if len(sys.argv) > 2 else 1
w = W()
check(lib.pannotia_create(ctypes.byref(w)), "create")
check(lib.pannotia_open(w, world_file.encode()), "open")
for _ in range(years):
    check(lib.pannotia_step_year(w), "year step")
nx, ny, cell = ctypes.c_int(), ctypes.c_int(), ctypes.c_double()
lib.pannotia_size(w, ctypes.byref(nx), ctypes.byref(ny), ctypes.byref(cell))
year, month = ctypes.c_int64(), ctypes.c_int()
lib.pannotia_time(w, ctypes.byref(year), ctypes.byref(month))
n = nx.value * ny.value


def layer(name):
    buf = (ctypes.c_float * n)()
    check(lib.pannotia_get_layer(w, name.encode(), buf, n), name)
    return buf


sea, t, rain, river = layer("sea"), layer("t_mean"), layer("rain"), layer("river")
land = [i for i in range(n) if sea[i] == 0.0]
print("world %d x %d cells of %.0f km, year %d" % (nx.value, ny.value, cell.value / 1000.0, year.value))
print("land: %.1f%% of the cells; mean temperature %.2f C; mean rain %.0f mm/yr" % (
    100.0 * len(land) / n, sum(t[i] for i in land) / len(land), sum(rain[i] for i in land) / len(land)))
big = max(range(n), key=lambda i: river[i])
print("largest river: %.3g m3/yr at cell (x %d, y %d)" % (river[big], big % nx.value, big // nx.value))
try:
    import numpy as np
    a = np.frombuffer(t, dtype=np.float32).reshape(ny.value, nx.value)
    print("with numpy: temperature from %.1f to %.1f C" % (a.min(), a.max()))
except ImportError:
    pass
lib.pannotia_destroy(w)
