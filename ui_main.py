from __future__ import annotations

import os
import sys
from collections import deque
from typing import List, Dict, Optional
from datetime import datetime

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QGridLayout, QMessageBox, QFrame
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QPixmap

import pyqtgraph as pg

from params_dialog import ParamsDialog
from calibration_dialog import CalibrationDialog
from test_mode_dialog import TestModeDialog


def resource_path(relative_path: str) -> str:
    base = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base, relative_path)


class MainWidget(QWidget):
    def __init__(self, channel_names: List[str]):
        super().__init__()

        self.channel_names = channel_names
        self.name_to_index: Dict[str, int] = {n: i for i, n in enumerate(channel_names)}

        # Últimas leituras
        self.latest_eng_corr: Dict[str, float] = {}
        self.latest_eng_raw: Dict[str, float] = {}
        self.latest_ts_ms: Optional[int] = None

        self.n = len(channel_names)

        self.setWindowTitle("Supervisório de Pressão - ISM")
        self.resize(1120, 720)

        # buffers (5 min @ 10 Hz = 3000)
        self.max_points = 5 * 60 * 10
        self.t = deque(maxlen=self.max_points)
        self.y = [deque(maxlen=self.max_points) for _ in range(self.n)]

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        # ===== Header =====
        header = QFrame()
        header.setObjectName("Header")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(18, 14, 18, 14)
        header_layout.setSpacing(12)

        self.logo = QLabel()
        self.logo.setObjectName("Logo")
        self.logo.setFixedHeight(48)

        logo_path = resource_path(os.path.join("assets", "logo.png"))
        if os.path.exists(logo_path):
            pix = QPixmap(logo_path)
            self.logo.setPixmap(pix.scaledToHeight(44, Qt.SmoothTransformation))
        else:
            self.logo.setText("LOGO")
            self.logo.setAlignment(Qt.AlignCenter)

        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        title = QLabel("Supervisório de Pressão")
        title.setObjectName("HeaderTitle")
        subtitle = QLabel("ISM - Engenharia")
        subtitle.setObjectName("HeaderSubtitle")

        title_box.addWidget(title)
        title_box.addWidget(subtitle)

        self.status_pill = QLabel("PARADO")
        self.status_pill.setObjectName("StatusPill")
        self.status_pill.setAlignment(Qt.AlignCenter)

        header_layout.addWidget(self.logo)
        header_layout.addLayout(title_box)
        header_layout.addStretch(1)
        header_layout.addWidget(self.status_pill)
        root.addWidget(header)

        # ===== Controls =====
        controls = QFrame()
        controls.setObjectName("Controls")
        controls_layout = QHBoxLayout(controls)
        controls_layout.setContentsMargins(12, 10, 12, 10)
        controls_layout.setSpacing(10)

        self.lbl_conn = QLabel("Status do sistema: PARADO")
        self.lbl_conn.setObjectName("ConnLabel")

        self.btn_test = QPushButton("Modo Teste")
        self.btn_test.setObjectName("BtnStop")

        self.btn_calib = QPushButton("Calibração")
        self.btn_calib.setObjectName("BtnStop")

        self.btn_config = QPushButton("Configurar Ensaio")
        self.btn_config.setObjectName("BtnStop")

        self.btn_start = QPushButton("Iniciar DAQ")
        self.btn_start.setObjectName("BtnStart")

        self.btn_stop = QPushButton("Parar DAQ")
        self.btn_stop.setObjectName("BtnStop")
        self.btn_stop.setEnabled(False)

        controls_layout.addWidget(self.lbl_conn)
        controls_layout.addStretch(1)
        controls_layout.addWidget(self.btn_test)
        controls_layout.addWidget(self.btn_calib)
        controls_layout.addWidget(self.btn_config)
        controls_layout.addWidget(self.btn_start)
        controls_layout.addWidget(self.btn_stop)
        root.addWidget(controls)

        # ===== Cards =====
        grid_frame = QFrame()
        grid_frame.setObjectName("CardsArea")
        grid = QGridLayout(grid_frame)
        grid.setContentsMargins(12, 12, 12, 12)
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(12)

        self.value_labels = []
        self.status_labels = []

        for i, name in enumerate(channel_names):
            card = QFrame()
            card.setObjectName("Card")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 10, 12, 10)
            card_layout.setSpacing(8)

            top_row = QHBoxLayout()
            title = QLabel(name)
            title.setObjectName("CardTitle")

            st = QLabel("OK")
            st.setObjectName("TagOK")
            st.setAlignment(Qt.AlignCenter)

            top_row.addWidget(title)
            top_row.addStretch(1)
            top_row.addWidget(st)

            val = QLabel("--")
            val.setObjectName("CardValue")
            val.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

            unit = QLabel("bar")
            unit.setObjectName("CardUnit")

            card_layout.addLayout(top_row)
            card_layout.addWidget(val)
            card_layout.addWidget(unit)

            self.value_labels.append(val)
            self.status_labels.append(st)

            row = i // 3
            col = i % 3
            grid.addWidget(card, row, col)

        # Cards extras
        self.card_phi = QLabel("-- %")
        self.card_phi.setObjectName("CardValue")
        self.card_k = QLabel("-- mD")
        self.card_k.setObjectName("CardValue")

        def add_metric_card(title_txt: str, value_label: QLabel, row: int, col: int):
            card = QFrame()
            card.setObjectName("Card")
            lay = QVBoxLayout(card)
            lay.setContentsMargins(12, 10, 12, 10)
            lay.setSpacing(8)

            t = QLabel(title_txt)
            t.setObjectName("CardTitle")

            lay.addWidget(t)
            lay.addWidget(value_label)

            u = QLabel("")
            u.setObjectName("CardUnit")
            lay.addWidget(u)

            grid.addWidget(card, row, col)

        last_row = (len(channel_names) - 1) // 3 + 1
        add_metric_card("Porosidade", self.card_phi, last_row, 0)
        add_metric_card("Permeabilidade", self.card_k, last_row, 1)

        root.addWidget(grid_frame)

        # ===== Plot =====
        plot_frame = QFrame()
        plot_frame.setObjectName("PlotFrame")
        plot_layout = QVBoxLayout(plot_frame)
        plot_layout.setContentsMargins(12, 12, 12, 12)
        plot_layout.setSpacing(8)

        plot_title = QLabel("Tendência (tempo real)")
        plot_title.setObjectName("PlotTitle")
        plot_layout.addWidget(plot_title)

        self.plot = pg.PlotWidget()
        self.plot.setBackground("w")
        self.plot.showGrid(x=True, y=True, alpha=0.25)
        self.plot.setLabel("left", "Pressão", units="bar")
        self.plot.setLabel("bottom", "Amostras")
        self.plot.addLegend(offset=(10, 10))

        self.curves = []
        for name in channel_names:
            curve = self.plot.plot([], [], name=name, width=2)
            self.curves.append(curve)

        plot_layout.addWidget(self.plot, 1)
        root.addWidget(plot_frame, 1)

        # ===== Dialogs =====
        self.params_dialog = ParamsDialog(
            self,
            get_pressure_bar_by_name=self.get_pressure_bar_by_name,
            set_results_callback=self.set_results
        )
        self.btn_config.clicked.connect(self.params_dialog.show)

        self.calib_dialog = CalibrationDialog(
            self,
            channel_names=self.channel_names,
            get_raw_by_name=self.get_pressure_raw_by_name,
            get_corr_by_name=self.get_pressure_bar_by_name,
            calibration_path="calibration.json"
        )
        self.btn_calib.clicked.connect(self.calib_dialog.show)

        self.test_dialog = TestModeDialog(
            self,
            get_raw_by_name=self.get_pressure_raw_by_name,
            get_corr_by_name=self.get_pressure_bar_by_name,
            channel_names=self.channel_names
        )
        self.btn_test.clicked.connect(self.test_dialog.show)

        # ===== QSS =====
        self.setStyleSheet("""
            QWidget { font-family: "Segoe UI"; background: #f3f5fb; }

            #Header { background-color: #0b1220; border-radius: 14px; }
            #Logo { background: transparent; }
            #HeaderTitle { background: transparent; color: #ffffff; font-size: 20px; font-weight: 800; }
            #HeaderSubtitle { background: transparent; color: #8fa3d6; font-size: 12px; font-weight: 600; }

            #StatusPill {
                min-width: 110px; height: 30px; border-radius: 15px; padding: 0 14px;
                font-weight: 800; background: #d7dbe6; color: #0b1220;
            }

            #Controls { background: #ffffff; border-radius: 12px; border: 1px solid #e4e8f2; }
            #ConnLabel { color: #0b1220; font-weight: 700; }

            QPushButton {
                height: 36px; padding: 0 16px; border-radius: 10px; font-weight: 800; border: none;
            }
            QPushButton#BtnStart:enabled { background: #0b1220; color: white; }
            QPushButton#BtnStop:enabled { background: #ffffff; color: #0b1220; border: 1px solid #cfd6ea; }
            QPushButton:disabled { background: #d7dbe6; color: #7a849a; }

            #Card { background: #ffffff; border-radius: 12px; border: 1px solid #e4e8f2; }
            #CardTitle { color: #0b1220; font-size: 13px; font-weight: 800; background: transparent; }
            #CardValue { color: #0b1220; font-size: 28px; font-weight: 900; background: transparent; }
            #CardUnit { color: #6b7896; font-size: 12px; font-weight: 700; background: transparent; }

            QLabel#TagOK {
                min-width: 92px; height: 22px; border-radius: 11px; padding: 0 10px;
                background: #c7f7c7; color: #0b1220; font-weight: 800; font-size: 11px;
            }
            QLabel#TagWarn {
                min-width: 92px; height: 22px; border-radius: 11px; padding: 0 10px;
                background: #ffd6a6; color: #0b1220; font-weight: 800; font-size: 11px;
            }
            QLabel#TagBad {
                min-width: 92px; height: 22px; border-radius: 11px; padding: 0 10px;
                background: #ffb3b3; color: #0b1220; font-weight: 800; font-size: 11px;
            }

            #PlotFrame { background: #ffffff; border-radius: 12px; border: 1px solid #e4e8f2; }
            #PlotTitle { color: #0b1220; font-size: 13px; font-weight: 800; background: transparent; }
        """)

        self.set_running(False)

    # ========== Compatibilidade com main.py ==========
    def set_running(self, running: bool):
        self.btn_start.setEnabled(not running)
        self.btn_stop.setEnabled(running)

        if running:
            self.lbl_conn.setText("Status do sistema: RODANDO")
            self.status_pill.setText("RODANDO")
            self.status_pill.setStyleSheet("""
                min-width: 110px; height: 30px; border-radius: 15px; padding: 0 14px;
                font-weight: 800; color: #0b1220; background: #c7f7c7;
            """)
        else:
            self.lbl_conn.setText("Status do sistema: PARADO")
            self.status_pill.setText("PARADO")
            self.status_pill.setStyleSheet("""
                min-width: 110px; height: 30px; border-radius: 15px; padding: 0 14px;
                font-weight: 800; color: #0b1220; background: #d7dbe6;
            """)

    def show_error(self, msg: str):
        QMessageBox.critical(self, "Erro", msg)

    # ========== APIs para dialogs ==========
    def get_pressure_bar_by_name(self, name: str) -> Optional[float]:
        return self.latest_eng_corr.get(name)

    def get_pressure_raw_by_name(self, name: str) -> Optional[float]:
        return self.latest_eng_raw.get(name)

    def set_results(self, phi_percent: Optional[float], k_mD: Optional[float]):
        if phi_percent is not None:
            self.card_phi.setText(f"{phi_percent:.2f} %")
        if k_mD is not None:
            self.card_k.setText(f"{k_mD:.2f} mD")

    # ========== Atualização do DAQ ==========
    def update_data(self, ts: str, mA: List[float], eng_raw: List[float], eng_corr: List[float], status: List[str]):
        # salva último pacote por nome
        for i, name in enumerate(self.channel_names):
            self.latest_eng_raw[name] = float(eng_raw[i])
            self.latest_eng_corr[name] = float(eng_corr[i])

        # timestamp p/ decay
        self.latest_ts_ms = int(datetime.now().timestamp() * 1000)
        self.params_dialog.feed_decay_sample(self.latest_ts_ms)

        # cards de pressão
        for i in range(self.n):
            self.value_labels[i].setText(f"{eng_corr[i]:.2f}")

            st = status[i]
            if st == "OK":
                self.status_labels[i].setObjectName("TagOK")
            elif st == "OPEN_LOOP":
                self.status_labels[i].setObjectName("TagWarn")
            else:
                self.status_labels[i].setObjectName("TagBad")

            self.status_labels[i].style().unpolish(self.status_labels[i])
            self.status_labels[i].style().polish(self.status_labels[i])
            self.status_labels[i].setText(st)

        # plot
        idx = self.t[-1] + 1 if len(self.t) else 0
        self.t.append(idx)
        for i in range(self.n):
            self.y[i].append(eng_corr[i])

        x = list(self.t)
        for i in range(self.n):
            self.curves[i].setData(x, list(self.y[i]))