# XYdraw Editor — editor_2d.py
# 2D canvas — 256×256 world space, Y=0 at bottom, faithful dot rendering.
# Canvas is always square (aspect-ratio locked) and fills available space.

import tkinter as tk
import math, copy
import constants as C
from project import Line2D, Rect2D, Circle2D, Ellipse2D, Bezier2D, Raster2D
import dialogs

TOOLS       = ["line","rectangle","circle","ellipse","bezier","raster"]
TOOL_LABELS = {"line":"/ Line","rectangle":"▭ Rectangle","circle":"◯ Circle",
               "ellipse":"⬭ Ellipse","bezier":"⌒ Bézier","raster":"▦ Raster"}

# ── Geometry helpers ─────────────────────────────────────────────────────────

def _clamp(v,lo=0,hi=255): return max(lo,min(hi,int(round(v))))

def _line_dots(x0,y0,x1,y1,n):
    return [(_clamp(x0+i/max(1,n)*(x1-x0)),_clamp(y0+i/max(1,n)*(y1-y0)))
            for i in range(n+1)]

def _circle_dots(cx,cy,r,n):
    n=max(3,n); step=360./n
    return [(_clamp(cx+math.sin(math.radians(i*step))*r),
             _clamp(cy+math.cos(math.radians(i*step))*r)) for i in range(n)]

def _ellipse_dots(cx,cy,rx,ry,n):
    n=max(3,n); step=360./n
    return [(_clamp(cx+math.sin(math.radians(i*step))*rx),
             _clamp(cy+math.cos(math.radians(i*step))*ry)) for i in range(n)]

def _bezier_dots(a1x,a1y,a2x,a2y,cp1x,cp1y,cp2x,cp2y,n):
    pts=[]
    for i in range(n+1):
        t=i/max(1,n)
        x0=(1-t)*a1x+t*cp1x; y0=(1-t)*a1y+t*cp1y
        x1=(1-t)*cp1x+t*cp2x; y1=(1-t)*cp1y+t*cp2y
        x2=(1-t)*cp2x+t*a2x; y2=(1-t)*cp2y+t*a2y
        x3=(1-t)*x0+t*x1; y3=(1-t)*y0+t*y1
        x4=(1-t)*x1+t*x2; y4=(1-t)*y1+t*y2
        pts.append((_clamp((1-t)*x3+t*x4),_clamp((1-t)*y3+t*y4)))
    return pts

def _seg_dist2(px,py,ax,ay,bx,by):
    dx,dy=bx-ax,by-ay; l2=dx*dx+dy*dy
    if l2<1e-9: return (px-ax)**2+(py-ay)**2
    t=max(0.,min(1.,((px-ax)*dx+(py-ay)*dy)/l2))
    return (px-ax-t*dx)**2+(py-ay-t*dy)**2


# ─────────────────────────────────────────────────────────────────────────────
class Editor2D(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C.BG_DARK)
        self.app       = app
        self.obj       = None
        self.tool      = "select"
        self.selection = set()
        self.color_2d  = C.COLOR_2D_DEFAULT
        self._canvas_sz = 512

        self._drawing     = False
        self._pts         = []
        self._drag_start  = None
        self._drag_orig   = []
        self._sel_start   = None
        self._moved       = False
        self._resize      = None    # {'h', 'idx', 'bk'}
        self._bez_handle  = None    # {'h', 'idx'}
        self._ctrl_down   = False
        self._shift_down  = False

        self._build_toolbar()
        self._build_canvas()

    # ── Size: always-square canvas ───────────────────────────────────────────
    @property
    def _size(self): return self._canvas_sz

    def _w2c(self,wx,wy):
        s=self._size; return wx*s/256., (255-wy)*s/256.

    def _c2w(self,cx,cy):
        s=self._size
        return _clamp(cx*256./s), _clamp(255-cy*256./s)

    def _refine(self): return max(2, self.app.project.refine)

    # ── Toolbar ──────────────────────────────────────────────────────────────
    def _build_toolbar(self):
        tb=tk.Frame(self,bg=C.BG_WIDGET,height=C.TOOLBAR_H)
        tb.pack(fill="x",side="top"); tb.pack_propagate(False)
        self._tool_btns={}
        for t in TOOLS:
            b=tk.Button(tb,text=TOOL_LABELS[t],bg=C.BG_WIDGET,fg=C.FG_NORMAL,
                        relief="flat",font=("Consolas",9),
                        activebackground=C.BG_HOVER,activeforeground=C.FG_BRIGHT,
                        padx=8,pady=4,cursor="hand2",command=lambda tt=t:self.set_tool(tt))
            b.pack(side="left",padx=2,pady=4); self._tool_btns[t]=b
        self._elem_count_var = tk.StringVar(value="Elements: 0")
        tk.Label(tb, textvariable=self._elem_count_var,
                 bg=C.BG_WIDGET, fg=C.FG_DIM, font=("Consolas",8)).pack(side="right", padx=8)
        self._highlight_tool()

    # ── Canvas (aspect-ratio locked square) ──────────────────────────────────
    def _build_canvas(self):
        self._cv_frame=tk.Frame(self,bg=C.BG_DARK)
        self._cv_frame.pack(fill="both",expand=True)
        self._cv_frame.bind("<Configure>",self._on_frame_resize)
        self.cv=tk.Canvas(self._cv_frame,width=512,height=512,bg=C.CANVAS_BG,
                          cursor="arrow",highlightthickness=1,
                          highlightbackground=C.BORDER)
        self.cv.place(x=0,y=0,width=512,height=512)
        self.cv.bind("<Configure>",      self._on_canvas_configure)
        self.cv.bind("<Button-1>",       self._on_click)
        self.cv.bind("<B1-Motion>",      self._on_drag)
        self.cv.bind("<ButtonRelease-1>",self._on_release)
        self.cv.bind("<Button-3>",       self._on_rclick)
        self.cv.bind("<Double-Button-1>",self._on_dbl)
        self.cv.bind("<Motion>",         self._on_move)
        self.cv.bind("<Escape>",         lambda e:self.set_tool("select"))
        self.cv.bind("<Delete>",         lambda e:self.delete_selected())
        self.cv.bind("<BackSpace>",      lambda e:self.delete_selected())
        self.cv.bind("<Key>",            self._on_key)
        self.cv.bind("<Control_L>",      lambda e:setattr(self,"_ctrl_down",True))
        self.cv.bind("<Control_R>",      lambda e:setattr(self,"_ctrl_down",True))
        self.cv.bind("<KeyRelease-Control_L>",lambda e:setattr(self,"_ctrl_down",False))
        self.cv.bind("<KeyRelease-Control_R>",lambda e:setattr(self,"_ctrl_down",False))
        self.cv.bind("<Shift_L>",        lambda e:setattr(self,"_shift_down",True))
        self.cv.bind("<Shift_R>",        lambda e:setattr(self,"_shift_down",True))
        self.cv.bind("<KeyRelease-Shift_L>",lambda e:setattr(self,"_shift_down",False))
        self.cv.bind("<KeyRelease-Shift_R>",lambda e:setattr(self,"_shift_down",False))
        self.cv.focus_set()

    def _on_canvas_configure(self,event):
        if event.width>1: self._canvas_sz=event.width
        self.cv.delete("grid"); self._draw_grid(); self.redraw()

    def _on_frame_resize(self,event):
        sz=max(128,min(event.width,event.height))
        self._canvas_sz=sz
        self.cv.place(x=0,y=0,width=sz,height=sz)

    # ── Tool management ──────────────────────────────────────────────────────
    def set_tool(self,t):
        prev=self.tool; self.tool=t
        self._pts=[]; self._drawing=False; self.cv.delete("preview")
        self.cv.config(cursor="arrow" if t=="select" else "crosshair")
        self._highlight_tool(); self.redraw()
        if t=="raster" and t!=prev: self._place_raster()

    def _highlight_tool(self):
        for t,b in self._tool_btns.items():
            b.config(bg=C.ACCENT if t==self.tool else C.BG_WIDGET,
                     fg=C.FG_BRIGHT if t==self.tool else C.FG_NORMAL)

    def _place_raster(self):
        if self.obj is None: return
        elem=Raster2D(10,10)
        if dialogs.edit_raster(self.winfo_toplevel(),elem):
            self.app.push_undo(); self.obj.elements.append(elem)
            self.selection={len(self.obj.elements)-1}; self.redraw()
        self.set_tool("select")

    # ── Grid (8×8 oscilloscope cells, toggleable) ────────────────────────────
    def _draw_grid(self):
        if not getattr(self.app,"_grid_2d_on",None) or not self.app._grid_2d_on.get():
            return
        s=self._size
        for i in range(9):
            p=i*s/8.; mid=(i==4)
            col=C.COLOR_GRID_MID if mid else C.COLOR_GRID
            w=1.5 if mid else 1; dash=(6,3) if mid else (4,4)
            self.cv.create_line(p,0,p,s,fill=col,width=w,dash=dash,tags="grid")
            self.cv.create_line(0,p,s,p,fill=col,width=w,dash=dash,tags="grid")

    # ── Dot rendering ────────────────────────────────────────────────────────
    def _dr(self): return max(1,min(3,self._size//256))

    def _draw_dots(self,world_pts,col,tag="elem"):
        r=self._dr()
        for wx,wy in world_pts:
            px,py=self._w2c(wx,wy)
            self.cv.create_rectangle(px-r,py-r,px+r,py+r,fill=col,outline="",tags=tag)

    def _elem_color(self,idx):
        return C.COLOR_SEL if idx in self.selection else self.color_2d

    def _draw_element(self,elem,idx,tag="elem"):
        col=self._elem_color(idx); rf=self._refine(); t=elem.type
        if t=="line":
            self._draw_dots(_line_dots(elem.start_x,elem.start_y,elem.end_x,elem.end_y,rf),col,tag)
        elif t=="rectangle":
            corners=[(elem.x,elem.y),(elem.x+elem.width,elem.y),
                     (elem.x+elem.width,elem.y+elem.height),(elem.x,elem.y+elem.height)]
            for i in range(4): self._draw_dots(_line_dots(*corners[i],*corners[(i+1)%4],rf),col,tag)
        elif t=="circle":
            self._draw_dots(_circle_dots(elem.cx,elem.cy,elem.r,rf),col,tag)
        elif t=="ellipse":
            self._draw_dots(_ellipse_dots(elem.cx,elem.cy,elem.rx,elem.ry,rf),col,tag)
        elif t=="bezier":
            self._draw_dots(_bezier_dots(elem.a1x,elem.a1y,elem.a2x,elem.a2y,
                                          elem.cp1x,elem.cp1y,elem.cp2x,elem.cp2y,rf),col,tag)
            if idx in self.selection: self._draw_bezier_handles(elem,tag)
        elif t=="raster":
            self._draw_raster(elem,col,tag)

    def _draw_bezier_handles(self,elem,tag="elem"):
        for name,wx,wy,fc in [("a1",elem.a1x,elem.a1y,C.FG_DIM),
                               ("a2",elem.a2x,elem.a2y,C.FG_DIM),
                               ("cp1",elem.cp1x,elem.cp1y,C.COLOR_BEZ_HANDLE),
                               ("cp2",elem.cp2x,elem.cp2y,C.COLOR_BEZ_HANDLE)]:
            px,py=self._w2c(wx,wy)
            self.cv.create_oval(px-5,py-5,px+5,py+5,fill=fc,outline=C.FG_BRIGHT,width=1,tags=tag)
        for (ax,ay),(bx,by) in [((elem.a1x,elem.a1y),(elem.cp1x,elem.cp1y)),
                                  ((elem.a2x,elem.a2y),(elem.cp2x,elem.cp2y))]:
            x0,y0=self._w2c(ax,ay); x1,y1=self._w2c(bx,by)
            self.cv.create_line(x0,y0,x1,y1,fill=C.COLOR_BEZ_LINE,dash=(3,3),tags=tag)

    def _draw_raster(self,elem,col,tag="elem"):
        """Raster always renders at refine=2 (library forced). Draw 3 dots per edge."""
        xs=255./elem.x_size; ys=255./elem.y_size
        for i,filled in enumerate(elem.cells):
            if not filled: continue
            row=i//elem.x_size; cx=i%elem.x_size
            x0,y0=cx*xs,row*ys; x1,y1=x0+xs,y0+ys
            for (ax,ay),(bx,by) in [((x0,y0),(x1,y0)),((x1,y0),(x1,y1)),
                                     ((x1,y1),(x0,y1)),((x0,y1),(x0,y0))]:
                self._draw_dots(_line_dots(ax,ay,bx,by,2),col,tag)

    # ── Resize handles ───────────────────────────────────────────────────────
    def _elem_bbox_world(self,elem):
        """(wx0,wy0,wx1,wy1) = (left,bottom,right,top) in world."""
        t=elem.type
        if t=="line":
            return (min(elem.start_x,elem.end_x),min(elem.start_y,elem.end_y),
                    max(elem.start_x,elem.end_x),max(elem.start_y,elem.end_y))
        elif t=="rectangle": return (elem.x,elem.y,elem.x+elem.width,elem.y+elem.height)
        elif t=="circle":    return (elem.cx-elem.r,elem.cy-elem.r,elem.cx+elem.r,elem.cy+elem.r)
        elif t=="ellipse":   return (elem.cx-elem.rx,elem.cy-elem.ry,elem.cx+elem.rx,elem.cy+elem.ry)
        elif t=="bezier":
            pts=_bezier_dots(elem.a1x,elem.a1y,elem.a2x,elem.a2y,
                              elem.cp1x,elem.cp1y,elem.cp2x,elem.cp2y,16)
            return (min(p[0] for p in pts),min(p[1] for p in pts),
                    max(p[0] for p in pts),max(p[1] for p in pts))
        elif t=="raster": return (0,0,255,255)
        return None

    def _elem_bbox_canvas(self,elem):
        """(cx0,cy0,cx1,cy1) padded canvas bbox."""
        b=self._elem_bbox_world(elem)
        if b is None: return None
        wx0,wy0,wx1,wy1=b
        p0x,p0y=self._w2c(wx0,wy1); p1x,p1y=self._w2c(wx1,wy0)
        return min(p0x,p1x)-4,min(p0y,p1y)-4,max(p0x,p1x)+4,max(p0y,p1y)+4

    def _handle_pos(self,bbox):
        x0,y0,x1,y1=bbox; mx,my=(x0+x1)/2,(y0+y1)/2
        return [(x0,y0),(mx,y0),(x1,y0),(x1,my),(x1,y1),(mx,y1),(x0,y1),(x0,my)]

    def _draw_resize_overlay(self,elem,idx):
        if elem.type=="bezier": return
        bbox=self._elem_bbox_canvas(elem)
        if bbox is None: return
        x0,y0,x1,y1=bbox
        self.cv.create_rectangle(x0,y0,x1,y1,outline=C.FG_DIM,fill="",dash=(4,3),tags="handles")
        H=C.HANDLE_PX
        for i,(hx,hy) in enumerate(self._handle_pos(bbox)):
            # Corners get a slightly different fill to distinguish from mid-side handles
            fill=C.ACCENT if i%2==0 else C.BG_WIDGET
            self.cv.create_rectangle(hx-H,hy-H,hx+H,hy+H,fill=fill,
                                     outline=C.FG_BRIGHT,tags="handles")

    def _hit_handle(self,cx,cy,elem):
        if elem.type=="bezier":
            for name,wx,wy in [("a1",elem.a1x,elem.a1y),("a2",elem.a2x,elem.a2y),
                                ("cp1",elem.cp1x,elem.cp1y),("cp2",elem.cp2x,elem.cp2y)]:
                px,py=self._w2c(wx,wy)
                if (cx-px)**2+(cy-py)**2<=(C.HIT_PX+4)**2: return name
            return None
        bbox=self._elem_bbox_canvas(elem)
        if bbox is None: return None
        H=C.HANDLE_PX+3
        for i,(hx,hy) in enumerate(self._handle_pos(bbox)):
            if abs(cx-hx)<=H and abs(cy-hy)<=H: return i
        return None

    def _apply_resize(self,elem,bk,handle,dcx,dcy):
        """Resize element. Side handles lock axis; corners allow both.
           Shift=aspect-ratio lock; Ctrl=resize around center."""
        s=max(1,self._size); scale=256./s
        orig=self._elem_bbox_world(bk)
        if orig is None: return
        wx0,wy0,wx1,wy1=orig   # left, bottom, right, top in world

        dx= dcx*scale           # canvas right = world right
        dy=-dcy*scale           # canvas down  = world down (Y inverted)

        # Handle roles
        move_left   = handle in (0,6,7)
        move_right  = handle in (2,3,4)
        move_top    = handle in (0,1,2)    # world top  = canvas top  = wy1
        move_bottom = handle in (4,5,6)   # world bot  = canvas bot  = wy0

        # Side handles lock axis
        if handle in (1,5): dx=0   # TC/BC: lock X
        if handle in (3,7): dy=0   # MR/ML: lock Y

        # Shift: preserve aspect ratio for corner handles
        if self._shift_down and handle in (0,2,4,6) and dx!=0 and dy!=0:
            ow=max(1,wx1-wx0); oh=max(1,wy1-wy0); ratio=ow/oh
            if abs(dx)/ratio>abs(dy): dy=math.copysign(abs(dx)/ratio,dy)
            else:                     dx=math.copysign(abs(dy)*ratio,dx)

        # Apply
        if not self._ctrl_down:
            nwx0=wx0+dx if move_left  else wx0
            nwx1=wx1+dx if move_right else wx1
            nwy1=wy1+dy if move_top   else wy1
            nwy0=wy0+dy if move_bottom else wy0
        else:
            # Ctrl: resize around center
            if move_left:   nwx0=wx0+dx; nwx1=wx1-dx
            elif move_right: nwx0=wx0-dx; nwx1=wx1+dx
            else:           nwx0,nwx1=wx0,wx1
            if move_top:    nwy1=wy1+dy; nwy0=wy0-dy
            elif move_bottom: nwy1=wy1-dy; nwy0=wy0+dy
            else:           nwy1,nwy0=wy1,wy0

        if nwx1<=nwx0: nwx1=nwx0+1
        if nwy1<=nwy0: nwy1=nwy0+1
        if nwx1<=nwx0: nwx1=nwx0+1
        if nwy1<=nwy0: nwy1=nwy0+1
        # Snap dragged corner or side to nearby world snap points
        if handle in (0,2,4,6):   # corner: snap both axes
            cx_w = nwx0 if move_left else nwx1
            cy_w = nwy1 if move_top else nwy0
            sx,sy = self._maybe_snap(cx_w, cy_w)
            if move_left:  nwx0 = sx
            else:          nwx1 = sx
            if move_top:   nwy1 = sy
            else:          nwy0 = sy
        elif handle in (1,5):   # top/bottom side: snap Y only
            cy_w = nwy1 if move_top else nwy0
            mid_x = (nwx0+nwx1)/2
            _,sy = self._maybe_snap(mid_x, cy_w)
            if move_top: nwy1=sy
            else:        nwy0=sy
        elif handle in (3,7):   # left/right side: snap X only
            cx_w = nwx0 if move_left else nwx1
            mid_y = (nwy0+nwy1)/2
            sx,_ = self._maybe_snap(cx_w, mid_y)
            if move_left: nwx0=sx
            else:         nwx1=sx
        if nwx1<=nwx0: nwx1=nwx0+1
        if nwy1<=nwy0: nwy1=nwy0+1
        self._remap_elem(elem,bk,nwx0,nwy0,nwx1,nwy1)

    def _remap_elem(self,elem,bk,nx0,ny0,nx1,ny1):
        t=bk.type
        if t=="rectangle":
            elem.x=_clamp(nx0); elem.y=_clamp(ny0)
            elem.width=_clamp(nx1-nx0,1); elem.height=_clamp(ny1-ny0,1)
        elif t=="ellipse":
            elem.cx=_clamp((nx0+nx1)/2); elem.cy=_clamp((ny0+ny1)/2)
            elem.rx=max(1,_clamp(abs(nx1-nx0)/2,1)); elem.ry=max(1,_clamp(abs(ny1-ny0)/2,1))
        elif t=="circle":
            elem.cx=_clamp((nx0+nx1)/2); elem.cy=_clamp((ny0+ny1)/2)
            elem.r=max(1,_clamp(min(abs(nx1-nx0),abs(ny1-ny0))/2,1))
        elif t=="line":
            ob=self._elem_bbox_world(bk)
            if ob:
                ox0,oy0,ox1,oy1=ob; ow=max(1,ox1-ox0); oh=max(1,oy1-oy0)
                nw=nx1-nx0; nh=ny1-ny0
                def map_x(v): return _clamp((v-ox0)/ow*nw+nx0)
                def map_y(v): return _clamp((v-oy0)/oh*nh+ny0)
                elem.start_x=map_x(bk.start_x); elem.start_y=map_y(bk.start_y)
                elem.end_x=map_x(bk.end_x);     elem.end_y=map_y(bk.end_y)

    # ── Public API ───────────────────────────────────────────────────────────
    def load_object(self,obj):
        self.obj=obj; self.selection=set(); self._pts=[]; self._drawing=False; self.redraw()

    def redraw(self):
        self.cv.delete("elem"); self.cv.delete("preview"); self.cv.delete("handles")
        self.cv.delete("grid"); self._draw_grid()
        n = len(self.obj.elements) if self.obj else 0
        self._elem_count_var.set(f"Elements: {n}")
        if self.obj is None: return
        for i,elem in enumerate(self.obj.elements): self._draw_element(elem,i)
        if self.tool=="select" and len(self.selection)==1:
            idx=next(iter(self.selection))
            if 0<=idx<len(self.obj.elements):
                self._draw_resize_overlay(self.obj.elements[idx],idx)

    def set_color(self,c): self.color_2d=c; self.redraw()
    def select_all(self):
        if self.obj: self.selection=set(range(len(self.obj.elements))); self.redraw()

    def get_selected_elements(self):
        return [self.obj.elements[i] for i in sorted(self.selection)] if self.obj else []

    def delete_selected(self):
        if not self.obj or not self.selection: return
        self.app.push_undo()
        self.obj.elements=[e for i,e in enumerate(self.obj.elements) if i not in self.selection]
        self.selection.clear(); self.redraw()

    # ── Hit testing ──────────────────────────────────────────────────────────
    def _hit_elem(self,cx,cy):
        if not self.obj: return None
        r=C.HIT_PX
        for i in range(len(self.obj.elements)-1,-1,-1):
            elem=self.obj.elements[i]; t=elem.type; rf=32
            if t=="line":
                pts=_line_dots(elem.start_x,elem.start_y,elem.end_x,elem.end_y,rf)
                for j in range(len(pts)-1):
                    ax,ay=self._w2c(*pts[j]); bx,by=self._w2c(*pts[j+1])
                    if _seg_dist2(cx,cy,ax,ay,bx,by)<=r*r: return i
            elif t=="rectangle":
                corners=[(elem.x,elem.y),(elem.x+elem.width,elem.y),
                          (elem.x+elem.width,elem.y+elem.height),(elem.x,elem.y+elem.height)]
                for j in range(4):
                    ax,ay=self._w2c(*corners[j]); bx,by=self._w2c(*corners[(j+1)%4])
                    if _seg_dist2(cx,cy,ax,ay,bx,by)<=r*r: return i
            elif t in ("circle","ellipse"):
                pts=(_circle_dots(elem.cx,elem.cy,elem.r,rf) if t=="circle"
                     else _ellipse_dots(elem.cx,elem.cy,elem.rx,elem.ry,rf))
                for j in range(len(pts)):
                    ax,ay=self._w2c(*pts[j]); bx,by=self._w2c(*pts[(j+1)%len(pts)])
                    if _seg_dist2(cx,cy,ax,ay,bx,by)<=r*r: return i
            elif t=="bezier":
                pts=_bezier_dots(elem.a1x,elem.a1y,elem.a2x,elem.a2y,
                                  elem.cp1x,elem.cp1y,elem.cp2x,elem.cp2y,rf)
                for j in range(len(pts)-1):
                    ax,ay=self._w2c(*pts[j]); bx,by=self._w2c(*pts[j+1])
                    if _seg_dist2(cx,cy,ax,ay,bx,by)<=r*r: return i
            elif t=="raster":
                # Only selectable on cell EDGES (like library outline rendering)
                xs=255./elem.x_size; ys=255./elem.y_size
                for k,filled in enumerate(elem.cells):
                    if not filled: continue
                    row=k//elem.x_size; col=k%elem.x_size
                    x0,y0=col*xs,row*ys; x1,y1=x0+xs,y0+ys
                    for (ax,ay),(bx,by) in [((x0,y0),(x1,y0)),((x1,y0),(x1,y1)),
                                             ((x1,y1),(x0,y1)),((x0,y1),(x0,y0))]:
                        ax2,ay2=self._w2c(ax,ay); bx2,by2=self._w2c(bx,by)
                        if _seg_dist2(cx,cy,ax2,ay2,bx2,by2)<=r*r: return i
        return None

    # ── Mouse events ─────────────────────────────────────────────────────────
    def _on_rclick(self,event):
        """Right-click: deselect all + cancel active tool → select mode."""
        self._pts=[]; self._drawing=False; self.cv.delete("preview")
        self.selection.clear()
        self.tool="select"
        self.cv.config(cursor="arrow"); self._highlight_tool(); self.redraw()

    def _on_click(self,event):
        cx,cy=event.x,event.y
        self._ctrl_down=bool(event.state&0x4); self._shift_down=bool(event.state&0x1)
        self.cv.focus_set()
        if self.tool=="select": self._start_select(cx,cy)
        elif self.tool in ("line","rectangle","circle","ellipse"): self._start_draw(cx,cy)
        elif self.tool=="bezier": self._bezier_click(cx,cy)

    def _on_drag(self,event):
        cx,cy=event.x,event.y
        self._ctrl_down=bool(event.state&0x4); self._shift_down=bool(event.state&0x1)
        if self.tool=="select": self._do_select_drag(cx,cy)
        elif self.tool in ("line","rectangle","circle","ellipse"): self._preview_draw(cx,cy)

    def _on_release(self,event):
        cx,cy=event.x,event.y
        if self.tool=="select": self._end_select(cx,cy)
        elif self.tool in ("line","rectangle","circle","ellipse"): self._end_draw(cx,cy)

    def _on_move(self,event):
        if self.tool=="bezier" and self._pts: self._bezier_preview(event.x,event.y)

    def _on_dbl(self,event):
        cx,cy=event.x,event.y
        if self.tool=="select" and self.obj:
            hit=self._hit_elem(cx,cy)
            if hit is not None: self._edit_element(hit)

    def _on_key(self,event):
        if event.keysym in ("Delete","BackSpace"): self.delete_selected()

    # ── Select mode ──────────────────────────────────────────────────────────
    def _start_select(self,cx,cy):
        if self.obj is None: return
        ctrl=self._ctrl_down
        # Check handles for single selection
        if len(self.selection)==1:
            idx=next(iter(self.selection))
            if 0<=idx<len(self.obj.elements):
                elem=self.obj.elements[idx]
                h=self._hit_handle(cx,cy,elem)
                if h is not None:
                    self.app.push_undo()
                    if elem.type=="bezier":
                        self._bez_handle={'h':h,'idx':idx}
                    else:
                        self._resize={'h':h,'idx':idx,'bk':elem.clone()}
                    self._drag_start=(cx,cy); return
        # Check element hit
        hit=self._hit_elem(cx,cy)
        if hit is not None:
            if ctrl:
                # Toggle: deselect if already selected, add if not
                if hit in self.selection: self.selection.discard(hit)
                else: self.selection.add(hit)
            else:
                if hit not in self.selection: self.selection={hit}
            self._drag_start=(cx,cy)
            self._drag_orig=[e.clone() for e in self.obj.elements]
            self._moved=False
        else:
            if not ctrl: self.selection.clear()
            self._sel_start=(cx,cy); self._drag_start=None
        self.redraw()

    def _do_select_drag(self,cx,cy):
        if self._bez_handle:
            idx=self._bez_handle['idx']; elem=self.obj.elements[idx]
            wx,wy=self._c2w(cx,cy); h=self._bez_handle['h']
            if h=="a1":  elem.a1x,elem.a1y   = wx,wy
            elif h=="a2": elem.a2x,elem.a2y   = wx,wy
            elif h=="cp1": elem.cp1x,elem.cp1y = wx,wy
            elif h=="cp2": elem.cp2x,elem.cp2y = wx,wy
            self.redraw(); return
        if self._resize and self._drag_start:
            r=self._resize; dcx=cx-self._drag_start[0]; dcy=cy-self._drag_start[1]
            elem=self.obj.elements[r['idx']]
            self._apply_resize(elem,r['bk'],r['h'],dcx,dcy)
            self.redraw(); return
        if self._drag_start and self.selection and self.obj:
            dx=cx-self._drag_start[0]; dy=cy-self._drag_start[1]
            s=max(1,self._size); dwx=round(dx*256./s); dwy=round(-dy*256./s)
            if dwx==0 and dwy==0: return
            self._moved=True
            for i,elem in enumerate(self.obj.elements):
                if i in self.selection: self._translate(elem,self._drag_orig[i],dwx,dwy)
            self.redraw()
            # Snap indicator: show potential snap for first selected element
            if len(self.selection)==1:
                idx=next(iter(self.selection)); elem=self.obj.elements[idx]
                verts=self._elem_key_vertices(elem)
                for vwx,vwy in verts:
                    sx,sy=self._maybe_snap(vwx,vwy,exclude_idx=idx)
                    if (sx,sy)!=(vwx,vwy): self._draw_snap_indicator(sx,sy,'elem'); break
        elif self._sel_start:
            self.cv.delete("selbox")
            x0,y0=self._sel_start
            self.cv.create_rectangle(x0,y0,cx,cy,outline=C.ACCENT,fill="",dash=(4,2),tags="selbox")

    def _end_select(self,cx,cy):
        if self._bez_handle: self._bez_handle=None; return
        if self._resize:
            self._resize=None; self._drag_start=None; return
        if self._moved:
            # Apply snap adjustment to moved elements
            if self.obj and len(self.selection)==1:
                idx=next(iter(self.selection)); elem=self.obj.elements[idx]
                adj_x,adj_y=self._translate_snap_adjust(elem,idx)
                if adj_x!=0 or adj_y!=0:
                    orig=self._drag_orig[idx] if idx<len(self._drag_orig) else elem
                    self._translate(elem, elem, adj_x, adj_y)
            self.app.push_undo(); self._moved=False; self._drag_start=None
        elif self._sel_start and self.obj:
            x0,y0=self._sel_start; xmin,xmax=min(x0,cx),max(x0,cx); ymin,ymax=min(y0,cy),max(y0,cy)
            new_sel=self._elements_in_box(xmin,ymin,xmax,ymax)
            if self._ctrl_down: self.selection|=new_sel
            else: self.selection=new_sel
            self._sel_start=None; self.cv.delete("selbox")
        self.redraw()

    def _elements_in_box(self,xmin,ymin,xmax,ymax):
        result=set()
        if not self.obj: return result
        for i,elem in enumerate(self.obj.elements):
            bbox=self._elem_bbox_canvas(elem)
            if bbox is None: continue
            bx0,by0,bx1,by1=bbox
            if not (bx1<xmin or bx0>xmax or by1<ymin or by0>ymax): result.add(i)
        return result

    def _translate(self,elem,orig,dwx,dwy):
        t=orig.type
        if t=="line":
            elem.start_x=_clamp(orig.start_x+dwx); elem.start_y=_clamp(orig.start_y+dwy)
            elem.end_x=_clamp(orig.end_x+dwx);     elem.end_y=_clamp(orig.end_y+dwy)
        elif t=="rectangle": elem.x=_clamp(orig.x+dwx); elem.y=_clamp(orig.y+dwy)
        elif t in ("circle","ellipse"): elem.cx=_clamp(orig.cx+dwx); elem.cy=_clamp(orig.cy+dwy)
        elif t=="bezier":
            for a in ("a1x","a2x","cp1x","cp2x"): setattr(elem,a,_clamp(getattr(orig,a)+dwx))
            for a in ("a1y","a2y","cp1y","cp2y"): setattr(elem,a,_clamp(getattr(orig,a)+dwy))

    def _translate_snap_adjust(self, elem, idx):
        """After translate, check if any vertex of elem snaps; return (adj_x, adj_y) world delta."""
        if not getattr(self.app,'_magnet_on',None) or not self.app._magnet_on.get():
            return 0, 0
        t=elem.type; verts=[]
        if t=="line":   verts=[(elem.start_x,elem.start_y),(elem.end_x,elem.end_y)]
        elif t=="rectangle": verts=[(elem.x,elem.y),(elem.x+elem.width,elem.y),
                                       (elem.x+elem.width,elem.y+elem.height),(elem.x,elem.y+elem.height)]
        elif t in ("circle","ellipse"): verts=[(elem.cx,elem.cy)]
        elif t=="bezier": verts=[(elem.a1x,elem.a1y),(elem.a2x,elem.a2y)]
        thresh=getattr(self.app,'_magnet_dist',8); s=self._size
        for wx,wy in verts:
            sx,sy=self._maybe_snap(wx,wy,exclude_idx=idx)
            if (sx,sy)!=(wx,wy): return sx-wx, sy-wy
        return 0,0

    # ── Drawing tools ────────────────────────────────────────────────────────
    def _start_draw(self,cx,cy): self._drawing=True; self._drag_start=(cx,cy)

    def _preview_draw(self,cx,cy):
        if not self._drawing or not self._drag_start: return
        self.cv.delete("preview"); ax,ay=self._drag_start; col=self.color_2d; t=self.tool
        self._draw_nearest_snap(cx,cy)
        if t=="line": self.cv.create_line(ax,ay,cx,cy,fill=col,width=1.5,tags="preview")
        elif t=="rectangle": self.cv.create_rectangle(min(ax,cx),min(ay,cy),max(ax,cx),max(ay,cy),
                                                       outline=col,fill="",width=1.5,tags="preview")
        elif t=="circle":
            r=math.hypot(cx-ax,cy-ay)
            self.cv.create_oval(ax-r,ay-r,ax+r,ay+r,outline=col,fill="",width=1.5,tags="preview")
        elif t=="ellipse": self.cv.create_oval(min(ax,cx),min(ay,cy),max(ax,cx),max(ay,cy),
                                               outline=col,fill="",width=1.5,tags="preview")

    def _end_draw(self,cx,cy):
        if not self._drawing or not self._drag_start: self._drawing=False; return
        ax,ay=self._drag_start; wx0,wy0=self._c2w(ax,ay); wx1,wy1=self._c2w(cx,cy)
        wx1,wy1=self._maybe_snap(wx1,wy1); wx0,wy0=self._maybe_snap(wx0,wy0)
        self._drawing=False; self.cv.delete("preview"); elem=None; t=self.tool
        if t=="line": elem=Line2D(wx0,wy0,wx1,wy1)
        elif t=="rectangle":
            x=min(wx0,wx1); y=min(wy0,wy1); w=abs(wx1-wx0); h=abs(wy1-wy0)
            if w>0 and h>0: elem=Rect2D(x,y,w,h)
        elif t=="circle":
            s=max(1,self._size)
            r=max(1,round(math.hypot(cx-ax,cy-ay)*256./s))
            elem=Circle2D(wx0,wy0,r)
        elif t=="ellipse":
            rx=max(1,abs(wx1-wx0)//2); ry=max(1,abs(wy1-wy0)//2)
            elem=Ellipse2D((wx0+wx1)//2,(wy0+wy1)//2,rx,ry)
        if elem and self.obj:
            self.app.push_undo(); self.obj.elements.append(elem)
            self.selection={len(self.obj.elements)-1}; self.redraw()

    # ── Bezier tool ──────────────────────────────────────────────────────────
    def _bezier_click(self,cx,cy):
        wx,wy=self._c2w(cx,cy); wx,wy=self._maybe_snap(wx,wy); self._pts.append((wx,wy))
        if len(self._pts)==4:
            (a1x,a1y),(cp1x,cp1y),(cp2x,cp2y),(a2x,a2y)=self._pts
            self._pts=[]; self.cv.delete("preview")
            if self.obj:
                self.app.push_undo()
                self.obj.elements.append(Bezier2D(a1x,a1y,a2x,a2y,cp1x,cp1y,cp2x,cp2y))
                self.selection={len(self.obj.elements)-1}; self.redraw()
            return
        self.redraw(); self._bezier_preview(cx,cy)

    def _bezier_preview(self,cx,cy):
        self.cv.delete("preview"); pts=list(self._pts); wx,wy=self._c2w(cx,cy); pm=pts+[(wx,wy)]
        for wx2,wy2 in pts:
            px,py=self._w2c(wx2,wy2)
            self.cv.create_oval(px-3,py-3,px+3,py+3,fill=C.COLOR_BEZ_HANDLE,outline="",tags="preview")
        for i in range(len(pm)-1):
            ax,ay=self._w2c(*pm[i]); bx,by=self._w2c(*pm[i+1])
            self.cv.create_line(ax,ay,bx,by,fill=C.COLOR_BEZ_LINE,dash=(3,3),tags="preview")
        # Snap indicator on hover
        swx,swy=self._maybe_snap(wx,wy)
        if (swx,swy)!=(wx,wy): self._draw_snap_indicator(swx,swy)
        if len(pm)==4:
            (a1x,a1y),(cp1x,cp1y),(cp2x,cp2y),(a2x,a2y)=pm
            self._draw_dots(_bezier_dots(a1x,a1y,a2x,a2y,cp1x,cp1y,cp2x,cp2y,self._refine()),
                            self.color_2d,"preview")
        labels=["Click: anchor 1","Click: control 1","Click: control 2","Click: anchor 2"]
        n=len(self._pts)
        if n<4:
            s=self._size
            self.cv.create_text(8,s-8,text=labels[n],anchor="sw",
                                fill=C.FG_DIM,font=("Consolas",8),tags="preview")

    # ── Element editing ──────────────────────────────────────────────────────
    def _edit_element(self,idx):
        if self.obj is None: return
        elem=self.obj.elements[idx]
        if elem.type=="raster":
            bk=copy.deepcopy(elem)
            if dialogs.edit_raster(self.winfo_toplevel(),elem): self.app.push_undo()
            else: self.obj.elements[idx]=bk
        else:
            bk=copy.deepcopy(elem); dialogs.edit_element(self.winfo_toplevel(),elem)
            if elem.to_dict()!=bk.to_dict(): self.app.push_undo()
        self.redraw()

    # ─── Snap / Magnetism ────────────────────────────────────────────────────
    def _snap_points_2d(self, exclude_idx=None):
        """Collect all snappable world points from elements."""
        pts = []
        if not self.obj: return pts
        for i,elem in enumerate(self.obj.elements):
            if i == exclude_idx: continue
            t = elem.type
            if t == "line":
                pts += [(elem.start_x, elem.start_y),(elem.end_x, elem.end_y)]
            elif t == "rectangle":
                pts += [(elem.x,elem.y),(elem.x+elem.width,elem.y),
                        (elem.x+elem.width,elem.y+elem.height),(elem.x,elem.y+elem.height)]
            elif t in ("circle","ellipse"):
                pts += [(elem.cx, elem.cy)]
            elif t == "bezier":
                pts += [(elem.a1x,elem.a1y),(elem.a2x,elem.a2y),
                        (elem.cp1x,elem.cp1y),(elem.cp2x,elem.cp2y)]
        return pts


    def _elem_key_vertices(self, elem):
        """Return key world points of elem for snap checking."""
        t=elem.type
        if t=="line":    return [(elem.start_x,elem.start_y),(elem.end_x,elem.end_y)]
        if t=="rectangle": return [(elem.x,elem.y),(elem.x+elem.width,elem.y),
                                   (elem.x+elem.width,elem.y+elem.height),(elem.x,elem.y+elem.height)]
        if t in ("circle","ellipse"): return [(elem.cx,elem.cy)]
        if t=="bezier":  return [(elem.a1x,elem.a1y),(elem.a2x,elem.a2y)]
        return []
    def _maybe_snap(self, wx, wy, exclude_idx=None):
        """Return (wx,wy) snapped to nearest snap point if within threshold pixels."""
        if not getattr(self.app,'_magnet_on',None) or not self.app._magnet_on.get():
            return wx, wy
        thresh = getattr(self.app,'_magnet_dist',8)
        s = self._size
        cx, cy = self._w2c(wx, wy)
        best_d2 = thresh**2; best = None
        for px2, py2 in self._snap_points_2d(exclude_idx):
            spx, spy = self._w2c(px2, py2)
            d2 = (spx-cx)**2+(spy-cy)**2
            if d2 < best_d2: best_d2=d2; best=(px2,py2)
        return best if best else (wx, wy)

    def _draw_snap_indicator(self, wx, wy, tag="preview"):
        """Draw a small crosshair at a snap target point."""
        px, py = self._w2c(wx, wy)
        r = 7; col = C.ACCENT2
        self.cv.create_oval(px-r,py-r,px+r,py+r, outline=col, fill="", width=1.5, tags=tag)
        self.cv.create_line(px-r,py, px+r,py, fill=col, width=1, tags=tag)
        self.cv.create_line(px, py-r, px, py+r, fill=col, width=1, tags=tag)

    def _draw_nearest_snap(self, cx, cy, exclude_idx=None, tag="preview"):
        """If magnetism on, draw indicator at the nearest snap point to canvas pos (cx,cy)."""
        if not getattr(self.app,'_magnet_on',None) or not self.app._magnet_on.get(): return
        thresh = getattr(self.app,'_magnet_dist',8)
        wx, wy = self._c2w(cx, cy)
        sx, sy = self._maybe_snap(wx, wy, exclude_idx)
        if (sx,sy) != (wx,wy):
            self._draw_snap_indicator(sx, sy, tag)