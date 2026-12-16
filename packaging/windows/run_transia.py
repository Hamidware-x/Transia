"""Entry point of the packaged Windows program (PyInstaller)."""
import multiprocessing

from transia.__main__ import main

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
