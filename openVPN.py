#!/usr/bin/env python3

import sys

from core.tray_app import VPNTrayApp


def main():
    app = VPNTrayApp(sys.argv)
    return app.exec_()


if __name__ == "__main__":
    sys.exit(main())