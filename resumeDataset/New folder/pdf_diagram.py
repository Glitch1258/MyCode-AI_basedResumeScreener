from collections import Counter
from pathlib import Path
from pypdf import PdfReader
from pypdf.errors import PdfReadError


def escape_latex(text: str) -> str:
    """Escape special LaTeX characters in labels or titles."""
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    for char, escaped in replacements.items():
        text = text.replace(char, escaped)
    return text


def collect_page_counts(folder_path: str) -> Counter[int]:
    """Read page counts for every PDF in folder_path."""
    folder = Path(folder_path)
    if not folder.is_dir():
        raise NotADirectoryError(f"Folder not found: {folder_path}")

    counts: Counter[int] = Counter()
    for entry in sorted(folder.iterdir(), key=lambda p: p.name.lower()):
        if entry.is_file() and entry.suffix.lower() == ".pdf":
            try:
                reader = PdfReader(str(entry))
                counts[len(reader.pages)] += 1
            except (PdfReadError, Exception) as exc:
                print(f"% Warning: Could not read '{entry.name}': {exc}", flush=True)
    return counts


def generate_pages_bargraph_latex(page_counts: Counter[int]) -> str:
    """Generate LaTeX pgfplots bar graph for Number of Resumes vs. Number of Pages."""
    if not page_counts:
        return "% No readable PDF resumes found in the specified folder.\n"

    sorted_pages = sorted(page_counts.keys())
    counts = [page_counts[p] for p in sorted_pages]
    max_y = max(counts, default=1) or 1
    y_upper = max(max_y + 1, 2)

    xtick_indices = ", ".join(str(i) for i in range(len(sorted_pages)))
    xticklabels = ", ".join(
        f"{{{p} {'page' if p == 1 else 'pages'}}}" for p in sorted_pages
    )
    coords = " ".join(f"({i}, {cnt})" for i, cnt in enumerate(counts))

    return "\n".join(
        [
            r"\documentclass[border=10pt]{standalone}",
            r"\usepackage{pgfplots}",
            r"\pgfplotsset{compat=1.18}",
            r"\begin{document}",
            r"\begin{tikzpicture}",
            r"\begin{axis}[",
            r"  title={Number of Resumes vs. Number of Pages},",
            r"  xlabel={Number of Pages},",
            r"  ylabel={Number of Resumes},",
            r"  ybar,",
            r"  bar width=24pt,",
            f"  ymin=0, ymax={y_upper},",
            r"  ytick distance=1,",
            f"  xtick={{{xtick_indices}}},",
            f"  xticklabels={{{xticklabels}}},",
            r"  nodes near coords,",
            r"  every node near coord/.append style={font=\small\bfseries},",
            r"  width=12cm, height=6.5cm,",
            r"  ymajorgrids=true, grid style=dashed,",
            r"]",
            f"\\addplot[fill=blue!55!white, draw=black] coordinates {{{coords}}};",
            r"\end{axis}",
            r"\end{tikzpicture}",
            r"\end{document}",
        ]
    )


if __name__ == "__main__":
    target_folder = r"."  # Change to your resumes folder path
    counts_by_page = collect_page_counts(target_folder)
    print(generate_pages_bargraph_latex(counts_by_page))