# -*- coding: utf-8 -*-
"""NitroPoly's operations. Each acts on Maya's selection and takes its settings as arguments.

Ported from NitroPoly 3.0 (srivignesh35.github.io/nitropoly) to maya.cmds and
maya.api.OpenMaya. Operations raise UserError for a selection they can't work on.
"""

import collections
import contextlib
import functools
import re

import maya.api.OpenMaya as om2
import maya.api.OpenMayaUI as omui2
import maya.cmds as cmds
import maya.mel as mel

SEL_OBJECT, SEL_VERTEX, SEL_EDGE, SEL_FACE = 12, 31, 32, 34

_INDEX = re.compile(r"\[(\d+)\]")


class UserError(Exception):
    """Something the artist can fix, such as the wrong selection."""


# ------------------------------------------------------------------------------ helpers


def _selected():
    return cmds.ls(selection=True, flatten=True) or []


def _filter(mask):
    return cmds.filterExpand(selectionMask=mask, expand=True)


def _require(mask, message):
    found = _filter(mask)
    if not found:
        raise UserError(message)
    return found


def _flat(components):
    if not components:
        return []
    return cmds.ls(components, flatten=True) or []


def _convert(components, **flags):
    """polyListComponentConversion, flattened; [] for nothing."""
    if not components:
        return []
    return _flat(cmds.polyListComponentConversion(components, **flags))


def _select(components):
    if components:
        cmds.select(components, replace=True)
    else:
        cmds.select(clear=True)


def _deselect(components):
    if components:
        cmds.select(components, deselect=True)


def _index(component):
    return int(_INDEX.search(component).group(1))


def _node(component):
    return component.split(".")[0]


def _transform():
    """The object of the last selected item, as ls names it; None with nothing selected."""
    objects = cmds.ls(selection=True, objectsOnly=True, long=True)
    if not objects:
        return None
    node = objects[-1]
    if cmds.objectType(node, isAType="shape"):
        node = cmds.listRelatives(node, parent=True, fullPath=True)[0]
    return cmds.ls(node)[0]


def _count(node, kind):
    flag = {"vtx": "vertex", "e": "edge", "f": "face"}[kind]
    return cmds.polyEvaluate(node, **{flag: True})


def _added(node, kind, before):
    """The components of `kind` the mesh gained since it had `before` of them."""
    after = _count(node, kind)
    if after <= before:
        return []
    return _flat("{}.{}[{}:{}]".format(node, kind, before, after - 1))


def _component_mode(node, kind):
    if node:
        mel.eval("resetPolySelectConstraint;")
        mel.eval('doMenuComponentSelection("{}", "{}");'.format(node, kind))


def _pos(component):
    return om2.MVector(*cmds.pointPosition(component, world=True))


def _move(component, vector):
    cmds.move(vector.x, vector.y, vector.z, component, absolute=True, worldSpace=True)


def _unit(vector):
    length = vector.length()
    return vector / length if length > 1e-12 else om2.MVector()


def _average(vectors):
    return sum(vectors, om2.MVector()) / len(vectors)


def _mesh(node):
    selection = om2.MSelectionList()
    selection.add(node)
    path = selection.getDagPath(0)
    path.extendToShape()
    return om2.MFnMesh(path)


def _edge_ends(edge):
    """The edge's two vertices; polySplit measures along the edge from the first."""
    node = _node(edge)
    start, end = _mesh(node).getEdgeVertices(_index(edge))
    return "{}.vtx[{}]".format(node, start), "{}.vtx[{}]".format(node, end)


def _soften(edges):
    if edges:
        cmds.polySoftEdge(edges, angle=180, constructionHistory=False)
        _select(edges)


@contextlib.contextmanager
def _centimetres():
    unit = cmds.currentUnit(query=True, linear=True)
    cmds.currentUnit(linear="cm")
    try:
        yield
    finally:
        cmds.currentUnit(linear=unit)


def _in_centimetres(func):
    """Run with the working unit set to cm, so distances mean the same in every scene."""
    @functools.wraps(func)
    def run(*args, **kwargs):
        with _centimetres():
            return func(*args, **kwargs)
    return run


def _edge_groups(edges):
    """The selected edges split into connected runs, each a list of edge names."""
    by_node = collections.OrderedDict()
    for edge in edges:
        by_node.setdefault(_node(edge), []).append(_index(edge))
    groups = []
    for node, indices in by_node.items():
        mesh = _mesh(node)
        ends = collections.OrderedDict((i, list(mesh.getEdgeVertices(i))) for i in indices)
        while ends:
            first, first_ends = ends.popitem()
            group = [first]
            for side, vertex in enumerate(first_ends):
                current = vertex
                while True:
                    following = [i for i, pair in ends.items() if current in pair]
                    if len(following) != 1:
                        break
                    edge = following[0]
                    if side == 0:
                        group.append(edge)
                    else:
                        group.insert(0, edge)
                    current = [v for v in ends.pop(edge) if v != current][0]
            groups.append(["{}.e[{}]".format(node, i) for i in group])
    return groups


def _ordered_chain(edges):
    """(edges, vertices, closed) of one run of edges, walked from one end to the other.

    An open run of n edges has n + 1 vertices; a closed loop starts anywhere and lists
    each vertex once.
    """
    node = _node(edges[0])
    mesh = _mesh(node)
    ends = dict((_index(e), mesh.getEdgeVertices(_index(e))) for e in edges)
    at_vertex = collections.defaultdict(list)
    for edge in sorted(ends):
        for vertex in ends[edge]:
            at_vertex[vertex].append(edge)
    tips = [v for v, touching in at_vertex.items() if len(touching) == 1]
    current = tips[0] if tips else ends[min(ends)][0]
    vertices, ordered, left = [current], [], set(ends)
    while True:
        following = [e for e in at_vertex[current] if e in left]
        if not following:
            break
        edge = following[0]
        left.discard(edge)
        ordered.append(edge)
        a, b = ends[edge]
        current = b if a == current else a
        vertices.append(current)
    closed = not tips and len(vertices) > 1 and vertices[-1] == vertices[0]
    if closed:
        vertices.pop()
    return (["{}.e[{}]".format(node, e) for e in ordered],
            ["{}.vtx[{}]".format(node, v) for v in vertices], closed)


def _planes_meet(n1, d1, n2, d2, n3, d3):
    """The point on the three planes n . x = d, or None when they don't meet in one."""
    det = n1 * (n2 ^ n3)
    if abs(det) < 1e-12:
        return None
    return ((n2 ^ n3) * d1 + (n3 ^ n1) * d2 + (n1 ^ n2) * d3) / det


def _closest_vertex(vertex, within):
    """The mesh's vertex nearest `vertex`, if closer than `within` cm; else None."""
    node = _node(vertex)
    index = _index(vertex)
    points = _mesh(node).getPoints(om2.MSpace.kWorld)
    target = points[index]
    best, best_distance = None, within
    for i in range(len(points)):
        if i == index:
            continue
        distance = points[i].distanceTo(target)
        if distance < best_distance:
            best, best_distance = i, distance
    return None if best is None else "{}.vtx[{}]".format(node, best)


def _flatten_onto(vertices, points, centre, normal):
    for vertex, point in zip(vertices, points):
        _move(vertex, point - normal * ((point - centre) * normal))


# ------------------------------------------------------------------------------ selection


def grow_loop():
    _require(SEL_EDGE, "Select edges first.")
    first = _selected()
    mel.eval('polySelectEdgesEveryN "edgeLoopOrBorder" 1;')
    loop = _selected()
    around = _convert(_convert(first, toVertex=True), fromVertex=True, toEdge=True)
    _select(list(set(around) & set(loop)))


def shrink_loop():
    _require(SEL_EDGE, "Select edges first.")
    first = _selected()
    if len(first) < 3:
        raise UserError("Select three or more edges in a loop.")
    mel.eval("ConvertSelectionToVertexPerimeter;")
    edges = _convert(_selected(), toEdge=True)
    _component_mode(_transform(), "edge")
    _select(list(set(first) - set(edges)))
    for edge in first:
        faces = _convert(_convert(edge, fromEdge=True, toVertex=True), fromVertex=True, toFace=True)
        if len(faces) == 4:
            _deselect([edge])


def _grow_ring_of(first):
    mel.eval('polySelectEdgesEveryN "edgeRing" 1;')
    ring = _selected()
    faces = _convert(first, fromEdge=True, toFace=True)
    edges = _convert(faces, fromFace=True, toEdge=True)
    _select(list(set(edges) & set(ring)))


def grow_ring():
    _require(SEL_EDGE, "Select edges first.")
    _grow_ring_of(_selected())


def shrink_ring():
    _require(SEL_EDGE, "Select edges first.")
    first = _selected()
    if len(first) < 3:
        raise UserError("Select three or more edges in a ring.")
    _select(_convert(first, toVertex=True))
    mel.eval("ConvertSelectionToEdgePerimeter;")
    perimeter = _selected()
    _select(list(set(first) - set(perimeter)))
    for edge in first:
        if len(_convert(edge, fromEdge=True, toFace=True)) == 1:
            _deselect([edge])


def dot_loop(skip):
    """Every (skip + 1)th edge along the loop; or, on two faces side by side, every (skip + 1)th face of their strip."""
    every = int(skip) + 1
    if _filter(SEL_EDGE):
        mel.eval('polySelectEdgesEveryN "edgeLoopOrBorder" {};'.format(every))
        return
    if not _filter(SEL_FACE):
        raise UserError("Select edges, or two faces side by side.")
    faces = _selected()
    shared = list(set(_convert(faces[0], fromFace=True, toEdge=True)) &
                  set(_convert(faces[-1], fromFace=True, toEdge=True)))
    if len(faces) != 2 or not shared:
        raise UserError("Select two faces side by side.")
    _select(shared)
    mel.eval('polySelectEdgesEveryN "edgeRing" 1;')
    ring = _selected()
    strip = _convert(ring, fromEdge=True, toFace=True)
    sides = list(set(_convert(strip, fromFace=True, toEdge=True)) - set(ring))
    if not sides:
        raise UserError("Select two faces side by side.")
    _select([sides[-1]])
    dot_loop(skip)
    picked = _convert(_selected(), fromEdge=True, toFace=True)
    _select(list(set(picked) & set(strip)))


def dot_ring(skip):
    _require(SEL_EDGE, "Select edges first.")
    mel.eval('polySelectEdgesEveryN "edgeRing" {};'.format(int(skip) + 1))


def select_hard_edges():
    selection = _selected()
    if not selection:
        raise UserError("Select an object first.")
    node = _node(selection[0])
    _select([node + ".e[0]"])
    _component_mode(node, "edge")
    mel.eval("polySelectConstraint -mode 3 -type 0x8000 -sm 1; resetPolySelectConstraint;")


def select_uv_edges():
    selection = _selected()
    if not selection:
        raise UserError("Select an object first.")
    node = _node(selection[0])
    _select([node + ".e[0]"])
    _component_mode(node, "edge")
    _select(cmds.ls(node + ".map[*]"))
    mel.eval("polySelectBorderShell 1;")
    mel.eval("PolySelectConvert 20;")
    inner = [edge for edge in _selected() if len(_convert(edge, fromEdge=True, toUV=True)) <= 2]
    _deselect(inner)
    _component_mode(node, "edge")


def point_to_point():
    _require(SEL_VERTEX, "Select two vertices.")
    selection = _selected()
    if len(selection) != 2:
        raise UserError("Select two vertices.")
    node = _transform()
    start, end = _index(selection[0]), _index(selection[1])
    _component_mode(node, "edge")
    cmds.select(clear=True)
    cmds.polySelect(node, shortestEdgePath=(start, end))


def _grow_face():
    mel.eval("ConvertSelectionToContainedEdges;")
    mel.eval("ConvertSelectionToEdges;")
    if _filter(SEL_EDGE):
        _grow_ring_of(_selected())
    mel.eval("ConvertSelectionToFaces;")


def face_fill():
    """Select the faces inside the ring of faces two selected faces span."""
    _require(SEL_FACE, "Select two faces.")
    selection = _selected()
    if len(selection) != 2:
        raise UserError("Select two faces.")
    node = _transform()
    cmds.waitCursor(state=True)
    try:
        grown_a, grown_b = [selection[0]], [selection[1]]
        meet = []
        for _ in range(100):
            _select(grown_a)
            _grow_face()
            grown_a = _selected()
            _select(grown_b)
            _grow_face()
            grown_b = _selected()
            meet = list(set(grown_a) & set(grown_b))
            if len(meet) == 2:
                break
        if len(meet) < 2:
            _select(selection)
            raise UserError("Couldn't find a ring of faces between the two.")

        border = []
        for face in selection:
            for other in meet[:2]:
                mel.eval("polySelectSp -loop {} {};".format(face, other))
                border.extend(_selected())
        border = list(set(_flat(border)))

        cmds.select(clear=True)
        start = _index(_convert(selection[0], fromFace=True, toVertex=True)[0])
        end = _index(_convert(selection[1], fromFace=True, toVertex=True)[1])
        cmds.polySelect(node, shortestEdgePath=(start, end))
        path = _convert(_selected(), fromEdge=True, toVertex=True)
        inside = list(set(path) - set(_convert(border, fromFace=True, toVertex=True)))
        seeds = list(set(_convert(inside, fromVertex=True, toFace=True)) - set(border))
        if not seeds:
            _select(border)
            return
        _select(seeds)
        for _ in range(len(border) // 4):
            mel.eval("PolySelectTraverse 1;")
            current = _selected()
            touching = set(current) & set(border)
            _select(list(set(current) - set(border)))
            if len(touching) == len(border):
                _select(list(set(current) | set(border)))
                break
    finally:
        cmds.waitCursor(state=False)


# ------------------------------------------------------------------------------ mesh


def clean_combine():
    """Combine the selected meshes into the first one, keeping its name, parent and pivot."""
    shapes = cmds.ls(selection=True, type="mesh", dag=True, noIntermediate=True)
    if not shapes or len(shapes) < 2:
        raise UserError("Select two or more meshes.")
    first = cmds.listRelatives(shapes[0], parent=True, fullPath=True)
    parent = cmds.listRelatives(first, parent=True, fullPath=True)
    if parent:
        in_world = cmds.parent(first, world=True)[0]
    else:
        in_world = first[0]
    shapes[0] = in_world
    pivot = cmds.xform(in_world, query=True, worldSpace=True, absolute=True, rotatePivot=True)
    combined = cmds.polyUnite(shapes)
    result = cmds.rename(combined[0], in_world.split("|")[-1])
    cmds.xform(result, rotatePivot=pivot)
    if parent:
        result = cmds.parent(result, parent, absolute=True)
    cmds.delete(result, constructionHistory=True, hierarchy="none")


def clean_detach():
    """Move the selected faces into a mesh of their own, beside the one they came from."""
    _require(SEL_FACE, "Select faces to detach.")
    faces = _selected()
    mesh = _node(faces[0])
    if len(faces) == _count(mesh, "f"):
        raise UserError("Select some of the faces, not all of them.")
    keep = set(face.split(".")[1] for face in faces)
    copy = cmds.duplicate(mesh, name=mesh.split("|")[-1], returnRootsOnly=True)[0]
    others = [face for face in _flat(copy + ".f[*]") if face.split(".")[1] not in keep]
    if others:
        cmds.delete(others)
    cmds.delete(faces)
    cmds.select(copy)
    cmds.xform(centerPivots=True)


def uni_connect():
    """One button that connects whatever is selected, the way the selection suggests."""
    selection = _selected()
    if _filter(SEL_OBJECT):
        mel.eval("dR_multiCutTool;")
        return

    if _filter(SEL_VERTEX):
        node = _node(selection[0])
        if len(selection) == 1:
            mel.eval("MergeVertexTool;")
        elif len(selection) == _count(node, "vtx"):
            cmds.polyMergeVertex(selection, distance=0.01, alwaysMergeTwoVertices=True,
                                 constructionHistory=False)
        else:
            before = _count(node, "e")
            cmds.polyConnectComponents(selection, constructionHistory=False)
            _soften(_added(node, "e", before))
            _select(selection)
        return

    if _filter(SEL_EDGE):
        node = _node(selection[0])
        if len(selection) == 1:
            if len(_convert(selection, fromEdge=True, toFace=True)) < 2:
                raise UserError("Select an inner edge to split, or two or more edges.")
            before = _count(node, "vtx")
            cmds.polySubdivideEdge(constructionHistory=False)
            _component_mode(node, "vertex")
            _select(_added(node, "vtx", before))
            return
        borders = [e for e in selection if len(_convert(e, fromEdge=True, toFace=True)) == 1]
        if len(selection) == 2 and len(borders) == 2:
            cmds.polyAppend(append=[_index(selection[0]), _index(selection[1])],
                            constructionHistory=False)
        elif len(selection) == len(borders):
            if _flat(cmds.polySelectSp(loop=True)) == selection:
                cmds.polyCloseBorder(constructionHistory=False)
            else:
                _select(selection)
                cmds.polyBridgeEdge(constructionHistory=False, divisions=0)
        else:
            before = _count(node, "vtx")
            cmds.polyConnectComponents(selection, constructionHistory=False)
            _soften(_convert(_added(node, "vtx", before), toEdge=True, internal=True))
        return

    if _filter(SEL_FACE):
        cmds.polyExtrudeFacet(selection, constructionHistory=False)
        cmds.polyMoveFacet(localScale=(1, 1, 1), constructionHistory=False)
        mel.eval('performPolyMove "" 0;')
        return

    mel.eval("dR_multiCutTool;")


def uni_remove():
    """One button that removes whatever is selected, the way the selection suggests."""
    selection = _selected()
    if _filter(SEL_OBJECT):
        cmds.delete(selection)
    elif _filter(SEL_VERTEX):
        mel.eval("DeleteVertex;" if len(selection) == 1 else "MergeToCenter;")
    elif _filter(SEL_EDGE):
        if len(selection) == 1:
            mel.eval("polyCollapseEdge;")
        else:
            mel.eval('polySelectEdgesEveryN "edgeLoopOrBorder" 1;')
            loop = _selected()
            _select(selection)
            mel.eval("polyCollapseEdge;" if set(loop) - set(selection) else "DeleteEdge;")
        cmds.select(clear=True)
    elif _filter(SEL_FACE):
        mel.eval("polyMergeToCenter;")
        _component_mode(_transform(), "facet")
    else:
        mel.eval("dR_multiCutTool;")


# ------------------------------------------------------------------------------ pivot and transform


def _selected_objects():
    objects = cmds.ls(selection=True, type="transform")
    if not objects:
        raise UserError("Select objects first.")
    return objects


def base_pivot():
    for node in _selected_objects():
        box = cmds.exactWorldBoundingBox(node)
        bottom = [(box[0] + box[3]) * 0.5, box[1], (box[2] + box[5]) * 0.5]
        cmds.xform(node, pivots=bottom, worldSpace=True)


def world_pivot():
    cmds.xform(_selected_objects(), pivots=(0, 0, 0), worldSpace=True)


def unfreeze_translate():
    """Put the translate values back on frozen objects, read from their pivots."""
    for node in _selected_objects():
        cmds.makeIdentity(node, apply=True, translate=True)
        cmds.move(0, 0, 0, node, rotatePivotRelative=True)
        offset = [-cmds.getAttr("{}.translate{}".format(node, axis)) for axis in "XYZ"]
        cmds.makeIdentity(node, apply=True, translate=True)
        for axis, value in zip("XYZ", offset):
            cmds.setAttr("{}.translate{}".format(node, axis), value)


def move_to_origin():
    for node in _selected_objects():
        cmds.move(0, 0, 0, node, rotatePivotRelative=True)


# ------------------------------------------------------------------------------ topology


@_in_centimetres
def corner_rotate(positive):
    """Swing the selected faces 90 degrees around the selected edge."""
    selection = _selected()
    edges = [s for s in selection if ".e[" in s]
    faces = [s for s in selection if ".e[" not in s]
    if len(edges) != 1 or not faces:
        raise UserError("Select one edge and the faces beside it (use multi-component selection).")
    pivot = _convert(edges, toVertex=True)
    to_move = [v for v in _convert(faces, toVertex=True) if v not in pivot]
    start, end = _pos(pivot[0]), _pos(pivot[1])
    axis = _unit(end - start if positive else start - end)
    for vertex in to_move:
        point = _pos(vertex)
        arm = start - point
        _move(vertex, point + (_unit(arm) ^ axis) * arm.length())
    _select(faces)


@_in_centimetres
def edge_extend(weld):
    """F2: on a border edge, bridge it to the next border; on a border corner vertex, fill the corner with a quad.

    A filled corner's new vertex welds to any vertex within `weld` cm.
    """
    edges = _filter(SEL_EDGE)
    verts = _filter(SEL_VERTEX)
    if edges:
        selection = _selected()
        if len(edges) != 1 or len(_convert(selection, fromEdge=True, toFace=True)) != 1:
            raise UserError("Select one border edge.")
        around = _convert(_convert(selection, toVertex=True), fromVertex=True, toEdge=True)
        borders = [e for e in around if len(_convert(e, fromEdge=True, toFace=True)) == 1]
        _select(list(set(borders) - set(selection)))
        cmds.polyBridgeEdge(constructionHistory=False, divisions=0)
        bridged = _selected()
        new_verts = _convert(bridged, fromEdge=True, toVertex=True)
        new_edges = _convert(new_verts, fromVertex=True, toEdge=True, internal=True)
        _select(list(set(new_edges) - set(bridged) - set(selection)))
        return

    if not verts or len(verts) != 1:
        raise UserError("Select one border edge, or one border corner vertex.")
    vertex = _selected()
    node = _node(vertex[0])
    borders = [e for e in _convert(vertex, toEdge=True)
               if len(_convert(e, fromEdge=True, toFace=True)) == 1]
    if len(borders) != 2:
        raise UserError("Select a vertex where two border edges meet.")
    ends = []
    for edge in borders:
        ends.extend(_convert(edge, fromEdge=True, toVertex=True))
    corner = [v for n, v in enumerate(ends) if v in ends[:n]]
    sides = list(set(ends) - set(corner))
    fourth = _pos(sides[1]) - (_pos(corner[0]) - _pos(sides[0]))

    edges_before = _count(node, "e")
    _select(borders)
    uni_connect()
    _select(_added(node, "e", edges_before))
    verts_before = _count(node, "vtx")
    cmds.polySubdivideEdge(constructionHistory=False)
    new_vertex = "{}.vtx[{}]".format(node, verts_before)
    _move(new_vertex, fourth)
    closest = _closest_vertex(new_vertex, weld)
    if closest:
        _move(new_vertex, _pos(closest))
        cmds.polyMergeVertex([closest, new_vertex], distance=1, constructionHistory=False)


@_in_centimetres
def bevel(grow, amount):
    """Push the inner vertices of each selected run of edges away from (grow) or towards the corner its ends point to.

    amount is the share of the way each click moves them, 0.1 for a tenth.
    """
    edges = _filter(SEL_EDGE)
    if not edges or len(edges) < 3:
        raise UserError("Select three or more edges in a row.")
    mix = 1 + amount if grow else 1 - amount
    groups = _edge_groups(_selected())
    targets = {}
    for group in groups:
        ordered, verts, closed = _ordered_chain(group)
        if closed or len(ordered) < 3:
            continue
        outer_a, outer_b = _pos(verts[0]), _pos(verts[-1])
        inner_a, inner_b = _pos(verts[1]), _pos(verts[-2])
        line1 = outer_a - outer_b
        line2 = outer_a - inner_a
        line3 = inner_b - outer_b
        normal3 = line1 ^ line2
        normal1 = line2 ^ normal3
        normal2 = line3 ^ normal3
        corner = _planes_meet(normal1, outer_a * normal1, normal2, outer_b * normal2,
                              normal3, outer_a * normal3)
        if corner is None or (corner - outer_a).length() >= 3000:
            continue
        for vertex in verts[1:-1]:
            targets[vertex] = corner * (1 - mix) + _pos(vertex) * mix
    for vertex, point in targets.items():
        _move(vertex, point)
    _select([edge for group in groups for edge in group])


# ------------------------------------------------------------------------------ connect


def _soft_connect():
    """polyConnectComponents on the selection; the new edges come out soft and selected."""
    node = _transform()
    new_edges = []
    if _filter(SEL_EDGE) or _filter(SEL_FACE):
        before = _count(node, "vtx")
        cmds.polyConnectComponents(constructionHistory=False)
        new_edges = _convert(_added(node, "vtx", before), toEdge=True, internal=True)
    elif _filter(SEL_VERTEX):
        before = _count(node, "e")
        cmds.polyConnectComponents(constructionHistory=False)
        new_edges = _added(node, "e", before)
    _soften(new_edges)
    return new_edges


def _corner_edges():
    found = []
    for edge in _selected():
        edge = [edge]
        verts = _convert(edge, toVertex=True)
        touching = _convert(verts, toEdge=True)
        overlap = []
        for vertex in verts:
            others = list(set(_convert(vertex, toEdge=True)) - set(edge))
            overlap.extend(_convert(others, toVertex=True))
        shared = [v for n, v in enumerate(overlap) if v in overlap[:n]]
        linked = list(set(_convert(shared, toEdge=True)) & set(touching))
        ends = list(set(_convert(linked, toVertex=True)) & set(verts))
        found.extend(_convert(ends, toEdge=True, internal=True))
    return found


def _build_angle(middle):
    verts = list(set(_convert(_convert(middle, toEdge=True), toVertex=True)) - {middle})
    faces = []
    for vertex in verts:
        faces.extend(_convert(vertex, toFace=True))
    shared_faces = [f for n, f in enumerate(faces) if f in faces[:n]]
    near = _convert(_convert(verts, toEdge=True), toVertex=True)
    top = list(set(_convert(shared_faces, toVertex=True)) - set(near))
    if not top or len(verts) < 2:
        return
    a, b, c = _pos(verts[0]), _pos(verts[1]), _pos(top[0])
    mid = (b - a) * 0.5 + a
    _move(middle, (c - mid) * 0.333 + mid)
    _select([middle] + top)
    _soft_connect()


def _top_vertex(verts):
    faces = []
    for vertex in verts:
        faces.extend(_convert(vertex, toFace=True))
    shared_faces = [f for n, f in enumerate(faces) if f in faces[:n]]
    face_verts = _convert(shared_faces, toVertex=True)
    if len(face_verts) != 6:
        return []
    near = _convert(_convert(verts, toEdge=True), toVertex=True)
    return list(set(face_verts) - set(near))


def _connect_corner():
    removed_edge = None
    if _filter(SEL_VERTEX):
        verts = _selected()
    else:
        removed_edge = _selected()
        if len(removed_edge) != 1:
            raise UserError("Select one edge or two vertices.")
        verts = _convert(removed_edge, toVertex=True)
    top = _top_vertex(verts)
    if removed_edge:
        cmds.delete(removed_edge)
    if not top:
        _select(verts)
        _soft_connect()
        return
    node = _node(verts[0])
    a, b, c = _pos(verts[0]), _pos(verts[1]), _pos(top[0])
    mid = (b - a) * 0.5 + a
    target = (c - mid) * 0.333 + mid
    edges_before = _count(node, "e")
    _select(verts)
    _soft_connect()
    _select(["{}.e[{}]".format(node, edges_before)])
    verts_before = _count(node, "vtx")
    cmds.polySubdivideEdge(divisions=1, constructionHistory=False)
    new_vertex = "{}.vtx[{}]".format(node, verts_before)
    _move(new_vertex, target)
    _select([new_vertex] + top)
    _soft_connect()


def corner_connect():
    """Connect the selection and turn the corners it makes into quads."""
    edges = _filter(SEL_EDGE)
    verts = _filter(SEL_VERTEX)
    if edges:
        if len(edges) < 2:
            raise UserError("Select two or more edges, or two vertices.")
        node = _transform()
        verts_before = _count(node, "vtx")
        _soft_connect()
        corners = _corner_edges()
        if corners:
            _select(corners)
            before = _convert(corners, toVertex=True)
            cmds.polySubdivideEdge(constructionHistory=False)
            _select(list(set(_convert(corners, toVertex=True)) - set(before)))
            for middle in _selected():
                _build_angle(middle)
        _select(_convert(_added(node, "vtx", verts_before), toEdge=True, internal=True))
        return
    if verts:
        if len(verts) < 2:
            raise UserError("Select two or more vertices.")
        if len(verts) == 2:
            _connect_corner()
        else:
            _soft_connect()
        return
    raise UserError("Select edges or vertices first.")


def end_connect():
    """Quad End: end a loop at the selected edge by turning the six-sided face beside it into quads."""
    edges = _filter(SEL_EDGE)
    if not edges or len(edges) != 1:
        raise UserError("Select one edge.")
    selection = _selected()
    ends = _convert(selection, toVertex=True)
    near = _convert(_convert(ends, toEdge=True), toVertex=True)
    inner = [f for f in _convert(selection, toFace=True) if len(_convert(f, toVertex=True)) == 6]
    if len(inner) != 1:
        raise UserError("Select an edge beside a six-sided face.")
    far = list(set(_convert(inner[0], toVertex=True)) - set(near))
    opposite = _convert(far, toEdge=True, internal=True)
    if len(opposite) != 1:
        raise UserError("Select an edge beside a six-sided face.")
    cmds.select(opposite[0], add=True)
    split = _soft_connect()
    before = _convert(split, toVertex=True)
    _select(split)
    cmds.polySubdivideEdge(constructionHistory=False)
    middle = list(set(_convert(split, toVertex=True)) - set(before))
    kept = []
    for vertex in ends:
        _select(middle + [vertex])
        corner_connect()
        kept.extend(_convert(_convert(_selected(), toVertex=True), toEdge=True))
    extra = list(set(_convert(middle, toEdge=True)) - set(kept))
    if extra:
        cmds.polyDelEdge(extra, constructionHistory=False, cleanVertices=True)


def distance_connect():
    """Connect two edges of one ring, through every edge of the ring between them."""
    _require(SEL_EDGE, "Select two edges.")
    selection = _selected()
    if len(selection) != 2:
        raise UserError("Select two edges.")
    node = _node(selection[0])
    before = _count(node, "vtx")
    face_edges = _convert(_convert(selection[0], fromEdge=True, toFace=True), fromFace=True, toEdge=True)
    if selection[1] in face_edges:
        cmds.polyConnectComponents(selection, constructionHistory=False)
    else:
        mel.eval("polySelectSp -ring {};".format(selection[0]))
        if selection[1] not in _selected():
            _select(selection)
            raise UserError("Select two edges on the same ring.")
        mel.eval("polySelectSp -ring {} {};".format(selection[0], selection[1]))
        cmds.polyConnectComponents(_selected(), constructionHistory=False)
    _soften(_convert(_added(node, "vtx", before), toEdge=True, internal=True))


def flow_connect():
    _require(SEL_EDGE, "Select two or more edges.")
    selection = _selected()
    if len(selection) < 2:
        raise UserError("Select two or more edges.")
    node = _node(selection[0])
    before = _count(node, "vtx")
    cmds.polyConnectComponents(selection, insertWithEdgeFlow=True, constructionHistory=False)
    _soften(_convert(_added(node, "vtx", before), toEdge=True, internal=True))


def vertex_to_edge():
    """Connect the selected vertex to the closest point of the selected edge."""
    selection = _selected()
    if len(selection) != 2:
        raise UserError("Select one vertex and one edge (use multi-component selection).")
    vertex, edge = selection
    if ".vtx[" not in vertex:
        vertex, edge = edge, vertex
    if ".vtx[" not in vertex or ".e[" not in edge:
        raise UserError("Select one vertex and one edge (use multi-component selection).")
    start, end = _edge_ends(edge)
    first, last = _pos(start), _pos(end)
    length = round((last - first).length(), 10)
    line = _unit(last - first)
    point = _pos(vertex)
    foot = last + line * ((point - last) * line)
    if str(length) != str(round((foot - first).length() + (foot - last).length(), 10)):
        raise UserError("The vertex has to sit beside the edge, not past its ends.")
    node = _node(vertex)
    before = _count(node, "vtx")
    cmds.polySplit(insertpoint=[(_index(edge), (foot - first).length() / length)],
                   constructionHistory=False)
    new_vertex = "{}.vtx[{}]".format(node, before)
    cmds.polyConnectComponents(vertex, new_vertex, constructionHistory=False)
    _select([new_vertex])


def selected_edges():
    """The selected edges, for the edge slot."""
    _require(SEL_EDGE, "Select an edge loop to load.")
    return _selected()


def selected_vertex():
    """The one selected vertex, for the vertex slot."""
    verts = _filter(SEL_VERTEX)
    if not verts or len(verts) != 1:
        raise UserError("Select one vertex to load.")
    return _selected()[0]


@_in_centimetres
def cut_and_stitch(source_edges, reach):
    """Cut the selected edges where the loaded loop's vertices face them, and weld to the loop.

    Only vertices within `reach` cm of an edge cut it.
    """
    if not source_edges:
        raise UserError("Load an edge loop first.")
    if not cmds.ls(source_edges):
        raise UserError("The loaded edges are gone. Load the loop again.")
    _require(SEL_EDGE, "Select the edges to cut, then Cut and Stitch.")
    targets = _selected()
    if len(source_edges) < len(targets):
        raise UserError("Select no more edges than the loaded loop has.")
    weld = _node(source_edges[0]) == _node(targets[0])
    node = _node(targets[0])
    verts_before = _count(node, "vtx")
    _, source_verts, _closed = _ordered_chain(source_edges)

    for edge in targets:
        _select([edge])
        try:
            cmds.scale(1.01, 1.01, 1.01, componentSpace=True)
        except RuntimeError:
            pass
        index = _index(edge)
        start, end = _edge_ends(edge)
        first, last = _pos(start), _pos(end)
        length = round((last - first).length(), 10)
        line = _unit(last - first)

        feet, sources, along = {}, {}, []
        for vertex in source_verts:
            point = _pos(vertex)
            foot = last + line * ((point - last) * line)
            if (point - foot).length() > reach:
                continue
            if str(length) == str(round((foot - first).length() + (foot - last).length(), 10)):
                i = len(feet)
                feet[i] = foot
                sources[i] = point
                along.append((first - foot).length())
        if not along:
            continue

        reverse = along[0] < along[-1]
        count = len(feet)
        for k, foot in list(feet.items()):
            t = (foot - first).length() / length
            o = k
            if reverse:
                t = 1 - t
                o = count - 1 - k
            if k == 0:
                _move(end, sources[o])
            elif k == count - 1:
                _move(start, sources[o])
            else:
                before = _count(node, "vtx")
                cmds.polySplit(insertpoint=[(index, t)])
                _move("{}.vtx[{}]".format(node, before), sources[o])

    if weld:
        welding = (_convert(source_edges, fromEdge=True, toVertex=True) +
                   _convert(targets, fromEdge=True, toVertex=True) +
                   _added(node, "vtx", verts_before))
        cmds.polyMergeVertex(welding, distance=0.1)
        cmds.select(clear=True)


def connect_to_vertex(target):
    """Connect each selected vertex to the loaded vertex."""
    if not target:
        raise UserError("Load a vertex first.")
    if not cmds.ls(target):
        raise UserError("The loaded vertex is gone. Load it again.")
    points = _selected()
    if not points:
        raise UserError("Select the vertices to connect, then Connect to Vertex.")
    node = _node(target)
    before = _count(node, "e")
    for point in points:
        cmds.select(target, point, replace=True)
        cmds.polyConnectComponents(constructionHistory=False)
    _soften(_added(node, "e", before))


# ------------------------------------------------------------------------------ loops


def _space(edges):
    """Space the vertices of each run of edges evenly along it."""
    node = None
    for group in _edge_groups(edges):
        if len(group) < 3:
            continue
        node = _node(group[0])
        verts = _convert(group, fromEdge=True, toVertex=True)
        cmds.select(cmds.polyListComponentConversion(verts, fromVertex=True, toEdge=True,
                                                     internal=True), replace=True)
        curve = cmds.polyToCurve(form=2, degree=1)[0]
        matched = {}
        for i in range(len(cmds.getAttr("{}.cv[*]".format(curve)))):
            cv = "{}.cv[{}]".format(curve, i)
            where = [round(x, 3) for x in cmds.xform(cv, query=True, worldSpace=True, translation=True)]
            for vertex in verts:
                if [round(x, 3) for x in cmds.xform(vertex, query=True, worldSpace=True,
                                                     translation=True)] == where:
                    matched[vertex] = cv
        cmds.rebuildCurve(curve, constructionHistory=True, replaceOriginal=True, rebuildType=0,
                          endKnots=1, keepRange=0, keepControlPoints=False, keepEndPoints=True,
                          keepTangents=False, spans=0, degree=1, tolerance=0)
        for vertex, cv in matched.items():
            cmds.xform(vertex, worldSpace=True, absolute=True,
                       translation=cmds.xform(cv, query=True, worldSpace=True, translation=True,
                                              absolute=True))
        cmds.delete(curve)
    if node:
        cmds.hilite(node)


@_in_centimetres
def space_loop():
    edges = _filter(SEL_EDGE)
    if not edges or len(edges) < 3:
        raise UserError("Select three or more edges in a row.")
    selection = _selected()
    _space(selection)
    _select(selection)
    _component_mode(_transform(), "edge")


@_in_centimetres
def straight_loop():
    edges = _filter(SEL_EDGE)
    if not edges or len(edges) < 2:
        raise UserError("Select two or more edges in a row.")
    selection = _selected()
    for group in _edge_groups(selection):
        _, verts, closed = _ordered_chain(group)
        if closed or len(verts) < 3:
            continue
        first, last = _pos(verts[-1]), _pos(verts[0])
        direction = _unit(last - first)
        for vertex in verts[1:-1]:
            point = first + direction * ((_pos(vertex) - first) * direction)
            cmds.move(point.x, point.y, point.z, vertex, worldSpace=True, worldSpaceDistance=True)
    _select(selection)
    _component_mode(_transform(), "edge")


def _circle(edges):
    for group in _edge_groups(edges):
        verts = _convert(group, fromEdge=True, toVertex=True)
        points = [_pos(v) for v in verts]
        centre = _average(points)
        distances = [(p - centre).length() for p in points]
        radius = sum(distances) / len(distances)
        for vertex, point, distance in zip(verts, points, distances):
            if distance > 1e-9:
                _move(vertex, centre + (point - centre) * (radius / distance))
        _space(group)
    _component_mode(_transform(), "edge")
    _select(edges)


@_in_centimetres
def circle():
    edges = _filter(SEL_EDGE)
    if not edges or len(edges) < 4:
        raise UserError("Select four or more edges in a loop.")
    _circle(_selected())


@_in_centimetres
def geo_poly():
    """Round off the selected faces: their outline becomes a circle and the inside relaxes."""
    _require(SEL_FACE, "Select faces first.")
    selection = _selected()
    verts = _convert(selection, toVertex=True)
    borders = [e for e in _convert(selection, fromFace=True, toEdge=True)
               if len(_convert(e, fromEdge=True, toFace=True)) == 1]
    mel.eval("ConvertSelectionToEdgePerimeter;")
    _circle(list(set(_selected() + borders)))
    inner = list(set(verts) - set(_convert(_selected(), toVertex=True)))
    if inner:
        _select(inner)
        cmds.polyAverageVertex(constructionHistory=False, iterations=5)
    _component_mode(_transform(), "facet")
    _select(selection)


@_in_centimetres
def view_planar():
    """Flatten the selection onto a plane facing the camera of the active view."""
    selection = _selected()
    if len(selection) < 2:
        raise UserError("Select the components to flatten.")
    verts = _convert(selection, toVertex=True)
    points = [_pos(v) for v in verts]
    camera = omui2.M3dView.active3dView().getCamera()
    name = om2.MFnDagNode(camera.transform()).fullPathName()
    forward = om2.MVector(*cmds.xform(name, query=True, matrix=True, worldSpace=True)[8:11])
    up = om2.MVector(*cmds.camera(name, query=True, worldUp=True))
    normal = _unit((forward ^ up) ^ up)
    _flatten_onto(verts, points, _average(points), normal)
    _select(selection)


@_in_centimetres
def average_planar():
    """Flatten the selection onto the plane of its faces' average normal."""
    selection = _selected()
    if len(selection) < 2:
        raise UserError("Select the components to flatten.")
    verts = _convert(selection, toVertex=True)
    points = [_pos(v) for v in verts]
    meshes = {}
    normals = []
    for face in _convert(selection, toFace=True):
        node = _node(face)
        if node not in meshes:
            meshes[node] = _mesh(node)
        normals.append(om2.MVector(meshes[node].getPolygonNormal(_index(face), om2.MSpace.kWorld)))
    if not normals:
        raise UserError("Select faces, or components of faces.")
    _flatten_onto(verts, points, _average(points), _unit(_average(normals)))
    _select(selection)


def center_loop():
    _require(SEL_EDGE, "Select edges first.")
    mel.eval("polyEditEdgeFlow -adjustEdgeFlow 1;")


def relax():
    selection = _selected()
    if not selection:
        raise UserError("Select components first.")
    cmds.polyAverageVertex(selection, constructionHistory=False, iterations=1)
    _select(selection)
