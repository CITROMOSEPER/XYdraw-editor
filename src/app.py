# XYdraw Editor — app.py
import tkinter as tk
from tkinter import filedialog, messagebox
import json, os

from constants import (
    BG_DARK, BG_PANEL, BG_WIDGET, BG_SEL, BG_HOVER,
    FG_NORMAL, FG_BRIGHT, FG_DIM, FG_TITLE,
    BORDER, COLOR_2D_DEFAULT, COLOR_3D_DEFAULT,
    SIDEBAR_W_DEFAULT, SIDEBAR_W_MIN, MAX_UNDO
)
from project import Project, XYObject, element_from_dict
from editor_2d import Editor2D
from editor_3d import Editor3D
from dialogs import ask_refine, ask_rename, show_export


class App(tk.Frame):
    def __init__(self, master, **kw):
        super().__init__(master, bg=BG_DARK, **kw)
        self.master = master

        self.project: Project = Project()
        self._filepath   = None
        self._modified   = False
        self._color_2d   = COLOR_2D_DEFAULT
        self._color_3d   = COLOR_3D_DEFAULT

        # Element-level clipboard (menu Edit > Cut/Copy/Paste on draw elements)
        self._elem_clipboard       = []
        self._elem_clipboard_otype = None

        # Object-level clipboard (sidebar right-click)
        self._obj_clipboard = None

        # Occlusion toggle — stored as plain bool tracked manually so we can
        # show "ON"/"OFF" in the menu label (not a tick mark).
        self._occlusion_on   = tk.BooleanVar(value=self.project.occlusion)
        self._grid_2d_on     = tk.BooleanVar(value=True)
        self._grid_3d_on     = tk.BooleanVar(value=True)
        self._magnet_on      = tk.BooleanVar(value=True)
        self._magnet_dist    = self.project.magnet_dist
        self._occl_menu_item = None   # index in m_view; updated on toggle

        # Persistent sidebar selection — index of the currently open object
        self._cur_obj_idx = None

        self._ctrl_t_armed = False

        self._build_ui()
        self._bind_keys()
        self._refresh_sidebar()
        self._update_title()

    # ─────────────────────────────────────────────────────────────────────────
    # UI construction
    # ─────────────────────────────────────────────────────────────────────────

    def _build_ui(self):
        self.pack(fill="both", expand=True)

        menubar = tk.Menu(self.master, bg=BG_PANEL, fg=FG_NORMAL,
                          activebackground=BG_SEL, activeforeground=FG_BRIGHT,
                          relief="flat", bd=0)
        self.master.config(menu=menubar)

        # File ─────────────────────────────────────────────────────────────
        mf = tk.Menu(menubar, tearoff=0, bg=BG_PANEL, fg=FG_NORMAL,
                     activebackground=BG_SEL, activeforeground=FG_BRIGHT)
        menubar.add_cascade(label="File", menu=mf)
        self._mf = mf   # keep ref for dynamic Import item
        mf.add_command(label="New",        accelerator="Ctrl+N", command=self._file_new)
        mf.add_command(label="Open…",      accelerator="Ctrl+O", command=self._file_open)
        mf.add_command(label="Save",       accelerator="Ctrl+S", command=self._file_save)
        mf.add_command(label="Save As…",   accelerator="Ctrl+Shift+S", command=self._file_save_as)
        mf.add_separator()
        self._import_menu_idx = 5   # position where Import sits when present
        self._import_in_menu  = False  # track visibility

        # Project ──────────────────────────────────────────────────────────
        mp = tk.Menu(menubar, tearoff=0, bg=BG_PANEL, fg=FG_NORMAL,
                     activebackground=BG_SEL, activeforeground=FG_BRIGHT)
        menubar.add_cascade(label="Project", menu=mp)
        mp.add_command(label="New 2D Object", command=self._new_2d_object)
        mp.add_command(label="New 3D Object", command=self._new_3d_object)

        # Edit ─────────────────────────────────────────────────────────────
        me = tk.Menu(menubar, tearoff=0, bg=BG_PANEL, fg=FG_NORMAL,
                     activebackground=BG_SEL, activeforeground=FG_BRIGHT)
        menubar.add_cascade(label="Edit", menu=me)
        me.add_command(label="Undo",             accelerator="Ctrl+Z", command=self.undo)
        me.add_command(label="Redo",             accelerator="Ctrl+Y", command=self.redo)
        me.add_separator()
        me.add_command(label="Cut elements",     accelerator="Ctrl+X", command=self._edit_cut)
        me.add_command(label="Copy elements",    accelerator="Ctrl+C", command=self._edit_copy)
        me.add_command(label="Paste elements",   accelerator="Ctrl+V", command=self._edit_paste)
        me.add_separator()
        me.add_command(label="Select All elements", accelerator="Ctrl+A", command=self._edit_select_all)
        me.add_separator()
        self._magnet_menu_idx = 9  # index in me (0=Undo,1=Redo,2=sep,3=Cut,4=Copy,5=Paste,6=sep,7=SelectAll,8=sep,9=Magnet)
        me.add_command(label=self._magnet_label(), command=self._toggle_magnet)
        me.add_command(label="Magnetism distance…", command=self._set_magnet_dist)
        self._me = me  # save ref for entryconfig

        # View ─────────────────────────────────────────────────────────────
        self._m_view = tk.Menu(menubar, tearoff=0, bg=BG_PANEL, fg=FG_NORMAL,
                               activebackground=BG_SEL, activeforeground=FG_BRIGHT)
        menubar.add_cascade(label="View", menu=self._m_view)
        self._m_view.add_command(label="Set Refine…", command=self._view_set_refine)
        # Occlusion toggle: label shows current state, click toggles
        self._occl_menu_item = 1   # index in m_view
        self._m_view.add_command(label=self._occl_label(), command=self._toggle_occlusion)
        self._m_view.add_separator()
        self._grid2d_menu_idx = 3
        self._m_view.add_command(label=self._grid_label("2D"), command=self._toggle_grid_2d)
        self._m_view.add_command(label=self._grid_label("3D"), command=self._toggle_grid_3d)

        # Export — single item, no sub-menu ───────────────────────────────
        menubar.add_command(label="Export…", command=self._do_export)

        # Help ─────────────────────────────────────────────────────────────
        mh = tk.Menu(menubar, tearoff=0, bg=BG_PANEL, fg=FG_NORMAL,
                     activebackground=BG_SEL, activeforeground=FG_BRIGHT)
        menubar.add_cascade(label="Help", menu=mh)
        mh.add_command(label="Open README", command=self._open_readme)

        # Layout ───────────────────────────────────────────────────────────
        self._pane = tk.PanedWindow(self, orient="horizontal",
                                    bg=BORDER, sashwidth=4, sashrelief="flat")
        self._pane.pack(fill="both", expand=True)

        self._sidebar = tk.Frame(self._pane, bg=BG_PANEL, width=SIDEBAR_W_DEFAULT)
        self._pane.add(self._sidebar, minsize=SIDEBAR_W_MIN, stretch="never")
        self._build_sidebar()

        self._editor_frame = tk.Frame(self._pane, bg=BG_DARK)
        self._pane.add(self._editor_frame, stretch="always")

        self._editor2d: Editor2D | None = None
        self._editor3d: Editor3D | None = None
        self._active_editor = None

    def _build_sidebar(self):
        sb = self._sidebar
        tk.Label(sb, text="Objects", bg=BG_PANEL, fg=FG_TITLE,
                 font=("Consolas", 10, "bold"), anchor="w").pack(fill="x", padx=8, pady=(8,2))
        tk.Frame(sb, bg=BORDER, height=1).pack(fill="x")

        lf = tk.Frame(sb, bg=BG_PANEL)
        lf.pack(fill="both", expand=True, padx=4, pady=4)
        sb_scroll = tk.Scrollbar(lf, orient="vertical")
        self._obj_list = tk.Listbox(lf, bg=BG_PANEL, fg=FG_NORMAL,
                                    selectbackground=BG_SEL, selectforeground=FG_BRIGHT,
                                    activestyle="none", font=("Consolas", 9),
                                    relief="flat", bd=0,
                                    yscrollcommand=sb_scroll.set)
        sb_scroll.config(command=self._obj_list.yview)
        sb_scroll.pack(side="right", fill="y")
        self._obj_list.pack(side="left", fill="both", expand=True)

        self._obj_list.bind("<<ListboxSelect>>", self._on_obj_select)
        self._obj_list.bind("<Button-3>",        self._on_obj_rclick)
        self._obj_list.bind("<ButtonPress-1>",   self._drag_start)
        self._obj_list.bind("<B1-Motion>",       self._drag_motion)
        self._obj_list.bind("<ButtonRelease-1>", self._drag_release)
        self._drag_idx = None

    # ─────────────────────────────────────────────────────────────────────────
    # Occlusion toggle
    # ─────────────────────────────────────────────────────────────────────────

    def _magnet_label(self):
        return f"Magnetism: {'ON' if self._magnet_on.get() else 'OFF'}"

    def _toggle_magnet(self):
        self._magnet_on.set(not self._magnet_on.get())
        self._me.entryconfig(self._magnet_menu_idx, label=self._magnet_label())

    def _set_magnet_dist(self):
        from dialogs import ask_magnet_dist
        v = ask_magnet_dist(self, self._magnet_dist)
        if v is not None:
            self._magnet_dist = v
            self.project.magnet_dist = v
            self._mark_modified()
        self._restore_sidebar_sel()

    def _grid_label(self, which):
        on = (self._grid_2d_on if which=="2D" else self._grid_3d_on).get()
        return f"{which} Grid Overlay: {'ON' if on else 'OFF'}"

    def _toggle_grid_2d(self):
        self._grid_2d_on.set(not self._grid_2d_on.get())
        self._m_view.entryconfig(3, label=self._grid_label("2D"))
        if isinstance(self._active_editor, Editor2D): self._active_editor.redraw()

    def _toggle_grid_3d(self):
        self._grid_3d_on.set(not self._grid_3d_on.get())
        self._m_view.entryconfig(4, label=self._grid_label("3D"))
        if isinstance(self._active_editor, Editor3D): self._active_editor._redraw()

    def _occl_label(self):
        state = "ON" if self._occlusion_on.get() else "OFF"
        return f"3D Occlusion: {state}"

    def _toggle_occlusion(self):
        self._occlusion_on.set(not self._occlusion_on.get())
        self.project.occlusion = self._occlusion_on.get()
        self._m_view.entryconfig(self._occl_menu_item, label=self._occl_label())
        self._mark_modified()
        # Redraw 3D editor if active
        if isinstance(self._active_editor, Editor3D):
            self._active_editor._redraw()

    # ─────────────────────────────────────────────────────────────────────────
    # Sidebar
    # ─────────────────────────────────────────────────────────────────────────

    def _refresh_sidebar(self, select=None):
        """Rebuild listbox. select=index to restore highlight."""
        lb = self._obj_list
        lb.delete(0, "end")
        for obj in self.project.objects:
            badge = "[2D]" if obj.otype == "2d" else "[3D]"
            lb.insert("end", f"{badge} {obj.name}")
        idx = select if select is not None else self._cur_obj_idx
        if idx is not None and 0 <= idx < lb.size():
            lb.selection_set(idx)
            lb.see(idx)
            self._cur_obj_idx = idx

    def _selected_obj_index(self):
        sel = self._obj_list.curselection()
        if sel: return sel[0]
        return self._cur_obj_idx   # fallback to last known

    def _selected_obj(self):
        i = self._selected_obj_index()
        if i is not None and 0 <= i < len(self.project.objects):
            return self.project.objects[i]
        return None

    def _on_obj_select(self, event=None):
        sel = self._obj_list.curselection()
        if not sel: return
        idx = sel[0]
        self._cur_obj_idx = idx
        obj = self.project.objects[idx]
        self._show_editor_for(obj)

    def _show_editor_for(self, obj):
        # Show Import item only for 3D objects (truly hidden otherwise)
        if obj.otype == "3d" and not self._import_in_menu:
            self._mf.insert_command(self._import_menu_idx,
                                    label="Import 3D file…",
                                    command=self._file_import_3d)
            self._import_in_menu = True
        elif obj.otype != "3d" and self._import_in_menu:
            self._mf.delete(self._import_menu_idx)
            self._import_in_menu = False
        if self._active_editor:
            self._active_editor.pack_forget()
        if obj.otype == "2d":
            if self._editor2d is None:
                self._editor2d = Editor2D(self._editor_frame, self)
            self._editor2d.load_object(obj)
            self._editor2d.set_color(self._color_2d)
            self._editor2d.pack(fill="both", expand=True)
            self._active_editor = self._editor2d
        else:
            if self._editor3d is None:
                self._editor3d = Editor3D(self._editor_frame, self)
            self._editor3d.load_object(obj)
            self._editor3d.set_color(self._color_3d)
            self._editor3d.pack(fill="both", expand=True)
            self._active_editor = self._editor3d

    # ─────────────────────────────────────────────────────────────────────────
    # Sidebar context menu (objects)
    # ─────────────────────────────────────────────────────────────────────────

    def _on_obj_rclick(self, event):
        idx = self._obj_list.nearest(event.y)
        if idx < 0 or idx >= len(self.project.objects): return
        self._obj_list.selection_clear(0, "end")
        self._obj_list.selection_set(idx)
        self._cur_obj_idx = idx
        self._on_obj_select()
        menu = tk.Menu(self, tearoff=0, bg=BG_PANEL, fg=FG_NORMAL,
                       activebackground=BG_SEL, activeforeground=FG_BRIGHT)
        menu.add_command(label="Rename…",     command=lambda: self._ctx_rename(idx))
        menu.add_command(label="Delete",      command=lambda: self._ctx_delete(idx))
        menu.add_separator()
        menu.add_command(label="Cut object",  command=lambda: self._ctx_cut(idx))
        menu.add_command(label="Copy object", command=lambda: self._ctx_copy(idx))
        menu.add_command(label="Paste object",command=self._ctx_paste)
        menu.tk_popup(event.x_root, event.y_root)

    def _ctx_rename(self, idx):
        obj = self.project.objects[idx]
        new_name = ask_rename(self, obj.name)
        # Restore sidebar selection after dialog closes
        if new_name and new_name != obj.name:
            obj.name = new_name; self._mark_modified()
        self._refresh_sidebar(select=idx)

    def _ctx_delete(self, idx):
        del self.project.objects[idx]
        if self._active_editor:
            self._active_editor.pack_forget(); self._active_editor = None
        new_idx = max(0, idx-1) if self.project.objects else None
        self._cur_obj_idx = new_idx
        self._refresh_sidebar(select=new_idx)
        if new_idx is not None: self._on_obj_select()
        self._mark_modified()

    def _ctx_cut(self, idx):
        self._ctx_copy(idx); self._ctx_delete(idx)

    def _ctx_copy(self, idx):
        self._obj_clipboard = self.project.objects[idx].clone()

    def _ctx_paste(self):
        if not self._obj_clipboard: return
        new_obj = self._obj_clipboard.clone(); new_obj.name += " (copy)"
        self.project.objects.append(new_obj)
        new_idx = len(self.project.objects) - 1
        self._cur_obj_idx = new_idx
        self._refresh_sidebar(select=new_idx)
        self._mark_modified()

    # ─────────────────────────────────────────────────────────────────────────
    # Drag-to-reorder
    # ─────────────────────────────────────────────────────────────────────────

    def _drag_start(self, event):  self._drag_idx = self._obj_list.nearest(event.y)
    def _drag_motion(self, event): pass
    def _drag_release(self, event):
        if self._drag_idx is None: return
        dest = self._obj_list.nearest(event.y)
        src  = self._drag_idx; self._drag_idx = None
        if src == dest or dest < 0: return
        obj = self.project.objects.pop(src)
        self.project.objects.insert(dest, obj)
        self._cur_obj_idx = dest
        self._refresh_sidebar(select=dest)
        self._mark_modified()

    # ─────────────────────────────────────────────────────────────────────────
    # Per-object Undo / Redo
    # ─────────────────────────────────────────────────────────────────────────

    def push_undo(self):
        obj = self._selected_obj()
        if obj is None: return
        if not hasattr(obj, "_undo_stack"): obj._undo_stack = []
        if not hasattr(obj, "_redo_stack"): obj._redo_stack = []
        snap = json.dumps([e.to_dict() for e in obj.elements])
        if obj._undo_stack and obj._undo_stack[-1] == snap: return
        obj._undo_stack.append(snap)
        if len(obj._undo_stack) > MAX_UNDO: obj._undo_stack.pop(0)
        obj._redo_stack.clear()
        self._mark_modified()

    def undo(self):
        obj = self._selected_obj()
        if obj is None: return
        stack = getattr(obj, "_undo_stack", [])
        if not stack: return
        if not hasattr(obj, "_redo_stack"): obj._redo_stack = []
        obj._redo_stack.append(json.dumps([e.to_dict() for e in obj.elements]))
        obj.elements = [element_from_dict(d) for d in json.loads(stack.pop())]
        if self._active_editor and self._active_editor.obj is obj:
            self._active_editor.load_object(obj)
        self._mark_modified()

    def redo(self):
        obj = self._selected_obj()
        if obj is None: return
        rs = getattr(obj, "_redo_stack", [])
        if not rs: return
        if not hasattr(obj, "_undo_stack"): obj._undo_stack = []
        obj._undo_stack.append(json.dumps([e.to_dict() for e in obj.elements]))
        obj.elements = [element_from_dict(d) for d in json.loads(rs.pop())]
        if self._active_editor and self._active_editor.obj is obj:
            self._active_editor.load_object(obj)
        self._mark_modified()

    # ─────────────────────────────────────────────────────────────────────────
    # Edit menu — draw elements
    # ─────────────────────────────────────────────────────────────────────────

    def _edit_copy(self):
        ed = self._active_editor; obj = self._selected_obj()
        if obj is None: return
        if isinstance(ed, Editor2D):
            self._elem_clipboard       = [obj.elements[i].to_dict() for i in sorted(ed.selection)]
            self._elem_clipboard_otype = "2d"
        elif isinstance(ed, Editor3D):
            self._elem_clipboard       = [obj.elements[i].to_dict() for i in sorted(ed.selection)]
            self._elem_clipboard_otype = "3d"

    def _edit_cut(self):
        self._edit_copy()
        if isinstance(self._active_editor, Editor2D): self._active_editor.delete_selected()
        elif isinstance(self._active_editor, Editor3D): self._active_editor._delete_selected()

    def _edit_paste(self):
        if not self._elem_clipboard: return
        obj = self._selected_obj()
        if obj is None or obj.otype != self._elem_clipboard_otype: return
        self.push_undo()
        pasted = [element_from_dict(d) for d in self._elem_clipboard]
        obj.elements.extend(pasted)
        n = len(obj.elements); nc = len(pasted)
        ed = self._active_editor
        if isinstance(ed, Editor2D) and ed.obj is obj:
            ed.selection = set(range(n-nc, n)); ed.redraw()
        elif isinstance(ed, Editor3D) and ed.obj is obj:
            ed.selection = set(range(n-nc, n)); ed._redraw()

    def _edit_select_all(self):
        obj = self._selected_obj(); ed = self._active_editor
        if obj is None: return
        if isinstance(ed, Editor2D):  ed.select_all()
        elif isinstance(ed, Editor3D):
            ed.selection = set(range(len(obj.elements))); ed._redraw()

    # ─────────────────────────────────────────────────────────────────────────
    # Project menu
    # ─────────────────────────────────────────────────────────────────────────

    def _new_2d_object(self):
        obj = XYObject(name="New 2D Object", otype="2d")
        self.project.objects.append(obj)
        idx = len(self.project.objects) - 1; self._cur_obj_idx = idx
        self._refresh_sidebar(select=idx); self._on_obj_select()
        self._mark_modified()

    def _new_3d_object(self):
        obj = XYObject(name="New 3D Object", otype="3d")
        self.project.objects.append(obj)
        idx = len(self.project.objects) - 1; self._cur_obj_idx = idx
        self._refresh_sidebar(select=idx); self._on_obj_select()
        self._mark_modified()

    # ─────────────────────────────────────────────────────────────────────────
    # View menu
    # ─────────────────────────────────────────────────────────────────────────

    def _view_set_refine(self):
        new_val = ask_refine(self, self.project.refine)
        # Restore sidebar selection after dialog
        if new_val is not None:
            self.project.refine = new_val; self._mark_modified()
            if isinstance(self._active_editor, Editor2D):
                self._active_editor.redraw()
        self._restore_sidebar_sel()

    def _restore_sidebar_sel(self):
        """Ensure the sidebar still shows the correct selection after a dialog."""
        if self._cur_obj_idx is not None:
            self._obj_list.selection_set(self._cur_obj_idx)
            self._obj_list.see(self._cur_obj_idx)

    # ─────────────────────────────────────────────────────────────────────────
    # Export — single menu item
    # ─────────────────────────────────────────────────────────────────────────

    def _do_export(self):
        obj = self._selected_obj()
        if obj is None:
            messagebox.showinfo("Export", "Select an object first.", parent=self)
            return
        show_export(self, obj, occlusion_on=self._occlusion_on.get())
        self._restore_sidebar_sel()

    # ─────────────────────────────────────────────────────────────────────────
    # File menu
    # ─────────────────────────────────────────────────────────────────────────

    def _file_import_3d(self):
        obj = self._selected_obj()
        if obj is None or obj.otype != "3d":
            return
        from dialogs import show_import_3d
        imported = show_import_3d(self, obj, self.push_undo)
        if imported:
            self._mark_modified()
            if isinstance(self._active_editor, Editor3D):
                self._active_editor.load_object(obj)
        self._restore_sidebar_sel()

    def _sync_project_settings(self):
        """Push project-level settings into the live UI variables."""
        self._occlusion_on.set(self.project.occlusion)
        self._magnet_dist = self.project.magnet_dist
        self._m_view.entryconfig(self._occl_menu_item, label=self._occl_label())

    def _file_new(self):
        if not self._confirm_discard(): return
        self.project = Project(); self._filepath = None; self._modified = False
        self._cur_obj_idx = None
        if self._active_editor:
            self._active_editor.pack_forget(); self._active_editor = None
        if self._import_in_menu:
            self._mf.delete(self._import_menu_idx)
            self._import_in_menu=False
        self._sync_project_settings()
        self._refresh_sidebar(); self._update_title()

    def _file_open(self):
        if not self._confirm_discard(): return
        path = filedialog.askopenfilename(parent=self, title="Open XYdraw project",
            filetypes=[("XYdraw project","*.xyd"),("All","*.*")])
        if not path: return
        try:
            with open(path,"r",encoding="utf-8") as f: data=f.read()
            self.project = Project.load_from_json(data)
            self._filepath = path; self._modified = False; self._cur_obj_idx = None
            if self._active_editor:
                self._active_editor.pack_forget(); self._active_editor = None
            if self._import_in_menu:
                self._mf.delete(self._import_menu_idx)
                self._import_in_menu=False
            self._sync_project_settings()
            self._refresh_sidebar(); self._update_title()
        except Exception as e:
            messagebox.showerror("Open failed", str(e), parent=self)

    def _file_save(self):
        if self._filepath: self._write_file(self._filepath)
        else: self._file_save_as()

    def _file_save_as(self):
        path = filedialog.asksaveasfilename(parent=self, title="Save XYdraw project",
            defaultextension=".xyd", filetypes=[("XYdraw project","*.xyd"),("All","*.*")])
        if not path: return
        self._write_file(path); self._filepath = path; self._update_title()

    def _write_file(self, path):
        try:
            with open(path,"w",encoding="utf-8") as f: f.write(self.project.to_json())
            self._modified = False; self._update_title()
        except Exception as e:
            messagebox.showerror("Save failed", str(e), parent=self)

    def _confirm_discard(self):
        if not self._modified: return True
        ans = messagebox.askyesnocancel("Unsaved changes",
            "The project has unsaved changes. Save before closing?", parent=self)
        if ans is None: return False
        if ans: self._file_save()
        return True

    # ─────────────────────────────────────────────────────────────────────────
    # Help
    # ─────────────────────────────────────────────────────────────────────────

    def _open_readme(self):
        readme = os.path.join(os.path.dirname(os.path.abspath(__file__)), "README.md")
        if not os.path.isfile(readme):
            messagebox.showinfo("Help", f"README.md not found at:\n{readme}", parent=self)
            return
        win = tk.Toplevel(self); win.title("README \u2013 XYdraw Editor")
        win.configure(bg=BG_DARK); win.geometry("800x600")
        from tkinter.scrolledtext import ScrolledText
        st = ScrolledText(win, bg="#0a0a0e", fg=FG_NORMAL, font=("Consolas",10), relief="flat")
        st.pack(fill="both", expand=True, padx=8, pady=8)
        with open(readme,"r",encoding="utf-8") as f: st.insert("1.0", f.read())
        st.config(state="disabled")

    # ─────────────────────────────────────────────────────────────────────────
    # Key bindings
    # ─────────────────────────────────────────────────────────────────────────

    def _bind_keys(self):
        root = self.master
        root.bind("<Control-n>", lambda e: self._file_new())
        root.bind("<Control-o>", lambda e: self._file_open())
        root.bind("<Control-s>", lambda e: self._file_save())
        root.bind("<Control-S>", lambda e: self._file_save_as())
        root.bind("<Control-z>", lambda e: self.undo())
        root.bind("<Control-y>", lambda e: self.redo())
        root.bind("<Control-Z>", lambda e: self.redo())
        root.bind("<Control-x>", lambda e: self._edit_cut())
        root.bind("<Control-v>", lambda e: self._edit_paste())
        root.bind("<Control-a>", lambda e: self._edit_select_all())
        root.bind("<KeyPress-t>",  self._on_key_t)
        root.bind("<KeyPress-c>",  self._on_key_c)

    def _on_key_t(self, event): self._ctrl_t_armed = bool(event.state & 0x4)
    def _on_key_c(self, event):
        if self._ctrl_t_armed and (event.state & 0x4): self._swap_colors()
        self._ctrl_t_armed = False

    def _swap_colors(self):
        self._color_2d, self._color_3d = self._color_3d, self._color_2d
        if self._editor2d: self._editor2d.set_color(self._color_2d)
        if self._editor3d: self._editor3d.set_color(self._color_3d)

    # ─────────────────────────────────────────────────────────────────────────
    # Title / modified
    # ─────────────────────────────────────────────────────────────────────────

    def _mark_modified(self): self._modified = True; self._update_title()

    def _update_title(self):
        fname = os.path.basename(self._filepath) if self._filepath else "untitled.xyd"
        mod   = " *" if self._modified else ""
        # en-dash (–) between app name and filename
        self.master.title(f"XYdraw Editor \u2013 {fname}{mod}")

    def on_closing(self):
        if self._confirm_discard(): self.master.destroy()