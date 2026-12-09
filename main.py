"""码仓管家 RepoMate 启动入口。

直接用 python 运行：python main.py
打包后：dist/RepoMate.exe
"""
from __future__ import annotations

import ctypes
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _enable_dpi() -> None:
    if sys.platform != "win32":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _install_excepthook() -> None:
    from app import logger

    def handler(exc_type, exc_value, exc_tb):
        logger.error("程序未捕获异常", exc_value)
        try:
            from tkinter import messagebox
            messagebox.showerror("码仓管家", "程序出现异常：\n{}\n\n详细日志已写入 {}".format(
                exc_value, logger.log_path()))
        except Exception:
            traceback.print_exception(exc_type, exc_value, exc_tb)

    sys.excepthook = handler


def main() -> int:
    _enable_dpi()
    _install_excepthook()
    from app.ui.app import App
    from app.constants import APP_TITLE

    app = App()
    app.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
