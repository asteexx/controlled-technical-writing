"""The number of words in a sentence, and references such as "F12" that are not words."""

from __future__ import annotations

import re

UNITS = set(
    """ms s sec min h hr hrs d % kb mb gb tb pb kib mib gib tib b px em rem pt hz khz mhz ghz mm cm m km kg g
    °c °f rpm rps qps kbps mbps gbps""".split()
)
# A reference in a diagram label: F189, S01, INC-1042. Two or more digits, so that "S3" or "EC2" is not a reference.
LABEL_REFERENCE_RE = re.compile(r"(?<![\w-])[A-Z]{1,5}-?\d{2,}[A-Za-z]?(?![\w])")
REFERENCE_TOKEN_RE = re.compile(r"[A-Z]{1,5}-?\d+[A-Za-z]?(?:[–-][A-Z]{0,5}-?\d+[A-Za-z]?)?|to|and|[–-]")


def strip_references(text: str) -> str:
    """Remove each group in parentheses that holds only references, for example "(F044, F091)" or "(S01; C16)".

    References help the reader check a claim. They do not add reading load, so the cell and edge-label limits
    do not count them.
    """

    def replace(match: re.Match[str]) -> str:
        tokens = [token for token in re.split(r"[\s,;]+", match.group(1)) if token]
        if tokens and any(re.search(r"\d", t) for t in tokens) and all(REFERENCE_TOKEN_RE.fullmatch(t) for t in tokens):
            return " "
        return match.group(0)

    return re.sub(r"\(([^()]*)\)", replace, text)


def has_label_reference(text: str, bare: bool = True) -> bool:
    """True if a diagram label holds a reference, for example "mother of (F189)" or "killed F157".

    With bare=False, only references in parentheses count. A box can have an identifier as its name, for example "INC-1042".
    """
    if strip_references(text) != text:
        return True
    return bare and LABEL_REFERENCE_RE.search(text) is not None


def count_words(text: str) -> int:
    tokens = [token for token in text.split() if re.search(r"\w", token)]
    count = 0
    skip = False
    for index, token in enumerate(tokens):
        if skip:
            skip = False
            continue
        count += 1
        if re.fullmatch(r"[\d.,]+%?", token) and index + 1 < len(tokens):
            if tokens[index + 1].lower().strip(".,;:") in UNITS:
                skip = True
    return count


def split_parentheses(text: str) -> tuple[str, list[str]]:
    outer = []
    inner: list[str] = []
    depth = 0
    current = []
    for char in text:
        if char == "(":
            if depth == 0:
                current = []
                outer.append(" P ")
            else:
                current.append(char)
            depth += 1
        elif char == ")" and depth > 0:
            depth -= 1
            if depth == 0:
                inner.append("".join(current))
            else:
                current.append(char)
        elif depth > 0:
            current.append(char)
        else:
            outer.append(char)
    if depth > 0:
        outer.append("".join(current))
    return "".join(outer), inner
