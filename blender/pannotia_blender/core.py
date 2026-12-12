# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 the authors of Pannotia
#
# The work of the add-on that does not touch Blender's user interface: run the Pannotia program, read the fields file it
# writes, build the terrain and water meshes, write the layers as mesh attributes, and colour a layer for display.
#
# The add-on never loads the Pannotia library into Blender. It runs bin/pannotia of a release folder as a separate
# program (pannotia.h of the release) and reads the fields file that program writes:
#   "PNFIELD1", int32 nx, ny, float64 cell size (m), int32 count, then per layer a 32-byte name and nx * ny float32,
#   cell (x, y) at y * nx + x.
# Mesh: vertex (x, y) of the grid is cell (x, y); Blender X is the column, Blender Y the row (so the layers "towards the
# higher column / row" point along +X / +Y); one Blender unit is one cell; heights are the ground in cells, times the
# height exaggeration. Every layer becomes a float attribute on the points, with the engine's own name and value.
import os
import re
import struct
import subprocess
from collections import OrderedDict

import numpy as np

FIELD_MAGICS = (b"PNFIELD1", b"ICSURV1\0")
RIVER_THRESHOLD = 1.0e9     # m3/yr: a cell with more river flow is drawn as river
COLOR_ATTR = "pn_color"
TERRAIN_NAME = "Pannotia terrain"
WATER_NAME = "Pannotia water"
RIVER_NAME = "Pannotia rivers"
RIVER_LIFT = 0.05           # cells: the river lines float this much above the ground, so the ground does not hide them


class PannotiaError(Exception):
    pass


# ---------------------------------------------------------------- the program

def program_path(release_dir):
    name = "pannotia.exe" if os.name == "nt" else "pannotia"
    return os.path.join(release_dir, "bin", name)


def worlds_in(release_dir):
    folder = os.path.join(release_dir, "worlds")
    if not os.path.isdir(folder):
        return []
    return sorted(f for f in os.listdir(folder) if f.endswith(".pnw"))


def command(release_dir, args):
    exe = program_path(release_dir)
    if not os.path.isfile(exe):
        raise PannotiaError("no Pannotia program at %s: set the release folder" % exe)
    return [exe] + [str(a) for a in args]


def check_run(proc_returncode, out, err, cmd):
    if proc_returncode != 0:
        msg = (err or out or "").strip().splitlines()
        raise PannotiaError("pannotia failed: %s" % (msg[-1] if msg else "exit %d" % proc_returncode))
    return out


def run(release_dir, args):
    cmd = command(release_dir, args)
    p = subprocess.run(cmd, capture_output=True, text=True)
    return check_run(p.returncode, p.stdout, p.stderr, cmd)


STATUS = re.compile(r"year (-?\d+), month (-?\d+), hash ([0-9a-f]+)")


def last_status(out):
    """(year, month, hash) of the last status line the program printed."""
    found = STATUS.findall(out)
    if not found:
        raise PannotiaError("the program printed no status")
    year, month, h = found[-1]
    return int(year), int(month), h


def step_args(world, state, fields, load, years):
    a = ["--world", world]
    if load:
        a += ["--load", state]
    if years > 0:
        a += ["--years", years]
    return a + ["--save", state, "--out", fields]


LAYER_LINE = re.compile(r"^    (\S+)\s+(.*?)(\s+after a step)?\s*$")


def catalog(release_dir):
    """The groups and layers the program lists: OrderedDict group -> list of (listed name, kind, unit, monthly, after_step).
    A 12-month layer is listed once as "<kind>_mMM"; its months are the layers "<kind>_m00" .. "<kind>_m11"."""
    out = run(release_dir, ["--list"])
    groups = OrderedDict()
    current = None
    for line in out.splitlines():
        if not line.startswith(" ") and ":" in line:
            current = line.split(":", 1)[0]
            groups[current] = []
            continue
        m = LAYER_LINE.match(line)
        if m and current is not None:
            name, unit, after = m.group(1), m.group(2), m.group(3) is not None
            monthly = name.endswith("_mMM")
            groups[current].append((name, name[:-4] if monthly else name, unit, monthly, after))
    if not groups:
        raise PannotiaError("the program listed no groups")
    return groups


# ---------------------------------------------------------------- the fields file

class Fields:
    def __init__(self, nx, ny, cell_m, layers):
        self.nx, self.ny, self.cell_m, self.layers = nx, ny, cell_m, layers

    def __getitem__(self, name):
        return self.layers[name]

    def __contains__(self, name):
        return name in self.layers


def read_fields(path):
    with open(path, "rb") as f:
        data = f.read()
    if len(data) < 28 or data[:8] not in FIELD_MAGICS:
        raise PannotiaError("%s is not a fields file of Pannotia" % path)
    nx, ny = struct.unpack_from("<ii", data, 8)
    (cell_m,) = struct.unpack_from("<d", data, 16)
    (count,) = struct.unpack_from("<i", data, 24)
    n = nx * ny
    if nx <= 0 or ny <= 0 or count < 0 or len(data) != 28 + count * (32 + 4 * n):
        raise PannotiaError("%s has a wrong size" % path)
    layers = OrderedDict()
    off = 28
    for _ in range(count):
        name = data[off:off + 32].split(b"\0", 1)[0].decode("ascii")
        off += 32
        layers[name] = np.frombuffer(data, dtype="<f4", count=n, offset=off)
        off += 4 * n
    return Fields(nx, ny, cell_m, layers)


# ---------------------------------------------------------------- meshes

def grid_quads(nx, ny, keep=None):
    """Vertex indices of the quads of an nx x ny grid, counter-clockwise seen from +Z; keep: bool per cell (vertex),
    a quad stays only if its four corners are kept."""
    x, y = np.meshgrid(np.arange(nx - 1), np.arange(ny - 1))
    v0 = (y * nx + x).ravel()
    q = np.stack([v0, v0 + 1, v0 + nx + 1, v0 + nx], axis=1)
    if keep is not None:
        q = q[keep[q].all(axis=1)]
    return q


def heights(z_m, cell_m, exaggeration):
    return (np.asarray(z_m, dtype=np.float64) / cell_m * exaggeration).astype(np.float32)


def fill_mesh(mesh, co, quads):
    mesh.clear_geometry()
    mesh.vertices.add(len(co))
    mesh.vertices.foreach_set("co", np.ascontiguousarray(co, dtype=np.float32).ravel())
    mesh.loops.add(quads.size)
    mesh.loops.foreach_set("vertex_index", np.ascontiguousarray(quads, dtype=np.int32).ravel())
    mesh.polygons.add(len(quads))
    mesh.polygons.foreach_set("loop_start", np.arange(0, quads.size, 4, dtype=np.int32))
    mesh.update(calc_edges=True)
    mesh.polygons.foreach_set("use_smooth", np.ones(len(quads), dtype=bool))


def grid_co(nx, ny, z):
    x, y = np.meshgrid(np.arange(nx, dtype=np.float32) - (nx - 1) / 2.0, np.arange(ny, dtype=np.float32) - (ny - 1) / 2.0)
    return np.stack([x.ravel(), y.ravel(), z], axis=1)


def object_for(bpy, name, mesh):
    ob = bpy.data.objects.get(name)
    if ob is None:
        ob = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(ob)
    elif ob.data != mesh:
        ob.data = mesh
    return ob


def build_terrain(bpy, fields, exaggeration):
    """The terrain object: the grid at the ground height (the sea bed below the sea), every layer an attribute."""
    nx, ny = fields.nx, fields.ny
    mesh = bpy.data.meshes.get(TERRAIN_NAME) or bpy.data.meshes.new(TERRAIN_NAME)
    if len(mesh.vertices) != nx * ny:
        for a in [a.name for a in mesh.attributes if not a.name.startswith(".") and a.name not in ("position", "sharp_face")]:
            mesh.attributes.remove(mesh.attributes[a])
        fill_mesh(mesh, grid_co(nx, ny, heights(fields["z"], fields.cell_m, exaggeration)), grid_quads(nx, ny))
    else:
        set_heights(mesh, fields["z"], fields.cell_m, exaggeration)
    write_layers(mesh, fields)
    ob = object_for(bpy, TERRAIN_NAME, mesh)
    ob["pannotia_cell_m"] = fields.cell_m
    ob["pannotia_nx"] = nx
    ob["pannotia_ny"] = ny
    return ob


def set_heights(mesh, z_m, cell_m, exaggeration):
    co = np.empty(len(mesh.vertices) * 3, dtype=np.float32)
    mesh.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    co[:, 2] = heights(z_m, cell_m, exaggeration)
    mesh.vertices.foreach_set("co", co.ravel())
    mesh.update()


def write_layers(mesh, fields):
    for name, values in fields.layers.items():
        a = mesh.attributes.get(name)
        if a is not None and (a.data_type != "FLOAT" or a.domain != "POINT"):
            mesh.attributes.remove(a)
            a = None
        if a is None:
            a = mesh.attributes.new(name, "FLOAT", "POINT")
        a.data.foreach_set("value", values)


def layer_of(mesh, name):
    a = mesh.attributes.get(name)
    if a is None:
        return None
    v = np.empty(len(a.data), dtype=np.float32)
    a.data.foreach_get("value", v)
    return v


def build_water(bpy, fields, exaggeration):
    """The water object: the sea at level 0 and every lake at its filled surface, over the water cells only."""
    nx, ny = fields.nx, fields.ny
    sea = fields["sea"] != 0
    lake = (fields["lake"] != 0) & ~sea
    wet = sea | lake
    level = np.where(lake, np.maximum(fields["z_fill"], fields["z"]), 0.0)
    quads = grid_quads(nx, ny, wet)
    used, inverse = np.unique(quads, return_inverse=True)
    co = grid_co(nx, ny, heights(level, fields.cell_m, exaggeration))[used]
    mesh = bpy.data.meshes.get(WATER_NAME) or bpy.data.meshes.new(WATER_NAME)
    fill_mesh(mesh, co, inverse.reshape(-1, 4))
    ob = object_for(bpy, WATER_NAME, mesh)
    mat = bpy.data.materials.get(WATER_NAME) or bpy.data.materials.new(WATER_NAME)
    if getattr(mat, "node_tree", None) is None and hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = (0.05, 0.18, 0.32, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.15
    mat.diffuse_color = (0.05, 0.18, 0.32, 1.0)
    if not mesh.materials:
        mesh.materials.append(mat)
    return ob


def surface_level(fields):
    """Where water would stand: the sea at 0, a lake at its filled surface, the ground elsewhere (m)."""
    sea = fields["sea"] != 0
    lake = (fields["lake"] != 0) & ~sea
    z = np.asarray(fields["z"], dtype=np.float64)
    return np.where(sea, 0.0, np.where(lake, np.maximum(np.asarray(fields["z_fill"], dtype=np.float64), z), z))


def river_radius(flow, width):
    """Half width of a river line, in cells: 0.025 at 1e9 m3/yr, +0.075 for every factor 10, times width."""
    return width * 0.5 * (0.05 + 0.15 * np.log10(np.maximum(flow, RIVER_THRESHOLD) / RIVER_THRESHOLD))


def build_rivers(bpy, fields, exaggeration, width):
    """The river lines: from every land cell with at least RIVER_THRESHOLD of river flow to the cell its water goes to
    (the engine's receiver), at the water surface; a geometry-nodes tube gives them a width that grows with the flow."""
    nx, ny = fields.nx, fields.ny
    flow = np.asarray(fields["river"], dtype=np.float64)
    rec = np.asarray(fields["receiver"]).astype(np.int64)
    land = fields["sea"] == 0
    src = np.nonzero((flow >= RIVER_THRESHOLD) & land & (rec >= 0))[0]
    dst = rec[src]
    used, inverse = np.unique(np.concatenate([src, dst]), return_inverse=True)
    level = heights(surface_level(fields), fields.cell_m, exaggeration) + np.float32(RIVER_LIFT)
    co = grid_co(nx, ny, level)[used]
    edges = inverse.reshape(2, -1).T
    mesh = bpy.data.meshes.get(RIVER_NAME) or bpy.data.meshes.new(RIVER_NAME)
    mesh.clear_geometry()
    mesh.vertices.add(len(co))
    mesh.vertices.foreach_set("co", np.ascontiguousarray(co, dtype=np.float32).ravel())
    mesh.edges.add(len(edges))
    mesh.edges.foreach_set("vertices", np.ascontiguousarray(edges, dtype=np.int32).ravel())
    mesh.update()
    # the width at a point: of the largest flow through it (a mouth carries the flow of the river that ends there)
    pflow = np.zeros(len(used))
    np.maximum.at(pflow, inverse[:len(src)], flow[src])
    np.maximum.at(pflow, inverse[len(src):], flow[src])
    a = mesh.attributes.get("pn_radius") or mesh.attributes.new("pn_radius", "FLOAT", "POINT")
    a.data.foreach_set("value", river_radius(pflow, width).astype(np.float32))
    ob = object_for(bpy, RIVER_NAME, mesh)
    mat = bpy.data.materials.get(RIVER_NAME) or bpy.data.materials.new(RIVER_NAME)
    if getattr(mat, "node_tree", None) is None and hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf is not None:
        bsdf.inputs["Base Color"].default_value = RIVER + (1.0,)
        bsdf.inputs["Roughness"].default_value = 0.2
    mat.diffuse_color = RIVER + (1.0,)
    if ob.modifiers.get("Pannotia tubes") is None:
        mod = ob.modifiers.new("Pannotia tubes", "NODES")
        mod.node_group = river_tubes(bpy, mat)
    return ob, len(src)


def river_tubes(bpy, mat):
    ng = bpy.data.node_groups.get("Pannotia river tubes")
    if ng is not None:
        return ng
    ng = bpy.data.node_groups.new("Pannotia river tubes", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    n = ng.nodes
    gi, go = n.new("NodeGroupInput"), n.new("NodeGroupOutput")
    to_curve = n.new("GeometryNodeMeshToCurve")
    radius = n.new("GeometryNodeSetCurveRadius")
    named = n.new("GeometryNodeInputNamedAttribute")
    named.data_type = "FLOAT"
    named.inputs["Name"].default_value = "pn_radius"
    circle = n.new("GeometryNodeCurvePrimitiveCircle")
    circle.inputs["Resolution"].default_value = 6
    circle.inputs["Radius"].default_value = 1.0
    to_mesh = n.new("GeometryNodeCurveToMesh")
    setmat = n.new("GeometryNodeSetMaterial")
    setmat.inputs["Material"].default_value = mat
    L = ng.links
    L.new(gi.outputs[0], to_curve.inputs["Mesh"])
    L.new(to_curve.outputs["Curve"], radius.inputs["Curve"])
    L.new(named.outputs["Attribute"], radius.inputs["Radius"])
    L.new(radius.outputs["Curve"], to_mesh.inputs["Curve"])
    L.new(circle.outputs["Curve"], to_mesh.inputs["Profile Curve"])
    if "Scale" in to_mesh.inputs:   # Blender 4.4 and later: the profile is scaled by this input, not by the curve radius
        L.new(named.outputs["Attribute"], to_mesh.inputs["Scale"])
    L.new(to_mesh.outputs["Mesh"], setmat.inputs["Geometry"])
    L.new(setmat.outputs["Geometry"], go.inputs[0])
    for i, node in enumerate((gi, to_curve, radius, to_mesh, setmat, go)):
        node.location = (220 * i, 0)
    named.location, circle.location = (220, -220), (440, -260)
    return ng


# ---------------------------------------------------------------- colours

def ramp(stops, t):
    """Piecewise-linear colour ramp: stops [(position, (r, g, b))], t in [0, 1] -> (n, 3)."""
    pos = np.array([s[0] for s in stops], dtype=np.float64)
    col = np.array([s[1] for s in stops], dtype=np.float64)
    t = np.clip(np.asarray(t, dtype=np.float64), 0.0, 1.0)
    return np.stack([np.interp(t, pos, col[:, k]) for k in range(3)], axis=1)


def hexc(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


# one hue, light to dark, per group; temperatures and signed motions: two hues around a grey middle
SEQUENTIAL = {
    "water": ["#eef4fa", "#7fb2d9", "#08306b"],
    "vegetation": ["#f7f4d8", "#9cc68a", "#0b4d1e"],
    "ice": ["#2b3440", "#8fa3b8", "#ffffff"],
    "climate": ["#f3f0f7", "#a99bcc", "#3f1d70"],
    "energy": ["#fdf0e0", "#f0a35c", "#7a2e05"],
    "geology": ["#f3eee6", "#b89c7c", "#4a3520"],
    "terrain": ["#f2f2f2", "#9a9a9a", "#2a2a2a"],
}
DIVERGING = ["#2a5d9f", "#7fa6cf", "#dcdcdc", "#e8a27f", "#a8321c"]
DIVERGING_NAMES = ("t_mean", "t_min", "t_max", "t", "tc", "vx", "vy", "om", "gw_flow_x", "gw_flow_y")
LOG_NAMES = ("river",)
LAND = [(0.0, hexc("#3d6b35")), (0.15, hexc("#6e9a4c")), (0.35, hexc("#b6ad6a")), (0.6, hexc("#8f6c4a")),
        (0.8, hexc("#7d7873")), (1.0, hexc("#f4f4f4"))]
SEA = [(0.0, hexc("#0e2f55")), (0.7, hexc("#2f6aa3")), (1.0, hexc("#6fa8d6"))]
LAKE = hexc("#3f8fc4")
RIVER = hexc("#2463a6")


def kind_of(name):
    m = re.match(r"^(.*)_m(\d\d)$", name)
    return m.group(1) if m else name


def landscape_colors(fields_get):
    """Land by height, the sea by depth, lakes (the rivers are their own object, build_rivers)."""
    z = np.asarray(fields_get("z"), dtype=np.float64)
    sea = np.asarray(fields_get("sea")) != 0
    lake = (np.asarray(fields_get("lake")) != 0) & ~sea
    rgb = np.empty((z.size, 3))
    land = ~sea
    top = max(float(z[land].max()) if land.any() else 1.0, 1.0)
    rgb[land] = ramp(LAND, np.sqrt(np.clip(z[land], 0.0, None) / top))
    deep = max(float(-z[sea].min()) if sea.any() else 1.0, 1.0)
    rgb[sea] = ramp(SEA, 1.0 - np.clip(-z[sea], 0.0, None) / deep)
    rgb[lake] = LAKE
    return rgb, "land by height (0 .. %.0f m), sea by depth (to %.0f m), lakes" % (top, -deep)


def layer_colors(name, group, unit, values):
    """Colours of one layer and a legend line: the range shown is the 1st to 99th percentile (log10 for river flow)."""
    v = np.asarray(values, dtype=np.float64)
    kind = kind_of(name)
    finite = np.isfinite(v)
    if unit == "class":
        ids = np.where(finite, v, -1).astype(np.int64)
        if set(np.unique(ids)) <= {0, 1}:
            rgb = np.where((ids == 1)[:, None], hexc("#c8553d"), hexc("#d9d9d9"))
            return rgb, "%s: 1 red, 0 grey" % name
        h = (ids * 2654435761) % 4294967296
        rgb = np.stack([(h >> s & 255) / 255.0 * 0.6 + 0.3 for s in (0, 8, 16)], axis=1)
        rgb[ids < 0] = hexc("#202020")
        return rgb, "%s: one colour per value" % name
    scale = "linear"
    if kind in LOG_NAMES:
        v = np.log10(np.maximum(v, 1.0))
        scale = "log10"
    if not finite.any():
        return np.full((v.size, 3), 0.5), "%s: no values" % name
    lo, hi = np.percentile(v[finite], [1.0, 99.0])
    if kind in DIVERGING_NAMES:
        # 0 (freezing, no motion) is the grey middle; each side is stretched to its own extreme
        lo, hi = min(lo, -1e-12), max(hi, 1e-12)
        t = np.where(v < 0, 0.5 - 0.5 * v / lo, 0.5 + 0.5 * v / hi)
        stops = [(i / (len(DIVERGING) - 1), hexc(c)) for i, c in enumerate(DIVERGING)]
        rgb = ramp(stops, np.where(finite, t, 0.5))
    else:
        span = hi - lo if hi > lo else 1.0
        t = (v - lo) / span
        seq = SEQUENTIAL.get(group, SEQUENTIAL["climate"])
        stops = [(i / (len(seq) - 1), hexc(c)) for i, c in enumerate(seq)]
        rgb = ramp(stops, np.where(finite, t, 0.0))
    if scale == "log10":
        legend = "%s: 10^%.1f .. 10^%.1f %s" % (name, lo, hi, unit)
    else:
        legend = "%s: %.4g .. %.4g %s" % (name, lo, hi, unit)
    return rgb, legend


def write_colors(mesh, rgb):
    a = mesh.color_attributes.get(COLOR_ATTR)
    if a is None:
        a = mesh.color_attributes.new(COLOR_ATTR, "FLOAT_COLOR", "POINT")
    rgba = np.ones((len(rgb), 4), dtype=np.float32)
    rgba[:, :3] = rgb
    a.data.foreach_set("color", rgba.ravel())
    mesh.color_attributes.active_color = a
    mesh.color_attributes.render_color_index = mesh.color_attributes.active_color_index


def terrain_material(bpy, mesh):
    mat = bpy.data.materials.get(TERRAIN_NAME) or bpy.data.materials.new(TERRAIN_NAME)
    if getattr(mat, "node_tree", None) is None and hasattr(mat, "use_nodes"):
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes.get("Principled BSDF")
    attr = nt.nodes.get("Pannotia colour")
    if attr is None:
        attr = nt.nodes.new("ShaderNodeAttribute")
        attr.name = "Pannotia colour"
        attr.location = (-350, 250)
    attr.attribute_type = "GEOMETRY"
    attr.attribute_name = COLOR_ATTR
    if bsdf is not None:
        nt.links.new(attr.outputs["Color"], bsdf.inputs["Base Color"])
        bsdf.inputs["Roughness"].default_value = 0.9
    if not mesh.materials:
        mesh.materials.append(mat)
    return mat
