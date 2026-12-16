from pathlib import Path
import traceback

try:
    from PyQt6.QtWidgets import QFileDialog, QMessageBox
except:
    from PyQt5.QtWidgets import QFileDialog, QMessageBox

from krita import *

from .ase_file import AsepriteFile, read_ase_file, load_document_from_ase, create_ase_from_document, save_ase_file

ASE_EXTENSIONS = (".aseprite", ".ase")

class KritaAsepriteExtension(Extension):
    # TODO: keep track of currently loaded files?
    curr_ase_files: list[AsepriteFile] = []

    def __init__(self, parent) -> None:
        super().__init__(parent)

    def setup(self):
        pass

    def createActions(self, window):
        action = window.createAction("openAse", "Open Aseprite file...", "tools/scripts")
        action.triggered.connect(self.open_ase_file)

        export_action = window.createAction("exportAse", "Export as Aseprite file...", "tools/scripts")
        export_action.triggered.connect(self.export_ase_file)

    def export_ase_file(self):
        title = "Export as Aseprite file"
        doc = Krita.instance().activeDocument()
        if doc is None:
            QMessageBox.information(None, title, "There is no document open.")
            return

        if doc.fileName():
            default_path = str(Path(doc.fileName()).with_suffix(ASE_EXTENSIONS[0]))
        else:
            default_path = (doc.name() or "untitled") + ASE_EXTENSIONS[0]

        filename, _ = QFileDialog.getSaveFileName(
            None, title, default_path, "Aseprite files (*.aseprite *.ase)"
        )
        if not filename:
            return
        if Path(filename).suffix.lower() not in ASE_EXTENSIONS:
            filename += ASE_EXTENSIONS[0]

        try:
            save_ase_file(create_ase_from_document(doc), filename)
        except Exception as e:
            traceback.print_exc()
            QMessageBox.critical(None, title, f"Could not export to Aseprite:\n{e}")
            return

        print(f"Exported aseprite file: {filename}")

    def open_ase_file(self):
        files,_ = QFileDialog().getOpenFileNames(caption="Open Aseprite file(s)...", filter="Aseprite files (*.ase *.aseprite)")

        if len(files) < 1:
            return

        print(f"Got {len(files)} aseprite files: {files}")
        for ase_file_name in files:
            if not ase_file_name:
                print("No aseprite file! returning...")
            else:
                ase = read_ase_file(ase_file_name)
                if ase is not None:
                    print(f"read aseprite file with size {ase.header.bounds} and {ase.header.num_frames} frame(s)")
                    load_document_from_ase(ase, Path(ase_file_name).name)

Krita.instance().addExtension(KritaAsepriteExtension(Krita.instance()))