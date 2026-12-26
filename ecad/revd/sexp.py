"""Minimal S-expression reader/writer for KiCad files.

Atoms are kept as `Q` (quoted string) or plain `str` (bare word / number) so a file
survives a read -> edit -> write round trip without changing meaning.
"""
from __future__ import annotations

import re
from typing import Iterator, List, Optional, Union

Node = Union[str, list]


class Q(str):
    """A string that must be written with quotes."""


_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)
_UNESC = {"\\n": "\n", '\\"': '"', "\\\\": "\\", "\\t": "\t"}


def parse(text: str) -> list:
    stack: List[list] = [[]]
    pos = 0
    n = len(text)
    while pos < n:
        m = _TOKEN.match(text, pos)
        if not m:
            break
        pos = m.end()
        if m.group(1):
            stack.append([])
        elif m.group(2):
            done = stack.pop()
            stack[-1].append(done)
        elif m.group(3) is not None:
            stack[-1].append(Q(re.sub(r"\\.", lambda k: _UNESC.get(k.group(0), k.group(0)[1]), m.group(3))))
        elif m.group(4) is not None:
            stack[-1].append(m.group(4))
    if len(stack) != 1:
        raise ValueError("unbalanced parentheses")
    return stack[0][0]


def _atom(a: str) -> str:
    if isinstance(a, Q):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    return a


def dump(node: Node, indent: int = 0) -> str:
    if not isinstance(node, list):
        return _atom(node)
    if all(not isinstance(x, list) for x in node):
        return "\t" * indent + "(" + " ".join(_atom(x) for x in node) + ")"
    head = []
    i = 0
    while i < len(node) and not isinstance(node[i], list):
        head.append(_atom(node[i]))
        i += 1
    out = ["\t" * indent + "(" + " ".join(head)]
    for x in node[i:]:
        out.append(dump(x, indent + 1) if isinstance(x, list) else "\t" * (indent + 1) + _atom(x))
    out.append("\t" * indent + ")")
    return "\n".join(out)


def kids(node: list, tag: str) -> Iterator[list]:
    for x in node:
        if isinstance(x, list) and x and x[0] == tag:
            yield x


def kid(node: list, tag: str) -> Optional[list]:
    return next(kids(node, tag), None)


def walk(node: list, tag: str) -> Iterator[list]:
    for x in node:
        if isinstance(x, list) and x:
            if x[0] == tag:
                yield x
            yield from walk(x, tag)
