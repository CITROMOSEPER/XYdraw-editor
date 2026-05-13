# XYdraw Editor — editor_3d.py
# 3-D viewport: orbit camera, translation & rotation gizmos, vertex spheres,
# Liang-Barsky clipped dots, snap-to-vertex magnetism.
#
# Mouse: RMB-drag = orbit (both axes inverted: drag-right = yaw-right, drag-up = pitch-up)
#        MMB-drag = pan orbit center   Scroll = zoom   Esc = cancel tool

import tkinter as tk
import math

import constants as C
from project import Line3D, Polygon3D
import renderer3d as r3
from dialogs import ask_add_line3d, ask_add_polygon3d, edit_element

# Translation arrow colours: X=red, Y=green, Z=blue (pos/neg)
_TCOL  = ["#ff4040", "#40dd40", "#4080ff"]
_TCOL2 = ["#ff9090", "#90ee90", "#90b8ff"]
# Rotation arc colours (same hue, lighter so they differ from translation)
_RCOL  = ["#ff8040", "#40ff80", "#40a0ff"]

_INT16 = C.INT16_MAX

_CAM_ATTR = {"cam_x":"_cam_x","cam_y":"_cam_y","cam_z":"_cam_z",
             "cam_x_dir":"_cam_xd","cam_y_dir":"_cam_yd","cam_z_dir":"_cam_zd"}

def _fmt(v): return f"{v:.1f}"

def _sd2(px,py,ax,ay,bx,by):
    dx,dy=bx-ax,by-ay; l2=dx*dx+dy*dy
    if l2<1e-9: return (px-ax)**2+(py-ay)**2
    t=max(0.,min(1.,((px-ax)*dx+(py-ay)*dy)/l2))
    return (px-ax-t*dx)**2+(py-ay-t*dy)**2

# Perpendicular vectors for each rotation axis: (v1x,v1y,v1z, v2x,v2y,v2z)
_ROT_PERP = [
    (0,1,0, 0,0,1),   # X-rot arc lives in YZ plane
    (1,0,0, 0,0,1),   # Y-rot arc lives in XZ plane
    (1,0,0, 0,1,0),   # Z-rot arc lives in XY plane
]
_AXIS_VECS = [(1,0,0),(0,1,0),(0,0,1)]


def _rodrigues(px,py,pz, cx,cy,cz, ux,uy,uz, angle):
    """Rodrigues rotation of point P around unit axis U through C by angle (radians)."""
    dx,dy,dz = px-cx, py-cy, pz-cz
    ca,sa = math.cos(angle), math.sin(angle)
    dot = dx*ux+dy*uy+dz*uz
    rx = ca*dx + sa*(uy*dz-uz*dy) + (1-ca)*dot*ux + cx
    ry = ca*dy + sa*(uz*dx-ux*dz) + (1-ca)*dot*uy + cy
    rz = ca*dz + sa*(ux*dy-uy*dx) + (1-ca)*dot*uz + cz
    return rx,ry,rz


class Editor3D(tk.Frame):
    def __init__(self, master, app, **kw):
        super().__init__(master, bg=C.BG_DARK, **kw)
        self.app = app
        self.obj = None
        self.color = C.COLOR_3D_DEFAULT

        self._orbit_cx = 0.; self._orbit_cy = 0.; self._orbit_cz = 0.
        self._orbit_r  = 400.; self._orbit_yaw = 30.; self._orbit_pit = 25.
        self._canvas_sz = 512

        self._cam_x = 0.; self._cam_y = 0.; self._cam_z = 0.
        self._cam_xd = 0.; self._cam_yd = 0.; self._cam_zd = 0.

        self._tool = "select"; self._ctrl_down = False

        self._orbit_active = False; self._orbit_start = (0,0); self._orbit_snap = (30.,25.)
        self._pan_active   = False; self._pan_start   = (0,0); self._pan_snap   = (0.,0.,0.)
        self._lmb_mode = None;      self._lmb_start   = (0,0)

        self.selection   = set()
        self._hover      = None
        self._sel_vertex = None     # (elem_idx, vertex_name) | None

        # Translation gizmo drag state
        self._trans_axis  = None    # (axis 0-2, sign +/-1) | None
        self._trans_center = None
        self._trans_last   = None

        # Rotation gizmo drag state
        self._rot_handle  = None    # (axis 0-2, signs_pair) | None
        self._rot_center  = None    # world 3-tuple
        self._rot_last_pos = (0,0)  # previous screen position for tangent drag

        # 3D snap hysteresis: keep vertex stuck to snap target while within radius
        self._snap_held        = False  # True = vertex is currently magnetically stuck
        self._snap_origin_px   = (0,0)  # screen position at drag start
        self._snap_held_world  = (0,0,0) # world pos of the snap target we're stuck to

        self._shift_down = False

        # Scale gizmo state — handle = (corner_idx, axis) or None
        self._scale_handle     = None   # (corner_idx 0-7, axis 0-2) or None
        self._scale_pivot_c    = None   # scalar pivot coord on the scaled axis
        self._scale_pivot_w    = None   # 3D world pivot (used for Shift uniform scale)
        self._scale_snap       = None   # {elem_idx: {attr: orig_val}} snapshot
        self._scale_orig_px    = (0,0)  # screen position at drag start

        self._build_ui()

    @property
    def _size(self): return self._canvas_sz

    def _prj(self, wx, wy, wz):
        pp = r3.project_point(wx, wy, wz, self._cam_x, self._cam_y, self._cam_z,
                               self._cam_xd, self._cam_yd, self._cam_zd)
        if pp is None: return None
        sz = self._size
        return pp[0]/256.*sz, (255-pp[1])/256.*sz

    # ─── UI ──────────────────────────────────────────────────────────────────
    def _build_ui(self):
        tb = tk.Frame(self, bg=C.BG_PANEL, height=44)
        tb.pack(fill="x", side="top"); tb.pack_propagate(False)

        self._tool_btns = {}
        for name, label in [("add_line","Line"), ("add_polygon","Polygon")]:
            b = tk.Button(tb, text=label, relief="flat", bg=C.BG_WIDGET, fg=C.FG_NORMAL,
                          activebackground=C.BG_PANEL, activeforeground=C.FG_BRIGHT,
                          font=("Consolas",9), padx=10, pady=4,
                          command=lambda n=name: self._set_tool(n))
            b.pack(side="left", padx=4, pady=6)
            self._tool_btns[name] = b
        self._elem_count_var = tk.StringVar(value="Elements: 0")
        tk.Label(tb, textvariable=self._elem_count_var,
                 bg=C.BG_PANEL, fg=C.FG_DIM, font=("Consolas",8)).pack(side="right", padx=8)

        self._cv_frame = tk.Frame(self, bg=C.BG_DARK)
        self._cv_frame.pack(fill="both", expand=True)
        self._cv_frame.bind("<Configure>", self._on_frame_resize)
        self.canvas = tk.Canvas(self._cv_frame, width=512, height=512, bg=C.CANVAS_BG,
                                highlightthickness=1, highlightbackground=C.BORDER,
                                cursor="arrow")
        self.canvas.place(x=0, y=0, width=512, height=512)
        self.canvas.bind("<Configure>", self._on_canvas_configure)

        # Editable camera info bar
        info = tk.Frame(self, bg=C.BG_PANEL, height=36)
        info.pack(fill="x", side="bottom"); info.pack_propagate(False)
        self._cam_vars = {}
        for key, short in [("cam_x","X"),("cam_y","Y"),("cam_z","Z"),
                            ("cam_x_dir","Xdir"),("cam_y_dir","Ydir"),("cam_z_dir","Zdir")]:
            f = tk.Frame(info, bg=C.BG_PANEL); f.pack(side="left", padx=5, pady=4)
            tk.Label(f, text=short+":", bg=C.BG_PANEL, fg=C.FG_DIM,
                     font=("Consolas",8)).pack(side="left")
            var = tk.StringVar(value="0.0"); self._cam_vars[key] = var
            ro = (key == "cam_z_dir")
            e = tk.Entry(f, textvariable=var, width=7, relief="flat",
                         bg=C.BG_WIDGET, fg=C.FG_BRIGHT, font=("Consolas",9),
                         insertbackground=C.FG_BRIGHT,
                         readonlybackground=C.BG_WIDGET,
                         state="readonly" if ro else "normal")
            e.pack(side="left")
            if not ro:
                e.bind("<Return>",   lambda ev, k=key: self._apply_cam_entry(k))

        c = self.canvas
        c.bind("<ButtonPress-1>",   self._on_lmb_press)
        c.bind("<B1-Motion>",       self._on_lmb_drag)
        c.bind("<ButtonRelease-1>", self._on_lmb_release)
        c.bind("<ButtonPress-3>",   self._on_rmb_press)
        c.bind("<B3-Motion>",       self._on_rmb_drag)
        c.bind("<ButtonRelease-3>", self._on_rmb_release)
        c.bind("<ButtonPress-2>",   self._on_mmb_press)
        c.bind("<B2-Motion>",       self._on_mmb_drag)
        c.bind("<ButtonRelease-2>", self._on_mmb_release)
        c.bind("<MouseWheel>",      self._on_scroll)
        c.bind("<Button-4>",        self._on_scroll)
        c.bind("<Button-5>",        self._on_scroll)
        c.bind("<Double-Button-1>", self._on_dbl)
        c.bind("<Motion>",          self._on_motion)
        c.bind("<Escape>",          lambda e: self._set_tool("select"))
        c.bind("<Delete>",          lambda e: self._delete_selected())
        c.bind("<BackSpace>",       lambda e: self._delete_selected())
        c.bind("<Control_L>",       lambda e: setattr(self,"_ctrl_down",True))
        c.bind("<KeyRelease-Control_L>", lambda e: setattr(self,"_ctrl_down",False))
        c.bind("<Shift_L>",         lambda e: setattr(self,"_shift_down",True))
        c.bind("<Shift_R>",         lambda e: setattr(self,"_shift_down",True))
        c.bind("<KeyRelease-Shift_L>", lambda e: setattr(self,"_shift_down",False))
        c.bind("<KeyRelease-Shift_R>", lambda e: setattr(self,"_shift_down",False))
        c.focus_set()
        self._set_tool("select")
        self._update_cam_and_redraw()

    def _on_canvas_configure(self, event):
        if event.width > 1: self._canvas_sz = event.width
        self._update_cam_and_redraw()

    def _on_frame_resize(self, event):
        sz = max(128, min(event.width, event.height))
        self._canvas_sz = sz
        self.canvas.place(x=0, y=0, width=sz, height=sz)

    # ─── Public API ──────────────────────────────────────────────────────────
    def load_object(self, obj):
        self.obj = obj; self.selection.clear(); self._sel_vertex = None; self._redraw()
    def set_color(self, c): self.color = c; self._redraw()

    # ─── Camera entries ──────────────────────────────────────────────────────
    def _apply_cam_entry(self, key):
        try: v = float(self._cam_vars[key].get())
        except ValueError: return
        if key == "cam_x":
            off = self._cam_x - self._orbit_cx; self._orbit_cx = v - off
        elif key == "cam_y":
            off = self._cam_y - self._orbit_cy; self._orbit_cy = v - off
        elif key == "cam_z":
            off = self._cam_z - self._orbit_cz; self._orbit_cz = v - off
        elif key == "cam_x_dir":   # pitch = orbit_pit directly
            self._orbit_pit = v
        elif key == "cam_y_dir":   # cam_yd = -orbit_yaw, so orbit_yaw = -v
            self._orbit_yaw = -v
        self._update_cam_and_redraw()

    # ─── Tool ────────────────────────────────────────────────────────────────
    def _set_tool(self, name):
        self._tool = name
        for n,b in self._tool_btns.items():
            b.config(fg=C.FG_BRIGHT if n==name else C.FG_NORMAL,
                     bg=C.ACCENT   if n==name else C.BG_WIDGET)

    # ─── Camera ──────────────────────────────────────────────────────────────
    def _compute_camera(self):
        cx,cy,cz = r3.orbit_cam_pos(self._orbit_cx, self._orbit_cy, self._orbit_cz,
                                     self._orbit_r, self._orbit_yaw, self._orbit_pit)
        xd,yd,zd = r3.orbit_cam_angles(cx,cy,cz, self._orbit_cx, self._orbit_cy, self._orbit_cz)
        self._cam_x=cx; self._cam_y=cy; self._cam_z=cz
        self._cam_xd=xd; self._cam_yd=yd; self._cam_zd=zd

    def _update_cam_info(self):
        for key,var in self._cam_vars.items():
            var.set(_fmt(round(getattr(self, _CAM_ATTR[key]))))

    def _update_cam_and_redraw(self):
        self._compute_camera(); self._update_cam_info(); self._redraw()

    # ─── Refine dots with Liang-Barsky ──────────────────────────────────────
    def _refine_dots(self, wx0,wy0,wz0, wx1,wy1,wz1):
        rf = max(2, self.app.project.refine)
        cx0,cy0,cz0 = r3.world_to_cam(wx0,wy0,wz0, self._cam_x,self._cam_y,self._cam_z,
                                        self._cam_xd,self._cam_yd,self._cam_zd)
        cx1,cy1,cz1 = r3.world_to_cam(wx1,wy1,wz1, self._cam_x,self._cam_y,self._cam_z,
                                        self._cam_xd,self._cam_yd,self._cam_zd)
        NEAR = 1.
        if cz0 < NEAR and cz1 < NEAR: return []
        if cz0 < NEAR:
            t=(NEAR-cz0)/(cz1-cz0); cx0+=t*(cx1-cx0); cy0+=t*(cy1-cy0); cz0=NEAR
        elif cz1 < NEAR:
            t=(NEAR-cz1)/(cz0-cz1); cx1+=t*(cx0-cx1); cy1+=t*(cy0-cy1); cz1=NEAR
        FOCAL = 128.
        psx=FOCAL*cx0/cz0; psy=FOCAL*cy0/cz0
        pex=FOCAL*cx1/cz1; pey=FOCAL*cy1/cz1
        clipped = r3.lb_clip(psx,psy,pex,pey)
        if clipped is None: return []
        psx,psy,pex,pey = clipped
        sz = self._size; dots = []
        for i in range(rf+1):
            t=i/max(1,rf)
            px=psx+t*(pex-psx)+128.; py=psy+t*(pey-psy)+128.
            dots.append((px/256.*sz, (255-py)/256.*sz))
        return dots

    # ─── Snap helpers ────────────────────────────────────────────────────────
    def _snap_points_3d(self, exclude_elem=None):
        if not self.obj: return []
        pts = []
        for i,el in enumerate(self.obj.elements):
            if i == exclude_elem: continue
            if isinstance(el, Line3D):
                pts += [(el.sx,el.sy,el.sz),(el.ex,el.ey,el.ez)]
            else:
                pts += [(el.p1x,el.p1y,el.p1z),(el.p2x,el.p2y,el.p2z),(el.p3x,el.p3y,el.p3z)]
        return pts

    def _maybe_snap_3d(self, wx,wy,wz, exclude_elem=None):
        if not getattr(self.app,'_magnet_on',None) or not self.app._magnet_on.get():
            return wx,wy,wz
        thresh = getattr(self.app,'_magnet_dist',8)
        cp = self._prj(wx,wy,wz)
        if not cp: return wx,wy,wz
        best_d2 = thresh**2; best = None
        for p3 in self._snap_points_3d(exclude_elem):
            pp = self._prj(*p3)
            if pp:
                d2 = (cp[0]-pp[0])**2+(cp[1]-pp[1])**2
                if d2 < best_d2: best_d2=d2; best=p3
        return best if best else (wx,wy,wz)

    # ─── Gizmo helpers ───────────────────────────────────────────────────────
    def _gizmo_center_for_selection(self):
        if not self.obj or not self.selection: return None
        if self._sel_vertex:
            ei,vn = self._sel_vertex
            if ei < len(self.obj.elements):
                el = self.obj.elements[ei]
                for attr,vname in [("sx","sx"),("ex","ex"),
                                   ("p1x","p1"),("p2x","p2"),("p3x","p3")]:
                    if vn == vname.replace("x","") or vn == vname:
                        break
                if isinstance(el,Line3D):
                    if vn=="sx": return (el.sx,el.sy,el.sz)
                    if vn=="ex": return (el.ex,el.ey,el.ez)
                else:
                    if vn=="p1": return (el.p1x,el.p1y,el.p1z)
                    if vn=="p2": return (el.p2x,el.p2y,el.p2z)
                    if vn=="p3": return (el.p3x,el.p3y,el.p3z)
        pts = []
        for i in self.selection:
            if i >= len(self.obj.elements): continue
            el = self.obj.elements[i]
            if isinstance(el,Line3D): pts+=[(el.sx,el.sy,el.sz),(el.ex,el.ey,el.ez)]
            else: pts+=[(el.p1x,el.p1y,el.p1z),(el.p2x,el.p2y,el.p2z),(el.p3x,el.p3y,el.p3z)]
        if not pts: return None
        return (sum(p[0] for p in pts)/len(pts),
                sum(p[1] for p in pts)/len(pts),
                sum(p[2] for p in pts)/len(pts))

    def _gizmo_len(self): return max(20, self._orbit_r * 0.09)   # rotation + scale
    def _trans_len(self):  return max(35, self._orbit_r * 0.17)   # translation (longer)

    def _cam_depth(self, wx, wy, wz):
        """Camera-space Z of a world point — smaller = closer to camera = drawn in front."""
        _,_,cz = r3.world_to_cam(wx,wy,wz, self._cam_x,self._cam_y,self._cam_z,
                                  self._cam_xd,self._cam_yd,self._cam_zd)
        return cz

    # ── Translation arrows ───────────────────────────────────────────────────
    def _draw_translation_arrows(self, center):
        L = self._trans_len()
        for axis in range(3):
            for sign in (1,-1):
                tip = list(center); tip[axis] += sign*L
                p0 = self._prj(*center); p1 = self._prj(*tip)
                if p0 and p1:
                    col = _TCOL[axis] if sign>0 else _TCOL2[axis]
                    self.canvas.create_line(p0[0],p0[1],p1[0],p1[1], fill=col, width=3,
                                           arrow=tk.LAST, arrowshape=(10,12,5), tags="gizmo")

    def _hit_translation(self, px,py, center):
        if center is None: return None
        L = self._trans_len(); thresh = C.HIT_PX*2.
        hits = []   # (cam_depth, screen_dist, axis, sign)
        for axis in range(3):
            for sign in (1,-1):
                tip=list(center); tip[axis]+=sign*L
                mid=((center[0]+tip[0])/2,(center[1]+tip[1])/2,(center[2]+tip[2])/2)
                p0=self._prj(*center); p1=self._prj(*tip)
                if p0 and p1:
                    d=math.sqrt(_sd2(px,py,p0[0],p0[1],p1[0],p1[1]))
                    if d < thresh:
                        hits.append((self._cam_depth(*mid), d, axis, sign))
        if not hits: return None
        hits.sort()   # closest-to-camera first
        return (hits[0][2], hits[0][3])

    def _trans_world_delta(self, center, axis, sign, dx, dy):
        L=self._trans_len()
        tip=list(center); tip[axis]+=sign*L
        p0=self._prj(*center); p1=self._prj(*tip)
        if not (p0 and p1): return 0.
        sdx=(p1[0]-p0[0])/L; sdy=(p1[1]-p0[1])/L
        l2=sdx*sdx+sdy*sdy
        if l2<1e-6: return 0.
        return (dx*sdx+dy*sdy)/l2*sign

    def _apply_translation(self, dworld, axis):
        def mv(v): return int(max(C.INT16_MIN,min(C.INT16_MAX,round(v+dworld))))
        if not self.obj: return
        if self._sel_vertex:
            ei,vn = self._sel_vertex
            if ei>=len(self.obj.elements): return
            el=self.obj.elements[ei]
            if isinstance(el,Line3D):
                for vname,attrs in [("sx",("sx","sy","sz")),("ex",("ex","ey","ez"))]:
                    if vn==vname: a=attrs[axis]; setattr(el,a,mv(getattr(el,a)))
            else:
                for vname,attrs in [("p1",("p1x","p1y","p1z")),
                                     ("p2",("p2x","p2y","p2z")),
                                     ("p3",("p3x","p3y","p3z"))]:
                    if vn==vname: a=attrs[axis]; setattr(el,a,mv(getattr(el,a)))
        else:
            for i in self.selection:
                if i>=len(self.obj.elements): continue
                el=self.obj.elements[i]
                if isinstance(el,Line3D):
                    for a in {0:("sx","ex"),1:("sy","ey"),2:("sz","ez")}[axis]:
                        setattr(el,a,mv(getattr(el,a)))
                else:
                    for attrs in [("p1x","p1y","p1z"),("p2x","p2y","p2z"),("p3x","p3y","p3z")]:
                        a=attrs[axis]; setattr(el,a,mv(getattr(el,a)))

    # ── Rotation arcs ────────────────────────────────────────────────────────
    def _rot_delta_from_tangent(self, drag_dx, drag_dy, center, axis, s1, s2):
        """Compute rotation delta from frame-to-frame screen drag using arc tangent projection.

        Uses the parametric tangent of the arc (dP/dt at t=pi/4), projected to screen space.
        This is camera-independent: works for all orbit angles.
        Axis correction: Y-axis arc goes in the negative rotation direction, so negate."""
        v1 = _ROT_PERP[axis][:3]; v2 = _ROT_PERP[axis][3:]
        R  = self._rot_radius()
        cx, cy, cz = center
        import math as _m
        t = _m.pi / 4
        # Arc midpoint at t=π/4 (midpoint of 15°–75° arc) with signs (s1, s2)
        px3 = cx + R*(s1*_m.cos(t)*v1[0] + s2*_m.sin(t)*v2[0])
        py3 = cy + R*(s1*_m.cos(t)*v1[1] + s2*_m.sin(t)*v2[1])
        pz3 = cz + R*(s1*_m.cos(t)*v1[2] + s2*_m.sin(t)*v2[2])
        # Parametric tangent dP/dt at t=pi/6
        # (normalized, direction of increasing t)
        tw = [(-s1*v1[i] + s2*v2[i]) for i in range(3)]
        tl = _m.sqrt(sum(x*x for x in tw))
        if tl < 1e-6: return 0.
        tw = [x/tl for x in tw]
        # Project arc point and arc point + eps*tangent to screen
        eps = R * 0.15
        p0 = self._prj(px3, py3, pz3)
        p1 = self._prj(px3 + tw[0]*eps, py3 + tw[1]*eps, pz3 + tw[2]*eps)
        if not (p0 and p1): return 0.
        stx = p1[0]-p0[0]; sty = p1[1]-p0[1]
        sl = _m.sqrt(stx*stx + sty*sty)
        if sl < 1e-6: return 0.
        stx /= sl; sty /= sl   # normalised screen tangent
        # Component of drag along tangent
        drag_along = drag_dx*stx + drag_dy*sty
        # Convert to angle: divide by projected arc radius (pixels per radian)
        cp = self._prj(cx, cy, cz)
        if cp:
            screen_r = _m.hypot(p0[0]-cp[0], p0[1]-cp[1])
            if screen_r > 4:
                delta = drag_along / screen_r
                # Y-axis arc parameterisation goes opposite to positive rotation
                if axis == 1: delta = -delta
                return delta
        return drag_along / 50.

    def _rot_radius(self): return self._gizmo_len()*0.72

    def _rot_arc_world_pts(self, center, axis, s1, s2, n=10):
        """60-degree arc points in world space."""
        R=self._rot_radius(); cx,cy,cz=center
        v1=_ROT_PERP[axis][:3]; v2=_ROT_PERP[axis][3:]
        pts=[]
        for i in range(n+1):
            t=math.pi/12 + math.pi/3*i/n
            x=cx+R*(s1*math.cos(t)*v1[0]+s2*math.sin(t)*v2[0])
            y=cy+R*(s1*math.cos(t)*v1[1]+s2*math.sin(t)*v2[1])
            z=cz+R*(s1*math.cos(t)*v1[2]+s2*math.sin(t)*v2[2])
            pts.append((x,y,z))
        return pts

    def _draw_rotation_arcs(self, center):
        """Only shown when element (not vertex) is selected."""
        if self._sel_vertex: return
        col_map=_RCOL
        for axis in range(3):
            col=col_map[axis]
            for s1,s2 in [(1,1),(-1,-1)]:
                world_pts=self._rot_arc_world_pts(center,axis,s1,s2)
                scr=[self._prj(*p) for p in world_pts]
                visible=[p for p in scr if p]
                if len(visible)<2: continue
                flat=[v for p in [p for p in scr if p] for v in p]
                # Polyline with smooth curve
                if len(flat)>=4:
                    self.canvas.create_line(*flat,fill=col,width=2,smooth=True,tags="gizmo")
                    # Arrowhead at start
                    p0=scr[1] if scr[1] else scr[0]; pe=scr[0]
                    if p0 and pe:
                        dx=pe[0]-p0[0]; dy=pe[1]-p0[1]; l=math.hypot(dx,dy)
                        if l>2:
                            self.canvas.create_line(p0[0],p0[1],pe[0],pe[1],
                                                   fill=col,width=2,arrow=tk.LAST,
                                                   arrowshape=(8,10,4),tags="gizmo")
                    # Arrowhead at end
                    pn=scr[-2] if scr[-2] else scr[-1]; pe=scr[-1]
                    if pn and pe:
                        dx=pe[0]-pn[0]; dy=pe[1]-pn[1]; l=math.hypot(dx,dy)
                        if l>2:
                            self.canvas.create_line(pn[0],pn[1],pe[0],pe[1],
                                                   fill=col,width=2,arrow=tk.LAST,
                                                   arrowshape=(8,10,4),tags="gizmo")

    def _hit_rotation(self, px,py, center):
        if self._sel_vertex or center is None: return None
        thresh = C.HIT_PX*1.8; hits = []   # (cam_depth, d, axis, signs)
        for axis in range(3):
            for s1,s2 in [(1,1),(-1,-1)]:
                pts=self._rot_arc_world_pts(center,axis,s1,s2,n=8)
                scr=[self._prj(*p) for p in pts]
                for j in range(len(scr)-1):
                    a=scr[j]; b=scr[j+1]
                    if a and b:
                        d=math.sqrt(_sd2(px,py,a[0],a[1],b[0],b[1]))
                        if d < thresh:
                            mid_w=tuple((pts[j][k]+pts[j+1][k])/2 for k in range(3))
                            hits.append((self._cam_depth(*mid_w), d, axis, (s1,s2)))
        if not hits: return None
        hits.sort()
        return (hits[0][2], hits[0][3])

    def _apply_rotation(self, delta_angle, axis):
        ux,uy,uz = _AXIS_VECS[axis]
        cx,cy,cz = self._rot_center
        def mv(v): return int(max(C.INT16_MIN,min(C.INT16_MAX,round(v))))
        if not self.obj: return
        for i in self.selection:
            if i>=len(self.obj.elements): continue
            el=self.obj.elements[i]
            if isinstance(el,Line3D):
                nx,ny,nz=_rodrigues(el.sx,el.sy,el.sz,cx,cy,cz,ux,uy,uz,delta_angle)
                el.sx=mv(nx); el.sy=mv(ny); el.sz=mv(nz)
                nx,ny,nz=_rodrigues(el.ex,el.ey,el.ez,cx,cy,cz,ux,uy,uz,delta_angle)
                el.ex=mv(nx); el.ey=mv(ny); el.ez=mv(nz)
            else:
                for attrs in [("p1x","p1y","p1z"),("p2x","p2y","p2z"),("p3x","p3y","p3z")]:
                    nx,ny,nz=_rodrigues(getattr(el,attrs[0]),getattr(el,attrs[1]),getattr(el,attrs[2]),
                                        cx,cy,cz,ux,uy,uz,delta_angle)
                    setattr(el,attrs[0],mv(nx)); setattr(el,attrs[1],mv(ny)); setattr(el,attrs[2],mv(nz))

    # ─── Snap indicator ─────────────────────────────────────────────────────────
    def _draw_snap_indicator_3d(self, wx, wy, wz):
        p=self._prj(wx,wy,wz)
        if p:
            r=9; col=C.ACCENT2
            self.canvas.create_oval(p[0]-r,p[1]-r,p[0]+r,p[1]+r,
                                    outline=col,fill="",width=2,dash=(4,2),tags="snapind")
            self.canvas.create_line(p[0]-r,p[1],p[0]+r,p[1],fill=col,width=1,tags="snapind")
            self.canvas.create_line(p[0],p[1]-r,p[0],p[1]+r,fill=col,width=1,tags="snapind")

    def _draw_vertex_snap_preview(self):
        """During translation drag of a vertex, show which vertex would snap to."""
        if not (self._trans_axis and self._sel_vertex and self.obj): return
        ei,vn=self._sel_vertex
        if ei>=len(self.obj.elements): return
        el=self.obj.elements[ei]
        if isinstance(el,Line3D):
            wx,wy,wz={'sx':(el.sx,el.sy,el.sz),'ex':(el.ex,el.ey,el.ez)}.get(vn,(0,0,0))
        else:
            wx,wy,wz={'p1':(el.p1x,el.p1y,el.p1z),'p2':(el.p2x,el.p2y,el.p2z),
                       'p3':(el.p3x,el.p3y,el.p3z)}.get(vn,(0,0,0))
        sx,sy,sz=self._maybe_snap_3d(wx,wy,wz,exclude_elem=ei)
        if (sx,sy,sz)!=(wx,wy,wz):
            self._draw_snap_indicator_3d(sx,sy,sz)


    # ─── Scale gizmo ─────────────────────────────────────────────────────────

    # Corner bit encoding: bit0=X, bit1=Y, bit2=Z  (0=min, 1=max)
    # Corner bit encoding: bit0=X bit1=Y bit2=Z (0=min,1=max)
    _CORNER_SIGNS = [(-1,-1,-1),(+1,-1,-1),(-1,+1,-1),(+1,+1,-1),
                     (-1,-1,+1),(+1,-1,+1),(-1,+1,+1),(+1,+1,+1)]

    # 12 edges: (corner_a, corner_b, axis)
    _BBOX_EDGES = [
        (0,1,0),(2,3,0),(4,5,0),(6,7,0),
        (0,2,1),(1,3,1),(4,6,1),(5,7,1),
        (0,4,2),(1,5,2),(2,6,2),(3,7,2),
    ]
    _EDGE_COLS  = ["#702828","#287028","#282870"]
    # Axis arrow colours for scale handles (brighter than translation)
    _SARROW_COL = ["#ff6060","#60ee60","#6090ff"]
    _SARROW_SEL = ["#ffb0b0","#b0ffb0","#b0c8ff"]

    def _sel_bbox_world(self):
        if not self.obj or not self.selection: return None
        pts = []
        for i in self.selection:
            if i >= len(self.obj.elements): continue
            el = self.obj.elements[i]
            if isinstance(el, Line3D): pts += [(el.sx,el.sy,el.sz),(el.ex,el.ey,el.ez)]
            else: pts += [(el.p1x,el.p1y,el.p1z),(el.p2x,el.p2y,el.p2z),(el.p3x,el.p3y,el.p3z)]
        if not pts: return None
        xs,ys,zs=[p[0] for p in pts],[p[1] for p in pts],[p[2] for p in pts]
        return (min(xs),min(ys),min(zs),max(xs),max(ys),max(zs))

    def _bbox_corners(self, bbox):
        x0,y0,z0,x1,y1,z1=bbox; vals=((x0,x1),(y0,y1),(z0,z1))
        return [(vals[0][(i>>0)&1],vals[1][(i>>1)&1],vals[2][(i>>2)&1]) for i in range(8)]

    def _scale_arrow_tip(self, bbox, corner_idx, axis):
        """World position of the tip of a scale arrow."""
        corners = self._bbox_corners(bbox)
        corn = corners[corner_idx]
        sign = self._CORNER_SIGNS[corner_idx][axis]
        # Fixed length — must NOT grow with element size
        arrow_len = self._gizmo_len()
        tip = list(corn); tip[axis] += sign * arrow_len
        return tuple(tip)

    def _draw_selection_cube(self, bbox):
        """Dotted axis-coloured bbox edges + 3 per-axis scale arrows at each corner."""
        corners = self._bbox_corners(bbox); c = self.canvas
        # Edges
        for ca,cb,axis in self._BBOX_EDGES:
            pa=self._prj(*corners[ca]); pb=self._prj(*corners[cb])
            if pa and pb:
                c.create_line(pa[0],pa[1],pb[0],pb[1],
                              fill=self._EDGE_COLS[axis],width=1,dash=(4,3),tags="scalehandle")
        # 3 arrows per corner
        sel_ci, sel_ax = (self._scale_handle if self._scale_handle else (None,None))
        for ci,corn in enumerate(corners):
            pp = self._prj(*corn)
            # small anchor dot at corner
            if pp:
                c.create_oval(pp[0]-3,pp[1]-3,pp[0]+3,pp[1]+3,
                              fill=C.FG_DIM,outline="",tags="scalehandle")
            for axis in range(3):
                tip = self._scale_arrow_tip(bbox,ci,axis)
                pt = self._prj(*tip)
                if pp and pt:
                    active = (ci==sel_ci and axis==sel_ax)
                    col = self._SARROW_SEL[axis] if active else self._SARROW_COL[axis]
                    c.create_line(pp[0],pp[1],pt[0],pt[1],fill=col,width=2,
                                 arrow=tk.LAST,arrowshape=(8,10,4),tags="scalehandle")

    def _hit_scale_handle(self, px, py, bbox):
        """Return (corner_idx, axis) of frontmost arrow within hit radius, else None."""""
        if self._sel_vertex: return None
        corners = self._bbox_corners(bbox)
        thresh = (C.HIT_PX+4)**2; hits = []   # (cam_depth, d, ci, axis)
        for ci,corn in enumerate(corners):
            pp = self._prj(*corn)
            if not pp: continue
            for axis in range(3):
                tip = self._scale_arrow_tip(bbox,ci,axis)
                pt = self._prj(*tip)
                if pt:
                    d = _sd2(px,py,pp[0],pp[1],pt[0],pt[1])
                    if d < thresh:
                        mid_w=((corn[0]+tip[0])/2,(corn[1]+tip[1])/2,(corn[2]+tip[2])/2)
                        hits.append((self._cam_depth(*mid_w), d, ci, axis))
        if not hits: return None
        hits.sort()
        return (hits[0][2], hits[0][3])

    def _scale_arrow_screen_vec(self, bbox, corner_idx, axis):
        """Normalised screen direction from corner to arrow tip, plus screen length.
        Returns (sdx, sdy, screen_len) with positive = outward (scale up)."""
        corners = self._bbox_corners(bbox)
        p0 = self._prj(*corners[corner_idx])
        p1 = self._prj(*self._scale_arrow_tip(bbox,corner_idx,axis))
        if not (p0 and p1): return None
        dx=p1[0]-p0[0]; dy=p1[1]-p0[1]
        l=math.hypot(dx,dy)
        if l<2: return None
        return dx/l, dy/l, l

    def _snapshot_selected(self):
        snap={}
        if not self.obj: return snap
        for i in self.selection:
            if i>=len(self.obj.elements): continue
            el=self.obj.elements[i]
            if isinstance(el,Line3D):
                snap[i]={a:getattr(el,a) for a in ('sx','sy','sz','ex','ey','ez')}
            else:
                snap[i]={a:getattr(el,a) for a in ('p1x','p1y','p1z',
                                                     'p2x','p2y','p2z','p3x','p3y','p3z')}
        return snap

    def _restore_snapshot(self, snap):
        if not self.obj: return
        for i,attrs in snap.items():
            if i<len(self.obj.elements):
                for a,v in attrs.items(): setattr(self.obj.elements[i],a,v)

    def _apply_scale_from_snap(self, snap, scale_factor, pivot):
        """Uniform 3-axis scale around a 3D pivot point."""
        pvx,pvy,pvz=pivot
        def sc(v,p): return int(max(C.INT16_MIN,min(C.INT16_MAX,round(p+(v-p)*scale_factor))))
        if not self.obj: return
        for i,attrs in snap.items():
            if i>=len(self.obj.elements): continue
            el=self.obj.elements[i]
            if isinstance(el,Line3D):
                el.sx=sc(attrs['sx'],pvx); el.sy=sc(attrs['sy'],pvy); el.sz=sc(attrs['sz'],pvz)
                el.ex=sc(attrs['ex'],pvx); el.ey=sc(attrs['ey'],pvy); el.ez=sc(attrs['ez'],pvz)
            else:
                for xk,yk,zk in [('p1x','p1y','p1z'),('p2x','p2y','p2z'),('p3x','p3y','p3z')]:
                    setattr(el,xk,sc(attrs[xk],pvx))
                    setattr(el,yk,sc(attrs[yk],pvy))
                    setattr(el,zk,sc(attrs[zk],pvz))

    def _apply_single_axis_scale(self, snap, scale_factor, pivot_coord, axis):
        """Scale ONLY one axis; other axes stay at original values."""
        axes_keys = [
            ('sx','ex','p1x','p2x','p3x'),  # X
            ('sy','ey','p1y','p2y','p3y'),  # Y
            ('sz','ez','p1z','p2z','p3z'),  # Z
        ][axis]
        def sc(v): return int(max(C.INT16_MIN,min(C.INT16_MAX,
                                                   round(pivot_coord+(v-pivot_coord)*scale_factor))))
        if not self.obj: return
        for i,attrs in snap.items():
            if i>=len(self.obj.elements): continue
            el=self.obj.elements[i]
            for k in axes_keys:
                if k in attrs: setattr(el,k,sc(attrs[k]))

    # ─── Rendering ───────────────────────────────────────────────────────────
    def _redraw(self):
        c=self.canvas; c.delete("all")
        n = len(self.obj.elements) if self.obj else 0
        self._elem_count_var.set(f"Elements: {n}")
        self._draw_floor_grid()
        self._draw_axes()
        if self.obj: self._draw_elements()
        # Draw bounding box + scale handles when elements (not vertex) selected
        if self.selection and not self._sel_vertex:
            bbox=self._sel_bbox_world()
            if bbox: self._draw_selection_cube(bbox)
        center=self._gizmo_center_for_selection()
        if center:
            self._draw_rotation_arcs(center)
            self._draw_translation_arrows(center)
        self._draw_vertex_snap_preview()
        self._draw_scope_grid()

    def _draw_floor_grid(self):
        c=self.canvas; sz=self._size; col=C.COLOR_GRID_3D
        EXT=_INT16
        # Adaptive: limit render distance to ~3x orbit radius, min 500
        max_dist = max(500, self._orbit_r*3)
        ext = min(EXT, int(max_dist))
        # Step: target ~20-30 visible lines, minimum 50
        raw_step = max(50, int(ext/15))
        # Round to "nice" value
        for nice in [50,100,200,500,1000,2000,5000,10000]:
            step=nice
            if ext/nice <= 30: break
        lo=-(ext//step)*step; hi=(ext//step)*step
        k=lo
        while k<=hi:
            v=k; w=2 if v==0 else 1
            seg=r3.project_line(-ext,0,v,ext,0,v,
                                 self._cam_x,self._cam_y,self._cam_z,
                                 self._cam_xd,self._cam_yd,self._cam_zd,sz,sz)
            if seg: c.create_line(*seg,fill=col,width=w)
            seg=r3.project_line(v,0,-ext,v,0,ext,
                                 self._cam_x,self._cam_y,self._cam_z,
                                 self._cam_xd,self._cam_yd,self._cam_zd,sz,sz)
            if seg: c.create_line(*seg,fill=col,width=w)
            k+=step

    def _draw_axes(self):
        c=self.canvas; L=150; sz=self._size
        for (dx,dy,dz),col,label in [((L,0,0),"#cc3030","X"),
                                      ((0,L,0),"#30cc30","Y"),
                                      ((0,0,L),"#3060cc","Z")]:
            seg=r3.project_line(0,0,0,dx,dy,dz,
                                 self._cam_x,self._cam_y,self._cam_z,
                                 self._cam_xd,self._cam_yd,self._cam_zd,sz,sz)
            if seg: c.create_line(*seg,fill=col,width=3)
            p=self._prj(dx,dy,dz)
            if p: c.create_text(p[0]+5,p[1]-5,text=label,fill=col,
                                font=("Consolas",11,"bold"),anchor="sw")

    def _draw_sphere(self, wx,wy,wz, col, r=6):
        p=self._prj(wx,wy,wz)
        if p:
            self.canvas.create_oval(p[0]-r,p[1]-r,p[0]+r,p[1]+r,
                                    fill=col,outline=C.FG_BRIGHT,width=1,tags="elem")

    def _draw_scope_grid(self):
        if not getattr(self.app,"_grid_3d_on",None) or not self.app._grid_3d_on.get(): return
        sz=self._size
        for i in range(9):
            p=i*sz/8.; mid=(i==4)
            col=C.COLOR_GRID_MID if mid else C.COLOR_GRID
            w=1.5 if mid else 1; dash=(6,3) if mid else (4,4)
            self.canvas.create_line(p,0,p,sz,fill=col,width=w,dash=dash)
            self.canvas.create_line(0,p,sz,p,fill=col,width=w,dash=dash)

    def _draw_elements(self):
        c=self.canvas; occlusion=self.app._occlusion_on.get()
        indexed=list(enumerate(self.obj.elements))

        if occlusion:
            # Painter's algorithm: sort back-to-front by polygon centroid depth.
            # Line3D has no fill so it is always rendered last (in front).
            def _centroid_depth(ie):
                _,el=ie
                if not isinstance(el,Polygon3D):
                    return float('-inf')   # lines always on top
                z1=r3.world_to_cam(el.p1x,el.p1y,el.p1z,
                                   self._cam_x,self._cam_y,self._cam_z,
                                   self._cam_xd,self._cam_yd,self._cam_zd)[2]
                z2=r3.world_to_cam(el.p2x,el.p2y,el.p2z,
                                   self._cam_x,self._cam_y,self._cam_z,
                                   self._cam_xd,self._cam_yd,self._cam_zd)[2]
                z3=r3.world_to_cam(el.p3x,el.p3y,el.p3z,
                                   self._cam_x,self._cam_y,self._cam_z,
                                   self._cam_xd,self._cam_yd,self._cam_zd)[2]
                return (z1+z2+z3)/3.0
            indexed.sort(key=_centroid_depth, reverse=True)   # farthest first

        for i,el in indexed:
            sel=i in self.selection; col=C.COLOR_SEL if sel else self.color
            if isinstance(el,Line3D):
                for px,py in self._refine_dots(el.sx,el.sy,el.sz,el.ex,el.ey,el.ez):
                    r=2; c.create_rectangle(px-r,py-r,px+r,py+r,fill=col,outline="",tags="elem")
                if sel:
                    sv=self._sel_vertex
                    rc="#ff6060" if (sv and sv[0]==i and sv[1]=="sx") else "#dd2020"
                    gc="#60ee60" if (sv and sv[0]==i and sv[1]=="ex") else "#20aa20"
                    self._draw_sphere(el.sx,el.sy,el.sz,rc)
                    self._draw_sphere(el.ex,el.ey,el.ez,gc)
            elif isinstance(el,Polygon3D):
                edges=[((el.p1x,el.p1y,el.p1z),(el.p2x,el.p2y,el.p2z)),
                       ((el.p2x,el.p2y,el.p2z),(el.p3x,el.p3y,el.p3z)),
                       ((el.p3x,el.p3y,el.p3z),(el.p1x,el.p1y,el.p1z))]
                if occlusion:
                    scr=[self._prj(ax,ay,az) for ax,ay,az in
                         [(el.p1x,el.p1y,el.p1z),(el.p2x,el.p2y,el.p2z),(el.p3x,el.p3y,el.p3z)]]
                    if all(scr):
                        flat=[v for p in scr for v in p]
                        # Fill with canvas background to occlude grid etc.
                        c.create_polygon(*flat,fill=C.CANVAS_BG,outline="",tags="elem")
                for (ax,ay,az),(bx,by,bz) in edges:
                    for px,py in self._refine_dots(ax,ay,az,bx,by,bz):
                        r=2; c.create_rectangle(px-r,py-r,px+r,py+r,fill=col,outline="",tags="elem")
                if sel:
                    sv=self._sel_vertex
                    for vn,wx,wy,wz,vc in [("p1",el.p1x,el.p1y,el.p1z,"#ff4040"),
                                            ("p2",el.p2x,el.p2y,el.p2z,"#40dd40"),
                                            ("p3",el.p3x,el.p3y,el.p3z,"#4080ff")]:
                        bright=sv and sv[0]==i and sv[1]==vn
                        self._draw_sphere(wx,wy,wz,C.FG_BRIGHT if bright else vc)

    # ─── Hit testing ─────────────────────────────────────────────────────────
    def _hit_vertex(self, px,py):
        if not self.obj: return None
        R2=(C.HIT_PX+4)**2
        for i in self.selection:
            if i>=len(self.obj.elements): continue
            el=self.obj.elements[i]
            verts=([(vn,wx,wy,wz) for vn,wx,wy,wz in
                    [("sx",el.sx,el.sy,el.sz),("ex",el.ex,el.ey,el.ez)]]
                   if isinstance(el,Line3D) else
                   [("p1",el.p1x,el.p1y,el.p1z),("p2",el.p2x,el.p2y,el.p2z),
                    ("p3",el.p3x,el.p3y,el.p3z)])
            for vn,wx,wy,wz in verts:
                p=self._prj(wx,wy,wz)
                if p and (px-p[0])**2+(py-p[1])**2<=R2: return (i,vn)
        return None

    def _hit_element(self, px,py):
        if not self.obj: return None
        best_i=None; best_d=C.HIT_PX**2; sz=self._size
        for i,el in enumerate(self.obj.elements):
            segs=[]
            if isinstance(el,Line3D):
                seg=r3.project_line(el.sx,el.sy,el.sz,el.ex,el.ey,el.ez,
                                     self._cam_x,self._cam_y,self._cam_z,
                                     self._cam_xd,self._cam_yd,self._cam_zd,sz,sz)
                if seg: segs.append(seg)
            else:
                for (ax,ay,az),(bx,by,bz) in [((el.p1x,el.p1y,el.p1z),(el.p2x,el.p2y,el.p2z)),
                                               ((el.p2x,el.p2y,el.p2z),(el.p3x,el.p3y,el.p3z)),
                                               ((el.p3x,el.p3y,el.p3z),(el.p1x,el.p1y,el.p1z))]:
                    seg=r3.project_line(ax,ay,az,bx,by,bz,
                                        self._cam_x,self._cam_y,self._cam_z,
                                        self._cam_xd,self._cam_yd,self._cam_zd,sz,sz)
                    if seg: segs.append(seg)
            for seg in segs:
                d=_sd2(px,py,seg[0],seg[1],seg[2],seg[3])
                if d<best_d: best_d=d; best_i=i
        return best_i

    def _elements_in_box(self, x0,y0,x1,y1):
        if not self.obj: return set()
        bx0,bx1=min(x0,x1),max(x0,x1); by0,by1=min(y0,y1),max(y0,y1); result=set()
        for i,el in enumerate(self.obj.elements):
            pts=([(el.sx,el.sy,el.sz),(el.ex,el.ey,el.ez)] if isinstance(el,Line3D)
                 else [(el.p1x,el.p1y,el.p1z),(el.p2x,el.p2y,el.p2z),(el.p3x,el.p3y,el.p3z)])
            scr=[self._prj(*p) for p in pts if self._prj(*p)]
            if not scr: continue
            ex0=min(p[0] for p in scr); ex1=max(p[0] for p in scr)
            ey0=min(p[1] for p in scr); ey1=max(p[1] for p in scr)
            if not (ex1<bx0 or ex0>bx1 or ey1<by0 or ey0>by1): result.add(i)
        return result

    def _delete_selected(self):
        if not self.obj or not self.selection: return
        self.app.push_undo()
        for i in sorted(self.selection,reverse=True): del self.obj.elements[i]
        self.selection.clear(); self._sel_vertex=None; self._redraw()

    # ─── LMB ─────────────────────────────────────────────────────────────────
    def _on_lmb_press(self, event):
        self.canvas.focus_set(); px,py=event.x,event.y
        self._ctrl_down=bool(event.state&0x4)
        if self._tool=="add_line":
            if self.obj:
                r=ask_add_line3d(self)
                if r: self.app.push_undo(); self.obj.elements.append(r)
            self._redraw(); return
        if self._tool=="add_polygon":
            if self.obj:
                r=ask_add_polygon3d(self)
                if r: self.app.push_undo(); self.obj.elements.append(r)
            self._redraw(); return

        center=self._gizmo_center_for_selection()
        if center:
            # Check scale handles on bbox corners first
            if not self._sel_vertex:
                bbox=self._sel_bbox_world()
                if bbox:
                    sh=self._hit_scale_handle(px,py,bbox)
                    if sh is not None:
                        self.app.push_undo()
                        self._scale_handle=sh
                        self._scale_snap=self._snapshot_selected()
                        self._scale_orig_px=(px,py)
                        ci, axis = sh
                        signs = self._CORNER_SIGNS[ci]
                        cx_w=(bbox[0]+bbox[3])/2; cy_w=(bbox[1]+bbox[4])/2; cz_w=(bbox[2]+bbox[5])/2
                        # Single-axis pivot: opposite FACE in the scaled axis (or center if Ctrl)
                        if self._ctrl_down:
                            pivot_coords = [cx_w, cy_w, cz_w]
                        else:
                            # If dragging outward (+sign), the opposite (min) face is fixed
                            pivot_coords = [
                                bbox[0] if signs[0]>0 else bbox[3],
                                bbox[1] if signs[1]>0 else bbox[4],
                                bbox[2] if signs[2]>0 else bbox[5],
                            ]
                        self._scale_pivot_c = pivot_coords[axis]
                        # Uniform pivot for Shift mode: opposite corner or center
                        opp = ci^7
                        corners2 = self._bbox_corners(bbox)
                        self._scale_pivot_w = (cx_w,cy_w,cz_w) if self._ctrl_down else corners2[opp]
                        return

            # Check rotation first (outer ring)
            rh=self._hit_rotation(px,py,center)
            if rh:
                self.app.push_undo()
                self._rot_handle=rh; self._rot_center=center
                self._rot_last_pos=(px,py)
                return
            # Check translation arrows
            th=self._hit_translation(px,py,center)
            if th:
                self.app.push_undo()
                self._trans_axis=th; self._trans_center=center; self._trans_last=(px,py)
                # Snap hysteresis: check if the vertex we're about to drag is already snapped
                self._snap_held = False; self._snap_origin_px = (px,py)
                if self._sel_vertex and self.obj:
                    ei,vn = self._sel_vertex; el = self.obj.elements[ei]
                    if isinstance(el,Line3D):
                        wx,wy,wz = {'sx':(el.sx,el.sy,el.sz),'ex':(el.ex,el.ey,el.ez)}.get(vn,(0,0,0))
                    else:
                        wx,wy,wz = {'p1':(el.p1x,el.p1y,el.p1z),'p2':(el.p2x,el.p2y,el.p2z),
                                     'p3':(el.p3x,el.p3y,el.p3z)}.get(vn,(0,0,0))
                    # Any other vertex exactly (within 1 unit) at the same world position?
                    snap_thresh = getattr(self.app,'_magnet_dist',8)
                    for snap_pt in self._snap_points_3d(exclude_elem=ei):
                        sp = self._prj(*snap_pt); cp2 = self._prj(wx,wy,wz)
                        if sp and cp2 and math.hypot(sp[0]-cp2[0],sp[1]-cp2[1]) < snap_thresh:
                            self._snap_held = True
                            self._snap_held_world = snap_pt
                            break
                return

        # Vertex hit (on selected elements)
        vh=self._hit_vertex(px,py)
        if vh: self._sel_vertex=vh; self._redraw(); return

        # Element hit
        hit=self._hit_element(px,py)
        if hit is not None:
            if self._ctrl_down: self.selection.add(hit)
            else:
                if hit not in self.selection: self.selection={hit}
            self._sel_vertex=None; self._lmb_mode="move"; self._lmb_start=(px,py)
        else:
            if not self._ctrl_down: self.selection.clear(); self._sel_vertex=None
            self._lmb_mode="rubberband"; self._lmb_start=(px,py)
        self._redraw()

    def _on_lmb_drag(self, event):
        px,py=event.x,event.y
        # Scale drag — per-axis arrow (or Shift = uniform)
        if self._scale_handle is not None and self._scale_snap is not None:
            drag_dx = px - self._scale_orig_px[0]
            drag_dy = py - self._scale_orig_px[1]
            ci, axis = self._scale_handle
            bbox = self._sel_bbox_world()
            if bbox:
                sv = self._scale_arrow_screen_vec(bbox, ci, axis)
                if sv:
                    sdx,sdy,screen_len = sv
                    # drag_along: positive = outward along arrow = scale up
                    drag_along = drag_dx*sdx + drag_dy*sdy
                    scale_factor = max(0.01, 1.0 + drag_along / max(screen_len*1.5, 20))
                    self._restore_snapshot(self._scale_snap)
                    if self._shift_down:
                        # Uniform scale in all 3 axes around opposite corner / center
                        self._apply_scale_from_snap(self._scale_snap, scale_factor,
                                                    self._scale_pivot_w)
                    else:
                        # Scale only the arrow's axis around its opposite face
                        self._apply_single_axis_scale(self._scale_snap, scale_factor,
                                                      self._scale_pivot_c, axis)
                    self._redraw()
            return

        # Rotation drag — use tangent projection (camera-independent)
        if self._rot_handle is not None:
            drag_dx = px - self._rot_last_pos[0]
            drag_dy = py - self._rot_last_pos[1]
            self._rot_last_pos = (px, py)
            axis, (s1, s2) = self._rot_handle
            delta = self._rot_delta_from_tangent(drag_dx, drag_dy,
                                                  self._rot_center, axis, s1, s2)
            if delta:
                self._apply_rotation(delta, axis)
                self._rot_center = self._gizmo_center_for_selection()
                self._redraw()
            return
        # Translation drag with snap hysteresis
        if self._trans_axis is not None:
            snap_thresh = getattr(self.app,'_magnet_dist',8)
            # Check total drag distance from origin (for hysteresis)
            total_drag = math.hypot(px - self._snap_origin_px[0], py - self._snap_origin_px[1])
            if self._snap_held:
                if total_drag < snap_thresh:
                    # Still within stuck zone — show snap indicator but don't move
                    self._redraw()
                    sw = self._snap_held_world
                    self._draw_snap_indicator_3d(*sw)
                    return
                else:
                    # Broke free of snap — start moving normally from here
                    self._snap_held = False
            dx=px-self._trans_last[0]; dy=py-self._trans_last[1]
            self._trans_last=(px,py)
            axis,sign=self._trans_axis
            dw=self._trans_world_delta(self._trans_center,axis,sign,dx,dy)
            self._apply_translation(dw,axis)
            self._trans_center=self._gizmo_center_for_selection()
            self._redraw()
            return
        # Rubber-band
        if self._lmb_mode=="rubberband":
            x0,y0=self._lmb_start; self._redraw()
            self.canvas.create_rectangle(x0,y0,px,py,
                                         outline="#aaaaaa",dash=(3,3),fill="",tags="rb")

    def _on_lmb_release(self, event):
        if self._scale_handle is not None:
            self._scale_handle=None; self._scale_snap=None
            self._scale_pivot_c=None; self._scale_pivot_w=None
            self._redraw(); return
        if self._rot_handle is not None: self._rot_handle=None; return
        if self._trans_axis is not None:
            # Snap on release only if vertex was freely dragged (not held in stuck zone)
            if not self._snap_held and self._sel_vertex and self.obj:
                ei,vn=self._sel_vertex; el=self.obj.elements[ei]
                if isinstance(el,Line3D):
                    wx,wy,wz={'sx':(el.sx,el.sy,el.sz),'ex':(el.ex,el.ey,el.ez)}.get(vn,(0,0,0))
                else:
                    wx,wy,wz={'p1':(el.p1x,el.p1y,el.p1z),'p2':(el.p2x,el.p2y,el.p2z),
                               'p3':(el.p3x,el.p3y,el.p3z)}.get(vn,(0,0,0))
                sx,sy,sz=self._maybe_snap_3d(wx,wy,wz,exclude_elem=ei)
                if (sx,sy,sz)!=(wx,wy,wz):
                    self._apply_translation(sx-wx,0)
                    self._apply_translation(sy-wy,1)
                    self._apply_translation(sz-wz,2)
            self._snap_held=False; self._trans_axis=None; self._redraw(); return
        if self._lmb_mode=="rubberband":
            x0,y0=self._lmb_start
            bs=self._elements_in_box(x0,y0,event.x,event.y)
            if self._ctrl_down: self.selection|=bs
            else: self.selection=bs
            self._redraw()
        self._lmb_mode=None

    # ─── RMB orbit (both axes inverted) ─────────────────────────────────────
    def _on_rmb_press(self, event):
        if self._tool in ("add_line","add_polygon"): self._set_tool("select")
        else:
            self._orbit_active=True; self._orbit_start=(event.x,event.y)
            self._orbit_snap=(self._orbit_yaw,self._orbit_pit)

    def _on_rmb_drag(self, event):
        if not self._orbit_active: return
        dx=event.x-self._orbit_start[0]; dy=event.y-self._orbit_start[1]
        yaw0,pit0=self._orbit_snap
        # Both axes inverted: drag right = yaw right, drag up = pitch up
        self._orbit_yaw=yaw0-dx*0.4
        self._orbit_pit=max(-89.,min(89.,pit0+dy*0.4))
        self._update_cam_and_redraw()

    def _on_rmb_release(self, event): self._orbit_active=False

    # ─── MMB pan ─────────────────────────────────────────────────────────────
    def _on_mmb_press(self, event):
        self._pan_active=True; self._pan_start=(event.x,event.y)
        self._pan_snap=(self._orbit_cx,self._orbit_cy,self._orbit_cz)

    def _on_mmb_drag(self, event):
        if not self._pan_active: return
        dx=event.x-self._pan_start[0]; dy=event.y-self._pan_start[1]
        cx0,cy0,cz0=self._pan_snap
        yaw=math.radians(self._orbit_yaw); pit=math.radians(self._orbit_pit)
        scale=self._orbit_r/max(256,self._size)
        rx=math.cos(yaw); rz=math.sin(yaw)
        ux=-math.sin(yaw)*math.sin(pit); uy=math.cos(pit); uz=math.cos(yaw)*math.sin(pit)
        self._orbit_cx=cx0-rx*dx*scale+ux*dy*scale
        self._orbit_cy=cy0+uy*dy*scale
        self._orbit_cz=cz0-rz*dx*scale+uz*dy*scale
        self._update_cam_and_redraw()

    def _on_mmb_release(self, event): self._pan_active=False

    # ─── Scroll ──────────────────────────────────────────────────────────────
    def _on_scroll(self, event):
        f=0.88 if (event.num==4 or event.delta>0) else 1.12
        self._orbit_r=max(1.,min(float(_INT16)*3,self._orbit_r*f))
        self._update_cam_and_redraw()

    # ─── Double-click edit ───────────────────────────────────────────────────
    def _on_dbl(self, event):
        if not self.obj: return
        hit=self._hit_element(event.x,event.y)
        if hit is None: return
        self.app.push_undo(); edit_element(self,self.obj.elements[hit]); self._redraw()

    def _on_motion(self, event):
        if self._orbit_active or self._pan_active or self._trans_axis or self._rot_handle: return
        hit=self._hit_element(event.x,event.y)
        if hit!=self._hover: self._hover=hit; self._redraw()