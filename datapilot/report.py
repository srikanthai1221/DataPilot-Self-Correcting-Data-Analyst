"""Stretch goal: export the answer and charts as a PDF report (first page = answer, then charts)."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.image as mpimg  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402


def export_pdf(answer: str, charts: list[Path], out_path: Path) -> Path:
    with PdfPages(out_path) as pdf:
        fig = plt.figure(figsize=(8.27, 11.69))  # A4
        fig.text(0.08, 0.95, "DataPilot report", fontsize=18, weight="bold", va="top")
        fig.text(0.08, 0.90, answer, fontsize=10, va="top", family="monospace", wrap=True)
        pdf.savefig(fig)
        plt.close(fig)
        for c in charts:
            fig = plt.figure(figsize=(8.27, 11.69))
            ax = fig.add_axes([0.05, 0.25, 0.9, 0.6])
            ax.imshow(mpimg.imread(c))
            ax.axis("off")
            ax.set_title(c.name)
            pdf.savefig(fig)
            plt.close(fig)
    return out_path
