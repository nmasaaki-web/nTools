# -*- coding: utf-8 -*-
"""Alembic Geometry Baker v1.0.3 | nTools standalone | Maya Python 3.
Run in Maya Script Editor (Python) or import and call show().
Exports evaluated local meshes with explicit world transforms, or world-space vertices. Keeps original rig intact.
Restores per-shape Smooth Mesh Preview settings after base geometry validation.
"""
import os
import re
import json
import math
import uuid
import hashlib
import traceback
from array import array
from collections import defaultdict
from datetime import datetime

import maya.cmds as cmds
import maya.api.OpenMaya as om

VERSION = '1.0.3'
WINDOW = 'nToolsAlembicGeometryBaker'
META = 'agbSourceVisibilityJSON'
TAG = 'agbVersion'
LAYER_META = 'agbDisplayLayersJSON'
UI = {}
BUSY = False
# Static render attributes only; plug names are checked against the installed renderer.
RENDER_ATTRS = (
    'castsShadows', 'receiveShadows', 'motionBlur', 'primaryVisibility',
    'smoothShading', 'visibleInReflections', 'visibleInRefractions', 'doubleSided',
    'opposite', 'aiOpaque', 'aiMatte', 'aiSelfShadows', 'aiVisibleInDiffuseReflection',
    'aiVisibleInDiffuseTransmission', 'aiVisibleInSpecularReflection',
    'aiVisibleInSpecularTransmission', 'aiVisibleInVolume', 'aiVisibleInShadow',
    'aiSubdivType', 'aiSubdivIterations', 'aiSubdivAdaptiveMetric',
    'aiSubdivAdaptiveSpace', 'aiSubdivPixelError', 'aiSubdivUvSmoothing',
    'aiSubdivSmoothDerivs', 'aiDispHeight', 'aiDispPadding', 'aiDispZeroValue',
    'aiDispAutobump', 'aiAutobumpVisibility', 'aiStepSize', 'aiVolumePadding',
)


# Smooth Mesh Preview settings are distinct from Arnold aiSubdiv* attributes.
# Maya versions expose different optional OpenSubdiv controls; read only plugs
# that exist on the source. Restore displaySmoothMesh last to avoid triggering
# unnecessary preview tessellation while changing its other options.
SMOOTH_ATTRS = (
    'smoothDrawType', 'useGlobalSmoothDrawType',
    'smoothLevel', 'renderSmoothLevel', 'useSmoothPreviewForRender',
    'continuity', 'smoothUVs', 'keepBorder', 'keepHardEdge', 'keepMapBorders',
    'propagateEdgeHardness', 'keepSelectionBorder', 'keepTessellation',
    'keepTesselation',
    'osdVertBoundary', 'osdFvarBoundary', 'osdFvarPropagateCorners',
    'osdCreaseMethod', 'osdSmoothTriangles', 'osdAdaptiveTessellationLevel',
    'osdAdaptiveLevel', 'osdAdaptive',
    'sofx', 'sofy', 'sofz', 'smoothMeshSelectionMode', 'displaySubdComps',
    'displaySmoothMesh',
)
SMOOTH_CORE = ('displaySmoothMesh', 'smoothLevel', 'renderSmoothLevel',
               'useSmoothPreviewForRender')


def _log(message):
    message = str(message)
    print('[AGB] ' + message)
    if UI.get('log') and cmds.scrollField(UI['log'], exists=True):
        cmds.scrollField(UI['log'], e=True, insertText=message + '\n')


def _status(message):
    if UI.get('status') and cmds.text(UI['status'], exists=True):
        cmds.text(UI['status'], e=True, label=message)
    _log(message)


def _leaf(path):
    return path.rsplit('|', 1)[-1]


def _safe_name(path):
    name = re.sub(r'[^a-zA-Z0-9_]+', '_', _leaf(path)).strip('_')
    return (name or 'Mesh')[:60]


def _dag(path):
    selection = om.MSelectionList()
    selection.add(path)
    return selection.getDagPath(0)


def _fn(path):
    dag = _dag(path)
    return dag, om.MFnMesh(dag)


def _shape_paths(roots):
    """Walk DAG paths, not short names; preserves individual instance paths."""
    found, visited = set(), set()
    stack = list(roots)
    while stack:
        path = stack.pop()
        if path in visited:
            continue
        visited.add(path)
        if not cmds.objExists(path):
            continue
        typ = cmds.nodeType(path)
        if typ == 'mesh':
            if not cmds.getAttr(path + '.intermediateObject'):
                found.add(path)
        elif cmds.objectType(path, isAType='transform'):
            for child in cmds.listRelatives(path, children=True, fullPath=True) or []:
                # Rebuild relative to the specific instance path.
                stack.append(path + '|' + _leaf(child))
    return sorted(found)


def _selection_meshes():
    roots = cmds.ls(selection=True, long=True, objectsOnly=True) or []
    paths = _shape_paths(roots)
    if not paths:
        raise RuntimeError('Select a polygon mesh or group in the Outliner first.')
    return roots, paths


def _topology(path):
    _, mesh = _fn(path)
    counts, indices = mesh.getVertices()
    h = hashlib.sha256()
    h.update(array('i', counts).tobytes())
    h.update(b'|')
    h.update(array('i', indices).tobytes())
    return (mesh.numVertices, mesh.numEdges, mesh.numPolygons, h.hexdigest())


def _shaders(path):
    dag, mesh = _fn(path)
    shaders, indices = mesh.getConnectedShaders(dag.instanceNumber())
    names = [om.MFnDependencyNode(sg).name() for sg in shaders]
    result = tuple(names[i] if 0 <= i < len(names) else None for i in indices)
    if len(result) != mesh.numPolygons:
        raise RuntimeError('Cannot read face shader assignment: ' + path)
    return result


def _face_components(shape, ids):
    """Compress sorted face IDs into Maya component ranges."""
    if not ids:
        return []
    out = []
    a = b = ids[0]
    for index in ids[1:]:
        if index == b + 1:
            b = index
        else:
            out.append('%s.f[%s]' % (shape, a if a == b else '%d:%d' % (a, b)))
            a = b = index
    out.append('%s.f[%s]' % (shape, a if a == b else '%d:%d' % (a, b)))
    return out


def _restore_shaders(shape, assignment):
    if not assignment:
        raise RuntimeError('Empty mesh: ' + shape)
    if None in assignment:
        raise RuntimeError('Unassigned faces are not supported in v1.0: ' + shape)
    groups = defaultdict(list)
    for i, sg in enumerate(assignment):
        groups[sg].append(i)
    for sg in groups:
        if not cmds.objExists(sg) or cmds.nodeType(sg) != 'shadingEngine':
            raise RuntimeError('Missing shading group: ' + str(sg))
    # Assign whole shape first, then override face ranges. This also clears
    # importer-created/default assignments without touching the source shape.
    base = max(groups, key=lambda sg: len(groups[sg]))
    cmds.sets(shape, edit=True, forceElement=base)
    for sg, ids in groups.items():
        if sg == base:
            continue
        components = _face_components(shape, ids)
        for offset in range(0, len(components), 400):
            cmds.sets(components[offset:offset + 400], edit=True, forceElement=sg)
    if _shaders(shape) != assignment:
        raise RuntimeError('Face material verification failed: ' + shape)


def _render_snapshot(path):
    result = {}
    for attr in RENDER_ATTRS:
        plug = path + '.' + attr
        if cmds.objExists(plug):
            try:
                value = cmds.getAttr(plug)
                if isinstance(value, (bool, int, float, str)):
                    result[attr] = value
            except RuntimeError:
                pass
    return result


def _copy_render_attrs(shape, values, warnings):
    for attr, value in values.items():
        plug = shape + '.' + attr
        if not cmds.objExists(plug):
            warnings.append('Render attribute unavailable: ' + plug)
            continue
        try:
            if cmds.getAttr(plug, settable=True):
                if isinstance(value, str):
                    cmds.setAttr(plug, value, type='string')
                else:
                    cmds.setAttr(plug, value)
            if cmds.getAttr(plug) != value:
                warnings.append('Render attribute differs: ' + plug)
        except (RuntimeError, TypeError, ValueError):
            warnings.append('Could not copy render attribute: ' + plug)


def _smooth_snapshot(shape):
    """Read the source shape's static preview settings (not smoothed geometry)."""
    result = {}
    for attr in SMOOTH_ATTRS:
        plug = shape + '.' + attr
        if not cmds.objExists(plug):
            if attr in SMOOTH_CORE:
                raise RuntimeError('Required Smooth Mesh Preview attribute missing: ' + plug)
            continue
        value = cmds.getAttr(plug)
        if not isinstance(value, (bool, int, float)):
            raise RuntimeError('Cannot read scalar Smooth Mesh Preview attribute: ' + plug)
        result[attr] = value
    return result


def _smooth_equal(expected, actual):
    if isinstance(expected, float):
        return isinstance(actual, (int, float)) and math.isclose(
            expected, actual, rel_tol=1e-6, abs_tol=1e-7)
    return expected == actual


def _restore_smooth(shape, values):
    """Copy and verify all captured preview settings, never modify the source."""
    for attr in SMOOTH_ATTRS:
        if attr not in values:
            continue
        plug = shape + '.' + attr
        if not cmds.objExists(plug):
            raise RuntimeError('Smooth Mesh Preview attribute missing on cache: ' + plug)
        value = values[attr]
        if not _smooth_equal(value, cmds.getAttr(plug)):
            if not cmds.getAttr(plug, settable=True):
                raise RuntimeError('Smooth Mesh Preview attribute is not editable: ' + plug)
            cmds.setAttr(plug, value)
    # A second pass catches attributes reset as a side effect of other settings.
    _verify_smooth(shape, values)


def _verify_smooth(shape, values):
    for attr, expected in values.items():
        plug = shape + '.' + attr
        if not cmds.objExists(plug):
            raise RuntimeError('Smooth Mesh Preview attribute missing: ' + plug)
        actual = cmds.getAttr(plug)
        if not _smooth_equal(expected, actual):
            raise RuntimeError('Smooth Mesh Preview verification failed: %s (expected %s, got %s)' %
                               (plug, expected, actual))


def _create_group(name, parent=None):
    result = cmds.createNode('transform', name=name, **({'parent': parent} if parent else {}))
    return cmds.ls(result, long=True)[0] if not parent else parent + '|' + _leaf(result)


def _visibility_inputs(path):
    """Effective DAG visibility (not viewport display layers/overrides)."""
    chunks = path.split('|')[1:]
    for i in range(1, len(chunks) + 1):
        p = '|' + '|'.join(chunks[:i])
        for attr in ('visibility', 'lodVisibility'):
            plug = p + '.' + attr
            if cmds.objExists(plug):
                yield plug


def _connect_visibility(source, dest, helpers):
    inputs = list(_visibility_inputs(source))
    if not inputs:
        return
    out = inputs[0]
    for plug in inputs[1:]:
        node = cmds.createNode('multiplyDivide', name='AGB_tmpVis#')
        helpers.append(node)
        cmds.connectAttr(out, node + '.input1X', force=True)
        cmds.connectAttr(plug, node + '.input2X', force=True)
        out = node + '.outputX'
    cmds.connectAttr(out, dest + '.visibility', force=True)


def _make_proxy(group, record, helpers, write_vis, geometry_mode):
    transform = _create_group(record['id'], group)
    shape = cmds.createNode('mesh', name=record['id'] + 'Shape', parent=transform)
    shape = transform + '|' + _leaf(shape)
    source = record['source']
    dag = _dag(source)
    # Obtain the matrix for this exact DAG instance. Do not connect worldMesh
    # directly to inMesh: separate the local geometry and the world matrix.
    matrix = '%s.worldMatrix[%d]' % (source, dag.instanceNumber())
    if geometry_mode == 'local_transform':
        node = cmds.createNode('decomposeMatrix', name='AGB_tmpMatrix#')
        helpers.append(node)
        cmds.connectAttr(source + '.outMesh', shape + '.inMesh', force=True)
        cmds.connectAttr(matrix, node + '.inputMatrix', force=True)
        # Proxy is a child of an identity group, with identity pivots and XYZ order.
        # Connect all affine channels, including shear; the point preflight guards
        # against decomposition problems (e.g. singular/negative-scale matrices).
        for output, target in (('outputTranslate', 'translate'),
                               ('outputRotate', 'rotate'),
                               ('outputScale', 'scale'),
                               ('outputShear', 'shear')):
            cmds.connectAttr(node + '.' + output, transform + '.' + target, force=True)
    elif geometry_mode == 'world_vertices':
        node = cmds.createNode('transformGeometry', name='AGB_tmpGeometry#')
        helpers.append(node)
        cmds.connectAttr(source + '.outMesh', node + '.inputGeometry', force=True)
        cmds.connectAttr(matrix, node + '.transform', force=True)
        cmds.connectAttr(node + '.outputGeometry', shape + '.inMesh', force=True)
    else:
        raise ValueError('Unknown geometry mode: ' + str(geometry_mode))
    if write_vis:
        _connect_visibility(source, shape, helpers)
    if _topology(shape) != record['topology']:
        raise RuntimeError('Temporary mesh topology mismatch: ' + source)
    _restore_shaders(shape, record['materials'])
    return shape


def _quote_arg(value):
    value = str(value)
    if '"' in value or '\n' in value or '\r' in value:
        raise ValueError('Unsupported quote or newline in path: ' + value)
    return '"' + value + '"'


def _frame_samples(start, end, step):
    n = int(math.floor((end - start) / step + 1e-8))
    return [start + i * step for i in range(n + 1)]


def _validation_frames(samples, full):
    if full:
        return samples
    return sorted(set([samples[0], samples[len(samples) // 2], samples[-1]]))


def _world_points(path):
    _, mesh = _fn(path)
    return mesh.getPoints(om.MSpace.kWorld)


def _point_snapshot(path):
    # Compact, independent snapshot, unaffected by subsequent scene evaluation.
    return array('d', (v for p in _world_points(path) for v in (p.x, p.y, p.z)))


def _compare_points(expected, actual):
    if len(expected) != len(actual) or len(expected) % 3:
        return False, float('inf'), 'vertex count differs'
    worst = 0.0
    bad = None
    for i in range(0, len(expected), 3):
        a = tuple(expected[i:i+3])
        b = tuple(actual[i:i+3])
        if not all(math.isfinite(v) for v in a + b):
            return False, float('inf'), 'non-finite vertex %d' % (i // 3)
        error = max(abs(x-y) for x,y in zip(a,b))
        tolerance = max(0.0001, max(1.0, *(abs(x) for x in a)) * 0.000005)
        worst = max(worst, error)
        if error > tolerance and (bad is None or error > bad[0]):
            bad = (error, i//3, a, b)
    if bad:
        return False, worst, 'vertex %d: source %s / result %s' % (bad[1], bad[2], bad[3])
    return True, worst, ''



def _assert_points(expected, actual, stage, f, source):
    good, error, detail = _compare_points(expected, actual)
    if not good:
        raise RuntimeError('%s: world point mismatch at frame %g (max error %.6g): %s\n%s' %
                           (stage, f, error, source, detail))


def _load_plugins():
    for name in ('AbcExport', 'AbcImport'):
        try:
            loaded = cmds.pluginInfo(name, q=True, loaded=True)
        except RuntimeError:
            loaded = False
        if not loaded:
            cmds.loadPlugin(name, quiet=True)


def _default_dir():
    root = cmds.workspace(q=True, rootDirectory=True)
    return os.path.normpath(os.path.join(root, 'cache', 'alembic'))


def _unique_file(folder, label):
    os.makedirs(folder, exist_ok=True)
    stem = '%s_%s_%s' % (label, datetime.now().strftime('%Y%m%d_%H%M%S'), uuid.uuid4().hex[:8])
    return os.path.join(folder, stem + '.abc').replace('\\', '/')


def _set_text_attr(node, attr, value):
    if not cmds.attributeQuery(attr, node=node, exists=True):
        cmds.addAttr(node, longName=attr, dataType='string')
    cmds.setAttr(node + '.' + attr, value, type='string')


def _direct_layer(path):
    """A DAG node has one direct display-layer membership (default if none)."""
    layers = cmds.listConnections(path + '.drawOverride', source=True,
                                  destination=False, type='displayLayer') or []
    layers = list(set(layers))
    if len(layers) > 1:
        raise RuntimeError('Ambiguous display layer membership: ' + path)
    return layers[0] if layers else 'defaultLayer'


def _layer_ref(layer):
    return {'name': layer, 'uuid': (cmds.ls(layer, uuid=True) or [None])[0]}


def _resolve_layer(ref):
    names = cmds.ls(ref['uuid'], type='displayLayer') if ref.get('uuid') else []
    if not names and cmds.objExists(ref['name']) and not ref.get('uuid'):
        names = [ref['name']]
    if not names or len(names) != 1:
        raise RuntimeError('Display layer missing or ambiguous: ' + ref['name'])
    return names[0]


def _layer_plan(records):
    items, blocked, seen = [], [], set()
    for rec in records:
        path = rec['source']
        uid = (cmds.ls(path, uuid=True) or [None])[0]
        # A shared shape's drawOverride is not per-instance; never hide
        # additional instances by changing the shared shape's layer.
        if not uid or _dag(path).isInstanced():
            blocked.append(path)
            continue
        if uid in seen:
            continue
        seen.add(uid)
        previous = _direct_layer(path)
        items.append({'uuid': uid, 'path': path, 'previous_layer': _layer_ref(previous)})
    return items, blocked


def _new_layer(name, visible):
    # Create empty; do not accidentally add current selection or descendants.
    layer = cmds.createDisplayLayer(name=name, empty=True, makeCurrent=False)
    try:
        cmds.setAttr(layer + '.visibility', bool(visible))
    except Exception:
        _safe_delete([layer])
        raise
    return layer


def _add_to_layer(layer, path):
    # Shape-only membership is intentional: a mesh transform may also parent
    # other meshes, rig controls, cameras, etc. Do not recurse or reparent.
    cmds.editDisplayLayerMembers(layer, path, noRecurse=True)
    if _direct_layer(path) != layer:
        raise RuntimeError('Display layer membership was not applied: ' + path)


def _rollback_members(items):
    errors = []
    for item in reversed(items):
        try:
            path = _resolve_source(item)
            previous = _resolve_layer(item['previous_layer'])
            if _direct_layer(path) != previous:
                _add_to_layer(previous, path)
        except Exception as exc:
            errors.append(str(exc))
            _log('Display layer rollback warning: ' + str(exc))
    return errors


def _resolve_source(item):
    paths = cmds.ls(item['uuid'], long=True) or []
    if item['path'] in paths:
        return item['path']
    if len(paths) == 1:
        return paths[0]
    raise RuntimeError('Source missing or ambiguous: ' + item['path'])


def _safe_delete(nodes):
    existing = [n for n in nodes if cmds.objExists(n)]
    if existing:
        try:
            cmds.delete(existing)
        except Exception as exc:
            _log('Cleanup warning: ' + str(exc))


def bake(folder, start, end, step=1.0, hide_original=True, dg=True,
         write_uv_sets=True, write_color_sets=True, write_visibility=True,
         verify_all=False, check_points=True, motion_blur=False,
         geometry_mode='local_transform'):
    """Execute bake; returns dict with group, file, and warnings, or raises.

    motion_blur adds sampling outside the requested range (+/- 0.25 frames)
    and sets step to 0.25 or finer. No renderer settings are modified.
    """
    global BUSY
    if BUSY:
        raise RuntimeError('A bake is already running.')
    start, end, step = map(float, (start, end, step))
    if not all(math.isfinite(x) for x in (start, end, step)) or end < start or step <= 0:
        raise ValueError('Invalid frame range or step.')
    if motion_blur:
        start -= 0.25
        end += 0.25
        step = min(step, 0.25)
    if (end - start) / step > 50000:
        raise ValueError('Too many samples (maximum 50,001).')
    if not math.isclose((end - start) / step, round((end - start) / step), abs_tol=1e-6, rel_tol=0):
        raise ValueError('Frame range must be divisible by Step.')
    if not str(folder).strip():
        raise ValueError('Choose an output directory.')
    folder = os.path.expanduser(os.path.expandvars(str(folder).strip()))
    if not os.path.isabs(folder):
        folder = os.path.join(cmds.workspace(q=True, rootDirectory=True), folder)
    roots, source_paths = _selection_meshes()
    _load_plugins()
    old_time = cmds.currentTime(q=True)
    old_selection = cmds.ls(selection=True, long=True) or []
    old_namespace = cmds.namespaceInfo(currentNamespace=True, absoluteName=True)
    old_eval = (cmds.evaluationManager(q=True, mode=True) or ['off'])[0]
    old_abc = set(cmds.ls(type='AlembicNode') or [])
    temp_group = None
    out_group = None
    file_path = None
    helpers = []
    moved = []
    created_layers = []
    original_layer = None
    cache_layer = None
    originals_hidden = False
    warnings = []
    records = []
    completed = False
    chunk = False
    BUSY = True
    try:
        cmds.undoInfo(openChunk=True, chunkName='Alembic Geometry Baker')
        chunk = True
        cmds.namespace(setNamespace=':')
        if dg and old_eval != 'off':
            cmds.evaluationManager(mode='off')
        cmds.currentTime(start, edit=True, update=True)
        _status('Reading %d mesh(es) and face assignments (v%s)...' % (len(source_paths), VERSION))
        label = _safe_name(roots[0]) if len(roots) == 1 else 'MultiSelection'
        if label[0].isdigit():
            label = 'AGB_' + label
        file_path = _unique_file(folder, label)
        for i, path in enumerate(source_paths, 1):
            _, fn = _fn(path)
            materials = _shaders(path)
            if not materials or None in materials:
                raise RuntimeError('Empty mesh or unassigned faces: ' + path + '\nAssign a material to all faces first.')
            records.append({'id': 'AGB_%04d_%s' % (i, _safe_name(path.rsplit('|', 1)[0])),
                            'source': path, 'topology': _topology(path),
                            'materials': materials, 'uvs': set(fn.getUVSetNames()),
                            'colors': set(fn.getColorSetNames()),
                            'render': _render_snapshot(path),
                            'smooth': _smooth_snapshot(path)})
        layer_items, blocked = _layer_plan(records)
        temp_group = _create_group('AGB_EXPORT_TEMP#')
        for rec in records:
            rec['proxy'] = _make_proxy(temp_group, rec, helpers, write_visibility, geometry_mode)
        samples = _frame_samples(start, end, step)
        check_frames = _validation_frames(samples, verify_all)
        point_frames = set(_validation_frames(samples, False))
        snapshots = {}
        _status('Preflight: checking source and temporary meshes (%s)...' % geometry_mode)
        # Always check proxy coordinates, even if the optional post-import point
        # check is off. No export is attempted with a known incorrect proxy.
        for f in sorted(point_frames):
            cmds.currentTime(f, edit=True, update=True)
            for rec in records:
                source = rec['source']
                expected = _point_snapshot(source)
                _assert_points(expected, _point_snapshot(rec['proxy']),
                               'PRE-EXPORT PROXY', f, source)
                if check_points:
                    snapshots[(f, rec['id'])] = expected
        cmds.currentTime(start, edit=True, update=True)
        _log('Preflight passed (%d frames).' % len(point_frames))
        args = ['-frameRange', str(start), str(end), '-step', str(step),
                '-worldSpace', '-dataFormat', 'ogawa', '-uvWrite', '-writeFaceSets']
        if write_uv_sets:
            args.append('-writeUVSets')
        if write_color_sets:
            args.append('-writeColorSets')
        if write_visibility:
            args.append('-writeVisibility')
        args += ['-root', _quote_arg(temp_group), '-file', _quote_arg(file_path)]
        _status('Exporting Alembic: %g - %g (step %g)...' % (start, end, step))
        cmds.AbcExport(j=' '.join(args))
        if not os.path.isfile(file_path) or os.path.getsize(file_path) == 0:
            raise RuntimeError('Alembic export did not create a valid-sized file.')
        # Remove live proxies before import, so imported meshes are independent.
        cmds.delete(temp_group)
        temp_group = None
        _safe_delete(helpers)
        helpers = []
        out_group = _create_group(label + '_ABC_GRP#')
        _status('Importing Alembic...')
        import_args = {'mode': 'import', 'reparent': out_group}
        if write_color_sets:
            import_args['recreateAllColorSets'] = True
        cmds.AbcImport(file_path, **import_args)
        cmds.currentTime(start, edit=True, update=True)
        imported = _shape_paths([out_group])
        by_id = defaultdict(list)
        for path in imported:
            by_id[_leaf(path.rsplit('|', 1)[0])].append(path)
        if len(imported) != len(records):
            raise RuntimeError('Imported mesh count mismatch: expected %d, got %d.' % (len(records), len(imported)))
        _status('Restoring object / per-face materials...')
        for rec in records:
            matches = by_id.get(rec['id'], [])
            if len(matches) != 1:
                raise RuntimeError('Could not uniquely match imported mesh: ' + rec['id'])
            dest = rec['dest'] = matches[0]
            if _topology(dest) != rec['topology']:
                raise RuntimeError('Imported topology differs: ' + rec['source'])
            _restore_shaders(dest, rec['materials'])
            _copy_render_attrs(dest, rec['render'], warnings)
            _, fn = _fn(dest)
            if write_uv_sets and not rec['uvs'].issubset(set(fn.getUVSetNames())):
                warnings.append('UV set names differ: ' + rec['source'])
            if write_color_sets and not rec['colors'].issubset(set(fn.getColorSetNames())):
                warnings.append('Color set names differ: ' + rec['source'])
            _log('Restored: %s | %d faces, %d shading group(s)' %
                 (rec['source'], len(rec['materials']), len(set(rec['materials']))))
        # Check topology at all requested samples or start/middle/end.
        # Point comparison uses original scene evaluation (best for standard rig animation).
        _status('Validating %d sample frame(s)...' % len(check_frames))
        for f in check_frames:
            cmds.currentTime(f, edit=True, update=True)
            for rec in records:
                dest = rec['dest']
                if _topology(dest) != rec['topology'] or _topology(rec['source']) != rec['topology']:
                    raise RuntimeError('Topology changed at frame %g: %s' % (f, rec['source']))
                if f in point_frames:
                    # The preview settings are static snapshots. Do not silently
                    # replace sampled animated preview settings with a constant.
                    _verify_smooth(rec['source'], rec['smooth'])
                    if _shaders(rec['source']) != rec['materials'] or _shaders(dest) != rec['materials']:
                        raise RuntimeError('Material assignment changed at frame %g: %s' % (f, rec['source']))
                    if check_points:
                        expected = snapshots[(f, rec['id'])]
                        actual_source = _point_snapshot(rec['source'])
                        _assert_points(expected, actual_source,
                                       'SOURCE EVALUATION CHANGED (before/after export)', f, rec['source'])
                        _assert_points(expected, _point_snapshot(dest),
                                       'POST-IMPORT CACHE', f, rec['source'])
        # Apply preview settings only after all base-mesh checks: the proxy
        # and Alembic remain unsmoothed, so face IDs and cache size are preserved.
        cmds.currentTime(start, edit=True, update=True)
        _status('Restoring Smooth Mesh Preview settings...')
        for rec in records:
            _restore_smooth(rec['dest'], rec['smooth'])
            _log('Smooth restored: %s | display=%s, preview=%s, render=%s, usePreview=%s' %
                 (rec['source'], rec['smooth']['displaySmoothMesh'], rec['smooth']['smoothLevel'],
                  rec['smooth']['renderSmoothLevel'], rec['smooth']['useSmoothPreviewForRender']))
        _log('Smooth Mesh Preview verified on %d mesh(es).' % len(records))
        # Only touch display layers after all geometry/material/smooth checks pass.
        # The original shape visibility, including any animation, stays intact.
        cmds.currentTime(old_time, edit=True, update=True)
        for rec in records:
            _verify_smooth(rec['dest'], rec['smooth'])
        _set_text_attr(out_group, TAG, VERSION)
        _set_text_attr(out_group, 'agbCacheFile', file_path)
        _set_text_attr(out_group, META, '[]')  # compatibility with v1.0.x
        suffix = uuid.uuid4().hex[:6]
        prefix = '%s_%s' % (label, suffix)
        cache_layer = _new_layer('AGB_ALEMBIC_' + prefix, False)
        created_layers.append(cache_layer)
        # Include the output group and all imported descendants, so the cache
        # can be toggled by layer without changing its baked visibility curves.
        cmds.editDisplayLayerMembers(cache_layer, out_group)
        if _direct_layer(out_group) != cache_layer:
            raise RuntimeError('Could not register the cache group in its display layer.')
        for rec in records:
            if _direct_layer(rec['dest']) != cache_layer:
                _add_to_layer(cache_layer, rec['dest'])
        if blocked:
            warnings.append('Originals were NOT moved to a layer (instanced/shared shape): ' + ', '.join(blocked))
            warnings.append('Cache layer is hidden for safety. Resolve the shared instances before switching.')
        elif warnings:
            # Keep existing source display state untouched on validation warnings.
            warnings.append('Cache layer is hidden for safety; source layer membership is unchanged. Review the warnings.')
        else:
            original_layer = _new_layer('AGB_ORIGINAL_' + prefix, bool(not hide_original))
            created_layers.append(original_layer)
            for item in layer_items:
                # Record before the command, in case Maya modifies then raises.
                moved.append(item)
                _add_to_layer(original_layer, _resolve_source(item))
                if item['previous_layer']['name'] != 'defaultLayer':
                    _log('Previous layer saved: %s -> %s' % (item['path'], item['previous_layer']['name']))
            if hide_original:
                cmds.setAttr(cache_layer + '.visibility', True)
                originals_hidden = True
            else:
                _log('Original layer visible; cache layer hidden to avoid double rendering.')
        _set_text_attr(out_group, LAYER_META, json.dumps({
            'original': _layer_ref(original_layer) if original_layer else None,
            'cache': _layer_ref(cache_layer), 'members': moved}, ensure_ascii=False))
        if original_layer:
            _log('ORIGINAL display layer: ' + original_layer)
        _log('ALEMBIC display layer: ' + cache_layer)
        completed = True
        for warning in warnings:
            _log('WARNING: ' + warning)
        _status('Done: %d meshes | %s' % (len(records), out_group))
        _log('Cache: ' + file_path)
        return {'group': out_group, 'file': file_path, 'warnings': warnings,
                'mesh_count': len(records), 'originals_hidden': originals_hidden,
                'original_layer': original_layer, 'cache_layer': cache_layer}
    finally:
        if not completed:
            rollback_errors = _rollback_members(moved)
            # Never delete the recovery layer if restoring previous membership
            # failed; leave it visible and report the issue for manual repair.
            if rollback_errors and original_layer:
                try:
                    cmds.setAttr(original_layer + '.visibility', True)
                except Exception as exc:
                    _log('Layer recovery warning: ' + str(exc))
                _safe_delete([layer for layer in created_layers if layer != original_layer])
            else:
                _safe_delete(created_layers)
            if out_group:
                _safe_delete([out_group])
            _safe_delete(list(set(cmds.ls(type='AlembicNode') or []) - old_abc))
            if file_path and os.path.isfile(file_path):
                # Keep the external file for diagnosis; never remove a user's cache.
                _log('Exported file retained after failed bake: ' + file_path)
        if temp_group:
            _safe_delete([temp_group])
        _safe_delete(helpers)
        try:
            cmds.namespace(setNamespace=old_namespace)
            if dg and old_eval != 'off':
                cmds.evaluationManager(mode=old_eval)
            cmds.currentTime(old_time, edit=True, update=True)
            if completed and out_group:
                cmds.select(out_group, replace=True)
            elif old_selection:
                cmds.select([s for s in old_selection if cmds.objExists(s)], replace=True)
            else:
                cmds.select(clear=True)
        except Exception as exc:
            _log('Scene state restoration warning: ' + str(exc))
        finally:
            if chunk:
                cmds.undoInfo(closeChunk=True)
            BUSY = False


def _selected_output_groups():
    groups = []
    for node in cmds.ls(selection=True, long=True, objectsOnly=True) or []:
        while node and node.startswith('|'):
            if cmds.objExists(node + '.' + META) or cmds.objExists(node + '.' + LAYER_META):
                if node not in groups:
                    groups.append(node)
                break
            node = node.rsplit('|', 1)[0]
    if not groups:
        raise RuntimeError('Select an Alembic Geometry Baker output group.')
    return groups


def _switch_layers(groups, show_original):
    plans = []
    for group in groups:
        data = json.loads(cmds.getAttr(group + '.' + LAYER_META))
        if not data.get('original'):
            raise RuntimeError('No automatically managed original layer: ' + group)
        original_name = _resolve_layer(data['original'])
        cache_name = _resolve_layer(data['cache'])
        for item in data.get('members', []):
            if _direct_layer(_resolve_source(item)) != original_name:
                raise RuntimeError('Original mesh is no longer in its managed display layer: ' + item['path'])
        original = original_name + '.visibility'
        cache = cache_name + '.visibility'
        for plug in (original, cache):
            if not cmds.getAttr(plug, settable=True):
                raise RuntimeError('Display layer visibility is not editable: ' + plug)
        # Turn off the other layer first to avoid showing both together.
        plans.extend([(cache, False), (original, True)] if show_original else
                     [(original, False), (cache, True)])
    applied = []
    cmds.undoInfo(openChunk=True, chunkName='AGB Switch Display Layers')
    try:
        for plug, value in plans:
            applied.append((plug, cmds.getAttr(plug)))
            cmds.setAttr(plug, value)
        _status('Original layer ON / Alembic layer OFF.' if show_original else
                'Original layer OFF / Alembic layer ON.')
    except Exception:
        for plug, value in reversed(applied):
            try:
                cmds.setAttr(plug, value)
            except Exception as exc:
                _log('Layer switch rollback warning: ' + str(exc))
        raise
    finally:
        cmds.undoInfo(closeChunk=True)


def show_cache(*_):
    groups = _selected_output_groups()
    if any(not cmds.objExists(g + '.' + LAYER_META) for g in groups):
        raise RuntimeError('Show Alembic Layer requires a v1.0.2 or later output group.')
    _switch_layers(groups, False)


def restore_originals(*_):
    """Show originals, hide cache; supports legacy visibility metadata too."""
    groups = _selected_output_groups()
    layered = [g for g in groups if cmds.objExists(g + '.' + LAYER_META)]
    if layered:
        if len(layered) != len(groups):
            raise RuntimeError('Select either legacy or display-layer cache groups, not both.')
        _switch_layers(layered, True)
        return
    # Preflight all originals before changing any visibility.
    plans = []
    for group in groups:
        data = json.loads(cmds.getAttr(group + '.' + META) or '[]')
        if not data:
            raise RuntimeError('No automatically hidden source objects recorded: ' + group)
        if not cmds.getAttr(group + '.visibility', settable=True):
            raise RuntimeError('Cache visibility is locked: ' + group)
        items = []
        for item in data:
            plug = _resolve_source(item) + '.visibility'
            if not cmds.getAttr(plug, settable=True) or cmds.listConnections(plug, s=True, d=False):
                raise RuntimeError('Original visibility is no longer editable: ' + plug)
            items.append((plug, item['value']))
        plans.append((group, items))
    applied = []
    cmds.undoInfo(openChunk=True, chunkName='AGB Restore Originals')
    try:
        for group, items in plans:
            for plug, value in items:
                applied.append((plug, cmds.getAttr(plug)))
                cmds.setAttr(plug, value)
            plug = group + '.visibility'
            applied.append((plug, cmds.getAttr(plug)))
            cmds.setAttr(plug, False)
        _status('Original visibility restored; cache hidden.')
    except Exception:
        for plug, value in reversed(applied):
            try:
                cmds.setAttr(plug, value)
            except Exception:
                pass
        raise
    finally:
        cmds.undoInfo(closeChunk=True)


def _range_changed(*_):
    mode = cmds.optionMenu(UI['range'], q=True, value=True)
    custom = mode == 'Custom Range'
    if mode == 'Animation Range':
        start = cmds.playbackOptions(q=True, animationStartTime=True)
        end = cmds.playbackOptions(q=True, animationEndTime=True)
    elif not custom:
        start = cmds.playbackOptions(q=True, minTime=True)
        end = cmds.playbackOptions(q=True, maxTime=True)
    else:
        start = cmds.floatField(UI['start'], q=True, value=True)
        end = cmds.floatField(UI['end'], q=True, value=True)
    for key, val in [('start', start), ('end', end)]:
        cmds.floatField(UI[key], e=True, enable=custom, value=val)


def _browse(*_):
    folder = cmds.textFieldButtonGrp(UI['folder'], q=True, text=True)
    result = cmds.fileDialog2(fileMode=3, caption='Select Alembic cache directory', startingDirectory=folder)
    if result:
        cmds.textFieldButtonGrp(UI['folder'], e=True, text=result[0])


def _preview(*_):
    try:
        _, meshes = _selection_meshes()
        _status('%d non-intermediate polygon mesh(es) selected.' % len(meshes))
        for path in meshes:
            _log(path)
    except Exception as exc:
        _status(str(exc))


def _error(exc):
    _status('ERROR: ' + str(exc))
    traceback.print_exc()
    cmds.confirmDialog(title='Alembic Geometry Baker', message=str(exc), button=['OK'], defaultButton='OK', icon='critical')


def _restore_ui(*_):
    try:
        restore_originals()
    except Exception as exc:
        _error(exc)


def _show_cache_ui(*_):
    try:
        show_cache()
    except Exception as exc:
        _error(exc)


def _run_ui(*_):
    if BUSY:
        return
    cmds.scrollField(UI['log'], e=True, text='')
    cmds.button(UI['bake'], e=True, enable=False)
    try:
        _range_changed()
        result = bake(
            cmds.textFieldButtonGrp(UI['folder'], q=True, text=True),
            cmds.floatField(UI['start'], q=True, value=True),
            cmds.floatField(UI['end'], q=True, value=True),
            step=float(cmds.optionMenu(UI['step'], q=True, value=True)),
            geometry_mode=('local_transform' if cmds.optionMenu(UI['geometry_mode'], q=True, select=True) == 1
                           else 'world_vertices'),
            **{key: cmds.checkBox(UI[key], q=True, value=True) for key in
               ('hide_original', 'dg', 'write_uv_sets', 'write_color_sets',
                'write_visibility', 'verify_all', 'check_points', 'motion_blur')})
        message = '%d mesh(es) baked.\n%s\n\n%s' % (
            result['mesh_count'], result['file'],
            'Original layer OFF / Alembic layer ON.' if result['originals_hidden'] else 'Alembic layer OFF for safety.')
        if result['original_layer']:
            message += '\n\nDisplay Layers:\n' + result['original_layer'] + '\n' + result['cache_layer'] + '\nToggle V in the Layer Editor.'
        if result['warnings']:
            message += '\n\nWarnings: see the tool log before rendering.'
        cmds.confirmDialog(title='Bake complete', message=message, button=['OK'], defaultButton='OK')
    except Exception as exc:
        _error(exc)
    finally:
        if cmds.button(UI['bake'], exists=True):
            cmds.button(UI['bake'], e=True, enable=True)


def show():
    """Open the standalone Maya window."""
    if cmds.window(WINDOW, exists=True):
        cmds.deleteUI(WINDOW, window=True)
    UI.clear()
    win = cmds.window(WINDOW, title='nTools | Alembic Geometry Baker ' + VERSION,
                      widthHeight=(520, 680), sizeable=True)
    cmds.scrollLayout(childResizable=True)
    main = cmds.columnLayout(adjustableColumn=True, rowSpacing=7, columnAttach=('both', 12))
    cmds.text(label='ALEMBIC GEOMETRY BAKER', align='left', height=32, font='boldLabelFont')
    cmds.text(label='Select group(s) or mesh(es) in Outliner. Original rig is preserved.', align='left', wordWrap=True)
    cmds.button(label='Check Selected Meshes', height=28, command=_preview)
    cmds.separator(height=10, style='in')
    cmds.text(label='Frame Range', align='left', font='boldLabelFont')
    UI['range'] = cmds.optionMenu(changeCommand=_range_changed)
    for option in ('Time Slider', 'Animation Range', 'Custom Range'):
        cmds.menuItem(label=option)
    cmds.rowLayout(numberOfColumns=3, adjustableColumn=3, columnWidth3=(155, 155, 155))
    for key, label in [('start', 'Start Frame'), ('end', 'End Frame')]:
        cmds.columnLayout(adjustableColumn=True)
        cmds.text(label=label, align='left')
        UI[key] = cmds.floatField(precision=3, width=145)
        cmds.setParent('..')
    cmds.columnLayout(adjustableColumn=True)
    cmds.text(label='Step', align='left')
    UI['step'] = cmds.optionMenu(width=145)
    for option in ('1.0', '0.5', '0.25'):
        cmds.menuItem(label=option)
    cmds.setParent('..')
    cmds.setParent(main)
    UI['folder'] = cmds.textFieldButtonGrp(label='Output Directory', text=_default_dir(),
                                           buttonLabel='Browse...', buttonCommand=_browse,
                                           adjustableColumn=2, columnWidth3=(100, 310, 75))
    cmds.separator(height=10, style='in')
    cmds.text(label='Material Restoration', align='left', font='boldLabelFont')
    cmds.text(label='Object Assign + Per-Face Assign: always ON / verified after import', align='left', wordWrap=True)
    cmds.text(label='Smooth Mesh Preview + render divisions: always ON / verified after import', align='left', wordWrap=True)
    UI['hide_original'] = cmds.checkBox(label='Hide ORIGINAL display layer after successful validation', value=True)
    UI['dg'] = cmds.checkBox(label='Use DG Evaluation during bake (restore afterwards)', value=True)
    UI['motion_blur'] = cmds.checkBox(label='Motion Blur Samples (+/- 0.25 frames, step <= 0.25)', value=False)
    cmds.frameLayout(label='Advanced Settings', collapsable=True, collapse=True, marginWidth=8, marginHeight=6)
    cmds.columnLayout(adjustableColumn=True, rowSpacing=4)
    cmds.text(label='Geometry Mode', align='left')
    UI['geometry_mode'] = cmds.optionMenu()
    cmds.menuItem(label='Local Mesh + World Transform (Recommended)')
    cmds.menuItem(label='World-Space Vertices (Alternative)')
    cmds.text(label='Source / proxy position preflight is always enabled.', align='left', wordWrap=True)
    for key, label, value in (
        ('write_uv_sets', 'Write all UV Sets', True),
        ('write_color_sets', 'Write Color Sets', True),
        ('write_visibility', 'Write DAG Visibility', True),
        ('verify_all', 'Verify topology at every cached sample (slower)', False),
        ('check_points', 'Validate cache world positions at start / middle / end', True),
    ):
        UI[key] = cmds.checkBox(label=label, value=value)
    cmds.text(label='Default topology check: start / middle / end. Fixed topology only.', align='left', wordWrap=True)
    cmds.setParent(main)
    UI['bake'] = cmds.button(label='Bake to Alembic  |  Export + Import + Restore', height=44,
                            backgroundColor=(0.24, 0.40, 0.53), command=_run_ui)
    cmds.text(label='Switch layers in Channel Box / Layer Editor (V), or select the cache group and use:', align='left', wordWrap=True)
    cmds.button(label='Show Originals / Hide Alembic', height=29, command=_restore_ui)
    cmds.button(label='Show Alembic / Hide Originals', height=29, command=_show_cache_ui)
    cmds.separator(height=8, style='in')
    UI['status'] = cmds.text(label='Ready.', align='left', wordWrap=True)
    UI['log'] = cmds.scrollField(editable=False, wordWrap=True, height=155, text='')
    _range_changed()
    cmds.showWindow(win)
    return win


if __name__ == '__main__':
    show()
