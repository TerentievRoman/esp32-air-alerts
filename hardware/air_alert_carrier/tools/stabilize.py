"""Робить збережені pcbnew файли детермінованими: pcbnew роздає випадкові UUID і сортує елементи за ними,
тому кожна генерація дає великий diff. Тут елементи сортуються за змістом, а UUID призначаються
за позицією (uuid5), тож однаковий дизайн = однаковий файл."""
import sys
import uuid

from tools import sexp

NS = uuid.UUID('3b4e9d2a-7c61-4f0e-9a8d-5e2f1c0b7a66')


def _has_uuid(node):
    return isinstance(node, list) and any(isinstance(x, list) and x and x[0] == 'uuid' for x in node)


def _content_key(node):
    """Текстовий ключ сортування без uuid-ів (рекурсивно)."""
    if not isinstance(node, list):
        return sexp._atom(node)
    return '(' + ' '.join(_content_key(x) for x in node if not (isinstance(x, list) and x and x[0] == 'uuid')) + ')'


def _sort_children(node):
    """Сортує дочірні списки з uuid у межах їх групи (за головою), решту лишає на місці."""
    if not isinstance(node, list):
        return
    for x in node:
        _sort_children(x)
    groups = {}
    for x in node:
        if _has_uuid(x):
            groups.setdefault(x[0], []).append(x)
    sorted_groups = {h: sorted(v, key=_content_key) for h, v in groups.items()}
    out = []
    for x in node:
        if _has_uuid(x):
            out.append(sorted_groups[x[0]].pop(0))
        else:
            out.append(x)
    node[:] = out


def _rotate_polygons(node):
    """Заливка зон: pcbnew починає полігон з довільної вершини. Починаємо з найменшої (x, y)."""
    if not isinstance(node, list):
        return
    if node and node[0] in ('filled_polygon', 'polygon'):
        for pts in node:
            if isinstance(pts, list) and pts and pts[0] == 'pts':
                xy = [p for p in pts[1:] if isinstance(p, list) and p and p[0] == 'xy']
                if xy and len(xy) == len(pts) - 1:
                    i = min(range(len(xy)), key=lambda k: (float(xy[k][1]), float(xy[k][2])))
                    pts[1:] = xy[i:] + xy[:i]
    for x in node:
        _rotate_polygons(x)


def _assign_uuids(node, counter):
    if not isinstance(node, list):
        return
    for x in node:
        if isinstance(x, list) and x and x[0] == 'uuid':
            x[1] = sexp.Str(str(uuid.uuid5(NS, str(counter[0]))))
            counter[0] += 1
        else:
            _assign_uuids(x, counter)


def stabilize_text(text: str) -> str:
    tree = sexp.parse(text)
    _rotate_polygons(tree)
    _sort_children(tree)
    _assign_uuids(tree, [0])
    return sexp.dump(tree)


def stabilize_file(path: str):
    with open(path) as f:
        text = f.read()
    with open(path, 'w') as f:
        f.write(stabilize_text(text))


if __name__ == '__main__':
    for p in sys.argv[1:]:
        stabilize_file(p)
