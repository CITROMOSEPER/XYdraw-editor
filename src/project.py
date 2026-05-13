# XYdraw Editor — project.py
# All data-model classes and JSON serialisation

import json, copy


# ─────────────────────────────────────────────────────────────────────────────
# 2D element classes
# ─────────────────────────────────────────────────────────────────────────────

class Line2D:
    type = "line"
    def __init__(self, start_x=10, start_y=10, end_x=120, end_y=120):
        self.start_x = int(start_x); self.start_y = int(start_y)
        self.end_x   = int(end_x);   self.end_y   = int(end_y)

    def to_dict(self):
        return dict(type=self.type, start_x=self.start_x, start_y=self.start_y,
                    end_x=self.end_x, end_y=self.end_y)

    @staticmethod
    def from_dict(d):
        return Line2D(d["start_x"], d["start_y"], d["end_x"], d["end_y"])

    def clone(self): return copy.deepcopy(self)


class Rect2D:
    type = "rectangle"
    def __init__(self, x=20, y=20, width=80, height=60):
        self.x = int(x); self.y = int(y)
        self.width = int(width); self.height = int(height)

    def to_dict(self):
        return dict(type=self.type, x=self.x, y=self.y, width=self.width, height=self.height)

    @staticmethod
    def from_dict(d):
        return Rect2D(d["x"], d["y"], d["width"], d["height"])

    def clone(self): return copy.deepcopy(self)


class Circle2D:
    type = "circle"
    def __init__(self, cx=128, cy=128, r=60):
        self.cx = int(cx); self.cy = int(cy); self.r = int(r)

    def to_dict(self):
        return dict(type=self.type, cx=self.cx, cy=self.cy, r=self.r)

    @staticmethod
    def from_dict(d):
        return Circle2D(d["cx"], d["cy"], d["r"])

    def clone(self): return copy.deepcopy(self)


class Ellipse2D:
    type = "ellipse"
    def __init__(self, cx=128, cy=128, rx=80, ry=40):
        self.cx = int(cx); self.cy = int(cy)
        self.rx = int(rx); self.ry = int(ry)

    def to_dict(self):
        return dict(type=self.type, cx=self.cx, cy=self.cy, rx=self.rx, ry=self.ry)

    @staticmethod
    def from_dict(d):
        return Ellipse2D(d["cx"], d["cy"], d["rx"], d["ry"])

    def clone(self): return copy.deepcopy(self)


class Bezier2D:
    """Cubic Bézier — args match library: bezier_curve(a1x,a1y, a2x,a2y, cp1x,cp1y, cp2x,cp2y)"""
    type = "bezier"
    def __init__(self, a1x=30, a1y=60, a2x=226, a2y=60,
                 cp1x=80, cp1y=200, cp2x=176, cp2y=200):
        self.a1x  = int(a1x);  self.a1y  = int(a1y)
        self.a2x  = int(a2x);  self.a2y  = int(a2y)
        self.cp1x = int(cp1x); self.cp1y = int(cp1y)
        self.cp2x = int(cp2x); self.cp2y = int(cp2y)

    def to_dict(self):
        return dict(type=self.type,
                    a1x=self.a1x, a1y=self.a1y, a2x=self.a2x, a2y=self.a2y,
                    cp1x=self.cp1x, cp1y=self.cp1y, cp2x=self.cp2x, cp2y=self.cp2y)

    @staticmethod
    def from_dict(d):
        return Bezier2D(d["a1x"], d["a1y"], d["a2x"], d["a2y"],
                        d["cp1x"], d["cp1y"], d["cp2x"], d["cp2y"])

    def clone(self): return copy.deepcopy(self)


class Raster2D:
    """render_raster(bool raster[], x_size, y_size)
    cells[] is row-major with y=0 at bottom (matching DAC/oscilloscope convention).
    cell index = y * x_size + x, y=0 bottom, y=y_size-1 top.
    """
    type = "raster"
    def __init__(self, x_size=8, y_size=8, cells=None):
        self.x_size = int(x_size)
        self.y_size = int(y_size)
        self.cells  = list(cells) if cells else [False] * (x_size * y_size)

    def resize(self, new_xsz, new_ysz):
        new_cells = []
        for y in range(new_ysz):
            for x in range(new_xsz):
                if x < self.x_size and y < self.y_size:
                    new_cells.append(self.cells[y * self.x_size + x])
                else:
                    new_cells.append(False)
        self.x_size = new_xsz
        self.y_size = new_ysz
        self.cells  = new_cells

    def to_dict(self):
        return dict(type=self.type, x_size=self.x_size, y_size=self.y_size,
                    cells=[int(c) for c in self.cells])

    @staticmethod
    def from_dict(d):
        return Raster2D(d["x_size"], d["y_size"], [bool(c) for c in d["cells"]])

    def clone(self): return copy.deepcopy(self)


# ─────────────────────────────────────────────────────────────────────────────
# 3D element classes
# ─────────────────────────────────────────────────────────────────────────────

class Line3D:
    type = "line3d"
    def __init__(self, sx=0, sy=0, sz=0, ex=100, ey=0, ez=0):
        self.sx = int(sx); self.sy = int(sy); self.sz = int(sz)
        self.ex = int(ex); self.ey = int(ey); self.ez = int(ez)

    def to_dict(self):
        return dict(type=self.type,
                    sx=self.sx, sy=self.sy, sz=self.sz,
                    ex=self.ex, ey=self.ey, ez=self.ez)

    @staticmethod
    def from_dict(d):
        return Line3D(d["sx"], d["sy"], d["sz"], d["ex"], d["ey"], d["ez"])

    def clone(self): return copy.deepcopy(self)


class Polygon3D:
    type = "polygon3d"
    def __init__(self, p1x=0, p1y=0, p1z=0,
                 p2x=100, p2y=0, p2z=0,
                 p3x=50, p3y=100, p3z=0):
        self.p1x=int(p1x); self.p1y=int(p1y); self.p1z=int(p1z)
        self.p2x=int(p2x); self.p2y=int(p2y); self.p2z=int(p2z)
        self.p3x=int(p3x); self.p3y=int(p3y); self.p3z=int(p3z)

    def to_dict(self):
        return dict(type=self.type,
                    p1x=self.p1x, p1y=self.p1y, p1z=self.p1z,
                    p2x=self.p2x, p2y=self.p2y, p2z=self.p2z,
                    p3x=self.p3x, p3y=self.p3y, p3z=self.p3z)

    @staticmethod
    def from_dict(d):
        return Polygon3D(d["p1x"], d["p1y"], d["p1z"],
                         d["p2x"], d["p2y"], d["p2z"],
                         d["p3x"], d["p3y"], d["p3z"])

    def clone(self): return copy.deepcopy(self)


# ─────────────────────────────────────────────────────────────────────────────
# Element factory
# ─────────────────────────────────────────────────────────────────────────────

_2D_TYPES = {
    "line": Line2D, "rectangle": Rect2D, "circle": Circle2D,
    "ellipse": Ellipse2D, "bezier": Bezier2D, "raster": Raster2D,
}
_3D_TYPES = {"line3d": Line3D, "polygon3d": Polygon3D}

def element_from_dict(d):
    t = d.get("type", "")
    if t in _2D_TYPES:
        return _2D_TYPES[t].from_dict(d)
    if t in _3D_TYPES:
        return _3D_TYPES[t].from_dict(d)
    raise ValueError(f"Unknown element type: {t}")


# ─────────────────────────────────────────────────────────────────────────────
# XYObject — a named 2D or 3D object containing elements
# ─────────────────────────────────────────────────────────────────────────────

class XYObject:
    def __init__(self, name="object", otype="2d"):
        self.name     = name
        self.otype    = otype    # "2d" or "3d"
        self.elements = []       # list of element objects

    def to_dict(self):
        return dict(name=self.name, otype=self.otype,
                    elements=[e.to_dict() for e in self.elements])

    @staticmethod
    def from_dict(d):
        obj = XYObject(d["name"], d["otype"])
        obj.elements = [element_from_dict(e) for e in d.get("elements", [])]
        return obj

    def clone(self):
        return XYObject.from_dict(self.to_dict())


# ─────────────────────────────────────────────────────────────────────────────
# Project
# ─────────────────────────────────────────────────────────────────────────────

class Project:
    def __init__(self):
        self.objects     = []
        self.refine      = 50
        self.occlusion   = True   # 3D occlusion on by default
        self.magnet_dist = 20     # snap threshold in pixels
        # Default: one empty 2D object
        self.objects.append(XYObject("my 2d object", "2d"))

    # ── Serialisation ────────────────────────────────────────────────────────

    def to_dict(self):
        return dict(refine=self.refine,
                    occlusion=self.occlusion,
                    magnet_dist=self.magnet_dist,
                    objects=[o.to_dict() for o in self.objects])

    def to_json(self):
        return json.dumps(self.to_dict())

    def from_dict(self, d):
        self.refine      = d.get("refine", 50)
        self.occlusion   = d.get("occlusion", True)
        self.magnet_dist = d.get("magnet_dist", 20)
        self.objects     = [XYObject.from_dict(o) for o in d.get("objects", [])]

    def from_json(self, s):
        self.from_dict(json.loads(s))

    @staticmethod
    def load_from_json(s):
        """Factory: create a Project from a JSON string."""
        p = Project.__new__(Project)
        p.objects     = []
        p.refine      = 50
        p.occlusion   = True
        p.magnet_dist = 20
        p.from_dict(json.loads(s))
        return p

    # ── Helpers ──────────────────────────────────────────────────────────────

    def new_empty(self):
        self.refine      = 50
        self.occlusion   = True
        self.magnet_dist = 20
        self.objects     = [XYObject("my 2d object", "2d")]