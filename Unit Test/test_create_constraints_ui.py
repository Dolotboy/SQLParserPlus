import json
import runpy
import tkinter as tk
from pathlib import Path
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

from test_add_view_button import APP_PATH, _descendants


class CreateConstraintsUITests(unittest.TestCase):
    def check_import(self, script, check, dominant=False):
        def inspect(root):
            try:
                root.update()
                menu = root.nametowidget(root["menu"])
                if dominant:
                    root.nametowidget(menu.entrycget("Options", "menu")).invoke("Use Dominant Block Size")
                file_menu = root.nametowidget(menu.entrycget("File", "menu"))
                file_menu.invoke("Open...")
                root.update_idletasks()
                canvas = next(w for w in _descendants(root) if isinstance(w, tk.Canvas))
                check(root, canvas)
            finally:
                root.destroy()

        with TemporaryDirectory() as directory, patch("os.path.expanduser", return_value=directory), \
                patch("tkinter.filedialog.askopenfilename", return_value=str(script)), \
                patch.object(tk.Tk, "mainloop", inspect):
            try:
                runpy.run_path(str(APP_PATH))["main"]()
            except tk.TclError as exc:
                if "display" in str(exc):
                    self.skipTest(str(exc))
                raise

    def test_script10_diagram(self):
        def check(root, canvas):
            labels = [canvas.itemcget(i, "text") for i in canvas.find_all()
                      if canvas.type(i) == "text"]
            self.assertEqual(sum("[PK]" in label for label in labels), 18)
            # Four of the 29 foreign keys have a second column.
            self.assertEqual(len(canvas.find_withtag("link_line")), 33)

        self.check_import(APP_PATH.parent / "Demo" / "example-script10.sql", check)

    def assert_contents_fit(self, canvas):
        sizes = set()
        for bg in canvas.find_withtag("type:table_bg"):
            tag = canvas.gettags(bg)[0]
            x1, y1, x2, y2 = canvas.coords(bg)
            for item in canvas.find_withtag(tag):
                tags = canvas.gettags(item)
                if "type:column" in tags:
                    sizes.add(int(canvas.tk.call("font", "actual", canvas.itemcget(item, "font"), "-size")))
                elif "type:title" not in tags:
                    continue
                left, top, right, bottom = canvas.bbox(item)
                self.assertTrue(x1 <= left <= right <= x2 and y1 <= top <= bottom <= y2,
                                canvas.itemcget(item, "text"))
        self.assertEqual(len(sizes), 1)
        return sizes.pop()

    def test_dominant_import_uses_one_font_at_each_zoom(self):
        def check(root, canvas):
            self.assertEqual(len(canvas.find_withtag("type:table_bg")), 17)
            self.assertEqual(self.assert_contents_fit(canvas), 10)
            for delta, expected in [(-120, 9), (-120, 8), (120, 9)]:
                canvas.event_generate("<MouseWheel>", delta=delta, x=100, y=100)
                root.update_idletasks()
                self.assertEqual(self.assert_contents_fit(canvas), expected)
                self.assertEqual(len(canvas.find_withtag("link_line")), 33)
                rows = set()
                for col in canvas.find_withtag("type:column"):
                    _, top, _, bottom = canvas.bbox(col)
                    rows.add((top + bottom) / 2)
                for link in canvas.find_withtag("link_line"):
                    _, start, _, end = canvas.coords(link)
                    self.assertIn(start, rows)
                    self.assertIn(end, rows)

        self.check_import(APP_PATH.parent / "Demo" / "example-script10.sql", check, dominant=True)

    def test_saved_sizes_and_manual_creation(self):
        data = {
            "tables": [{"name": "items", "columns": [{"name": "id", "dataType": "INT"}]}],
            "views": [{"name": "details", "columns": [{"name": f"long_column_name_{i}"} for i in range(8)]}],
            "UML": [
                {"table": "items", "x": 200, "y": 150, "width": 360, "height": 220},
                {"table": "details", "x": 550, "y": 150, "width": 60, "height": 40},
            ],
        }

        def check(root, canvas):
            self.assertEqual(self.assert_contents_fit(canvas), 10)
            table, view = canvas.find_withtag("type:table_bg")
            self.assertEqual(canvas.coords(table), [20, 40, 380, 260])
            left, top, right, bottom = canvas.coords(view)
            self.assertGreater(right - left, 60)
            self.assertGreater(bottom - top, 40)
            self.assertEqual((left + right, top + bottom), (1100, 300))
            for label in ("Add Table", "Add View"):
                next(w for w in _descendants(root)
                     if isinstance(w, tk.Button) and w["text"] == label).invoke()
                added = canvas.find_withtag("type:table_bg")[-1]
                x1, y1, x2, y2 = canvas.coords(added)
                self.assertEqual((x2 - x1, y2 - y1), (360, 220))

        with TemporaryDirectory() as directory:
            path = Path(directory) / "layout.json"
            path.write_text(json.dumps(data))
            self.check_import(path, check, dominant=True)
