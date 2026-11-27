"""A readable line diff for the review screen."""
import difflib


def line_diff(old: str, new: str, context: int = 2) -> list[dict]:
    """[{'kind': 'ctx'|'del'|'add'|'gap', 'text': ...}], unchanged runs collapsed to `context` lines."""
    a = (old or "").splitlines()
    b = (new or "").splitlines()
    rows: list[dict] = []
    matcher = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    for index, group in enumerate(matcher.get_grouped_opcodes(context)):
        first_line = group[0][1]
        if index > 0 or first_line > 0:
            rows.append({"kind": "gap", "text": "অপরিবর্তিত লাইন"})
        for tag, i1, i2, j1, j2 in group:
            if tag == "equal":
                rows += [{"kind": "ctx", "text": t} for t in a[i1:i2]]
            else:
                rows += [{"kind": "del", "text": t} for t in a[i1:i2]]
                rows += [{"kind": "add", "text": t} for t in b[j1:j2]]
    return rows


def has_changes(old: str, new: str) -> bool:
    return (old or "").strip() != (new or "").strip()
