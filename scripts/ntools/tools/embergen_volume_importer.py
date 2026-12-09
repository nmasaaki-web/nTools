# -*- coding: utf-8 -*-
# EmberGen Volume Importer v1.6.1 | Maya Python 3 / MtoA / optional Bifrost
import os
import re
import math
import traceback
from contextlib import contextmanager
import maya.cmds as cmds


@contextmanager
def undo_chunk(name):
    cmds.undoInfo(openChunk=True, chunkName=name)
    try:
        yield
    finally:
        cmds.undoInfo(closeChunk=True)


def popup(title, message):
    print('[EmberGen] ' + title + '\n' + message)
    cmds.confirmDialog(title=title, message=message, button=['OK'])


def load_plugin(name):
    if not cmds.pluginInfo(name, q=True, loaded=True):
        cmds.loadPlugin(name, quiet=True)


def string_attr(node, attr, value):
    cmds.setAttr(node + '.' + attr, value, type='string')


def enum_set(node, attr, label):
    entries = cmds.attributeQuery(attr, node=node, listEnum=True)[0].split(':')
    index = 0
    for entry in entries:
        name, sep, number = entry.partition('=')
        if sep:
            index = int(number)
        if name.lower() == label.lower():
            cmds.setAttr(node + '.' + attr, index)
            return
        index += 1
    raise RuntimeError('Unknown enum: {}.{} = {}'.format(node, attr, label))


def sequence_info(path, enabled=True):
    path = os.path.abspath(path).replace('\\', '/')
    match = re.match(r'^(.*?)(\d+)(\.vdb)$', os.path.basename(path), re.I)
    if not enabled or not match:
        return path, None, None
    prefix, digits, ext = match.groups()
    folder = os.path.dirname(path)
    pad = len(digits)
    pattern = re.compile(r'^' + re.escape(prefix) + r'(\d{' + str(pad) + r'})' + re.escape(ext) + r'$', re.I)
    frames = sorted({int(m.group(1)) for f in os.listdir(folder)
                     for m in [pattern.match(f)] if m and os.path.isfile(os.path.join(folder, f))})
    if len(frames) < 2:
        return path, None, None
    if frames[-1] - frames[0] + 1 != len(frames):
        raise RuntimeError('VDB sequence has missing frames. Disable Auto Detect to import a single file.')
    return folder + '/' + prefix + '#' * pad + ext, frames[0], frames[-1]


def set_grids(shape, grids):
    plug = shape + '.grids'
    if cmds.getAttr(plug, type=True) == 'stringArray':
        cmds.setAttr(plug, len(grids), *grids, type='stringArray')
    else:
        cmds.setAttr(plug, ' '.join(grids), type='string')


def control(root, name, label, default, targets, minimum=0, maximum=None):
    kw = dict(longName=name, niceName=label, attributeType='double',
              defaultValue=default, minValue=minimum, keyable=True)
    if maximum is not None:
        kw['maxValue'] = maximum
    cmds.addAttr(root, **kw)
    for target in targets:
        cmds.connectAttr(root + '.' + name, target, force=True)



# Playback is driven by a time-dependent Maya expression (saved in the .ma/.mb
# scene), not by scriptJobs. This survives reopening and batch rendering.
# No Frame Offset control: Start Frame has one unambiguous meaning.
def evaluate_playback(scene_frame, start_frame, speed, source_first, source_last,
                      hide_before=True, hold_last=False):
    """Pure reference implementation for the per-frame Maya expression."""
    if source_last < source_first or speed <= 0 or not math.isfinite(speed):
        raise ValueError('Invalid VDB frame range or playback speed')
    elapsed = float(scene_frame) - float(start_frame)
    offset = math.floor(max(0.0, elapsed) * speed + 0.000001)
    frame = min(source_last, source_first + offset)
    visible = ((elapsed >= 0 or not hide_before) and
               (offset <= source_last - source_first or hold_last))
    return int(frame), bool(visible)


def playback_expression(root, shape, first, last):
    """Return a Maya MEL expression for one imported VDB sequence.

    Names must be unique, simple, root-level Maya names. They are taken from
    Maya-created nodes, not user-entered untrusted expression fragments.
    """
    root = root.rsplit('|', 1)[-1]
    shape = shape.rsplit('|', 1)[-1]
    for node in (root, shape):
        if not re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*$', node):
            raise ValueError('Unsafe Maya expression node name: ' + node)
    first, last = int(first), int(last)
    if last < first:
        raise ValueError('Invalid source frame range')
    # Clamp the VDB frame but independently control visibility outside range.
    # floor() deliberately holds source frames when speed < 1 (no VDB blending).
    return (
        'float $egElapsed = frame - {r}.startFrame;\n'
        'float $egSourceOffset = floor(max(0, $egElapsed) * {r}.playbackSpeed + 0.000001);\n'
        '{s}.frame = clamp({a}, {b}, {a} + $egSourceOffset);\n'
        '{s}.visibility = (($egElapsed >= 0 || {r}.hideBeforeStart == 0) && '
        '($egSourceOffset <= {n} || {r}.holdLastFrame == 1));\n'
    ).format(r=root, s=shape, a=first, b=last, n=last - first)


def _playback_bool(root, name, label, initial):
    cmds.addAttr(root, longName=name, niceName=label,
                 attributeType='bool', defaultValue=bool(initial), keyable=True)


def create_playback_controls(root, shape, source_first, source_last, start_frame,
                             playback_speed=1.0, hide_before=True, hold_last=False):
    """Attach editable Maya timing controls to an aiVolume VDB sequence.

    The parent visibility stays artist-editable. The aiVolume shape visibility
    and optional Bifrost VP2 child follow the playback range instead.
    """
    if not math.isfinite(playback_speed) or not 0.05 <= playback_speed <= 8.0:
        raise ValueError('Playback Speed must be between 0.05 and 8.0.')
    if source_last < source_first:
        raise ValueError('Invalid VDB source range')
    source = cmds.connectionInfo(shape + '.frame', sourceFromDestination=True) or ''
    if source:
        raise RuntimeError('The VDB frame is already driven: ' + source)
    if cmds.connectionInfo(shape + '.visibility', sourceFromDestination=True):
        raise RuntimeError('Volume Shape Visibility already has an input. Not overwritten.')
    attr_names = ('startFrame', 'playbackSpeed', 'hideBeforeStart', 'holdLastFrame',
                  'egSourceFirst', 'egSourceLast', 'egPlaybackVersion')
    for name in attr_names:
        if cmds.objExists(root + '.' + name):
            raise RuntimeError('Existing playback control not overwritten: ' + name)
    expression = None
    created_attrs = []
    synced = []
    try:
        cmds.addAttr(root, longName='startFrame', niceName='Start Frame',
                     attributeType='long', defaultValue=int(start_frame), keyable=True)
        created_attrs.append('startFrame')
        cmds.addAttr(root, longName='playbackSpeed', niceName='Playback Speed',
                     attributeType='double', defaultValue=float(playback_speed),
                     minValue=0.05, maxValue=8.0, keyable=True)
        created_attrs.append('playbackSpeed')
        _playback_bool(root, 'hideBeforeStart', 'Hide Before Start', hide_before)
        created_attrs.append('hideBeforeStart')
        _playback_bool(root, 'holdLastFrame', 'Hold Last Frame', hold_last)
        created_attrs.append('holdLastFrame')
        cmds.addAttr(root, longName='egSourceFirst', attributeType='long',
                     defaultValue=int(source_first), hidden=True)
        created_attrs.append('egSourceFirst')
        cmds.addAttr(root, longName='egSourceLast', attributeType='long',
                     defaultValue=int(source_last), hidden=True)
        created_attrs.append('egSourceLast')
        cmds.addAttr(root, longName='egPlaybackVersion', attributeType='long',
                     defaultValue=1, hidden=True)
        created_attrs.append('egPlaybackVersion')
        expression = cmds.expression(
            name=root.rsplit('|', 1)[-1] + '_VDB_Playback_EXPR',
            string=playback_expression(root, shape, source_first, source_last),
            alwaysEvaluate=True)
        for child in preview_children(root):
            sync_preview_visibility(shape, child)
            synced.append(child)
    except Exception:
        # Preserve older scenes even when an expression or Bifrost connection
        # fails to compile. No connection or attribute should be left behind.
        for child in reversed(synced):
            target = child + '.visibility'
            try:
                if (cmds.connectionInfo(target, sourceFromDestination=True) or '') == shape + '.visibility':
                    cmds.disconnectAttr(shape + '.visibility', target)
            except Exception:
                pass
        if expression and cmds.objExists(expression):
            try:
                cmds.delete(expression)
            except Exception:
                pass
        for name in reversed(created_attrs):
            try:
                cmds.deleteAttr(root + '.' + name)
            except Exception:
                pass
        raise
    print('[EmberGen] Playback: source {}-{}, Maya start {}, speed {}x; '
          'hide before {}, hold last {}.'.format(
              source_first, source_last, start_frame, playback_speed,
              hide_before, hold_last))
    return expression


def sync_preview_visibility(shape, preview_transform):
    """Keep the Bifrost viewport preview in sync with aiVolume shape visibility."""
    source = shape + '.visibility'
    target = preview_transform + '.visibility'
    old = cmds.connectionInfo(target, sourceFromDestination=True) or ''
    if old == source:
        return
    if old:
        raise RuntimeError('Existing VP2 visibility connection was not replaced: ' + old)
    cmds.connectAttr(source, target, force=False)



def selected_volume():
    found = set()
    for node in cmds.ls(sl=True, long=True, objectsOnly=True) or []:
        candidates = [node]
        # Selecting a preview child also resolves its owning volume.
        candidates += cmds.listRelatives(node, parent=True, fullPath=True) or []
        for candidate in candidates[:]:
            candidates += cmds.listRelatives(candidate, parent=True, fullPath=True) or []
        for candidate in candidates:
            if cmds.nodeType(candidate) == 'aiVolume':
                found.add(candidate)
            elif cmds.nodeType(candidate) == 'transform':
                found.update(cmds.listRelatives(candidate, shapes=True, type='aiVolume', fullPath=True) or [])
    if len(found) != 1:
        raise RuntimeError('Select exactly one aiVolume or its transform in the Outliner.')
    shape = found.pop()
    return cmds.listRelatives(shape, parent=True, fullPath=True)[0], shape


# Bifrost preview: direct graph output, all four offline output categories disabled.
RENDER_FLAGS = ('displayFinalInRenderer', 'displayProxyInRenderer',
                'displayDiagnosticInRenderer', 'displayOutputsInRenderer')


def secure_preview(graph):
    for attr in RENDER_FLAGS + ('displayOutputsInViewport',):
        if not cmds.objExists(graph + '.' + attr):
            raise RuntimeError('Bifrost render exclusion is unavailable: ' + attr)
    for attr in RENDER_FLAGS:
        plug = graph + '.' + attr
        cmds.setAttr(plug, lock=False)
        cmds.setAttr(plug, False)
        cmds.setAttr(plug, lock=True)
        if cmds.getAttr(plug) or not cmds.getAttr(plug, lock=True):
            raise RuntimeError('Cannot enforce render exclusion: ' + plug)
    cmds.setAttr(graph + '.displayOutputsInViewport', True)
    # Additional ray-visibility protection; not the primary exclusion mechanism.
    for attr in ('primaryVisibility', 'castsShadows', 'receiveShadows',
                 'visibleInReflections', 'visibleInRefractions', 'aiVisibleInDiffuseReflection',
                 'aiVisibleInDiffuseTransmission', 'aiVisibleInSpecularReflection',
                 'aiVisibleInSpecularTransmission', 'aiVisibleInVolume'):
        plug = graph + '.' + attr
        if cmds.objExists(plug) and cmds.getAttr(plug, settable=True):
            cmds.setAttr(plug, False)
            cmds.setAttr(plug, lock=True)


def graph_nodes(graph, scope='/'):
    return {str(n).strip('/').rsplit('/', 1)[-1]
            for n in (cmds.vnnCompound(graph, scope, listNodes=True) or [])}


def add_graph_node(graph, name, namespaces, scope='/'):
    candidates = ['BifrostGraph,' + ns + ',' + name for ns in namespaces]
    def attempt(candidate):
        before = graph_nodes(graph, scope)
        try:
            cmds.vnnCompound(graph, scope, addNode=candidate)
            after = graph_nodes(graph, scope) - before
            if len(after) == 1:
                return scope.rstrip('/') + '/' + after.pop()
        except Exception:
            pass
        for extra in graph_nodes(graph, scope) - before:
            cmds.vnnCompound(graph, scope, removeNode=extra)
        return None
    for candidate in candidates:
        result = attempt(candidate)
        if result:
            return result
    # The library namespace can differ across Bifrost versions.
    try:
        for library in cmds.vnn(libraries='BifrostGraph') or []:
            for item in cmds.vnn(nodes=['BifrostGraph', library]) or []:
                item = str(item)
                if re.split(r'[, :]+', item)[-1] != name:
                    continue
                if item.startswith('BifrostGraph,'):
                    candidate = item
                elif ',' in item:
                    candidate = 'BifrostGraph,' + item
                elif '::' in item:
                    ns, tail = item.rsplit('::', 1)
                    candidate = 'BifrostGraph,' + ns + ',' + tail
                else:
                    candidate = 'BifrostGraph,' + library + ',' + item
                result = attempt(candidate)
                if result:
                    return result
    except Exception as exc:
        print('[EmberGen] Node discovery: ' + str(exc))
    raise RuntimeError('Bifrost node not found: ' + name)


def add_vdb_reader(graph):
    try:
        return add_graph_node(graph, 'read_OpenVDB', ('File::Geometry',))
    except RuntimeError:
        return add_graph_node(graph, 'read_OpenVDB_volume', ('File::Geometry',))


def port_type(graph, node, port):
    value = cmds.vnnNode(graph, node, queryPortDataType=port)
    if isinstance(value, (list, tuple)):
        return value[0] if value else ''
    return str(value or '')


def port_names(graph, node):
    # Maya/Bifrost can return either 'filename' or 'read_OpenVDB.filename'.
    # vnnNode queryPortDataType takes the local port name; vnnConnect takes
    # the full node/port path. Normalize once before either operation.
    raw = cmds.vnnNode(graph, node, listPorts=True) or []
    if isinstance(raw, str):
        raw = [raw]
    prefix = node.strip('/') + '.'
    leaf_prefix = node.rsplit('/', 1)[-1] + '.'
    names = []
    for entry in raw:
        name = str(entry).strip().lstrip('/')
        for candidate in (prefix, leaf_prefix):
            if name.startswith(candidate):
                name = name[len(candidate):]
                break
        if name and name not in names:
            names.append(name)
    print('[EmberGen] Bifrost ports {}: {}'.format(node, names))
    return names


def graph_input(graph, reader, source, port, name, grayscale=False):
    typ = port_type(graph, reader, port)
    if not typ:
        raise RuntimeError('Bifrost port has no type: ' + port)
    print('[EmberGen] Bifrost input: {}.{} ({}) <- {}'.format(reader, port, typ, source))
    cmds.vnnCompound(graph, '/', createInputPort=[name, typ])
    cmds.vnnConnect(graph, '/input.' + name, reader + '.' + port)
    target = graph + '.' + name
    if not cmds.objExists(target):
        raise RuntimeError('Bifrost did not expose Maya input: ' + name)
    if grayscale:
        children = cmds.attributeQuery(name, node=graph, listChildren=True) or []
        if len(children) != 3:
            raise RuntimeError('Cannot expose RGB control on Bifrost input: ' + name)
        for child in children:
            cmds.connectAttr(source, graph + '.' + child, force=True)
    else:
        cmds.connectAttr(source, target, force=True)


def output_port(graph, node, names):
    ports = port_names(graph, node)
    for p in names:
        if p in ports:
            typ = port_type(graph, node, p)
            if typ:
                return p, typ
    raise RuntimeError('Output not found on {}: {}'.format(node, ports))


def graph_output(graph, node, names, explicit_type=None):
    p, reported_type = output_port(graph, node, names)
    # The viewport settings compound is automatically lifted over the
    # array from read_OpenVDB. VNN may report its scalar signature Object
    # rather than the evaluated array<Object> type before compilation.
    t = explicit_type or reported_type
    cmds.vnnCompound(graph, '/', createOutputPort=['preview_volume', t])
    actual = cmds.vnnCompound(graph, '/', queryPortDataType='preview_volume')
    if isinstance(actual, (tuple, list)):
        actual = actual[0] if actual else ''
    if str(actual).replace(' ', '') != t.replace(' ', ''):
        raise RuntimeError('Preview output type mismatch: expected {}, got {}'.format(t, actual))
    cmds.vnnConnect(graph, node + '.' + p, '/output.preview_volume')
    print('[EmberGen] Preview output {}.{} (reported {}, declared {})'.format(node, p, reported_type, t))


def preview_children(root):
    return [n for n in (cmds.listRelatives(root, children=True, type='transform', fullPath=True) or [])
            if cmds.objExists(n + '.egViewportPreview') and cmds.getAttr(n + '.egViewportPreview')]


def delete_preview(child):
    # Only delete utility nodes explicitly owned by this preview.
    helpers = []
    if cmds.objExists(child + '.egPreviewHelpers'):
        helpers = cmds.listConnections(child + '.egPreviewHelpers', source=True, destination=False) or []
    cmds.delete(child)
    for helper in set(helpers):
        if cmds.objExists(helper) and cmds.nodeType(helper) == 'multiplyDivide':
            cmds.delete(helper)


# Only VP2 is affected by these modes. Arnold keeps the full VDB.
VP2_MODES = ('Lightweight', 'Density Only', 'Original Display')


def set_preview_port(graph, node, port, value):
    cmds.vnnNode(graph, node, setPortDefaultValues=[port, str(value)])
    print('[EmberGen] VP2 {}.{} = {}'.format(node, port, value))


def configure_preview_output(graph, reader, mode):
    if mode not in VP2_MODES:
        raise RuntimeError('Unknown VP2 quality: ' + str(mode))
    outputs = ('volumes', 'volume', 'out_volumes', 'out_volume')
    if mode == 'Original Display':
        graph_output(graph, reader, outputs)
        return

    # The supported EmberGen export convention uses the source grid density.
    # Leave rename_properties at the installed default (known to display smoke).
    if 'properties' not in port_names(graph, reader):
        raise RuntimeError('Density filter unavailable; try Original Display.')
    set_preview_port(graph, reader, 'properties', 'density')
    if mode == 'Density Only':
        graph_output(graph, reader, outputs)
        return

    settings = add_graph_node(graph, 'set_viewport_volume_settings',
                              ('Rendering::Materials', 'Rendering::Viewport',
                               'Rendering::Utilities', 'Rendering',
                               'Geometry::Volume', 'Geometry::Properties', 'Geometry'))
    # NanoVTT is the installed default in Bifrost 2.7+. No guessed enum ordinal.
    available = set(port_names(graph, settings))
    options = {'quality': 0.35, 'interactive_quality': 0.2,
               'coarsen_tile_tree': 1, 'precompute_lighting': 'false',
               'geometry_depth_test': 'true', 'auto_quality': 'true',
               'target_fps': 24, 'interactive_target_fps': 30,
               'coarsen_tile_tree_start': 1}
    required = ('volume', 'quality', 'interactive_quality', 'coarsen_tile_tree',
                'geometry_depth_test', 'precompute_lighting')
    if not set(required).issubset(available):
        raise RuntimeError('VP2 quality ports unavailable; try Density Only.')
    for port, value in options.items():
        if port in available:
            set_preview_port(graph, settings, port, value)
    reader_port, reader_type = output_port(graph, reader, outputs)
    cmds.vnnConnect(graph, reader + '.' + reader_port, settings + '.volume')
    # The array overload of the viewport settings node may report Object
    # before compilation; match the source reader's actual array output.
    output_type = 'array<Object>' if reader_port in ('volumes', 'out_volumes') else reader_type
    graph_output(graph, settings, ('out_volume', 'volume'), explicit_type=output_type)


def make_preview(root, shape, mode='Lightweight'):
    load_plugin('bifrostGraph')
    child = None
    try:
        leaf = root.rsplit('|', 1)[-1].replace(':', '_')
        child = cmds.createNode('transform', name=leaf + '_VP2_PREVIEW', parent=root)
        child = cmds.ls(child, long=True)[0]
        graph = cmds.createNode('bifrostGraphShape', name=leaf + '_VP2_PREVIEWShape', parent=child)
        graph = cmds.ls(graph, long=True)[0]
        secure_preview(graph)
        reader = add_vdb_reader(graph)
        ports = port_names(graph, reader)
        if 'filename' not in ports:
            raise RuntimeError('Bifrost reader filename port not found: ' + str(ports))
        graph_input(graph, reader, shape + '.filename', 'filename', 'vdb_file')
        if cmds.getAttr(shape + '.useFrameExtension'):
            if 'frame' not in ports:
                raise RuntimeError('Bifrost reader frame port not found.')
            graph_input(graph, reader, shape + '.frame', 'frame', 'vdb_frame')
        configure_preview_output(graph, reader, mode)
        secure_preview(graph)
        if cmds.objExists(root + '.egPlaybackVersion'):
            sync_preview_visibility(shape, child)
        cmds.addAttr(child, longName='egViewportPreview', attributeType='bool', defaultValue=True)
        cmds.setAttr(child + '.egViewportPreview', lock=True)
        try:
            if cmds.objExists(child + '.useOutlinerColor'):
                cmds.setAttr(child + '.useOutlinerColor', True)
                cmds.setAttr(child + '.outlinerColor', 0.25, 0.65, 0.95, type='float3')
        except Exception:
            pass
        return child
    except Exception:
        if child and cmds.objExists(child):
            delete_preview(child)
        raise


class EmberGenVolumeImporter:
    WINDOW = 'emberGenVolumeImporter'
    TEMPERATURE_RANGE = 2.0

    def __init__(self):
        self.show()

    def browse(self, *_):
        paths = cmds.fileDialog2(fileMode=1, caption='Select EmberGen VDB', fileFilter='OpenVDB (*.vdb)')
        if paths:
            cmds.textFieldButtonGrp(self.file_field, e=True, text=paths[0].replace('\\', '/'))

    def fire_mode(self):
        return cmds.radioButtonGrp(self.mode, q=True, select=True) == 1

    def mode_change(self, *_):
        fire = self.fire_mode()
        cmds.columnLayout(self.temp_layout, e=True, manage=fire)
        name = cmds.textFieldGrp(self.name, q=True, text=True)
        if name in ('EmberGen_Fire', 'EmberGen_Smoke', 'EmberGen_Volume'):
            cmds.textFieldGrp(self.name, e=True, text='EmberGen_Fire' if fire else 'EmberGen_Smoke')

    def create(self, *_):
        created = []
        root = None
        try:
            path = cmds.textFieldButtonGrp(self.file_field, q=True, text=True).strip()
            if not os.path.isfile(path) or not path.lower().endswith('.vdb'):
                raise RuntimeError('Select a valid VDB file first.')
            load_plugin('mtoa')
            fire = self.fire_mode()
            divisor = cmds.floatFieldGrp(self.divisor, q=True, value1=True)
            if fire and (not math.isfinite(divisor) or divisor <= 0):
                raise RuntimeError('Temperature Range must be positive.')
            filename, first, last = sequence_info(path, cmds.checkBox(self.sequence, q=True, value=True))
            start = cmds.intFieldGrp(self.start, q=True, value1=True)
            speed = cmds.floatFieldGrp(self.playback_speed, q=True, value1=True)
            hide_before = cmds.checkBox(self.hide_before, q=True, value=True)
            hold_last = cmds.checkBox(self.hold_last, q=True, value=True)
            name = re.sub(r'[^a-zA-Z0-9_]', '_', cmds.textFieldGrp(self.name, q=True, text=True).strip()) or 'EmberGen_Volume'
            if name[0].isdigit():
                name = 'VDB_' + name
            with undo_chunk('Import EmberGen Volume'):
                try:
                    root = cmds.createNode('transform', name=name)
                    created.append(root)
                    shape = cmds.createNode('aiVolume', name=root + 'Shape', parent=root)
                    is_sequence = first is not None
                    cmds.setAttr(shape + '.useFrameExtension', is_sequence)
                    if is_sequence:
                        cmds.setAttr(shape + '.frame', first)
                    string_attr(shape, 'filename', filename)
                    set_grids(shape, ['density', 'temperature'] if fire else ['density'])
                    cmds.setAttr(shape + '.stepSize', 0)
                    cmds.setAttr(shape + '.stepScale', 1)
                    if is_sequence:
                        # Driven timing replaces fixed keyframe locations. The
                        # parent Channel Box can be edited after importing.
                        expr = create_playback_controls(root, shape, first, last, start,
                                                        playback_speed=speed,
                                                        hide_before=hide_before,
                                                        hold_last=hold_last)
                        created.append(expr)
                    else:
                        print('[EmberGen] Static VDB: playback controls are unnecessary.')
                    shader = cmds.shadingNode('aiStandardVolume', asShader=True, name=root + '_VolumeShader')
                    created.append(shader)
                    string_attr(shader, 'densityChannel', 'density')
                    string_attr(shader, 'scatterColorChannel', '')
                    string_attr(shader, 'emissionChannel', '')
                    enum_set(shader, 'interpolation', 'tricubic')
                    enum_set(shader, 'emissionMode', 'blackbody' if fire else 'none')
                    enum_set(shader, 'emissionScaling', 'none')
                    # Keep v1.1 behavior deliberately: both nodes use temperature.
                    string_attr(shader, 'temperatureChannel', 'temperature' if fire else '')
                    cmds.setAttr(shader + '.emission', 1 if fire else 0)
                    cmds.setAttr(shader + '.scatterAnisotropy', 0)
                    brightness = 0.3 if fire else 0.5
                    control(root, 'smokeDensity', 'Smoke Density', 1, [shader + '.density'])
                    control(root, 'smokeBrightness', 'Smoke Brightness', brightness,
                            [shader + '.scatterColor' + c for c in 'RGB'], maximum=1)
                    control(root, 'smokeScatter', 'Smoke Scatter', 1, [shader + '.scatter'], maximum=1)
                    if fire:
                        sample = cmds.shadingNode('aiVolumeSampleFloat', asUtility=True, name=root + '_TemperatureRemap')
                        created.append(sample)
                        string_attr(sample, 'channel', 'temperature')
                        enum_set(sample, 'interpolation', 'tricubic')
                        for attr, value in dict(inputMin=0, inputMax=divisor, outputMin=0, outputMax=1,
                                                contrast=1, contrastPivot=0.5, bias=0.5, gain=0.5,
                                                clampMin=False, clampMax=False).items():
                            cmds.setAttr(sample + '.' + attr, value)
                        cmds.connectAttr(sample + '.outValue', shader + '.temperature', force=True)
                        control(root, 'fireTemperature', 'Fire Temperature (炎の温度)', 1, [sample + '.outputMax'])
                        control(root, 'fireIntensity', 'Fire Intensity', 1, [shader + '.blackbodyIntensity'])
                        control(root, 'blackbodyKelvin', 'Blackbody Kelvin', 5000, [shader + '.blackbodyKelvin'], minimum=1)
                        control(root, 'blackbodyContrast', 'Blackbody Contrast', 1, [shader + '.blackbodyContrast'])
                        control(root, 'temperatureRange', 'Temperature Range (温度補正)', divisor, [sample + '.inputMax'], minimum=0.000001)
                    else:
                        cmds.setAttr(shader + '.blackbodyIntensity', 0)
                    control(root, 'stepScale', 'Step Scale', 1, [shape + '.stepScale'], minimum=0.01)
                    sg = cmds.sets(renderable=True, noSurfaceShader=True, empty=True, name=root + '_SG')
                    created.append(sg)
                    cmds.connectAttr(shader + '.outColor', sg + '.volumeShader', force=True)
                    if cmds.objExists(sg + '.aiVolumeShader'):
                        cmds.connectAttr(shader + '.outColor', sg + '.aiVolumeShader', force=True)
                    cmds.sets(shape, e=True, forceElement=sg)
                    cmds.select(root, r=True)
                except Exception:
                    for node in reversed(created):
                        if cmds.objExists(node):
                            cmds.delete(node)
                    raise
            cmds.inViewMessage(amg='EmberGen Volume created.', pos='midCenter', fade=True)
        except Exception as exc:
            traceback.print_exc()
            popup('Import failed', str(exc))

    def preview_on(self, *_):
        try:
            root, shape = selected_volume()
            with undo_chunk('Create or Rebuild VP2 Volume Preview'):
                existing = preview_children(root)
                # Retain only previews whose offline outputs are secured.
                for child in existing:
                    graphs = cmds.listRelatives(child, shapes=True, type='bifrostGraphShape', fullPath=True) or []
                    try:
                        if len(graphs) != 1:
                            raise RuntimeError('Invalid old preview.')
                        secure_preview(graphs[0])
                    except Exception:
                        delete_preview(child)
                        raise
                mode = cmds.optionMenuGrp(self.vp2_mode, q=True, value=True)
                new = make_preview(root, shape, mode)
                for child in existing:
                    delete_preview(child)
                leaf = root.rsplit('|', 1)[-1].replace(':', '_')
                if new.rsplit('|', 1)[-1] != leaf + '_VP2_PREVIEW':
                    cmds.rename(new, leaf + '_VP2_PREVIEW')
                cmds.select(root, r=True)
            cmds.inViewMessage(amg='VP2 preview rebuilt: ' + mode + ' (offline output disabled).', pos='midCenter', fade=True)
        except Exception as exc:
            traceback.print_exc()
            popup('Viewport preview failed', str(exc) + '\n\nArnold volume unchanged. Previous safe preview retained if available.')

    def preview_off(self, *_):
        try:
            root, _ = selected_volume()
            with undo_chunk('Remove VP2 Volume Preview'):
                children = preview_children(root)
                for child in children:
                    delete_preview(child)
                cmds.select(root, r=True)
            cmds.inViewMessage(amg='VP2 preview removed.' if children else 'No VP2 preview found.', pos='midCenter', fade=True)
        except Exception as exc:
            popup('Remove preview failed', str(exc))

    def show(self):
        if cmds.window(self.WINDOW, exists=True):
            cmds.deleteUI(self.WINDOW)
        cmds.window(self.WINDOW, title='EmberGen Volume Importer v1.6.1', widthHeight=(510, 480), sizeable=True, resizeToFitChildren=False)
        form = cmds.formLayout()
        self.scroll = cmds.scrollLayout(
            parent=form, childResizable=True,
            minChildWidth=420, borderVisible=False
        )
        cmds.formLayout(form, e=True, attachForm=[
            (self.scroll, 'top', 6), (self.scroll, 'bottom', 6),
            (self.scroll, 'left', 8), (self.scroll, 'right', 8)
        ])
        main = cmds.columnLayout(parent=self.scroll, adjustableColumn=True, rowSpacing=5)
        cmds.text(label='EMBERGEN VOLUME IMPORTER', font='boldLabelFont', height=30)
        cmds.text(label='OpenVDB | Arnold CPU / GPU | Bifrost VP2')
        cmds.separator(height=10)
        self.name = cmds.textFieldGrp(label='Object Name', text='EmberGen_Fire', columnWidth2=(155, 200), adjustableColumn2=2)
        self.file_field = cmds.textFieldButtonGrp(label='VDB File', buttonLabel='Browse', buttonCommand=self.browse, columnWidth3=(85, 220, 65), adjustableColumn3=2)
        self.sequence = cmds.checkBox(label='Auto Detect VDB Sequence', value=True)
        self.start = cmds.intFieldGrp(numberOfFields=1, label='Maya Start Frame', value1=1, columnWidth2=(155, 120), adjustableColumn2=2)
        self.playback_speed = cmds.floatFieldGrp(numberOfFields=1, label='Playback Speed', value1=1.0,
                                               precision=2,
                                               columnWidth2=(155, 120), adjustableColumn2=2)
        self.hide_before = cmds.checkBox(label='Hide Before Start', value=True)
        self.hold_last = cmds.checkBox(label='Hold Last Frame', value=False)
        cmds.text(label='For sequences: edit Start Frame / Playback Speed on parent Channel Box later.', align='left')
        cmds.separator(height=10)
        cmds.text(label='VOLUME TYPE', font='boldLabelFont', align='left')
        self.mode = cmds.radioButtonGrp(numberOfRadioButtons=2, labelArray2=['Fire + Smoke', 'Smoke Only'], select=1, vertical=True, changeCommand=self.mode_change)
        self.temp_layout = cmds.columnLayout(adjustableColumn=True, rowSpacing=6)
        cmds.textFieldGrp(label='Temperature Channel', text='temperature', editable=False, columnWidth2=(175, 190), adjustableColumn2=2)
        self.divisor = cmds.floatFieldGrp(numberOfFields=1, label='Temperature Range', value1=self.TEMPERATURE_RANGE, precision=3, columnWidth2=(175, 190), adjustableColumn2=2)
        cmds.text(label='EmberGen: Remap values ON (use the tested remap settings)', align='left')
        cmds.text(label='温度補正：大きいほど低温。炎の温度は Fire Temperature で調整。', align='left')
        cmds.setParent(main)
        cmds.button(label='IMPORT VDB / CREATE VOLUME', height=40, backgroundColor=(0.27, 0.48, 0.35), command=self.create)
        cmds.separator(height=13)
        cmds.text(label='VIEWPORT 2.0 PREVIEW (Select one aiVolume)', font='boldLabelFont', align='left')
        cmds.text(label='Shape only (smoke/density; no flame color)', align='left')
        self.vp2_mode = cmds.optionMenuGrp(label='VP2 Quality', columnWidth2=(155, 200), adjustableColumn2=2)
        for label in VP2_MODES:
            cmds.menuItem(label=label)
        cmds.text(label='Lightweight: density only / reduced VP2 quality', align='left')
        cmds.text(label='If invisible: try Density Only or Original Display.', align='left')
        cmds.button(label='Create / Rebuild VP2 Volume Preview', height=35, backgroundColor=(0.25, 0.39, 0.55), command=self.preview_on)
        cmds.button(label='Remove VP2 Volume Preview', height=30, command=self.preview_off)
        cmds.text(label='VP2 only | Offline render disabled + locked', align='left')
        cmds.text(label='炎の色は Arnold RenderView / IPR で確認。', align='left')
        cmds.text(label='Select the parent volume to edit Channel Box controls.', height=24)
        cmds.showWindow(self.WINDOW)
        cmds.window(self.WINDOW, e=True, widthHeight=(510, 480))



# nTools entry point. The original standalone source called its window at import
# time; keep module import side-effect free to support shelf Update/hot reload.
def show():
    """Open EmberGen Volume Importer v1.6.1 with editable playback."""
    return EmberGenVolumeImporter()


if __name__ == '__main__':
    show()
