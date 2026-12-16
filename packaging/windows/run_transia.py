"""Entry point of the packaged Windows program (PyInstaller)."""
import multiprocessing

from transia.startup import main  # not transia.__main__: PyInstaller never bundles modules named __main__

if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
