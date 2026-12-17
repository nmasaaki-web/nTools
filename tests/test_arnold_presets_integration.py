# -*- coding: utf-8 -*-
"""Headless contract tests for imported Arnold Render Presets v2.1."""
import importlib.util
import json
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'scripts/ntools/tools/arnold_scene_render_presets.py'

def importer():
    maya=types.ModuleType('maya');maya.__path__=[]
    cmds=types.ModuleType('maya.cmds');maya.cmds=cmds
    spec=importlib.util.spec_from_file_location('_nTools_arnold_preset_tests',SOURCE)
    mod=importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules,{'maya':maya,'maya.cmds':cmds}):
        spec.loader.exec_module(mod)
    return mod

class ArnoldPresetIntegrationTests(unittest.TestCase):
    def test_module_import_does_not_open_ui(self):
        mod=importer()
        self.assertTrue(callable(mod.show))
        self.assertEqual(mod.ArnoldSceneRenderPresetsV21.WINDOW,'arnoldSceneRenderPresets')

    def test_shelf_launch_invokes_original_ui_once(self):
        mod=importer()
        with mock.patch.object(mod,'show_arnold_scene_render_presets',return_value='OK') as start:
            self.assertEqual(mod.show(),'OK')
            start.assert_called_once_with()

    def test_uploaded_features_and_presets_preserved(self):
        mod=importer()
        for label in ('Default','Outdoor - Preview','Outdoor - Animation','Outdoor - Best',
                      'Indoor - Preview','Indoor - Animation','Indoor - Best'):
            self.assertIn(label,mod.PRESETS)
        for label in ('Auto','Keep Current','Off','OptiX','OIDN',
                      'Noice - Still Image','Noice - Image Sequence'):
            self.assertIn(label,mod.DENOISE_MODES)
        self.assertEqual(mod.resolve_denoiser('Auto','Outdoor - Preview','GPU'),'OptiX')
        self.assertEqual(mod.resolve_denoiser('Auto','Outdoor - Preview','CPU'),'OIDN')
        self.assertEqual(mod.resolve_denoiser('Auto','Indoor - Animation','GPU'),'OIDN')

    def test_gpu_does_not_write_cpu_specific_lobe_samples(self):
        mod=importer()
        cpu=mod.preset_values('Outdoor - Preview','CPU',False,False)
        gpu=mod.preset_values('Outdoor - Preview','GPU',False,False)
        for k in mod.LOBE:
            self.assertIn(k,cpu)
            self.assertNotIn(k,gpu)
        self.assertGreaterEqual(gpu['maxaa'],cpu['maxaa'])

    def test_transparent_volume_increase_expected_depth(self):
        mod=importer()
        base=mod.preset_values('Indoor - Animation','CPU',False,False)
        heavy=mod.preset_values('Indoor - Animation','CPU',True,True)
        self.assertGreater(heavy['trans'],base['trans'])
        self.assertGreater(heavy['vol'],base['vol'])
        self.assertGreater(heavy['opacity'],base['opacity'])

    def test_manifest_position(self):
        m=json.loads((ROOT/'version.json').read_text(encoding='utf-8'))
        self.assertEqual(m['version'],'1.0.33')
        ids=[t['id'] for t in m['tools']]
        idx=ids.index('arnold_presets')
        self.assertEqual(ids[idx-1:idx+2],['embergen','arnold_presets','alembic_baker'])
        tool=m['tools'][idx]
        self.assertEqual((tool['module'],tool['entry'],tool['version']),
                         ('arnold_scene_render_presets','show','2.1'))

    def test_hot_update_blocked_while_preset_window_open(self):
        spec=importlib.util.spec_from_file_location('_nTools_arnold_installer_test',ROOT/'install.py')
        mgr=importlib.util.module_from_spec(spec);spec.loader.exec_module(mgr)
        name='ntools.tools.arnold_scene_render_presets'
        with mock.patch.dict(sys.modules,{name:types.SimpleNamespace()}), \
             mock.patch.object(mgr,'_maya',return_value=(types.SimpleNamespace(window=lambda name,**kwargs:name=='arnoldSceneRenderPresets'),None)):
            blockers=mgr._hot_update_blockers({name})
        self.assertEqual(len(blockers),1)
        self.assertIn('Arnold Scene Render Presets',blockers[0])

    def test_hot_update_blocked_while_report_open(self):
        spec=importlib.util.spec_from_file_location('_nTools_arnold_installer_test2',ROOT/'install.py')
        mgr=importlib.util.module_from_spec(spec);spec.loader.exec_module(mgr)
        name='ntools.tools.arnold_scene_render_presets'
        with mock.patch.dict(sys.modules,{name:types.SimpleNamespace()}), \
             mock.patch.object(mgr,'_maya',return_value=(types.SimpleNamespace(window=lambda name,**kwargs:name=='arnoldSceneRenderPresetsReport'),None)):
            blockers=mgr._hot_update_blockers({name})
        self.assertEqual(len(blockers),1)

    def test_hot_update_allows_closed_preset_windows(self):
        spec=importlib.util.spec_from_file_location('_nTools_arnold_installer_test3',ROOT/'install.py')
        mgr=importlib.util.module_from_spec(spec);spec.loader.exec_module(mgr)
        name='ntools.tools.arnold_scene_render_presets'
        with mock.patch.dict(sys.modules,{name:types.SimpleNamespace()}), \
             mock.patch.object(mgr,'_maya',return_value=(types.SimpleNamespace(window=lambda name,**kwargs:False),None)):
            self.assertEqual(mgr._hot_update_blockers({name}),[])

if __name__=='__main__':unittest.main()
