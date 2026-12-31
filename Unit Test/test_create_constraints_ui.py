import runpy
import tkinter as tk
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_add_view_button import APP_PATH, _descendants


class CreateConstraintsUITests(unittest.TestCase):
    def test_script10_diagram(self):
        def inspect(root):
            try:
                root.withdraw()
                menu = root.nametowidget(root["menu"])
                file_menu = root.nametowidget(menu.entrycget("File", "menu"))
                file_menu.invoke("Open...")
                root.update_idletasks()
                canvas = next(w for w in _descendants(root) if isinstance(w, tk.Canvas))
                labels = [canvas.itemcget(i, "text") for i in canvas.find_all()
                          if canvas.type(i) == "text"]
                self.assertEqual(sum("[PK]" in label for label in labels), 18)
                # Four of the 29 foreign keys have a second column.
                self.assertEqual(len(canvas.find_withtag("link_line")), 33)
            finally:
                root.destroy()

        script = APP_PATH.parent / "Demo" / "example-script10.sql"
        with TemporaryDirectory() as directory, patch("os.path.expanduser", return_value=directory), \
                patch("tkinter.filedialog.askopenfilename", return_value=str(script)), \
                patch.object(tk.Tk, "mainloop", inspect):
            try:
                runpy.run_path(str(APP_PATH))["main"]()
            except tk.TclError as exc:
                if "display" in str(exc):
                    self.skipTest(str(exc))
                raise
