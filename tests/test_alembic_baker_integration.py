# -*- coding: utf-8 -*-
"""Alembic Geometry Baker v1.0.3 and nTools 1.0.33 shelf/update integration."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'scripts/ntools/tools/alembic_geometry_baker.py'


def load_baker():
    maya = types.ModuleType('maya')
    maya.__path__ = []
    api = types.ModuleType('maya.api')
    api.__path__ = []
    api.OpenMaya = types.ModuleType('maya.api.OpenMaya')
    cmds = types.ModuleType('maya.cmds')
    maya.cmds = cmds
    spec = importlib.util.spec_from_file_location('_alembic_baker_shelf_test', SOURCE)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {'maya': maya, 'maya.cmds': cmds,
                                       'maya.api': api,
                                       'maya.api.OpenMaya': api.OpenMaya}):
        spec.loader.exec_module(module)
    return module


def load_installer():
    spec = importlib.util.spec_from_file_location('_alembic_installer_test', ROOT / 'install.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AlembicIntegrationTests(unittest.TestCase):
    def test_import_does_not_open_window_or_bake(self):
        module = load_baker()
        self.assertEqual(module.VERSION, '1.0.3')
        self.assertEqual(module.WINDOW, 'nToolsAlembicGeometryBaker')
        self.assertTrue(callable(module.show))
        self.assertFalse(module.BUSY)

    def test_uploaded_core_features_present(self):
        source = SOURCE.read_text(encoding='utf-8')
        parsed = ast.parse(source)
        names = {n.name for n in parsed.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        for n in ('bake', 'show', '_selection_meshes', '_restore_shaders',
                  '_restore_smooth', '_assert_points', 'show_cache',
                  'restore_originals', '_layer_plan'):
            self.assertIn(n, names)
        self.assertIn("if __name__ == '__main__':", source)
        for flag in ("'-writeFaceSets'", "'-dataFormat'", "'-worldSpace'", "'-writeUVSets'"):
            self.assertIn(flag, source)

    def test_manifest_exact_order_and_entry(self):
        m = json.loads((ROOT/'version.json').read_text(encoding='utf-8'))
        self.assertEqual(m['version'], '1.0.33')
        ids = [t['id'] for t in m['tools']]
        self.assertEqual(ids, ['sketchfab','polyhaven','city','material','quadruped',
                               'embergen','arnold_presets','alembic_baker','collector'])
        index = ids.index('alembic_baker')
        t = m['tools'][index]
        self.assertEqual((t['module'],t['entry'],t['version'],t['short'],t['icon']),
                         ('alembic_geometry_baker','show','1.0.3','ABC','alembic_baker.png'))

    def test_icon_and_manual_present(self):
        self.assertTrue((ROOT/'scripts/ntools/icons/alembic_baker.png').is_file())
        readme = (ROOT/'README.md').read_text(encoding='utf-8')
        self.assertIn('docs/tools/alembic_baker.md', readme)
        doc = (ROOT/'docs/tools/alembic_baker.md').read_text(encoding='utf-8')
        self.assertIn('ARNの右、集合！の左', doc)

    def test_close_window_required_before_update(self):
        manager = load_installer()
        source = load_baker()
        name = 'ntools.tools.alembic_geometry_baker'
        fake_cmds = types.SimpleNamespace(window=lambda x, **k: x==source.WINDOW)
        with mock.patch.dict(sys.modules,{name:source}), mock.patch.object(manager,'_maya', return_value=(fake_cmds,None)):
            blockers = manager._hot_update_blockers({name})
        self.assertEqual(len(blockers),1)
        self.assertIn('Alembic Geometry Baker',blockers[0])

    def test_baking_blocks_update_even_if_window_closed(self):
        manager=load_installer()
        source=load_baker()
        source.BUSY=True
        name='ntools.tools.alembic_geometry_baker'
        fake=types.SimpleNamespace(window=lambda *_args,**_kwargs:False)
        with mock.patch.dict(sys.modules,{name:source}), mock.patch.object(manager,'_maya',return_value=(fake,None)):
            blockers=manager._hot_update_blockers({name})
        self.assertEqual(len(blockers),1)
        self.assertIn('ベイク処理中',blockers[0])

    def test_closed_idle_baker_allows_update(self):
        manager=load_installer()
        source=load_baker()
        name='ntools.tools.alembic_geometry_baker'
        fake=types.SimpleNamespace(window=lambda *_args,**_kwargs:False)
        with mock.patch.dict(sys.modules,{name:source}), mock.patch.object(manager,'_maya',return_value=(fake,None)):
            self.assertEqual(manager._hot_update_blockers({name}),[])

    def test_installer_manifest_hashes_and_compilable(self):
        m = json.loads((ROOT/'version.json').read_text(encoding='utf-8'))
        for name, digest in m['files'].items():
            raw = (ROOT/name).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),digest,name)
            if name.endswith('.py'):
                compile(raw,name,'exec')
        self.assertIn('scripts/ntools/tools/alembic_geometry_baker.py',m['files'])
        self.assertIn('scripts/ntools/icons/alembic_baker.png',m['files'])


if __name__ == '__main__':
    unittest.main()
