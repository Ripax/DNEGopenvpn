import html
import os

from PyQt5.QtCore import QThread, QTimer, Qt, pyqtSignal
from PyQt5.QtWidgets import QTextEdit, QVBoxLayout, QWidget


class LogTailer(QThread):
    new_log_line = pyqtSignal(str)

    def __init__(self, logfile):
        super().__init__()
        self.logfile = logfile
        self._running = True

    def run(self):
        try:
            with open(self.logfile, "r") as file_handle:
                file_handle.seek(0, os.SEEK_END)
                while self._running:
                    line = file_handle.readline()
                    if line:
                        self.new_log_line.emit(line)
                    else:
                        self.msleep(200)
        except Exception as error:
            self.new_log_line.emit(f"Error reading log: {error}\n")

    def stop(self):
        self._running = False
        self.wait()


class LogViewer(QWidget):
    def __init__(self, log_file):
        super().__init__()
        self.setWindowFlags(Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("VPN Logs")
        self.resize(600, 400)
        layout = QVBoxLayout()
        self.text_edit = QTextEdit()
        self.text_edit.setReadOnly(True)
        layout.addWidget(self.text_edit)
        self.setLayout(layout)
        self.log_file = log_file

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.load_logs)
        self.timer.start(2000)

        self.last_loaded_text = ""
        self.load_logs()

    def load_logs(self):
        try:
            with open(self.log_file, "r") as file_handle:
                logs = file_handle.readlines()
                html_lines = []
                for line in logs:
                    escaped_line = html.escape(line)
                    if "ERROR" in line:
                        html_lines.append(f'<span style="color:red;">{escaped_line}</span>')
                    elif "WARNING" in line:
                        html_lines.append(f'<span style="color:orange;">{escaped_line}</span>')
                    elif "INFO" in line:
                        html_lines.append(f'<span style="color:blue;">{escaped_line}</span>')
                    elif "CONNECTED" in line or "Initialization Sequence Completed" in line:
                        html_lines.append(f'<span style="color:green;font-weight:bold;">{escaped_line}</span>')
                    else:
                        html_lines.append(f'<span>{escaped_line}</span>')

                html_output = "<pre style='font-family: monospace;'>" + "".join(html_lines) + "</pre>"

                if html_output != self.last_loaded_text:
                    self.last_loaded_text = html_output
                    self.text_edit.setHtml(html_output)
                    self.text_edit.verticalScrollBar().setValue(self.text_edit.verticalScrollBar().maximum())
        except Exception as error:
            self.text_edit.setPlainText(f"Error loading logs:\n{error}")

    def clear_log(self):
        self.text_edit.clear()

    def closeEvent(self, event):
        event.ignore()
        self.hide()