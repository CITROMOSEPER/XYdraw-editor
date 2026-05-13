# XYdraw Editor — export.py
import re
from project import (Line2D, Rect2D, Circle2D, Ellipse2D, Bezier2D, Raster2D,
                     Line3D, Polygon3D)

def _sanitize(name):
    s = re.sub(r'[^A-Za-z0-9_]', '_', name)
    if s and s[0].isdigit(): s = '_' + s
    return s or "object"

def _2d_code(elem, obj_var, offset):
    ox = " + offset_x" if offset else ""
    oy = " + offset_y" if offset else ""
    t = elem.type
    if t == "line":
        return (f"{obj_var}.line({elem.start_x}{ox}, {elem.start_y}{oy}, "
                f"{elem.end_x}{ox}, {elem.end_y}{oy});")
    elif t == "rectangle":
        return (f"{obj_var}.rectangle({elem.x}{ox}, {elem.y}{oy}, "
                f"{elem.width}, {elem.height});")
    elif t == "circle":
        return f"{obj_var}.circle({elem.cx}{ox}, {elem.cy}{oy}, {elem.r});"
    elif t == "ellipse":
        return (f"{obj_var}.ellipse({elem.cx}{ox}, {elem.cy}{oy}, "
                f"{elem.rx}, {elem.ry});")
    elif t == "bezier":
        return (f"{obj_var}.bezier_curve("
                f"{elem.a1x}{ox}, {elem.a1y}{oy}, "
                f"{elem.a2x}{ox}, {elem.a2y}{oy}, "
                f"{elem.cp1x}{ox}, {elem.cp1y}{oy}, "
                f"{elem.cp2x}{ox}, {elem.cp2y}{oy});")
    elif t == "raster":
        cells_str = ", ".join("1" if c else "0" for c in elem.cells)
        vn = f"raster_{_sanitize(obj_var)}"
        return (f"bool {vn}[] = {{{cells_str}}};\n"
                f"    {obj_var}.render_raster({vn}, {elem.x_size}, {elem.y_size});")
    return f"// unknown: {t}"

def _3d_wire(elem, obj_var, offset):
    ox = " + offset_x" if offset else ""
    oy = " + offset_y" if offset else ""
    oz = " + offset_z" if offset else ""
    cam = "cam_x, cam_y, cam_z, cam_x_dir, cam_y_dir, cam_z_dir"
    t = elem.type
    if t == "line3d":
        return (f"{obj_var}.threeD_line({elem.sx}{ox}, {elem.sy}{oy}, {elem.sz}{oz}, "
                f"{elem.ex}{ox}, {elem.ey}{oy}, {elem.ez}{oz}, {cam});")
    elif t == "polygon3d":
        return (f"{obj_var}.polygon({elem.p1x}{ox}, {elem.p1y}{oy}, {elem.p1z}{oz}, "
                f"{elem.p2x}{ox}, {elem.p2y}{oy}, {elem.p2z}{oz}, "
                f"{elem.p3x}{ox}, {elem.p3y}{oy}, {elem.p3z}{oz}, {cam});")
    return f"// unknown 3D: {t}"

def _3d_scene(elem, obj_var, offset):
    ox = " + offset_x" if offset else ""
    oy = " + offset_y" if offset else ""
    oz = " + offset_z" if offset else ""
    t = elem.type
    if t == "line3d":
        return (f"{obj_var}.add_threeD_line_to_scenebuffer("
                f"{elem.sx}{ox}, {elem.sy}{oy}, {elem.sz}{oz}, "
                f"{elem.ex}{ox}, {elem.ey}{oy}, {elem.ez}{oz});")
    elif t == "polygon3d":
        return (f"{obj_var}.add_polygon_to_scenebuffer("
                f"{elem.p1x}{ox}, {elem.p1y}{oy}, {elem.p1z}{oz}, "
                f"{elem.p2x}{ox}, {elem.p2y}{oy}, {elem.p2z}{oz}, "
                f"{elem.p3x}{ox}, {elem.p3y}{oy}, {elem.p3z}{oz});")
    return f"// unknown 3D: {t}"


def generate_code(obj, static=True, occlusion=True, obj_var="XYdraw", brace_style="allman"):
    """
    Generate C++ function for one XYObject.

    brace_style: "allman"  →  void f()\n{\n}\n
                 "kr"      →  void f() {\n}\n
    """
    fname  = f"render_{_sanitize(obj.name)}"
    offset = not static

    args = []
    if offset:
        args += ["int offset_x", "int offset_y", "int offset_z"]
    if obj.otype == "3d" and not occlusion:
        args += ["int cam_x", "int cam_y", "int cam_z",
                 "int cam_x_dir", "int cam_y_dir", "int cam_z_dir"]
    arg_str = ", ".join(args)

    if brace_style == "kr":
        header = f"void {fname}({arg_str}) {{"
        footer = "}"
    else:  # allman
        header = f"void {fname}({arg_str})\n{{"
        footer = "}"

    body_lines = []
    if obj.otype == "2d":
        for elem in obj.elements:
            code = _2d_code(elem, obj_var, offset)
            for ln in code.split("\n"):
                body_lines.append("    " + ln)
    else:
        for elem in obj.elements:
            if occlusion:
                code = _3d_scene(elem, obj_var, offset)
            else:
                code = _3d_wire(elem, obj_var, offset)
            body_lines.append("    " + code)

    return header + "\n" + "\n".join(body_lines) + "\n" + footer