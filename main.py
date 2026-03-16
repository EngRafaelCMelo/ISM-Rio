import sys
import json
import os
import traceback

from PyQt5.QtWidgets import QApplication, QMessageBox
from PyQt5.QtCore import QThread, QTimer

from ui_main import MainWidget
from splash import SplashWidget
from daq_worker import DaqWorker


def resource_path(relative_path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base, relative_path)


def load_channel_names(config_path: str):
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)
    return [c["name"] for c in cfg["channels"]]


def show_fatal_error(title: str, err: Exception):
    msg = f"{title}\n\n{err}\n\n{traceback.format_exc()}"
    QMessageBox.critical(None, "Erro", msg)


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    splash = SplashWidget()
    splash.show()

    def open_main():
        try:
            config_path = resource_path("config.json")
            channel_names = load_channel_names(config_path)

            w = MainWidget(channel_names)
            w.show()
            splash.close()

            thread = QThread()
            worker = DaqWorker(config_path)
            worker.moveToThread(thread)

            # ========= Conexões =========
            def on_start():
                if not thread.isRunning():
                    thread.start()
                w.set_running(True)

            def on_stop():
                worker.stop()
                w.set_running(False)

            w.btn_start.clicked.connect(on_start)
            w.btn_stop.clicked.connect(on_stop)

            thread.started.connect(worker.start)

            worker.started.connect(lambda: w.set_running(True))
            worker.stopped.connect(lambda: w.set_running(False))
            worker.stopped.connect(thread.quit)

            # payload esperado: ts, mA, eng_raw, eng, status
            worker.data.connect(lambda p: w.update_data(p["ts"], p["mA"], p["eng_raw"], p["eng"], p["status"]))

            worker.error.connect(w.show_error)
            worker.error.connect(lambda _: w.set_running(False))
            worker.error.connect(thread.quit)

            app.aboutToQuit.connect(worker.stop)
            app.aboutToQuit.connect(thread.quit)

            w.set_running(False)

            # mantém refs
            app._w = w
            app._thread = thread
            app._worker = worker

            app.setQuitOnLastWindowClosed(True)

        except Exception as e:
            show_fatal_error("Falha ao abrir a tela principal.", e)

    QTimer.singleShot(600, open_main)
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()