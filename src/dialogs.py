# XYdraw Editor — dialogs.py
import tkinter as tk
from tkinter import filedialog, messagebox, scrolledtext
import os, math
import constants as C
import export as exp


# ─── Style helpers ───────────────────────────────────────────────────────────
def _style(win, title, w=400, h=300):
    win.title(title); win.configure(bg=C.BG_PANEL)
    win.resizable(False,False); win.grab_set(); win.transient()
    win.update_idletasks()
    sw,sh=win.winfo_screenwidth(),win.winfo_screenheight()
    win.geometry(f"{w}x{h}+{(sw-w)//2}+{(sh-h)//2}")

def _lbl(p,text,**kw):
    kw.setdefault("bg",C.BG_PANEL); kw.setdefault("fg",C.FG_NORMAL)
    kw.setdefault("font",("Consolas",9))
    return tk.Label(p,text=text,**kw)

def _btn(p,text,cmd,**kw):
    kw.setdefault("bg",C.BG_WIDGET); kw.setdefault("fg",C.FG_BRIGHT)
    kw.setdefault("activebackground",C.BG_HOVER); kw.setdefault("activeforeground",C.FG_BRIGHT)
    kw.setdefault("relief","flat"); kw.setdefault("font",("Consolas",9))
    kw.setdefault("padx",8); kw.setdefault("pady",4); kw.setdefault("cursor","hand2")
    return tk.Button(p,text=text,command=cmd,**kw)

def _entry(p,var=None,width=10):
    return tk.Entry(p,textvariable=var,width=width,bg=C.BG_INPUT,fg=C.FG_BRIGHT,
                    insertbackground=C.FG_BRIGHT,relief="flat",font=("Consolas",10),
                    highlightthickness=1,highlightcolor=C.ACCENT,highlightbackground=C.BORDER)

def _intvar_row(frame,row,label,var,minv=None,maxv=None):
    _lbl(frame,label).grid(row=row,column=0,sticky="e",padx=(8,4),pady=3)
    e=_entry(frame,var,8); e.grid(row=row,column=1,sticky="w",padx=4,pady=3)
    if minv is not None:
        _lbl(frame,f"({minv}–{maxv})",fg=C.FG_DIM,font=("Consolas",8)
             ).grid(row=row,column=2,sticky="w",padx=2)
    return e


# ─── Simple dialogs ──────────────────────────────────────────────────────────
def ask_refine(parent,current):
    result=[None]; d=tk.Toplevel(parent); _style(d,"Set Refine",300,140)
    var=tk.StringVar(value=str(current))
    _lbl(d,"Refine value (controls curve/line quality):").pack(pady=(16,4))
    e=_entry(d,var,10); e.pack()
    def ok():
        try: v=max(1,int(var.get())); result[0]=v; d.destroy()
        except ValueError: messagebox.showerror("Error","Enter a positive integer.",parent=d)
    bf=tk.Frame(d,bg=C.BG_PANEL); bf.pack(pady=12)
    _btn(bf,"OK",ok).pack(side="left",padx=4); _btn(bf,"Cancel",d.destroy).pack(side="left",padx=4)
    e.bind("<Return>",lambda e: ok()); e.focus_set(); d.wait_window(); return result[0]

def ask_rename(parent,current_name):
    result=[None]; d=tk.Toplevel(parent); _style(d,"Rename Object",320,130)
    var=tk.StringVar(value=current_name)
    _lbl(d,"New name:").pack(pady=(16,4)); e=_entry(d,var,28); e.pack()
    def ok():
        v=var.get().strip()
        if not v: messagebox.showerror("Error","Name cannot be empty.",parent=d); return
        result[0]=v; d.destroy()
    bf=tk.Frame(d,bg=C.BG_PANEL); bf.pack(pady=12)
    _btn(bf,"OK",ok).pack(side="left",padx=4); _btn(bf,"Cancel",d.destroy).pack(side="left",padx=4)
    e.select_range(0,"end"); e.bind("<Return>",lambda ev: ok()); e.focus_set()
    d.wait_window(); return result[0]


# ─── Generic property dialog ─────────────────────────────────────────────────
def _prop_dialog(parent,title,fields):
    result=[None]; d=tk.Toplevel(parent); _style(d,title,340,60+len(fields)*34+60)
    frm=tk.Frame(d,bg=C.BG_PANEL); frm.pack(fill="both",expand=True,padx=8,pady=8)
    frm.columnconfigure(1,weight=1)
    vars_=[]
    for i,(lbl,val,mn,mx) in enumerate(fields):
        v=tk.StringVar(value=str(val)); vars_.append(v); _intvar_row(frm,i,lbl,v,mn,mx)
    def ok():
        vals=[]
        for (lbl,_,mn,mx),v in zip(fields,vars_):
            try:
                n=int(v.get())
                if mn is not None: n=max(mn,n)
                if mx is not None: n=min(mx,n)
                vals.append(n)
            except ValueError:
                messagebox.showerror("Error",f"'{lbl}' must be an integer.",parent=d); return
        result[0]=vals; d.destroy()
    bf=tk.Frame(d,bg=C.BG_PANEL); bf.pack(pady=8)
    _btn(bf,"OK",ok).pack(side="left",padx=4); _btn(bf,"Cancel",d.destroy).pack(side="left",padx=4)
    d.bind("<Return>",lambda e: ok()); d.wait_window(); return result[0]


# ─── 2D element dialogs ──────────────────────────────────────────────────────
def edit_line2d(p,e):
    r=_prop_dialog(p,"Edit Line",[("start_x",e.start_x,0,255),("start_y",e.start_y,0,255),
                                   ("end_x",e.end_x,0,255),("end_y",e.end_y,0,255)])
    if r: e.start_x,e.start_y,e.end_x,e.end_y=r

def edit_rect2d(p,e):
    r=_prop_dialog(p,"Edit Rectangle",[("x",e.x,0,255),("y",e.y,0,255),
                                        ("x_length",e.width,0,255),("y_length",e.height,0,255)])
    if r: e.x,e.y,e.width,e.height=r

def edit_circle2d(p,e):
    r=_prop_dialog(p,"Edit Circle",[("origin_x",e.cx,0,255),("origin_y",e.cy,0,255),("radius",e.r,1,255)])
    if r: e.cx,e.cy,e.r=r

def edit_ellipse2d(p,e):
    r=_prop_dialog(p,"Edit Ellipse",[("origin_x",e.cx,0,255),("origin_y",e.cy,0,255),
                                      ("radius_x",e.rx,1,255),("radius_y",e.ry,1,255)])
    if r: e.cx,e.cy,e.rx,e.ry=r

def edit_bezier2d(p,e):
    r=_prop_dialog(p,"Edit Bézier",[("anchor1_x",e.a1x,0,255),("anchor1_y",e.a1y,0,255),
                                     ("anchor2_x",e.a2x,0,255),("anchor2_y",e.a2y,0,255),
                                     ("cp1_x",e.cp1x,0,255),("cp1_y",e.cp1y,0,255),
                                     ("cp2_x",e.cp2x,0,255),("cp2_y",e.cp2y,0,255)])
    if r: e.a1x,e.a1y,e.a2x,e.a2y,e.cp1x,e.cp1y,e.cp2x,e.cp2y=r

_I16=C.INT16_MAX; _i16=C.INT16_MIN
def edit_line3d(p,e):
    r=_prop_dialog(p,"Edit 3D Line",[("start_x",e.sx,_i16,_I16),("start_y",e.sy,_i16,_I16),
                                      ("start_z",e.sz,_i16,_I16),("end_x",e.ex,_i16,_I16),
                                      ("end_y",e.ey,_i16,_I16),("end_z",e.ez,_i16,_I16)])
    if r: e.sx,e.sy,e.sz,e.ex,e.ey,e.ez=r

def edit_polygon3d(p,e):
    r=_prop_dialog(p,"Edit 3D Polygon",[
        ("p1_x",e.p1x,_i16,_I16),("p1_y",e.p1y,_i16,_I16),("p1_z",e.p1z,_i16,_I16),
        ("p2_x",e.p2x,_i16,_I16),("p2_y",e.p2y,_i16,_I16),("p2_z",e.p2z,_i16,_I16),
        ("p3_x",e.p3x,_i16,_I16),("p3_y",e.p3y,_i16,_I16),("p3_z",e.p3z,_i16,_I16)])
    if r: e.p1x,e.p1y,e.p1z,e.p2x,e.p2y,e.p2z,e.p3x,e.p3y,e.p3z=r

def edit_element(parent,elem):
    t=elem.type
    if   t=="line":      edit_line2d(parent,elem)
    elif t=="rectangle": edit_rect2d(parent,elem)
    elif t=="circle":    edit_circle2d(parent,elem)
    elif t=="ellipse":   edit_ellipse2d(parent,elem)
    elif t=="bezier":    edit_bezier2d(parent,elem)
    elif t=="line3d":    edit_line3d(parent,elem)
    elif t=="polygon3d": edit_polygon3d(parent,elem)


# ─── Raster editor ───────────────────────────────────────────────────────────
class RasterDialog:
    CELL_PX = 28
    def __init__(self, parent, elem):
        self.elem=elem; self.accepted=False
        self.d=tk.Toplevel(parent); self.d.title("Edit Raster")
        self.d.configure(bg=C.BG_PANEL); self.d.grab_set(); self.d.transient()
        top=tk.Frame(self.d,bg=C.BG_PANEL); top.pack(fill="x",padx=8,pady=8)
        self.xsz=tk.StringVar(value=str(elem.x_size)); self.ysz=tk.StringVar(value=str(elem.y_size))
        _lbl(top,"cols:").pack(side="left")
        _entry(top,self.xsz,4).pack(side="left",padx=4)
        _lbl(top,"rows:").pack(side="left",padx=(8,0))
        _entry(top,self.ysz,4).pack(side="left",padx=4)
        _btn(top,"Apply",self._apply_size).pack(side="left",padx=6)
        self.cf=tk.Frame(self.d,bg=C.BG_PANEL); self.cf.pack(padx=8,pady=4)
        self._build_canvas()
        bf=tk.Frame(self.d,bg=C.BG_PANEL); bf.pack(pady=8)
        _btn(bf,"Clear",self._clear).pack(side="left",padx=4)
        _btn(bf,"Fill",self._fill).pack(side="left",padx=4)
        _btn(bf,"OK",self._ok).pack(side="left",padx=12)
        _btn(bf,"Cancel",self.d.destroy).pack(side="left",padx=4)
        self._centre(); self.d.wait_window()

    def _centre(self):
        self.d.update_idletasks()
        sw,sh=self.d.winfo_screenwidth(),self.d.winfo_screenheight()
        w,h=self.d.winfo_reqwidth(),self.d.winfo_reqheight()
        self.d.geometry(f"+{(sw-w)//2}+{(sh-h)//2}")

    def _build_canvas(self):
        for w in self.cf.winfo_children(): w.destroy()
        px=self.CELL_PX; xsz=self.elem.x_size; ysz=self.elem.y_size
        self.cv=tk.Canvas(self.cf,width=xsz*px+1,height=ysz*px+1,
                          bg=C.CANVAS_BG,highlightthickness=1,
                          highlightbackground=C.BORDER,cursor="arrow")
        self.cv.pack()
        _lbl(self.cf,"← X  Y↑",fg=C.FG_DIM,font=("Consolas",7)).pack(anchor="w")
        self.cv.bind("<Button-1>",self._toggle)
        self.cv.bind("<B1-Motion>",self._drag)
        self._drag_state={}; self._redraw()

    def _cell(self,event):
        px=self.CELL_PX; col=int(event.x//px); row=int(event.y//px)
        xsz=self.elem.x_size; ysz=self.elem.y_size
        if 0<=col<xsz and 0<=row<ysz:
            arr_row=ysz-1-row; return arr_row*xsz+col, row, col
        return None,None,None

    def _toggle(self,event):
        idx,r,c=self._cell(event)
        if idx is None: return
        self.elem.cells[idx]=not self.elem.cells[idx]
        self._drag_state={(r,c):self.elem.cells[idx]}; self._redraw()

    def _drag(self,event):
        idx,r,c=self._cell(event)
        if idx is None or (r,c) in self._drag_state: return
        v=next(iter(self._drag_state.values()),True)
        self.elem.cells[idx]=v; self._drag_state[(r,c)]=v; self._redraw()

    def _redraw(self):
        self.cv.delete("all"); px=self.CELL_PX
        xsz=self.elem.x_size; ysz=self.elem.y_size
        for i,filled in enumerate(self.elem.cells):
            row=i//xsz; col=i%xsz; rt=ysz-1-row
            x0=col*px+1; y0=rt*px+1; x1=x0+px-1; y1=y0+px-1
            fill=C.COLOR_2D_DEFAULT if filled else "#0a0a0a"
            self.cv.create_rectangle(x0,y0,x1,y1,fill=fill,outline=C.BORDER)

    def _apply_size(self):
        try: nx=max(1,min(64,int(self.xsz.get()))); ny=max(1,min(64,int(self.ysz.get())))
        except ValueError: return
        self.elem.resize(nx,ny); self._build_canvas()

    def _clear(self): self.elem.cells=[False]*(self.elem.x_size*self.elem.y_size); self._redraw()
    def _fill(self):  self.elem.cells=[True]*(self.elem.x_size*self.elem.y_size); self._redraw()
    def _ok(self): self.accepted=True; self.d.destroy()

def edit_raster(parent,elem): dlg=RasterDialog(parent,elem); return dlg.accepted


# ─── 3D add dialogs ──────────────────────────────────────────────────────────
def ask_add_line3d(parent):
    from project import Line3D
    r=_prop_dialog(parent,"Add 3D Line",[
        ("start_x",0,_i16,_I16),("start_y",0,_i16,_I16),("start_z",0,_i16,_I16),
        ("end_x",100,_i16,_I16),("end_y",0,_i16,_I16),("end_z",0,_i16,_I16)])
    return Line3D(*r) if r else None

def ask_add_polygon3d(parent):
    from project import Polygon3D
    r=_prop_dialog(parent,"Add 3D Polygon",[
        ("p1_x",0,_i16,_I16),("p1_y",0,_i16,_I16),("p1_z",0,_i16,_I16),
        ("p2_x",100,_i16,_I16),("p2_y",0,_i16,_I16),("p2_z",0,_i16,_I16),
        ("p3_x",50,_i16,_I16),("p3_y",100,_i16,_I16),("p3_z",0,_i16,_I16)])
    return Polygon3D(*r) if r else None


# ─── Magnetism distance dialog ────────────────────────────────────────────────
def ask_magnet_dist(parent, current):
    result=[None]; d=tk.Toplevel(parent); _style(d,"Magnetism Distance",300,150)
    var=tk.StringVar(value=str(current))
    _lbl(d,"Snap threshold (pixels):").pack(pady=(16,4))
    e=_entry(d,var,8); e.pack()
    _lbl(d,"(Elements snap when within this many pixels)",fg=C.FG_DIM,
         font=("Consolas",7)).pack()
    def ok():
        try: v=max(1,min(50,int(var.get()))); result[0]=v; d.destroy()
        except ValueError: pass
    bf=tk.Frame(d,bg=C.BG_PANEL); bf.pack(pady=10)
    _btn(bf,"OK",ok).pack(side="left",padx=4); _btn(bf,"Cancel",d.destroy).pack(side="left",padx=4)
    e.bind("<Return>",lambda e:ok()); e.focus_set(); d.wait_window(); return result[0]


# ─── 3D import dialog ────────────────────────────────────────────────────────
def show_import_3d(parent, obj, push_undo_fn):
    """
    Open a file, import OBJ/STL triangles into obj.elements, show warnings.
    Returns True if anything was imported.
    """
    from tkinter import filedialog, scrolledtext
    import importer3d

    # Use semicolons to separate extensions within each filter entry.
    # The space-separated form ("*.stl *.STL") works on Linux/macOS but is
    # ignored by the Windows Common File Dialog, which requires semicolons —
    # causing STL files to be invisible in the dialog on Windows.
    path = filedialog.askopenfilename(
        parent=parent, title="Import 3D file",
        filetypes=[
            ("3D files",      "*.obj;*.OBJ;*.stl;*.STL"),
            ("Wavefront OBJ", "*.obj;*.OBJ"),
            ("STL",           "*.stl;*.STL"),
            ("All files",     "*.*"),
        ]
    )
    if not path: return False

    # Parse — import_file returns (polys, warnings, auto_scale)
    try:
        import importer3d
        polys, warnings, auto_scale = importer3d.import_file(path)
    except Exception as e:
        messagebox.showerror("Import failed", str(e), parent=parent)
        return False

    # Always show results window so warnings / triangle count are visible
    d = tk.Toplevel(parent); d.title("Import 3D — Results")
    d.configure(bg=C.BG_PANEL); d.grab_set(); d.transient()

    fname = os.path.basename(path)
    _lbl(d, f"File: {fname}", font=("Consolas",9,"bold")).pack(anchor="w", padx=12, pady=(12,0))
    _lbl(d, f"Triangles imported: {len(polys)}").pack(anchor="w", padx=12, pady=(2,0))

    if warnings:
        _lbl(d, "Warnings:", font=("Consolas",9,"bold"), fg=C.ACCENT).pack(
            anchor="w", padx=12, pady=(8,0))
        t = scrolledtext.ScrolledText(d, width=70, height=min(10, len(warnings)+2),
                                      bg=C.BG_INPUT, fg="#ffcc66",
                                      font=("Consolas",8), relief="flat", wrap="word")
        t.pack(fill="x", padx=12, pady=4)
        for w in warnings: t.insert("end", "• " + w + "\n")
        t.config(state="disabled")

    # Scale control
    sf = tk.Frame(d, bg=C.BG_PANEL); sf.pack(fill="x", padx=12, pady=6)
    _lbl(sf, "Scale (%):").pack(side="left")
    scale_var = tk.StringVar(value="100")
    _entry(sf, scale_var, 6).pack(side="left", padx=6)
    hint = (f"(100 = auto-scaled ×{auto_scale:.4g} to fit world; "
            f"200 = double, 50 = halve)")
    _lbl(sf, hint, fg=C.FG_DIM, font=("Consolas",7)).pack(side="left")

    result = [False]

    def do_import():
        try:
            pct = float(scale_var.get())
            if pct <= 0: raise ValueError
        except ValueError:
            messagebox.showerror("Bad input", "Scale must be a positive number.", parent=d)
            return
        factor = pct / 100.0
        push_undo_fn()
        for poly in polys:
            from importer3d import _clamp_i16
            import importer3d as _im
            if factor != 1.0:
                obj.elements.append(type(poly)(
                    _clamp_i16(poly.p1x*factor), _clamp_i16(poly.p1y*factor), _clamp_i16(poly.p1z*factor),
                    _clamp_i16(poly.p2x*factor), _clamp_i16(poly.p2y*factor), _clamp_i16(poly.p2z*factor),
                    _clamp_i16(poly.p3x*factor), _clamp_i16(poly.p3y*factor), _clamp_i16(poly.p3z*factor),
                ))
            else:
                obj.elements.append(poly)
        result[0] = True
        d.destroy()

    def do_cancel():
        d.destroy()

    bf = tk.Frame(d, bg=C.BG_PANEL); bf.pack(fill="x", padx=12, pady=(4,12))
    _btn(bf, "Import into object", do_import, bg=C.ACCENT, fg=C.FG_BRIGHT).pack(side="left", padx=(0,8))
    _btn(bf, "Cancel", do_cancel).pack(side="left")

    d.update_idletasks()
    sw, sh = d.winfo_screenwidth(), d.winfo_screenheight()
    w2, h2 = max(520, d.winfo_reqwidth()), max(200, d.winfo_reqheight())
    d.geometry(f"{w2}x{h2}+{(sw-w2)//2}+{(sh-h2)//2}")
    d.resizable(True, False)
    d.wait_window()
    return result[0]


# ─── Export dialog ───────────────────────────────────────────────────────────
def show_export(parent, obj, occlusion_on=False, initial_static=True):
    d=tk.Toplevel(parent); d.title(f"Export \u2013 {obj.name}")
    d.configure(bg=C.BG_PANEL); d.grab_set(); d.transient()

    # ── Options row ──────────────────────────────────────────────────────────
    opt=tk.Frame(d,bg=C.BG_PANEL); opt.pack(fill="x",padx=10,pady=(10,0))

    # Coordinate mode
    col1=tk.Frame(opt,bg=C.BG_PANEL); col1.pack(side="left",padx=10)
    _lbl(col1,"Coordinate mode:",font=("Consolas",9,"bold")).pack(anchor="w")
    static_var=tk.BooleanVar(value=initial_static)
    tk.Radiobutton(col1,text="Static coordinates",variable=static_var,value=True,
                   bg=C.BG_PANEL,fg=C.FG_NORMAL,selectcolor=C.BG_WIDGET,
                   activebackground=C.BG_PANEL).pack(anchor="w")
    tk.Radiobutton(col1,text="Offset coordinates",variable=static_var,value=False,
                   bg=C.BG_PANEL,fg=C.FG_NORMAL,selectcolor=C.BG_WIDGET,
                   activebackground=C.BG_PANEL).pack(anchor="w")

    # Brace style
    col2=tk.Frame(opt,bg=C.BG_PANEL); col2.pack(side="left",padx=20)
    _lbl(col2,"Brace style:",font=("Consolas",9,"bold")).pack(anchor="w")
    brace_var=tk.StringVar(value="allman")
    tk.Radiobutton(col2,text="Allman (brace on new line)",variable=brace_var,value="allman",
                   bg=C.BG_PANEL,fg=C.FG_NORMAL,selectcolor=C.BG_WIDGET,
                   activebackground=C.BG_PANEL).pack(anchor="w")
    tk.Radiobutton(col2,text="K&R (brace inline)",variable=brace_var,value="kr",
                   bg=C.BG_PANEL,fg=C.FG_NORMAL,selectcolor=C.BG_WIDGET,
                   activebackground=C.BG_PANEL).pack(anchor="w")

    # Object variable name
    col3=tk.Frame(opt,bg=C.BG_PANEL); col3.pack(side="left",padx=20)
    _lbl(col3,"Object variable name:",font=("Consolas",9,"bold")).pack(anchor="w")
    obj_var_var=tk.StringVar(value="XYdraw")
    _entry(col3,obj_var_var,12).pack(anchor="w",pady=(4,0))
    _lbl(col3,"(used as prefix in calls)",fg=C.FG_DIM,font=("Consolas",7)).pack(anchor="w")

    # ── Preview ──────────────────────────────────────────────────────────────
    _lbl(d,"Generated code:").pack(anchor="w",padx=10,pady=(8,0))
    txt=scrolledtext.ScrolledText(d,width=82,height=22,bg=C.BG_INPUT,fg=C.FG_BRIGHT,
                                  font=("Consolas",9),relief="flat",
                                  insertbackground=C.FG_BRIGHT)
    txt.pack(fill="both",expand=True,padx=10,pady=4)

    def refresh(*_):
        code=exp.generate_code(obj,
                                static=static_var.get(),
                                occlusion=occlusion_on,
                                obj_var=obj_var_var.get() or "XYdraw",
                                brace_style=brace_var.get())
        txt.config(state="normal"); txt.delete("1.0","end"); txt.insert("1.0",code)
        txt.config(state="disabled")

    static_var.trace_add("write",refresh); brace_var.trace_add("write",refresh)
    obj_var_var.trace_add("write",refresh); refresh()

    # ── Buttons + status ─────────────────────────────────────────────────────
    status_var=tk.StringVar(value="")
    def set_status(msg): status_var.set(msg); d.after(4000,lambda:status_var.set(""))

    def copy_clip():
        code=txt.get("1.0","end").strip()
        d.clipboard_clear(); d.clipboard_append(code); set_status("Copied to clipboard")

    def save_new():
        code=txt.get("1.0","end").strip()
        path=filedialog.asksaveasfilename(parent=d,defaultextension=".cpp",
            filetypes=[("C++ source","*.cpp *.h *.ino"),("All","*.*")])
        if path:
            with open(path,"w") as f: f.write(code+"\n")
            set_status(f"Saved to {os.path.basename(path)}")

    def append_file():
        code=txt.get("1.0","end").strip()
        path=filedialog.askopenfilename(parent=d,title="Append to .cpp",
            filetypes=[("C++ source","*.cpp *.h *.ino"),("All","*.*")])
        if path:
            with open(path,"a") as f: f.write("\n"+code+"\n")
            set_status(f"Appended to {os.path.basename(path)}")

    # Bottom bar: [Copy][Save][Append]  status...  [Close]
    bf=tk.Frame(d,bg=C.BG_PANEL); bf.pack(fill="x",padx=10,pady=6)
    _btn(bf,"Copy to clipboard",copy_clip).pack(side="left",padx=(0,4))
    _btn(bf,"Save to new .cpp",save_new).pack(side="left",padx=4)
    _btn(bf,"Append to .cpp",append_file).pack(side="left",padx=4)
    _btn(bf,"Close",d.destroy).pack(side="right",padx=(4,0))
    tk.Label(bf,textvariable=status_var,bg=C.BG_PANEL,fg=C.ACCENT2,
             font=("Consolas",8),anchor="w").pack(side="left",fill="x",expand=True,padx=12)

    d.update_idletasks()
    sw,sh=d.winfo_screenwidth(),d.winfo_screenheight()
    ww,wh=min(860,sw-40),min(760,sh-60)
    d.geometry(f"{ww}x{wh}+{(sw-ww)//2}+{(sh-wh)//2}")
    d.resizable(True,True)
    try: d.state("zoomed")
    except: pass