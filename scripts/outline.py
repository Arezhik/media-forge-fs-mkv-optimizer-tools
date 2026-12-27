#!/usr/bin/env python3
"""Print sorted function ranges for a C or H file.

Each line is ``start-end | name`` with inclusive line numbers, ordered by
start line, end line, then name. Universal Ctags is used only when
``ctags --version`` reports Universal Ctags. Any other ctags, a failure, or
a result with no functions falls back to the Python scanner. ``--no-ctags``
forces that scanner.
"""

import json
import os
import subprocess
import sys

EXCLUDED = {
    "if",
    "for",
    "while",
    "switch",
    "sizeof",
    "return",
    "typeof",
    "__typeof__",
    "__typeof",
    "_Generic",
    "_Alignof",
    "alignof",
    "alignas",
    "_Alignas",
    "do",
    "else",
    "goto",
    "break",
    "continue",
    "case",
    "default",
    "typedef",
    "struct",
    "enum",
    "union",
    "static",
    "extern",
    "register",
    "inline",
    "__inline",
    "__inline__",
    "const",
    "volatile",
    "signed",
    "unsigned",
    "void",
    "int",
    "char",
    "short",
    "long",
    "float",
    "double",
    "_Bool",
    "bool",
    "_Complex",
    "_Imaginary",
    "restrict",
    "__restrict",
    "__restrict__",
    "_Noreturn",
    "_Static_assert",
    "_Thread_local",
    "auto",
}

SPEC_SKIP = {
    "*",
    "&",
    "(",
    ")",
    "const",
    "volatile",
    "restrict",
    "__restrict",
    "__restrict__",
    "__const",
    "__volatile",
}

STRING_PREFIXES = {"L", "u", "U", "u8"}


class Signature(object):
    def __init__(self, name, line, end):
        self.name = name
        self.line = line
        self.end = end


def _skip_line_continuation(text, i, n, line):
    if i + 1 < n and text[i] == "\\" and text[i + 1] == "\n":
        return i + 2, line + 1, True
    return i, line, False


def _skip_string(text, i, n, line, quote):
    while i < n:
        i, line, continued = _skip_line_continuation(text, i, n, line)
        if continued:
            continue
        ch = text[i]
        if ch == "\\":
            i += 1
            if i < n:
                if text[i] == "\n":
                    line += 1
                i += 1
            continue
        if ch == "\n":
            return i, line
        if ch == quote:
            return i + 1, line
        i += 1
    return i, line


def _skip_preprocessor(text, i, n, line):
    while i < n:
        ch = text[i]
        if ch == "\\" and i + 1 < n and text[i + 1] == "\n":
            i += 2
            line += 1
            continue
        if ch == "\n":
            return i + 1, line + 1
        i += 1
    return i, line


def lex(text):
    """Tokenize C, hiding comments, literals, and preprocessor lines."""
    tokens = []
    n = len(text)
    i = 0
    line = 1
    at_line_start = True
    while i < n:
        ch = text[i]
        if ch == "\n":
            line += 1
            i += 1
            at_line_start = True
            continue
        if ch in " \t\r\v\f":
            i += 1
            continue
        if ch == "\\" and i + 1 < n and text[i + 1] == "\n":
            i += 2
            line += 1
            continue
        if at_line_start and ch == "#":
            i, line = _skip_preprocessor(text, i, n, line)
            at_line_start = True
            continue
        at_line_start = False
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            i += 2
            while i < n and text[i] != "\n":
                if text[i] == "\\" and i + 1 < n and text[i + 1] == "\n":
                    i += 2
                    line += 1
                    continue
                i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                if text[i] == "\n":
                    line += 1
                i += 1
            i = min(n, i + 2)
            continue
        if ch in "\"'":
            i, line = _skip_string(text, i + 1, n, line, ch)
            continue
        if ch.isalpha() or ch == "_":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] == "_"):
                j += 1
            word = text[i:j]
            if word in STRING_PREFIXES and j < n and text[j] in "\"'":
                i, line = _skip_string(text, j + 1, n, line, text[j])
                continue
            tokens.append(("id", word, line))
            i = j
            continue
        if ch.isdigit():
            i += 1
            while i < n and (text[i].isalnum() or text[i] in "._"):
                i += 1
            continue
        if ch in "(){};=*[]&":
            tokens.append(("sym", ch, line))
            i += 1
            continue
        i += 1
    return tokens


def _has_specifier(tokens, name_index, region_start):
    k = name_index - 1
    while k >= region_start and tokens[k][1] in SPEC_SKIP:
        k -= 1
    if k < region_start:
        return False
    return tokens[k][0] == "id"


def _try_signature(tokens, start):
    paren = 0
    name = None
    name_line = None
    j = start
    limit = len(tokens)
    while j < limit:
        kind, value, line = tokens[j]
        if paren == 0 and value in (";", "{", "=", "}"):
            return None
        if value == "(":
            if (
                paren == 0
                and j > 0
                and tokens[j - 1][0] == "id"
                and tokens[j - 1][1] not in EXCLUDED
                and _has_specifier(tokens, j - 1, start)
            ):
                name = tokens[j - 1][1]
                name_line = tokens[j - 1][2]
            paren += 1
        elif value == ")":
            if paren == 0:
                return None
            paren -= 1
            if paren == 0 and name is not None:
                return Signature(name, name_line, j + 1)
        j += 1
    return None


def _skip_balanced(tokens, open_i, open_ch, close_ch):
    depth = 0
    k = open_i
    while k < len(tokens):
        value = tokens[k][1]
        if value == open_ch:
            depth += 1
        elif value == close_ch:
            depth -= 1
            if depth == 0:
                return k + 1
        k += 1
    return len(tokens)


def _extend_chain(tokens, first):
    """Attach sibling signatures that share one body.

    ``#if`` / ``#else`` entry points such as ``wmain`` and ``main`` are both
    real definitions. The preprocessor keeps one of them, then one ``{``.
    """
    chain = [first]
    j = first.end
    while j < len(tokens) and len(chain) < 4:
        value = tokens[j][1]
        if value == "{":
            return chain, j
        if value in (";", "=", "}"):
            return None
        if value == "(":
            j = _skip_balanced(tokens, j, "(", ")")
            continue
        if value == "[":
            j = _skip_balanced(tokens, j, "[", "]")
            continue
        if (
            tokens[j][0] == "id"
            and j + 1 < len(tokens)
            and tokens[j + 1][1] == "("
        ):
            j = _skip_balanced(tokens, j + 1, "(", ")")
            continue
        nxt = _try_signature(tokens, j)
        if nxt is None or nxt.end <= j:
            return None
        chain.append(nxt)
        j = nxt.end
    return None


def scan_text(text):
    tokens = lex(text)
    funcs = []
    i = 0
    n = len(tokens)
    while i < n:
        value = tokens[i][1]
        if value == "{":
            nxt = _skip_balanced(tokens, i, "{", "}")
            i = nxt if nxt > i else i + 1
            continue
        if tokens[i][0] != "id":
            i += 1
            continue
        sig = _try_signature(tokens, i)
        if sig is None or sig.end <= i:
            i += 1
            continue
        found = _extend_chain(tokens, sig)
        if found is None:
            i += 1
            continue
        chain, body = found
        end_at = _skip_balanced(tokens, body, "{", "}")
        if end_at <= body:
            i += 1
            continue
        end_line = tokens[end_at - 1][2]
        for item in chain:
            funcs.append((item.line, end_line, item.name))
        i = end_at
    return funcs


def _read_text(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _universal_ctags():
    try:
        proc = subprocess.run(
            ["ctags", "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    blob = (proc.stdout or "") + "\n" + (proc.stderr or "")
    return "Universal Ctags" in blob


def _ctags_functions(path):
    command = [
        "ctags",
        "--output-format=json",
        "--fields=+ne",
        "--c-kinds=f",
        "-f",
        "-",
        "--",
        path,
    ]
    try:
        proc = subprocess.run(
            command,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    funcs = []
    for raw in proc.stdout.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if obj.get("_type") not in (None, "tag"):
            continue
        if obj.get("kind") not in ("function", "f"):
            continue
        name = obj.get("name")
        if not isinstance(name, str) or not name:
            continue
        try:
            start = int(obj.get("line"))
        except (TypeError, ValueError):
            continue
        end = obj.get("end")
        end_no = None
        if end is not None and end != "":
            try:
                end_no = int(end)
            except (TypeError, ValueError):
                end_no = None
        funcs.append((start, end_no, name))
    if not funcs:
        return None
    return funcs


def _fill_missing_ends(funcs, py_funcs):
    by_key = {(name, start): end for start, end, name in py_funcs}
    by_name = {}
    for start, end, name in py_funcs:
        by_name.setdefault(name, []).append((start, end))
    filled = []
    for start, end, name in funcs:
        if end is None or end <= 0:
            end = by_key.get((name, start))
            if end is None:
                cands = by_name.get(name, [])
                if len(cands) == 1:
                    end = cands[0][1]
                elif cands:
                    best = min(cands, key=lambda item: abs(item[0] - start))
                    end = best[1]
            if end is None:
                end = start
        filled.append((start, end, name))
    return filled


def outline(path, no_ctags):
    text = _read_text(path)
    py_funcs = scan_text(text)
    funcs = py_funcs
    if not no_ctags and _universal_ctags():
        tagged = _ctags_functions(path)
        if tagged is not None:
            funcs = _fill_missing_ends(tagged, py_funcs)
    funcs.sort(key=lambda item: (item[0], item[1], item[2]))
    return funcs


def _usage():
    sys.stderr.write("usage: outline.py [--no-ctags] <file.c|file.h>\n")


def main(argv):
    no_ctags = False
    files = []
    for arg in argv[1:]:
        if arg == "--no-ctags":
            no_ctags = True
        elif arg.startswith("-") and arg != "-":
            sys.stderr.write("outline.py: unknown option: %s\n" % arg)
            return 2
        else:
            files.append(arg)
    if len(files) != 1:
        _usage()
        return 2
    path = files[0]
    if not os.path.isfile(path):
        sys.stderr.write("outline.py: %s: No such file or directory\n" % path)
        return 1
    ext = os.path.splitext(path)[1]
    if ext not in (".c", ".h"):
        sys.stderr.write("outline.py: %s: expected a .c or .h file\n" % path)
        return 2
    try:
        funcs = outline(path, no_ctags)
    except OSError as exc:
        sys.stderr.write("outline.py: %s: %s\n" % (path, exc.strerror or exc))
        return 1
    sys.stdout.write("".join("%d-%d | %s\n" % item for item in funcs))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
