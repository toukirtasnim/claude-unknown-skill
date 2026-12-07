"""Hand-rolled SKILL.md frontmatter parser.

Python's standard library has no YAML parser, so this module parses the
small documented subset this tool needs — the keys named in the spec —
and treats anything it cannot parse as "unparseable frontmatter", which is
itself a frontmatter failure. It is deliberately not a general YAML
parser:

- Top level is parsed strictly: a non-blank, non-comment line with no
  colon, a list item with no parent key, or a tab-indented line is
  unparseable.
- Nested content is parsed only one level deep (the list/map children of
  a top-level key, which is all the documented keys need). Anything deeper
  — e.g. a real SKILL.md `hooks:` block with matchers nested inside it —
  is skipped, not rejected, so real-world files do not false-positive.
  Indented continuation lines (block scalars, wrapped values) are folded
  into the previous value.

Documented keys and forms:
  name: <scalar>                     (quoted or unquoted)
  user-invocable: <bool>
  disable-model-invocation: <bool>
  skillOverrides:                    (nested map, skill name -> "off")
    <skill>: "off"
  paths: <scalar> |                  (scalar or simple list)
    - <path>
    - <path>
"""

import re


class Frontmatter(object):
    """Result of parsing one SKILL.md frontmatter block."""

    def __init__(self):
        self.opening_ok = False        # line 1 is exactly ---
        self.closing_index = None      # 0-based index of the closing --- line
        self.fields = {}               # key -> str | list[str] | dict[str, str]
        self.line_numbers = {}         # key -> 1-based line number of the key
        self.value_lines = {}          # (key, subkey) -> 1-based line number
        self.unparseable = None        # (1-based line number, line text) or None

    @property
    def has_block(self):
        return self.opening_ok and self.closing_index is not None


_BOOL_WORDS = {"true": True, "false": False,
               "yes": True, "no": False, "on": True, "off": False}

_KEY_RE = re.compile(r"^([A-Za-z0-9_.-]+):(.*)$")


def _strip_quotes(value):
    """Remove one pair of matching single or double quotes."""
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def as_bool(value):
    """Interpret a frontmatter scalar as a boolean, or None if not boolean."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return _BOOL_WORDS.get(value.strip().strip("'\"").lower())
    return None


def parse_frontmatter(text):
    """Parse the frontmatter block of a SKILL.md file's text.

    Returns a Frontmatter. Never raises on malformed input — malformed
    input is reported through opening_ok / closing_index / unparseable.
    """
    result = Frontmatter()
    lines = text.splitlines()
    if not lines:
        return result
    if lines[0] != "---":
        return result
    result.opening_ok = True

    # Find the closing --- (a line whose stripped content is exactly ---).
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            result.closing_index = i
            break
    if result.closing_index is None:
        return result

    block = lines[1:result.closing_index]
    current_key = None       # top-level key whose nested block we are in
    current_kind = None      # "list" | "map" | None
    child_indent = None      # indent (spaces) of the nested block's children
    current_subkey = None    # last subkey seen inside a map block

    for offset, raw in enumerate(block):
        lineno = offset + 2  # 1-based line number in the file
        if result.unparseable is not None:
            break
        if raw == "" or raw.strip() == "":
            continue
        if raw.lstrip().startswith("#"):
            continue
        if "\t" in raw[:len(raw) - len(raw.lstrip())]:
            # Tab anywhere in the leading whitespace: illegal in YAML.
            result.unparseable = (lineno, raw)
            break
        indent = len(raw) - len(raw.lstrip(" "))
        stripped = raw.strip()

        if indent == 0:
            if stripped.startswith("- "):
                # List item with no parent key.
                result.unparseable = (lineno, raw)
                break
            match = _KEY_RE.match(stripped)
            if not match:
                result.unparseable = (lineno, raw)
                break
            key, value = match.group(1), match.group(2).strip()
            result.line_numbers[key] = lineno
            current_key = key
            current_kind = None
            child_indent = None
            current_subkey = None
            if value == "":
                # Nested block (list or map) follows.
                result.fields[key] = None
            else:
                result.fields[key] = _strip_quotes(value)
            continue

        # Indented line: belongs to the current top-level key's block.
        if current_key is None:
            result.unparseable = (lineno, raw)
            break
        if child_indent is None:
            child_indent = indent
        if indent > child_indent:
            # Deeper than the block's children: nested content of a child
            # (e.g. matchers inside a hooks: entry). Skip it.
            continue
        if indent < child_indent:
            # Dedented back toward the top level without a new key: a
            # stray indented line. Treat as unparseable.
            result.unparseable = (lineno, raw)
            break
        if stripped.startswith("- "):
            item = _strip_quotes(stripped[2:].strip())
            if current_kind is None:
                current_kind = "list"
                result.fields[current_key] = []
            if current_kind != "list":
                result.unparseable = (lineno, raw)
                break
            result.fields[current_key].append(item)
            current_subkey = None
            continue
        sub = _KEY_RE.match(stripped)
        if sub:
            subkey, subvalue = sub.group(1), sub.group(2).strip()
            if current_kind is None:
                current_kind = "map"
                result.fields[current_key] = {}
            if current_kind != "map":
                result.unparseable = (lineno, raw)
                break
            result.fields[current_key][subkey] = _strip_quotes(subvalue)
            result.value_lines[(current_key, subkey)] = lineno
            current_subkey = subkey
            continue
        # Indented continuation line (block scalar / wrapped value):
        # fold into the previous value instead of failing.
        if current_kind == "map" and current_subkey is not None:
            prev = result.fields[current_key][current_subkey]
            result.fields[current_key][current_subkey] = prev + " " + stripped
        elif current_kind is None and isinstance(
                result.fields.get(current_key), str):
            result.fields[current_key] += " " + stripped
        elif current_kind == "list" and result.fields.get(current_key):
            result.fields[current_key][-1] += " " + stripped
        else:
            result.unparseable = (lineno, raw)
            break

    # A key left as None had an empty nested block (e.g. "paths:" with
    # nothing under it): normalise to an empty list.
    for key, value in list(result.fields.items()):
        if value is None:
            result.fields[key] = []

    return result
