#!/usr/bin/env python3
"""Show PNG charts one at a time for a live demo.

Usage:
  python3 scripts/show_charts.py docs/cache-sensitivity
  python3 scripts/show_charts.py docs/precision-comparison performance.png cache.png

Press Enter after each figure to continue. If no display is available, prints
the file paths instead of opening windows.
"""

import argparse
import sys
from pathlib import Path


def list_pngs(directory, names):
    directory = Path(directory)
    if names:
        paths = []
        for name in names:
            path = directory / name
            if not path.is_file():
                sys.exit(f"Missing chart: {path}")
            paths.append(path)
        return paths
    paths = sorted(directory.glob("*.png"))
    if not paths:
        sys.exit(f"No PNG charts in {directory}")
    return paths


def show_with_matplotlib(paths):
    import matplotlib

    for backend in ("TkAgg", "QtAgg", "Agg"):
        try:
            matplotlib.use(backend, force=True)
            break
        except Exception:
            continue

    import matplotlib.pyplot as plt
    import matplotlib.image as mpimg

    if matplotlib.get_backend().lower() == "agg":
        return False

    for i, path in enumerate(paths, start=1):
        image = mpimg.imread(path)
        fig, ax = plt.subplots(figsize=(9, 5.5))
        ax.imshow(image)
        ax.axis("off")
        ax.set_title(f"({i}/{len(paths)}) {path.name}", fontsize=12)
        fig.tight_layout()
        print(f"Showing {path} — press Enter in this terminal for the next chart")
        plt.show(block=False)
        plt.pause(0.1)
        try:
            input()
        except EOFError:
            pass
        plt.close(fig)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path, help="directory containing PNG charts")
    parser.add_argument(
        "names",
        nargs="*",
        help="optional chart filenames in display order",
    )
    args = parser.parse_args()

    if not args.directory.is_dir():
        sys.exit(f"Not a directory: {args.directory}")

    paths = list_pngs(args.directory, args.names)
    try:
        shown = show_with_matplotlib(paths)
    except Exception as exc:
        print(f"Could not open a chart window ({exc}).", file=sys.stderr)
        shown = False

    if not shown:
        print("Display unavailable. Chart paths for this experiment:")
        for path in paths:
            print(f"  {path.resolve()}")
        print("Open those PNGs manually, then press Enter to continue.")
        try:
            input()
        except EOFError:
            pass


if __name__ == "__main__":
    main()
