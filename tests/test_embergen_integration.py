# -*- coding: utf-8 -*-
"""Headless contract tests for EmberGen v1.5.2 and nTools shelf integration."""
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
IMPORTER = ROOT / 'scripts/ntools/tools/embergen_volume_importer.py'


def load_importer():
    maya = types.ModuleType('maya')
    maya.__path__ = []
    cmds = types.ModuleType('maya.cmds')
    maya.cmds = cmds
    spec = importlib.util.spec_from_file_location('_embergen_test_module', IMPORTER)
    module = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {'maya': maya, 'maya.cmds': cmds}):
        spec.loader.exec_module(module)
    return module


class EmberGenIntegrationTests(unittest.TestCase):
    def test_import_is_side_effect_free(self):
        module = load_importer()  # Would crash if original import-time UI call remained.
        self.assertTrue(callable(module.show))
        self.assertEqual(module.EmberGenVolumeImporter.WINDOW, 'emberGenVolumeImporter')

    def test_show_creates_one_window(self):
        module = load_importer()
        with mock.patch.object(module, 'EmberGenVolumeImporter', return_value='OK') as maker:
            self.assertEqual(module.show(), 'OK')
            maker.assert_called_once_with()

    def test_original_maya_arnold_bifrost_logic_present(self):
        text = IMPORTER.read_text(encoding='utf-8')
        for expression in ('def make_preview(', 'def secure_preview(', 'def set_preview_port(',
                           'def configure_preview_output(', 'def selected_volume(',
                           'class EmberGenVolumeImporter:', "'aiVolume'", "'aiStandardVolume'",
                           "'temperature'", "'Smoke Only'", "'Lightweight'"):
            self.assertIn(expression, text)
        self.assertIn("if __name__ == '__main__':", text)
        self.assertEqual(text.count('EmberGenVolumeImporter()'), 1)

    def test_sequence_detects_contiguous_files(self):
        module = load_importer()
        with tempfile.TemporaryDirectory() as temp:
            files = [Path(temp) / ('smoke_%04d.vdb' % i) for i in (12,13,14)]
            for file in files: file.write_bytes(b'x')
            pattern, first, last = module.sequence_info(str(files[0]))
            self.assertTrue(pattern.endswith('smoke_####.vdb'))
            self.assertEqual((first,last), (12,14))

    def test_sequence_missing_frames_rejected(self):
        module = load_importer()
        with tempfile.TemporaryDirectory() as temp:
            files = [Path(temp) / ('fx_%04d.vdb' % i) for i in (1,3)]
            for file in files: file.write_bytes(b'x')
            with self.assertRaisesRegex(RuntimeError, 'missing frames'):
                module.sequence_info(str(files[0]))
            path, first, last = module.sequence_info(str(files[0]), False)
            self.assertEqual(path, files[0].as_posix())
            self.assertIsNone(first)
            self.assertIsNone(last)

    def test_non_sequence_import_is_single_file(self):
        module = load_importer()
        with tempfile.TemporaryDirectory() as temp:
            file = Path(temp)/'cloud.vdb'; file.write_bytes(b'x')
            self.assertEqual(module.sequence_info(str(file)), (file.as_posix(),None,None))

    def test_release_has_correct_tool_entry(self):
        m=json.loads((ROOT/'version.json').read_text(encoding='utf-8'))
        self.assertEqual(m['version'],'1.0.33')
        self.assertEqual([x['id'] for x in m['tools']],
                         ['sketchfab','polyhaven','city','material','quadruped','embergen','arnold_presets','alembic_baker','collector'])
        tool=next(t for t in m['tools'] if t['id']=='embergen')
        self.assertEqual((tool['module'],tool['entry'],tool['version']),
                         ('embergen_volume_importer','show','1.6.1'))

    def test_block_update_when_embergen_window_open(self):
        spec=importlib.util.spec_from_file_location('_nt_embergen_mgr',ROOT/'install.py')
        manager=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manager)
        name='ntools.tools.embergen_volume_importer'
        dummy=types.SimpleNamespace()
        window=mock.Mock(return_value=True)
        with mock.patch.dict(sys.modules,{name:dummy}), mock.patch.object(manager,'_maya',return_value=(types.SimpleNamespace(window=window),None)):
            blockers=manager._hot_update_blockers({name})
        self.assertEqual(len(blockers),1)
        self.assertIn('EmberGen',blockers[0])
        window.assert_called_once_with('emberGenVolumeImporter', exists=True)

    def test_closed_window_allows_update(self):
        spec=importlib.util.spec_from_file_location('_nt_embergen_mgr_closed',ROOT/'install.py')
        manager=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(manager)
        name='ntools.tools.embergen_volume_importer'
        with mock.patch.dict(sys.modules,{name:types.SimpleNamespace()}), mock.patch.object(manager,'_maya',return_value=(types.SimpleNamespace(window=lambda *args,**kwargs:False),None)):
            self.assertEqual(manager._hot_update_blockers({name}),[])

if __name__=='__main__': unittest.main()
