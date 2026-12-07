# -*- coding: utf-8 -*-
# Arnold Scene Render Presets v2.1 | Maya Python 3 / MtoA
# Standalone. Paste into Maya Script Editor (Python).
import math
import traceback
from contextlib import contextmanager
import maya.cmds as cmds

OPT = 'defaultArnoldRenderOptions'
# Key: (UI label, possible Maya attribute names)
ATTRS = {
    'aa': ('Camera (AA)', ('AASamples', 'AA_samples')),
    'adaptive': ('Adaptive Sampling', ('enableAdaptiveSampling', 'enable_adaptive_sampling')),
    'maxaa': ('Max Camera (AA)', ('AASamplesMax', 'AA_samples_max')),
    'threshold': ('Adaptive Threshold', ('AAAdaptiveThreshold', 'AA_adaptive_threshold')),
    'ds': ('Diffuse Samples', ('GIDiffuseSamples', 'GI_diffuse_samples')),
    'ss': ('Specular Samples', ('GISpecularSamples', 'GI_specular_samples')),
    'ts': ('Transmission Samples', ('GITransmissionSamples', 'GI_transmission_samples')),
    'sss': ('SSS Samples', ('GISssSamples', 'GISSSSamples', 'GI_sss_samples')),
    'vs': ('Volume Indirect Samples', ('GIVolumeSamples', 'GI_volume_samples')),
    'total': ('Total Ray Depth', ('GITotalDepth', 'GI_total_depth')),
    'diff': ('Diffuse Ray Depth', ('GIDiffuseDepth', 'GI_diffuse_depth')),
    'spec': ('Specular Ray Depth', ('GISpecularDepth', 'GI_specular_depth')),
    'trans': ('Transmission Ray Depth', ('GITransmissionDepth', 'GI_transmission_depth')),
    'vol': ('Volume Ray Depth', ('GIVolumeDepth', 'GI_volume_depth')),
    'opacity': ('Transparency Depth', ('autoTransparencyDepth', 'transparencyDepth', 'auto_transparency_depth', 'transparency_depth')),
}
LOBE = {'ds', 'ss', 'ts', 'sss', 'vs'}
PRESETS = {
    'Default': None,
    'Outdoor - Preview': (False, 0),
    'Outdoor - Animation': (False, 1),
    'Outdoor - Best': (False, 2),
    'Indoor - Preview': (True, 0),
    'Indoor - Animation': (True, 1),
    'Indoor - Best': (True, 2),
}


def preset_values(name, device, transparent, volume):
    """Pure policy function. Default values are queried in Maya separately."""
    if name == 'Default':
        return {}
    indoor, q = PRESETS[name]
    gpu = device == 'GPU'
    # All values are starting points, not render-time guarantees.
    aa = (3, 3, 4)[q] if gpu else (2, 3, 4)[q]
    maxaa = ((8, 24, 40) if gpu else (6, 12, 20))[q]
    threshold = (.08, .025, .015)[q]
    diff = ((2, 3, 4) if indoor else (1, 2, 3))[q]
    spec = (1, 2, 3)[q]
    trans = (4, 8, 12)[q] if transparent else (2, 2, 3)[q]
    opacity = (10, 16, 24)[q] if transparent else (8, 10, 12)[q]
    vol = (1, 2, 4)[q] if volume else 0
    if indoor:
        maxaa += (2, 6, 8)[q] if gpu else (1, 2, 4)[q]
    if transparent:
        maxaa += (2, 4, 6)[q] if gpu else (0, 1, 2)[q]
    if volume:
        maxaa += (2, 6, 8)[q] if gpu else (0, 1, 2)[q]
    # Total limits the combined path length; opacity has its own limit.
    total = max((5, 8, 10)[q], diff + spec + trans + vol)
    vals = dict(aa=aa, adaptive=True, maxaa=maxaa, threshold=threshold,
                total=total, diff=diff, spec=spec, trans=trans, vol=vol, opacity=opacity)
    if not gpu:
        vals.update(ds=((2, 3, 4) if indoor else (1, 2, 3))[q],
                    ss=(1, 2, 3)[q], ts=(1, 2, 3)[q] if transparent else 1,
                    sss=(1, 2, 3)[q], vs=(1, 2, 3)[q] if volume else 0)
    return vals


def ensure_options():
    if not cmds.pluginInfo('mtoa', q=True, loaded=True):
        cmds.loadPlugin('mtoa', quiet=True)
    if not cmds.objExists(OPT):
        import mtoa.core
        mtoa.core.createOptions()
    if not cmds.objExists(OPT):
        raise RuntimeError('Could not initialize Arnold render options.')


def find_plug(names):
    for name in names:
        plug = OPT + '.' + name
        if cmds.objExists(plug):
            return plug
    return None


def enum_choices(plug):
    node, attr = plug.rsplit('.', 1)
    labels = cmds.attributeQuery(attr, node=node, listEnum=True) or []
    result = {}
    index = 0
    for item in (labels[0].split(':') if labels else []):
        if '=' in item:
            item, value = item.rsplit('=', 1)
            index = int(value)
        result[item.strip().lower()] = index
        index += 1
    return result


def device_target(plug, device):
    choices = enum_choices(plug)
    if device.lower() not in choices:
        raise RuntimeError('Device enum unavailable: ' + str(choices))
    return choices[device.lower()]


def native_default(plug):
    node, attr = plug.rsplit('.', 1)
    values = cmds.attributeQuery(attr, node=node, listDefault=True)
    if not values or len(values) != 1:
        raise RuntimeError('Scalar attribute default unavailable')
    return values[0]


def display(value, key):
    if value is None:
        return '--'
    if key == 'adaptive':
        return 'ON' if value else 'OFF'
    if key == 'device':
        try:
            choices = enum_choices(find_plug(('renderDevice', 'render_device')))
            return next((k.upper() for k, v in choices.items() if v == value), str(value))
        except Exception:
            return str(value)
    if isinstance(value, float):
        return '{:.6g}'.format(value)
    return str(value)


def same(a, b):
    return a is not None and b is not None and math.isclose(float(a), float(b), rel_tol=1e-6, abs_tol=1e-8)


def row(key, label, plug, target=None, note=''):
    old = None
    if not plug:
        note = 'Unavailable in MtoA'
    else:
        try:
            old = cmds.getAttr(plug)
            if not note:
                if same(old, target):
                    note = 'Unchanged'
                elif not cmds.getAttr(plug, settable=True):
                    note = 'Locked/connected'
                else:
                    note = 'Change'
        except Exception as exc:
            note = 'Read failed: ' + str(exc)
    return dict(key=key, label=label, plug=plug, old=old, target=target, note=note)


def make_plan(name, device, transparent, volume):
    values = preset_values(name, device, transparent, volume)
    plug = find_plug(('renderDevice', 'render_device'))
    try:
        target = device_target(plug, device) if plug else None
        rows = [row('device', 'Render Device', plug, target)]
    except Exception as exc:
        rows = [row('device', 'Render Device', plug, note=str(exc))]
    for key, (label, names) in ATTRS.items():
        plug = find_plug(names)
        if name == 'Default':
            try:
                target = native_default(plug) if plug else None
                rows.append(row(key, label, plug, target))
            except Exception as exc:
                rows.append(row(key, label, plug, note='Default unavailable: ' + str(exc)))
        elif device == 'GPU' and key in LOBE:
            rows.append(row(key, label, plug, note='GPU: not changed'))
        else:
            rows.append(row(key, label, plug, values[key]))
    return rows


def plan_text(rows):
    lines = ['{:<26} {:>10} {:>10}  {}'.format('Parameter', 'Current', 'Target', 'Status'), '-' * 69]
    for r in rows:
        lines.append('{:<26} {:>10} {:>10}  {}'.format(r['label'], display(r['old'], r['key']),
                     display(r['target'], r['key']), r['note']))
    return '\n'.join(lines)


@contextmanager
def undo_chunk():
    cmds.undoInfo(openChunk=True, chunkName='Arnold Scene Render Presets')
    try:
        yield
    finally:
        cmds.undoInfo(closeChunk=True)


# Denoiser handling. Inspect actual Maya DG connections, not node names.
DENOISE_TYPES = {
    'OIDN': ('aiImagerDenoiserOidn', 'aiImagerDenoiserOIDN'),
    'OptiX': ('aiImagerDenoiserOptix', 'aiImagerDenoiserOptiX'),
    'Noice - Still Image': ('aiImagerDenoiserNoice', 'aiImagerArnoldDenoiser'),
}
DENOISE_MODES = ('Auto', 'Keep Current', 'Off', 'OptiX', 'OIDN',
                 'Noice - Still Image', 'Noice - Image Sequence')


def resolve_denoiser(mode, preset, device):
    if mode != 'Auto':
        return mode
    if preset == 'Default':
        return 'Keep Current'
    if preset.endswith('Preview'):
        return 'OptiX' if device == 'GPU' else 'OIDN'
    if preset.endswith('Animation'):
        return 'OIDN'
    return 'Noice - Still Image'


def denoise_kind(node):
    typ = cmds.nodeType(node).lower()
    for name, types in DENOISE_TYPES.items():
        if typ in [t.lower() for t in types]:
            return name
    return None


def imager_node(node):
    return cmds.nodeType(node).lower().startswith('aiimager')


def source_of(plug):
    return cmds.connectionInfo(plug, sourceFromDestination=True) or ''


def imager_slots():
    # MtoA versions may expose the imager chain on options or the output driver.
    slots = []
    for holder in (OPT, 'defaultArnoldDriver'):
        if not cmds.objExists(holder):
            continue
        for attr in ('imagers', 'imager', 'input', 'denoiser'):
            if not cmds.attributeQuery(attr, node=holder, exists=True):
                continue
            base = holder + '.' + attr
            multi = cmds.attributeQuery(attr, node=holder, multi=True)
            indices = cmds.getAttr(base, multiIndices=True) or [] if multi else []
            plugs = [base + '[%d]' % i for i in sorted(indices)] if multi else [base]
            linked = [(p, source_of(p)) for p in plugs]
            if any(s and not imager_node(s.split('.', 1)[0]) for p, s in linked):
                continue
            # A generic input is accepted only if an imager already feeds it.
            if attr in ('input', 'denoiser') and not any(s for p, s in linked):
                continue
            slots.append((base, multi, linked))
    return slots


def imager_input(node):
    for a in ('input', 'imagerInput'):
        p = node + '.' + a
        if cmds.objExists(p) and not cmds.attributeQuery(a, node=node, multi=True):
            return p
    return None


def imager_chain(src):
    result, seen = [], set()
    while src:
        node = src.split('.', 1)[0]
        if node in seen or not imager_node(node):
            raise RuntimeError('Unsupported or cyclic imager connection: ' + src)
        seen.add(node)
        result.append(node)
        inp = imager_input(node)
        src = source_of(inp) if inp else ''
    return list(reversed(result))


def active_slots():
    slots = imager_slots()
    used = [s for s in slots if any(src for _, src in s[2])]
    if used:
        return used
    # Prefer the global Arnold options if an empty chain must be created.
    return slots[:1]


def enable_plug(node):
    for attr in ('enable', 'enabled'):
        if cmds.objExists(node + '.' + attr):
            return node + '.' + attr
    raise RuntimeError('Enable attribute not found: ' + node)


def describe_denoisers():
    result = []
    for _, _, pairs in active_slots():
        for _, src in pairs:
            for node in imager_chain(src):
                if denoise_kind(node):
                    p = enable_plug(node)
                    result.append((node, denoise_kind(node), bool(cmds.getAttr(p))))
    return list(dict.fromkeys(result))


def sequence_settings():
    # Only use real attributes. Do not invent attributes or touch other drivers.
    specs = [
        ('Image Format', 'defaultArnoldDriver', ('ai_translator',), 'exr'),
        ('Merge AOVs', 'defaultArnoldDriver', ('mergeAOVs', 'merge_aovs'), True),
        ('Output Denoising AOVs', OPT, ('outputDenoisingAOVs', 'outputVarianceAOVs', 'output_denoising_aovs', 'output_variance_aovs'), True),
        ('AOV Mode', OPT, ('aovMode', 'aov_mode'), True),
        ('Pixel Filter', 'defaultArnoldFilter', ('ai_translator',), 'gaussian'),
    ]
    result = []
    for label, node, attrs, target in specs:
        p = next((node + '.' + a for a in attrs if cmds.objExists(node + '.' + a)), None)
        old = cmds.getAttr(p) if p else None
        # Preserve either Noice-compatible filter.
        if label == 'Pixel Filter' and old in ('gaussian', 'box'):
            target = old
        if label == 'AOV Mode' and p and cmds.getAttr(p, type=True) == 'enum':
            choices = enum_choices(p)
            target = next((v for k, v in choices.items() if k in ('on', 'enabled', 'enable')), None)
        result.append((label, p, old, target))
    return result


def denoise_preview(mode):
    lines = ['','DENOISING  |  ' + mode, '-' * 69]
    if mode == 'Keep Current':
        return '\n'.join(lines + ['Existing imagers / output settings unchanged.'])
    existing = describe_denoisers()
    wanted = mode if mode in DENOISE_TYPES else None
    used = False
    for node, kind, enabled in existing:
        target = kind == wanted and not used
        used |= target
        lines.append('{} [{}]: {} -> {}'.format(node, kind, 'ON' if enabled else 'OFF', 'ON' if target else 'OFF'))
    if wanted and not used:
        lines.append('Imager: create / connect ' + wanted + ' (if supported)')
    if not existing and not wanted:
        lines.append('No connected denoiser to disable.')
    if mode == 'Noice - Image Sequence':
        for label, p, old, target in sequence_settings():
            lines.append('{}: {} -> {}{}'.format(label, old, target, '' if p and target is not None else ' [manual / unavailable]'))
        lines.append('After Render Sequence: Arnold > Utilities > Arnold Denoiser (noice).')
        lines.append('Temporal Stability Frames: start with 2 (manual post-process).')
    elif mode != 'Keep Current':
        lines.append('File format and AOV settings unchanged.')
        if wanted == 'OIDN':
            lines.append('OIDN is per-frame; inspect motion for flicker.')
    return '\n'.join(lines)


def set_checked(plug, value, journal):
    old = cmds.getAttr(plug)
    if old == value:
        return old
    if not cmds.getAttr(plug, settable=True):
        raise RuntimeError('Locked/connected: ' + plug)
    journal.append(('set', plug, old))
    if isinstance(value, str):
        cmds.setAttr(plug, value, type='string')
    else:
        cmds.setAttr(plug, value)
    if cmds.getAttr(plug) != value:
        raise RuntimeError('Value did not apply: ' + plug)
    return old


def connect_checked(src, dst, journal):
    old = source_of(dst)
    if old == src:
        return
    journal.append(('connection', dst, old))
    if old:
        cmds.disconnectAttr(old, dst)
    cmds.connectAttr(src, dst)
    if source_of(dst) != src:
        raise RuntimeError('Connection not verified: ' + dst)


def output_for(node, dst, exemplar=''):
    # Reuse the existing source port convention if possible.
    if exemplar:
        attr = exemplar.split('.', 1)[1]
        if cmds.objExists(node + '.' + attr):
            return node + '.' + attr
    typ = cmds.getAttr(dst, type=True)
    for attr in ('message', 'out', 'outColor', 'output', 'outValue'):
        p = node + '.' + attr
        if cmds.objExists(p) and cmds.getAttr(p, type=True) == typ:
            return p
    raise RuntimeError('No compatible imager output for ' + dst)


def insert_imager(node, slot, journal):
    base, multi, pairs = slot
    connected = [(p, s) for p, s in pairs if s]
    if multi and connected and all(len(imager_chain(src)) == 1 for _, src in connected):
        # Array layouts: insert before first non-light-mixer entry. Preserve order.
        if any(len(imager_chain(s)) != 1 for _, s in connected):
            raise RuntimeError('Mixed array/chain layout; add imager in Render Settings manually.')
        sources = [s for _, s in connected]
        idx = 0
        while idx < len(sources) and 'lightmixer' in cmds.nodeType(sources[idx].split('.',1)[0]).lower():
            idx += 1
        occupied = [p for p, _ in connected]
        indices = cmds.getAttr(base, multiIndices=True) or []
        extra = base + '[%d]' % (max(indices + [-1]) + 1)
        destinations = occupied + [extra]
        sources.insert(idx, output_for(node, destinations[idx], sources[0]))
        # Disconnect all affected slots first, then reconnect; journal rollback restores them.
        for dst in occupied:
            old = source_of(dst)
            journal.append(('connection', dst, old))
            cmds.disconnectAttr(old, dst)
        for dst, src in zip(destinations, sources):
            connect_checked(src, dst, journal)
        return
    if connected:
        dst, src = connected[0]
        chain = imager_chain(src)
        idx = 0
        while idx < len(chain) and 'lightmixer' in cmds.nodeType(chain[idx]).lower():
            idx += 1
        if idx < len(chain):
            dst = imager_input(chain[idx])
            if not dst:
                raise RuntimeError('Imager input unavailable; cannot safely insert.')
        previous = source_of(dst)
        if previous:
            inp = imager_input(node)
            if not inp:
                raise RuntimeError('New imager has no input port.')
            connect_checked(previous, inp, journal)
        connect_checked(output_for(node, dst, previous or src), dst, journal)
    else:
        dst = base + '[0]' if multi else base
        connect_checked(output_for(node, dst), dst, journal)


def rollback_denoise(journal):
    errors = []
    for op, plug, old in reversed(journal):
        try:
            if op == 'set':
                if isinstance(old, str):
                    cmds.setAttr(plug, old, type='string')
                else:
                    cmds.setAttr(plug, old)
            elif op == 'connection':
                src = source_of(plug)
                if src:
                    cmds.disconnectAttr(src, plug)
                if old:
                    cmds.connectAttr(old, plug)
            elif op == 'create' and cmds.objExists(plug):
                cmds.delete(plug)
        except Exception as exc:
            errors.append(str(exc))
    return errors


def apply_denoiser(mode):
    changed, unchanged, skipped = [], [], []
    if mode == 'Keep Current':
        return changed, ['Denoiser: kept current'], skipped
    journal = []
    try:
        slots = active_slots()
        if not slots:
            raise RuntimeError('No supported global imager connection found. Use Arnold > Imagers manually.')
        if len(slots) != 1:
            raise RuntimeError('Multiple imager holders found; automatic editing skipped to preserve custom outputs.')
        existing = describe_denoisers()
        wanted = mode if mode in DENOISE_TYPES else None
        chosen = next((node for node, kind, _ in existing if kind == wanted), None)
        if wanted and not chosen:
            available = set(cmds.allNodeTypes() or [])
            typ = next((t for t in DENOISE_TYPES[wanted] if t in available), None)
            if not typ:
                raise RuntimeError('Imager type unavailable: ' + wanted)
            chosen = cmds.createNode(typ, name='ASRP_' + typ[2:])
            journal.append(('create', chosen, None))
            insert_imager(chosen, slots[0], journal)
            changed.append('Imager: created / connected ' + chosen)
            existing = describe_denoisers()
            if not any(n == chosen for n, _, _ in existing):
                raise RuntimeError('New imager not found in active chain.')
        for node, kind, enabled in existing:
            target = node == chosen
            p = enable_plug(node)
            old = set_checked(p, target, journal)
            label = '{} [{}]'.format(node, kind)
            if bool(old) != target:
                changed.append('{}: {} -> {}'.format(label, 'ON' if old else 'OFF', 'ON' if target else 'OFF'))
            else:
                unchanged.append('{}: {}'.format(label, 'ON' if target else 'OFF'))
        if chosen:
            for attr in ('layerSelection', 'outputSuffix', 'renderDevice'):
                plug = chosen + '.' + attr
                if cmds.objExists(plug):
                    unchanged.append('{}: {} (kept)'.format(plug, cmds.getAttr(plug)))
        if mode == 'Noice - Image Sequence':
            settings = sequence_settings()
            missing = [label for label,p,old,target in settings if not p or target is None]
            if missing:
                raise RuntimeError('Noice setup attributes unavailable: ' + ', '.join(missing) + '. Set these in Render Settings manually.')
            for label, p, old, target in settings:
                old = set_checked(p, target, journal)
                if old != target:
                    changed.append('{}: {} -> {}'.format(label, old, target))
                else:
                    unchanged.append('{}: {}'.format(label, target))
            unchanged.append('Run Noice after Render Sequence; temporal frames: 2 (manual).')
        if not existing and not wanted:
            unchanged.append('No connected denoiser.')
    except Exception as exc:
        errors = rollback_denoise(journal)
        return [], [], ['Denoising not applied: ' + str(exc)] + (['Rollback errors: ' + '; '.join(errors)] if errors else ['Denoising changes rolled back.'])
    return changed, unchanged, skipped


def apply_plan(rows, denoiser="Keep Current"):
    changed, unchanged, skipped = [], [], []
    with undo_chunk():
        for r in rows:
            key, label, plug, target = r['key'], r['label'], r['plug'], r['target']
            try:
                if plug is None or target is None:
                    raise RuntimeError(r['note'])
                old = cmds.getAttr(plug)
                if same(old, target):
                    unchanged.append('{}: {}'.format(label, display(old, key)))
                    continue
                if not cmds.getAttr(plug, settable=True):
                    raise RuntimeError('Locked or connected')
                cmds.setAttr(plug, target)
                actual = cmds.getAttr(plug)
                if not same(old, actual):
                    changed.append('{}: {} -> {}'.format(label, display(old, key), display(actual, key)))
                else:
                    unchanged.append('{}: {}'.format(label, display(actual, key)))
                if not same(target, actual):
                    raise RuntimeError('Requested {}, actual {}'.format(display(target, key), display(actual, key)))
            except Exception as exc:
                skipped.append('{}: {}'.format(label, exc))
                if key == 'device':
                    skipped.append('Preset stopped because Render Device could not be set.')
                    break
        else:
            dc, du, ds = apply_denoiser(denoiser)
            changed.extend(dc)
            unchanged.extend(du)
            skipped.extend(ds)
    return changed, unchanged, skipped


class ArnoldSceneRenderPresetsV21:
    WINDOW = 'arnoldSceneRenderPresets'
    REPORT = 'arnoldSceneRenderPresetsReport'

    def __init__(self):
        ensure_options()
        if cmds.window(self.WINDOW, exists=True):
            cmds.deleteUI(self.WINDOW)
        if cmds.window(self.REPORT, exists=True):
            cmds.deleteUI(self.REPORT)
        win = cmds.window(self.WINDOW, title='Arnold Scene Render Presets v2.1',
                          widthHeight=(680, 640), sizeable=True, resizeToFitChildren=False)
        form = cmds.formLayout(parent=win)
        scroll = cmds.scrollLayout(parent=form, childResizable=True, minChildWidth=330, borderVisible=False)
        cmds.formLayout(form, e=True, attachForm=[(scroll, side, 8) for side in ('top','bottom','left','right')])
        col = cmds.columnLayout(parent=scroll, adjustableColumn=True, rowSpacing=7)
        cmds.text(label='ARNOLD SCENE RENDER PRESETS', font='boldLabelFont', height=27)
        self.preset = cmds.optionMenuGrp(label='Scene Preset', columnWidth2=(110, 280), adjustableColumn2=2,
                                        changeCommand=self.refresh)
        for name in PRESETS:
            cmds.menuItem(label=name)
        # Keep Preview as initial selection, as in v1.0. Opening does not apply it.
        cmds.optionMenuGrp(self.preset, e=True, select=2)
        current_gpu = False
        try:
            plug = find_plug(('renderDevice', 'render_device'))
            current_gpu = cmds.getAttr(plug) == device_target(plug, 'GPU')
        except Exception:
            pass
        self.device = cmds.radioButtonGrp(label='Render Device', numberOfRadioButtons=2,
            labelArray2=['CPU', 'GPU'], select=2 if current_gpu else 1,
            columnWidth3=(110, 75, 75), changeCommand=self.refresh)
        self.transparent = cmds.checkBox(label='Transparent Objects (Glass / Opacity)', value=False, changeCommand=self.refresh)
        self.volume = cmds.checkBox(label='Volumes (Smoke / Fire / Fog)', value=False, changeCommand=self.refresh)
        cmds.separator(height=10)
        cmds.text(label='DENOISING', font='boldLabelFont', align='left')
        self.denoiser = cmds.optionMenuGrp(label='Denoiser', columnWidth2=(110, 280),
                                          adjustableColumn2=2, changeCommand=self.refresh)
        for mode in DENOISE_MODES:
            cmds.menuItem(label=mode)
        self.denoise_info = cmds.text(label='', align='left', wordWrap=True, height=42)
        self.info = cmds.text(label='', align='left', wordWrap=True, height=42)
        cmds.separator(height=10)
        cmds.text(label='PARAMETER PREVIEW  |  Current -> Target', font='boldLabelFont', align='left')
        self.details = cmds.scrollField(editable=False, wordWrap=False, font='smallFixedWidthFont', height=305)
        cmds.button(label='Refresh Current Values', height=27, command=self.refresh)
        cmds.button(label='APPLY RENDER SETTINGS', height=40, backgroundColor=(.29,.45,.36), command=self.apply)
        cmds.text(label='Scene-wide settings. Ctrl+Z to undo.\nOnly Noice Sequence changes output format / AOV settings.', align='left', wordWrap=True, height=36)
        cmds.showWindow(win)
        cmds.window(win, e=True, widthHeight=(680, 640))
        self.refresh()

    def selection(self):
        return (cmds.optionMenuGrp(self.preset, q=True, value=True),
                'GPU' if cmds.radioButtonGrp(self.device, q=True, select=True) == 2 else 'CPU',
                cmds.checkBox(self.transparent, q=True, value=True),
                cmds.checkBox(self.volume, q=True, value=True))

    def selected_denoiser(self, name, device):
        return resolve_denoiser(cmds.optionMenuGrp(self.denoiser, q=True, value=True), name, device)

    def refresh(self, *_):
        try:
            name, device, transparent, volume = self.selection()
            default = name == 'Default'
            cmds.checkBox(self.transparent, e=True, enable=not default)
            cmds.checkBox(self.volume, e=True, enable=not default)
            note = ('Default: restore managed MtoA attribute defaults; selected device is kept. Feature modifiers disabled.'
                    if default else ('GPU: AA and ray depth; CPU per-lobe samples are not changed.' if device == 'GPU'
                                     else 'CPU: AA, per-lobe samples and ray depth.'))
            renderer = cmds.getAttr('defaultRenderGlobals.currentRenderer')
            if renderer != 'arnold':
                note += '\nCurrent renderer: {} (not switched automatically).'.format(renderer)
            cmds.text(self.info, e=True, label=note)
            mode = self.selected_denoiser(name, device)
            cmds.text(self.denoise_info, e=True, label='Selected: ' + mode +
                (' | post-process after EXR render' if mode == 'Noice - Image Sequence' else ''))
            base = plan_text(make_plan(name, device, transparent, volume))
            try:
                extra = denoise_preview(mode)
            except Exception as exc:
                extra = '\nDENOISING: inspection failed: ' + str(exc)
            cmds.scrollField(self.details, e=True, text=base + '\n' + extra)
        except Exception as exc:
            cmds.scrollField(self.details, e=True, text='Preview failed: ' + str(exc))
            traceback.print_exc()

    def report(self, message):
        print('[Arnold Presets]\n' + message)
        if cmds.window(self.REPORT, exists=True):
            cmds.deleteUI(self.REPORT)
        win = cmds.window(self.REPORT, title='Render Settings - Applied Changes', widthHeight=(600, 430), sizeable=True)
        form = cmds.formLayout(parent=win)
        field = cmds.scrollField(parent=form, text=message, editable=False, wordWrap=False, font='smallFixedWidthFont')
        close = cmds.button(parent=form, label='OK', height=34, command=lambda *_: cmds.deleteUI(win))
        cmds.formLayout(form, e=True, attachForm=[(field,'top',8),(field,'left',8),(field,'right',8),
                                                (close,'left',8),(close,'right',8),(close,'bottom',8)],
                        attachControl=[(field,'bottom',8,close)])
        cmds.showWindow(win)

    def apply(self, *_):
        try:
            name, device, transparent, volume = self.selection()
            rows = make_plan(name, device, transparent, volume)
            # Re-read at Apply so the report reflects the real scene state.
            mode = self.selected_denoiser(name, device)
            if mode == 'Noice - Image Sequence':
                answer = cmds.confirmDialog(title='Noice Sequence', message=
                    'Change output to merged EXR with denoising AOVs and disable denoiser imagers?\n'
                    'Run Noice separately after rendering. Existing custom output drivers are not changed.',
                    button=['Apply', 'Cancel'], defaultButton='Apply', cancelButton='Cancel', dismissString='Cancel')
                if answer != 'Apply':
                    return
            changed, unchanged, skipped = apply_plan(rows, mode)
            self.refresh()
            lines = ['Preset: ' + name, 'Requested Device: ' + device, 'Denoiser: ' + mode]
            if name != 'Default':
                lines += ['Transparent Objects: ' + ('ON' if transparent else 'OFF'), 'Volumes: ' + ('ON' if volume else 'OFF')]
            lines += ['', 'CHANGED'] + (changed or ['None'])
            lines += ['', 'UNCHANGED'] + (unchanged or ['None'])
            lines += ['', 'SKIPPED / FAILED'] + (skipped or ['None'])
            lines += ['', 'Ctrl+Z: Undo this operation.']
            self.report('\n'.join(lines))
        except Exception as exc:
            traceback.print_exc()
            self.report('Apply failed: ' + str(exc))


def show_arnold_scene_render_presets():
    try:
        return ArnoldSceneRenderPresetsV21()
    except Exception as exc:
        traceback.print_exc()
        cmds.confirmDialog(title='Arnold Presets', message=str(exc), button=['OK'])


# Deliberately callable as well as directly executable from Script Editor.
def show():
    """Launch from nTools shelf; imported module stays side-effect free."""
    return show_arnold_scene_render_presets()


if __name__ == '__main__':
    show()
