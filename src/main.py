"""
XYdraw Arduino graphics library graphics editor
Nemes Dániel

Build command:

pyinstaller --onefile --noconsole --name "XYdraw Editor" --icon "images\XYdraw_editor_icon.ico" --add-data "images;images" main.py

"""

import tkinter as tk
import os
import sys
from app import App


def _resource_path(relative_path):
    """
    Return the absolute path to a bundled resource.

    When running as a PyInstaller --onefile executable, all data files are
    extracted to a temporary directory stored in sys._MEIPASS.  When running
    normally (e.g. from VSCode), __file__ gives the script directory.
    """
    if hasattr(sys, "_MEIPASS"):          # PyInstaller bundle
        base = sys._MEIPASS
    else:                                  # normal Python run
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, relative_path)


def main():
    root = tk.Tk()
    root.title("XYdraw Editor")
    root.configure(bg="#111111")

    icon_path = _resource_path(os.path.join("images", "XYdraw_editor_icon.png"))
    if os.path.isfile(icon_path):
        try:
            img = tk.PhotoImage(file=icon_path)
            # Keep a hard reference on the root window so the image is never
            # garbage-collected while the application is running.
            root._icon_image = img
            root.iconphoto(True, img)

            # Monkey-patch Toplevel so every dialog window (in dialogs.py,
            # app.py, etc.) automatically inherits the icon — without having
            # to touch any other file.
            _orig_toplevel_init = tk.Toplevel.__init__
            def _toplevel_with_icon(self, master=None, **kw):
                _orig_toplevel_init(self, master, **kw)
                try:
                    self.iconphoto(False, img)
                except Exception:
                    pass
            tk.Toplevel.__init__ = _toplevel_with_icon

        except Exception:
            pass

    root.minsize(860, 560)

    # Start maximized (full-screen with title bar)
    try:
        root.state("zoomed")          # Windows / some macOS
    except tk.TclError:
        try:
            root.attributes("-zoomed", True)  # Linux
        except tk.TclError:
            root.geometry("1400x900")

    app = App(root)
    root.protocol("WM_DELETE_WINDOW", app.on_closing)
    root.mainloop()

if __name__ == "__main__":
    main()