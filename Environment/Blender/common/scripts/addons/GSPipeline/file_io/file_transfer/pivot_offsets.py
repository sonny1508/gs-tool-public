"""3ds Max pivot offsets on FBX import: kept in the mesh, and off the children.

An FBX node can carry an offset between its pivot and its geometry (GeometricTranslation /
Rotation / Scaling, 3ds Max's object offset). It belongs to that node alone, but Blender's
Python importer puts it in the object's matrix, so every child moves by it too and the origin
leaves the pivot. The same in 3.6, 4.5 and 5.2.
"""
from __future__ import annotations

from contextlib import contextmanager

from mathutils import Matrix

_NO_OFFSET = {"geom_loc": (0.0, 0.0, 0.0), "geom_rot": (0.0, 0.0, 0.0), "geom_sca": (1.0, 1.0, 1.0)}


@contextmanager
def taken_off_nodes():
    """While open, import_scene.fbx builds objects at their pivots. Yields the list of
    (importer node, offset) that ``move_into_meshes`` needs once the import is done."""
    from io_scene_fbx import import_fbx

    node_class = import_fbx.FbxImportHelperNode
    original = node_class.__init__
    nodes = []

    def init(self, fbx_elem, bl_data, transform, is_bone):
        offset = None
        if transform and not is_bone and fbx_elem.props[2] not in {b'Camera', b'Light'}:
            offset = import_fbx.blen_read_object_transform_do(transform)[2]
            transform = transform._replace(**_NO_OFFSET)
        original(self, fbx_elem, bl_data, transform, is_bone)
        if offset is not None:
            nodes.append((self, offset))

    node_class.__init__ = init
    try:
        yield nodes
    finally:
        node_class.__init__ = original


def _corner_normals(mesh):
    """{(face, vertex): normal}, a key that survives flipping the faces."""
    if hasattr(mesh, "calc_normals_split"):  # 3.6
        mesh.calc_normals_split()
        normals = [loop.normal.copy() for loop in mesh.loops]
    else:
        normals = [corner.vector.copy() for corner in mesh.corner_normals]
    return {(face.index, mesh.loops[i].vertex_index): normals[i]
            for face in mesh.polygons for i in face.loop_indices}


def _transform(mesh, offset):
    # Custom normals are stored relative to the faces, so they follow a move or a turn but
    # not a stretch or a mirror.
    turn = offset.to_3x3()
    rigid = abs(offset.determinant() - 1) < 1e-4 and all(abs(axis.length - 1) < 1e-4 for axis in turn.col)
    normals = _corner_normals(mesh) if mesh.has_custom_normals and not rigid else None
    mesh.transform(offset, shape_keys=True)
    if offset.determinant() < 0:
        mesh.flip_normals()
    mesh.update()
    if normals:
        to_new = turn.inverted().transposed()
        custom = [None] * len(mesh.loops)
        for face in mesh.polygons:
            for i in face.loop_indices:
                custom[i] = (to_new @ normals[face.index, mesh.loops[i].vertex_index]).normalized()
        mesh.normals_split_custom_set(custom)


def move_into_meshes(nodes):
    """Move each mesh's offset into its vertices. Returns how many nodes had an offset."""
    by_mesh = {}
    for node, offset in nodes:
        obj = node.bl_obj
        if obj is None or obj.type != 'MESH':
            continue
        if node.post_matrix:  # baked axis conversion: the vertices are already in Blender's axes
            offset = node.post_matrix.inverted() @ offset @ node.post_matrix
        key = tuple(round(value, 6) for row in offset for value in row)
        by_mesh.setdefault(obj.data, {}).setdefault(key, (offset, []))[1].append(obj)

    for mesh, variants in by_mesh.items():
        # Instances with different offsets can't share one mesh any more.
        meshes = [mesh] + [mesh.copy() for _ in range(len(variants) - 1)]
        for data, (offset, objects) in zip(meshes, variants.values()):
            for obj in objects:
                if obj.data != data:
                    obj.data = data
            if offset != Matrix():
                _transform(data, offset)
    return sum(offset != Matrix() for _node, offset in nodes)
