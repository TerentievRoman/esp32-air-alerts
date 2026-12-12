"""Minimal KiCad s-expression parser/serialiser. Atoms are str, quoted strings are Str."""


class Str(str):
    """A quoted string (kept distinct from bare atoms so dump() can re-quote it)."""
    __slots__ = ()

    def __repr__(self):
        return f'Str({str.__repr__(self)})'


def parse(text: str):
    pos = 0
    n = len(text)
    stack = [[]]
    while pos < n:
        c = text[pos]
        if c.isspace():
            pos += 1
        elif c == '(':
            stack.append([])
            pos += 1
        elif c == ')':
            node = stack.pop()
            stack[-1].append(node)
            pos += 1
        elif c == '"':
            pos += 1
            out = []
            while text[pos] != '"':
                if text[pos] == '\\':
                    pos += 1
                    esc = text[pos]
                    out.append({'n': '\n', 't': '\t'}.get(esc, esc))
                else:
                    out.append(text[pos])
                pos += 1
            pos += 1
            stack[-1].append(Str(''.join(out)))
        else:
            start = pos
            while pos < n and not text[pos].isspace() and text[pos] not in '()':
                pos += 1
            stack[-1].append(text[start:pos])
    if len(stack) != 1 or len(stack[0]) != 1:
        raise ValueError('unbalanced s-expression')
    return stack[0][0]


def _quote(s: str) -> str:
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'


def _atom(a) -> str:
    if isinstance(a, Str):
        return _quote(a)
    if isinstance(a, float):
        return f'{a:.6f}'.rstrip('0').rstrip('.')
    return str(a)


def dump(node, level: int = 0) -> str:
    """KiCad-style layout: a list with nested lists breaks lines, leaf lists stay inline."""
    tab = '\t' * level
    if not any(isinstance(x, list) for x in node):
        return tab + '(' + ' '.join(_atom(x) for x in node) + ')\n'
    head = [x for x in node if not isinstance(x, list)]
    out = tab + '(' + ' '.join(_atom(x) for x in head) + '\n'
    for x in node:
        if isinstance(x, list):
            out += dump(x, level + 1)
    return out + tab + ')\n'
