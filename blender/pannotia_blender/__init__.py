# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 the authors of Pannotia
#
# Pannotia for Blender: open a world of a Pannotia release, step it year by year, and draw any of its 220 layers on the
# terrain. The add-on runs the release's bin/pannotia as a separate program and reads the file it writes; it never loads
# the Pannotia library into Blender. Sidebar of the 3D view, tab "Pannotia".
#
# The engine computes a whole year at a time; the month slider moves through the 12 months of the year just computed.
import os
import re
import subprocess
import tempfile

import bpy
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty

from . import core

GROUPS = [("LANDSCAPE", "Landscape", "Land by height, the sea by depth, lakes"),
          ("terrain", "Terrain", "Ground height and the sea"),
          ("water", "Water", "Lakes, rivers, rain, runoff, ground water"),
          ("vegetation", "Vegetation", "Leaves, wood, water debt"),
          ("ice", "Ice", "Snow and ice"),
          ("climate", "Climate", "The year's temperatures and light, and the 12 months"),
          ("energy", "Energy", "The energy field"),
          ("geology", "Geology", "Rock layers and plates of the deep history")]

_catalogs = {}       # release folder -> core.catalog(...)
_items = {}          # enum items handed to Blender must stay referenced
_busy = [False]


def settings(context):
    return context.scene.pannotia


def release_dir(s):
    return bpy.path.abspath(s.release_dir) if s.release_dir else ""


def catalog_of(s, quiet=True):
    d = release_dir(s)
    if d not in _catalogs:
        try:
            _catalogs[d] = core.catalog(d)
        except core.PannotiaError:
            if not quiet:
                raise
            return {}
    return _catalogs[d]


def world_items(self, context):
    d = release_dir(self)
    items = [(w, w[:-4], os.path.join(d, "worlds", w)) for w in core.worlds_in(d)] if d else []
    if not items:
        items = [("NONE", "(no worlds found)", "Set the release folder of Pannotia")]
    _items["worlds"] = items
    return items


def layer_items(self, context):
    if self.group == "LANDSCAPE":
        items = [("LANDSCAPE", "Land, sea, lakes, rivers", "")]
    else:
        items = []
        for listed, kind, unit, monthly, after in catalog_of(self).get(self.group, []):
            label = "%s (%s)%s" % (kind, unit, ", 12 months" if monthly else "")
            items.append((listed, label, "after a year step" if after else ""))
        if not items:
            items = [("NONE", "(open a world first)", "")]
    _items["layers", self.group] = items
    return items


def layer_entry(s):
    """(kind, unit, monthly) of the layer chosen."""
    for listed, kind, unit, monthly, after in catalog_of(s).get(s.group, []):
        if listed == s.layer:
            return kind, unit, monthly
    return None


def show(context):
    """Colour the terrain with the layer chosen in the sidebar."""
    s = settings(context)
    ob = bpy.data.objects.get(core.TERRAIN_NAME)
    if ob is None:
        return
    mesh = ob.data
    if s.group == "LANDSCAPE":
        rgb, legend = core.landscape_colors(lambda n: core.layer_of(mesh, n))
    else:
        e = layer_entry(s)
        if e is None:
            return
        name, unit, monthly = e
        attr = "%s_m%02d" % (name, s.month) if monthly else name
        values = core.layer_of(mesh, attr)
        if values is None:
            s.legend = "%s: not there yet (step a year)" % attr
            return
        rgb, legend = core.layer_colors(attr, s.group, unit, values)
    core.write_colors(mesh, rgb)
    core.terrain_material(bpy, mesh)
    s.legend = legend
    visible = s.group == "LANDSCAPE" or s.water_over_layers
    for name in (core.WATER_NAME, core.RIVER_NAME):
        o = bpy.data.objects.get(name)
        if o is not None:
            o.hide_viewport = o.hide_render = not visible


def _on_display(self, context):
    show(context)


def _on_group(self, context):
    items = layer_items(self, context)
    if items:
        self.layer = items[0][0]   # setting the layer shows it


def _on_exaggeration(self, context):
    ob = bpy.data.objects.get(core.TERRAIN_NAME)
    if ob is None or not self.fields_file or not os.path.isfile(self.fields_file):
        return
    z = core.layer_of(ob.data, "z")
    if z is None:
        return
    core.set_heights(ob.data, z, ob["pannotia_cell_m"], self.exaggeration)
    fields = core.read_fields(self.fields_file)
    core.build_water(bpy, fields, self.exaggeration)
    core.build_rivers(bpy, fields, self.exaggeration, self.river_width)


def _on_river_width(self, context):
    if self.fields_file and os.path.isfile(self.fields_file) and bpy.data.objects.get(core.RIVER_NAME) is not None:
        core.build_rivers(bpy, core.read_fields(self.fields_file), self.exaggeration, self.river_width)


class PannotiaSettings(bpy.types.PropertyGroup):
    release_dir: StringProperty(name="Release folder", subtype="DIR_PATH",
                                description="The Pannotia release folder (with bin/, lib/ and worlds/)")
    world: EnumProperty(name="World", items=world_items, description="A world file of the release (one era of the sample world)")
    first_year: BoolProperty(name="Compute its first year", default=True,
                             description="Open the world and compute one year, so the layers of a year (rain, rivers, climate) are there")
    years: IntProperty(name="Years", default=1, min=1, max=1000, description="Years to step")
    exaggeration: FloatProperty(name="Height exaggeration", default=40.0, min=0.0, soft_max=200.0, update=_on_exaggeration,
                                description="Heights are drawn this many times taller (one Blender unit is one cell)")
    river_width: FloatProperty(name="River width", default=1.0, min=0.0, soft_max=10.0, update=_on_river_width,
                               description="Rivers (from 1e9 m3/yr) are drawn this many times wider; the width grows with the flow")
    water_over_layers: BoolProperty(name="Water and rivers over layers", default=False, update=_on_display,
                                    description="Also show the water and the rivers when a layer is drawn (always with the landscape)")
    group: EnumProperty(name="Group", items=GROUPS, update=_on_group)
    layer: EnumProperty(name="Layer", items=layer_items, update=_on_display)
    month: IntProperty(name="Month", default=0, min=0, max=11, update=_on_display,
                       description="Month of the year just computed (month 0 starts at the summer solstice)")
    opened_world: StringProperty(name="World opened")
    year: IntProperty(name="Year", default=-1)
    engine_month: IntProperty(name="Engine month", default=-1)
    world_hash: StringProperty(name="Hash")
    legend: StringProperty(name="Legend")
    state_file: StringProperty(name="State file")
    fields_file: StringProperty(name="Fields file")


def cache_dir():
    try:
        return bpy.utils.extension_path_user(__package__, path="cache", create=True)
    except Exception:
        d = os.path.join(tempfile.gettempdir(), "pannotia")
        os.makedirs(d, exist_ok=True)
        return d


def cache_paths(context, world):
    key = re.sub(r"[^A-Za-z0-9_-]+", "_", "%s-%s" % (os.path.splitext(world)[0], context.scene.name))
    d = cache_dir()
    return os.path.join(d, key + ".pns"), os.path.join(d, key + ".fields")


def apply_result(context, out):
    """Read what the program wrote and bring the scene up to date."""
    s = settings(context)
    year, month, h = core.last_status(out)
    fields = core.read_fields(s.fields_file)
    terrain = core.build_terrain(bpy, fields, s.exaggeration)
    core.build_water(bpy, fields, s.exaggeration)
    core.build_rivers(bpy, fields, s.exaggeration, s.river_width)
    core.terrain_material(bpy, terrain.data)
    s.year, s.engine_month, s.world_hash = year, month, h
    show(context)
    return year


class _ProgramRun:
    """Runs bin/pannotia: at once in background Blender, otherwise beside Blender (the interface stays usable)."""
    _proc = None
    _timer = None

    def arguments(self, context):
        raise NotImplementedError

    def execute(self, context):
        if _busy[0]:
            self.report({"WARNING"}, "Pannotia is still computing")
            return {"CANCELLED"}
        s = settings(context)
        try:
            args = self.arguments(context)
            cmd = core.command(release_dir(s), args)
        except core.PannotiaError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        if bpy.app.background:
            p = subprocess.run(cmd, capture_output=True, text=True)
            return self.done(context, p.returncode, p.stdout, p.stderr, cmd)
        self._proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        _busy[0] = True
        wm = context.window_manager
        self._timer = wm.event_timer_add(0.25, window=context.window)
        wm.modal_handler_add(self)
        context.workspace.status_text_set("Pannotia: computing ...")
        return {"RUNNING_MODAL"}

    def modal(self, context, event):
        if event.type != "TIMER" or self._proc.poll() is None:
            return {"PASS_THROUGH"}
        out, err = self._proc.communicate()
        context.window_manager.event_timer_remove(self._timer)
        context.workspace.status_text_set(None)
        _busy[0] = False
        return self.done(context, self._proc.returncode, out, err, self._proc.args)

    def done(self, context, code, out, err, cmd):
        try:
            core.check_run(code, out, err, cmd)
            year = apply_result(context, out)
        except (core.PannotiaError, OSError) as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, "Pannotia: year %d" % year)
        return {"FINISHED"}


class PANNOTIA_OT_open(_ProgramRun, bpy.types.Operator):
    bl_idname = "pannotia.open_world"
    bl_label = "Open world"
    bl_description = "Open the world chosen and build its terrain"

    def arguments(self, context):
        s = settings(context)
        d = release_dir(s)
        if s.world in ("", "NONE"):
            raise core.PannotiaError("choose a world first (set the release folder)")
        world = os.path.join(d, "worlds", s.world)
        s.state_file, s.fields_file = cache_paths(context, s.world)
        s.opened_world = world
        catalog_of(s, quiet=False)
        return core.step_args(world, s.state_file, s.fields_file, False, 1 if s.first_year else 0)


class PANNOTIA_OT_step(_ProgramRun, bpy.types.Operator):
    bl_idname = "pannotia.step_years"
    bl_label = "Step"
    bl_description = "Compute the next years of the world opened"

    def arguments(self, context):
        s = settings(context)
        if not s.opened_world or not os.path.isfile(s.state_file):
            raise core.PannotiaError("open a world first")
        return core.step_args(s.opened_world, s.state_file, s.fields_file, True, s.years)


class PANNOTIA_OT_refresh(bpy.types.Operator):
    bl_idname = "pannotia.refresh"
    bl_label = "Look again"
    bl_description = "Look again for the program, its layers and the worlds in the release folder"

    def execute(self, context):
        _catalogs.pop(release_dir(settings(context)), None)
        try:
            catalog_of(settings(context), quiet=False)
        except core.PannotiaError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        return {"FINISHED"}


class PANNOTIA_PT_panel(bpy.types.Panel):
    bl_label = "Pannotia"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Pannotia"

    def draw(self, context):
        s = settings(context)
        col = self.layout.column()
        col.prop(s, "release_dir")
        row = col.row(align=True)
        row.prop(s, "world")
        row.operator("pannotia.refresh", text="", icon="FILE_REFRESH")
        col.prop(s, "first_year")
        col.operator("pannotia.open_world", icon="WORLD")
        row = col.row(align=True)
        row.prop(s, "years")
        row.operator("pannotia.step_years", icon="PLAY")
        if s.opened_world:
            box = col.box()
            box.label(text="%s, year %d" % (os.path.basename(s.opened_world)[:-4], s.year))
            box.label(text="hash %s" % s.world_hash)
        col.separator()
        col.prop(s, "group")
        col.prop(s, "layer")
        e = layer_entry(s) if s.group != "LANDSCAPE" else None
        if e is not None and e[2]:
            col.prop(s, "month", slider=True)
        col.prop(s, "exaggeration")
        col.prop(s, "river_width")
        col.prop(s, "water_over_layers")
        if s.legend:
            col.label(text=s.legend)


CLASSES = (PannotiaSettings, PANNOTIA_OT_open, PANNOTIA_OT_step, PANNOTIA_OT_refresh, PANNOTIA_PT_panel)


def register():
    for c in CLASSES:
        bpy.utils.register_class(c)
    bpy.types.Scene.pannotia = PointerProperty(type=PannotiaSettings)


def unregister():
    del bpy.types.Scene.pannotia
    for c in reversed(CLASSES):
        bpy.utils.unregister_class(c)
