"""Reads the plain-SQL migration files."""


def statements(sql: str) -> list[str]:
    """Split on semicolons, but not inside a $$ function body or a comment."""
    out, current, in_body = [], [], False
    for line in sql.splitlines():
        code = line.split("--", 1)[0].rstrip() if not in_body else line
        if not code.strip():
            continue
        if code.count("$$") % 2:
            in_body = not in_body
        current.append(code)
        if not in_body and code.endswith(";"):
            out.append("\n".join(current))
            current = []
    if current:
        raise ValueError(f"unfinished statement: {current[0]}")
    return out
