# -*- coding: utf-8 -*-
"""Headless playback contracts for EmberGen v1.6.1, no Maya required."""
import importlib.util
from pathlib import Path
import sys
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / 'scripts/ntools/tools/embergen_volume_importer.py'


def load():
    maya = types.ModuleType('maya')
    maya.__path__ = []
    cmds = types.ModuleType('maya.cmds')
    maya.cmds = cmds
    spec = importlib.util.spec_from_file_location('_test_eg_playback', FILE)
    mod = importlib.util.module_from_spec(spec)
    with mock.patch.dict(sys.modules, {'maya': maya, 'maya.cmds': cmds}):
        spec.loader.exec_module(mod)
    return mod


class TestPlaybackMath(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.eg = load()

    def test_defaults_before_start_hidden_and_starts_at_source_first(self):
        f = self.eg.evaluate_playback
        self.assertEqual(f(49, 50, 1, 101, 160), (101, False))
        self.assertEqual(f(50, 50, 1, 101, 160), (101, True))
        self.assertEqual(f(109, 50, 1, 101, 160), (160, True))
        self.assertEqual(f(110, 50, 1, 101, 160), (160, False))

    def test_hold_last_keeps_final_frame_visible(self):
        f = self.eg.evaluate_playback
        self.assertEqual(f(110, 50, 1, 101, 160, hold_last=True), (160, True))
        self.assertEqual(f(800, 50, 1, 101, 160, hold_last=True), (160, True))

    def test_hide_before_start_off_displays_first_source_frame(self):
        self.assertEqual(self.eg.evaluate_playback(3, 50, 1, 0, 10, hide_before=False), (0, True))

    def test_half_speed_holds_frames_in_pairs(self):
        f = self.eg.evaluate_playback
        frames = [f(i, 10, .5, 10, 12) for i in range(10, 17)]
        self.assertEqual(frames, [(10, True), (10, True), (11, True), (11, True),
                                  (12, True), (12, True), (12, False)])

    def test_double_speed_skips_source_frames(self):
        f = self.eg.evaluate_playback
        self.assertEqual([f(i, 10, 2, 100, 104) for i in (10,11,12,13)],
                         [(100,True),(102,True),(104,True),(104,False)])

    def test_negative_start(self):
        self.assertEqual(self.eg.evaluate_playback(-19, -20, 1, 1, 3), (2, True))

    def test_wrong_speed_rejected(self):
        for value in (0, -1, float('inf'), float('nan')):
            with self.assertRaises(ValueError):
                self.eg.evaluate_playback(1, 1, value, 1, 10)

    def test_expression_contains_per_asset_ranges_and_scene_attrs(self):
        e = self.eg.playback_expression('EmberGen_Explosion','EmberGen_ExplosionShape',11,20)
        for term in ('frame - EmberGen_Explosion.startFrame',
                     'EmberGen_Explosion.playbackSpeed',
                     'EmberGen_Explosion.hideBeforeStart',
                     'EmberGen_Explosion.holdLastFrame',
                     'EmberGen_ExplosionShape.frame = clamp(11, 20,',
                     'EmberGen_ExplosionShape.visibility',
                     '$egSourceOffset <= 9'):
            self.assertIn(term,e)
        self.assertNotIn('frameOffset',e)

    def test_expression_rejects_injection_in_node_names(self):
        with self.assertRaises(ValueError):
            self.eg.playback_expression('root;evil','volumeShape',1,20)


class TestPlaybackMayaContract(unittest.TestCase):
    def setUp(self):
        self.eg=load()
        self.created={}
        self.expressions={}
        self.connected={}
        self.deleted=[]

        def add_attr(root, **kw):
            self.created[root+'.'+kw['longName']]=kw

        def obj_exists(name):
            return name in self.created or name in self.expressions

        def expr(**kw):
            self.expressions['volume_EXPR']=kw
            return 'volume_EXPR'

        def connection_info(dst, **kw):
            return self.connected.get(dst,'')

        def connect(src,dst,**kw):
            self.connected[dst]=src

        def disconnect(src,dst):
            self.connected.pop(dst,None)

        def delete_attr(plug):
            self.created.pop(plug,None)

        def delete(node):
            self.deleted.append(node)
            self.expressions.pop(node,None)

        cmds=self.eg.cmds
        cmds.addAttr=mock.Mock(side_effect=add_attr)
        cmds.objExists=mock.Mock(side_effect=obj_exists)
        cmds.connectionInfo=mock.Mock(side_effect=connection_info)
        cmds.expression=mock.Mock(side_effect=expr)
        cmds.connectAttr=mock.Mock(side_effect=connect)
        cmds.disconnectAttr=mock.Mock(side_effect=disconnect)
        cmds.deleteAttr=mock.Mock(side_effect=delete_attr)
        cmds.delete=mock.Mock(side_effect=delete)

    def test_playback_controls_defaults_and_expression_are_created(self):
        with mock.patch.object(self.eg, 'preview_children',return_value=[]):
            result=self.eg.create_playback_controls('EmberGen_Explosion','EmberGen_ExplosionShape',1,60,50)
        self.assertEqual(result,'volume_EXPR')
        self.assertEqual(self.created['EmberGen_Explosion.startFrame']['defaultValue'],50)
        self.assertEqual(self.created['EmberGen_Explosion.playbackSpeed']['defaultValue'],1.0)
        self.assertTrue(self.created['EmberGen_Explosion.hideBeforeStart']['defaultValue'])
        self.assertFalse(self.created['EmberGen_Explosion.holdLastFrame']['defaultValue'])
        self.assertTrue(self.expressions['volume_EXPR']['alwaysEvaluate'])
        self.assertEqual(len(self.created),7)

    def test_existing_controls_cannot_be_overwritten(self):
        self.created['root.startFrame']={}
        with self.assertRaisesRegex(RuntimeError,'not overwritten'):
            self.eg.create_playback_controls('root','shape',1,100,1)
        self.eg.cmds.expression.assert_not_called()

    def test_rejects_existing_frame_driver(self):
        self.connected['shape.frame']='other.output'
        with self.assertRaisesRegex(RuntimeError,'already driven'):
            self.eg.create_playback_controls('root','shape',1,100,1)
        self.eg.cmds.addAttr.assert_not_called()

    def test_rejects_existing_shape_visibility_driver(self):
        self.connected['shape.visibility']='other.output'
        with self.assertRaisesRegex(RuntimeError,'already has an input'):
            self.eg.create_playback_controls('root','shape',1,100,1)

    def test_failure_cleans_controls(self):
        self.eg.cmds.expression.side_effect=RuntimeError('compile failed')
        with self.assertRaisesRegex(RuntimeError,'compile failed'):
            self.eg.create_playback_controls('root','shape',1,100,1)
        self.assertEqual(self.created,{})

    def test_preview_visibility_sync(self):
        with mock.patch.object(self.eg,'preview_children',return_value=['previewTransform']):
            self.eg.create_playback_controls('root','shape',1,2,1)
        self.assertEqual(self.connected['previewTransform.visibility'],'shape.visibility')

    def test_sync_preview_does_not_overwrite_custom_connection(self):
        self.connected['previewTransform.visibility']='custom.output'
        with self.assertRaisesRegex(RuntimeError,'not replaced'):
            self.eg.sync_preview_visibility('shape','previewTransform')
        self.assertEqual(self.connected['previewTransform.visibility'],'custom.output')

    def test_preview_sync_failure_rolls_back_created_expression_and_attrs(self):
        self.connected['previewTransform.visibility']='custom.output'
        with mock.patch.object(self.eg,'preview_children',return_value=['previewTransform']):
            with self.assertRaisesRegex(RuntimeError,'not replaced'):
                self.eg.create_playback_controls('root','shape',1,2,1)
        self.assertEqual(self.created,{})
        self.assertEqual(self.expressions,{})
        self.assertEqual(self.connected['previewTransform.visibility'],'custom.output')

    def test_old_migration_api_is_not_exposed(self):
        for name in ('_legacy_key_range', 'upgrade_selected_playback'):
            self.assertFalse(hasattr(self.eg, name))
        self.assertFalse(hasattr(self.eg.EmberGenVolumeImporter, 'convert_legacy'))

    def test_old_migration_ui_is_absent(self):
        source = FILE.read_text(encoding='utf-8')
        self.assertNotIn('Convert Selected Legacy VDB Playback', source)
        self.assertNotIn('Existing 2-key VDB imports only', source)

    def test_importer_uses_controls_not_old_frame_keys(self):
        text=FILE.read_text(encoding='utf-8')
        self.assertIn('expr = create_playback_controls(root, shape, first, last, start',text)
        self.assertNotIn('cmds.setKeyframe(shape, attribute=\'frame\'',text)
        self.assertIn('sync_preview_visibility(shape, child)',text)
        self.assertIn('self.playback_speed = cmds.floatFieldGrp', text)
        self.assertIn('self.hide_before = cmds.checkBox', text)
        self.assertIn('self.hold_last = cmds.checkBox', text)


if __name__=='__main__':
    unittest.main()
