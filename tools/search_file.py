"""Tool: search text in project files."""
from tools import ToolError, read_text, safe_path, walk_files

MAX_RESULTS = 50


def search_file(text):
    """Find lines that contain the text (not case sensitive). Also matches file names."""
    needle = text.strip().lower()
    if not needle:
        raise ToolError("Nothing to search for.")

    results = []
    for rel in walk_files():
        if needle in rel.lower():
            results.append(f"{rel}  (file name match)")
        try:
            lines = read_text(safe_path(rel)).splitlines()
        except (ToolError, OSError):
            continue  # skip big, binary or unreadable files
        for number, line in enumerate(lines, 1):
            if needle in line.lower():
                results.append(f"{rel}:{number}: {line.strip()[:150]}")
        if len(results) >= MAX_RESULTS:
            break

    if not results:
        return f"No match for: {text}"
    return "\n".join(results[:MAX_RESULTS])
