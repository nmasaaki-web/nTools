# -*- coding: utf-8 -*-
"""Known shelf migrations: preserve existing controls; insert Collector after RIG."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('nt_installer_collector_test',ROOT/'install.py')
manager=importlib.util.module_from_spec(spec);spec.loader.exec_module(manager)

class Cmds:
    def __init__(self,items):
        self.entries=[];self.n=0;self.icons={};self.icon_edits=[]
        for item in items:self.add(item)
    def add(self,item):
        self.n+=1
        name='obj'+str(self.n)
        self.entries.append((name,item))
        self.icons[name]='collector.png' if 'nt.launch(\'collector\')' in item else 'other.png'
    def shelfLayout(self,element,**kw):
        if kw.get('exists'):return True
        if kw.get('e'):
            key,position=kw['position']
            old=next((i for i,p in enumerate(self.entries) if p[0]==key),None)
            assert old is not None,key
            val=self.entries.pop(old);self.entries.insert(position-1,val)
            return
        raise AssertionError(kw)
    def shelfButton(self,path=None,**kwargs):
        if kwargs.get('q'):return self.icons[path.rsplit('|',1)[-1]]
        if kwargs.get('e'):
            name=path.rsplit('|',1)[-1]
            self.icons[name]=kwargs['image1']
            self.icon_edits.append((name,kwargs['image1']))
            return
        self.add(kwargs['command'].strip())
        self.icons[self.entries[-1][0]]=kwargs.get('image1','other.png')
    def setParent(self,where=None,**kw):return 'root' if kw.get('q') else None

class ShelfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest=json.loads((ROOT/'version.json').read_text(encoding='utf-8'))
    def signatures(self):
        with mock.patch.object(manager,'_target',return_value=ROOT/'scripts'/'ntools'):
            expected=[manager._tool_button(t)['command'].strip() for t in self.manifest['tools']]
            tail=[manager._SEPARATOR]+[manager._management_button(k)['command'].strip() for k in ('help','uninstall','update')]
        return expected,tail
    def execute(self,items,fail=False,current_icon=False):
        fake=Cmds(items)
        if current_icon:
            for name,item in fake.entries:
                if 'nt.launch(\'collector\')' in item:
                    fake.icons[name]=(ROOT/'scripts/ntools/icons/collector_whistle.png').as_posix()
        def paths(shelf):return [shelf+'|'+name for name,_ in fake.entries]
        def item(path):return next(value for name,value in fake.entries if name==path.rsplit('|',1)[-1])
        saved=[]
        with (mock.patch.object(manager,'_target',return_value=ROOT/'scripts'/'ntools'),
              mock.patch.object(manager,'_maya',return_value=(fake,None)),
              mock.patch.object(manager,'_shelf',return_value='tab|nTools'),
              mock.patch.object(manager,'_ui_snapshot',return_value=('Modeling',)),
              mock.patch.object(manager,'_owned_shelf',return_value=not fail),
              mock.patch.object(manager,'_backup_ui',return_value=Path('/tmp/backup')),
              mock.patch.object(manager,'_button_paths',side_effect=paths),
              mock.patch.object(manager,'_shelf_item',side_effect=item),
              mock.patch.object(manager,'_new_separator',side_effect=lambda shelf:fake.add(manager._SEPARATOR)),
              mock.patch.object(manager,'_save_ntools_shelf',side_effect=lambda:saved.append(True))):
            message=manager._sync_management_buttons(self.manifest)
        return [value for _,value in fake.entries],message,saved,fake.icon_edits
    def test_migrate_five_tools_to_six(self):
        expected,tail=self.signatures()
        migrated,message,saved,edits=self.execute(expected[:5]+tail)
        self.assertEqual(migrated,expected+tail)
        self.assertIn('Data Collector',message)
        self.assertEqual(saved,[True])
    def test_migrate_original_four_tools_to_six(self):
        expected,tail=self.signatures()
        migrated,message,saved,edits=self.execute([expected[i] for i in (0,1,3,4)]+tail[1:])
        self.assertEqual(migrated,expected+tail)
        self.assertEqual(len(saved),1)
    def test_up_to_date_shelf_is_unchanged(self):
        expected,tail=self.signatures()
        migrated,message,saved,edits=self.execute(expected+tail, current_icon=True)
        self.assertEqual(migrated,expected+tail)
        self.assertEqual(saved,[])
        self.assertEqual(edits,[])
    def test_refresh_collector_icon_without_rebuilding(self):
        expected,tail=self.signatures()
        migrated,message,saved,edits=self.execute(expected+tail)
        self.assertEqual(migrated,expected+tail)
        self.assertEqual(len(edits),1)
        self.assertTrue(edits[0][1].endswith('collector_whistle.png'))
        self.assertEqual(saved,[True])
        self.assertIn('集合アイコン更新',message)

    def test_upgrade_six_tool_layout_inserts_only_embergen(self):
        expected,tail=self.signatures()
        migrated,message,saved,edits=self.execute(expected[:5]+[expected[-1]]+tail,current_icon=True)
        self.assertEqual(migrated,expected+tail)
        self.assertIn('EmberGen Volume Importer',message)
        self.assertEqual(len(saved),1)
        self.assertEqual(edits,[])

    def test_reorder_from_v1028_without_recreating_buttons(self):
        expected,tail=self.signatures()
        # v1.0.28 had [RIG, collector, VDB]. v1.0.29 puts VDB first.
        old=expected[:5]+[expected[-1],expected[5]]+tail
        migrated,message,saved,edits=self.execute(old,current_icon=True)
        self.assertEqual(migrated,expected+tail)
        self.assertEqual(saved,[True])
        self.assertEqual(edits,[])
        self.assertIn('Arnold Scene Render Presets',message)

    def test_older_shelf_with_only_rig_and_collector_migrates(self):
        expected,tail=self.signatures()
        before=expected[:5]+[expected[-1]]+tail
        migrated,message,saved,edits=self.execute(before,current_icon=True)
        self.assertEqual(migrated,expected+tail)
        self.assertEqual(saved,[True])
        self.assertIn('EmberGen',message)

    def test_upgrade_v1029_inserts_arn_between_vdb_and_collector(self):
        expected,tail=self.signatures()
        old=expected[:6]+expected[-1:]+tail
        migrated,message,saved,edits=self.execute(old,current_icon=True)
        self.assertEqual(migrated,expected+tail)
        self.assertEqual(saved,[True])
        self.assertIn('Arnold Scene Render Presets',message)
        self.assertEqual(edits,[])

    def test_upgrade_v1028_reorders_vdb_and_inserts_arn(self):
        expected,tail=self.signatures()
        old=expected[:5]+[expected[-1],expected[5]]+tail
        migrated,message,saved,edits=self.execute(old,current_icon=True)
        self.assertEqual(migrated,expected+tail)
        self.assertEqual(saved,[True])
        self.assertIn('Arnold Scene Render Presets',message)
        self.assertEqual(edits,[])

    def test_upgrade_v1032_inserts_alembic_after_arn(self):
        expected, tail = self.signatures()
        self.assertEqual(len(expected), 9)
        # Installed v1.0.32 contains all tools except the new ABC button.
        old = expected[:7] + expected[8:] + tail
        migrated, message, saved, edits = self.execute(old, current_icon=True)
        self.assertEqual(migrated, expected + tail)
        self.assertEqual(saved, [True])
        self.assertEqual(edits, [])
        self.assertIn('Alembic Geometry Baker', message)

    def test_unknown_shelf_item_rejected(self):
        expected,tail=self.signatures()
        fake=Cmds(expected[:5]+['cmds.deleteUI("MayaWindow")']+tail)
        with (mock.patch.object(manager,'_target',return_value=ROOT/'scripts'/'ntools'),
              mock.patch.object(manager,'_maya',return_value=(fake,None)),
              mock.patch.object(manager,'_shelf',return_value='tab|nTools'),
              mock.patch.object(manager,'_ui_snapshot',return_value=('Modeling',)),
              mock.patch.object(manager,'_owned_shelf',return_value=False)):
            with self.assertRaisesRegex(RuntimeError,'管理対象外'):
                manager._sync_management_buttons(self.manifest)

if __name__=='__main__':unittest.main()
