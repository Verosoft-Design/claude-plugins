"""xpp-model-version.py: what the model publishes changed, so its version must be higher than the base's."""
import io
import shutil
import subprocess
import sys
from unittest.mock import patch

from fixtures import SCRIPTS, TempTest, load, object_xml, package, write

SCRIPT = 'xpp-model-version.py'


def entity(name='CTOWidgetEntity', fields=('CTOCode',), public='Yes', method='', private=()):
    mapped = ''.join(f'<AxDataEntityViewField xmlns="" i:type="AxDataEntityViewMappedField"><Name>{f}</Name>{"<AccessModifier>Private</AccessModifier>" if f in private else ""}<DataField>{f}</DataField></AxDataEntityViewField>' for f in (*fields, *private))
    return object_xml('AxDataEntityView', name, f'<SourceCode><Declaration><![CDATA[public class {name} extends common {{}}]]></Declaration><Methods>{method}</Methods></SourceCode>'
                      f'<IsPublic>{public}</IsPublic><PublicCollectionName>ctoWidgets</PublicCollectionName><PublicEntityName>ctoWidget</PublicEntityName><Fields>{mapped}</Fields>')


ACTION = '<Method><Name>release</Name><Source><![CDATA[[SysODataActionAttribute("release", true)]\npublic void release() {}]]></Source></Method>'


class ModelVersionTests(TempTest):
    def setUp(self):
        super().setUp()
        self.folder = package(self.root / 'ContosoAssets')
        self.entity = self.folder / 'AxDataEntityView' / 'CTOWidgetEntity.xml'
        write(self.entity, entity())
        self.git('init', '-q', '-b', 'main')
        self.commit()
        self.git('checkout', '-q', '-b', 'work')

    def git(self, *args):
        subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args], cwd=self.root, check=True, capture_output=True)

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', 'x')

    def version(self, text, name='Contoso Assets', pkg='ContosoAssets'):
        path = self.root / pkg / 'Descriptor' / f'{name}.xml'
        parts = dict(zip(('Major', 'Minor', 'Build', 'Revision'), text.split('.')))
        xml = path.read_text()
        for part, value in parts.items():
            start = xml.index(f'<Version{part}>') + len(f'<Version{part}>')
            xml = xml[:start] + value + xml[xml.index(f'</Version{part}>'):]
        path.write_text(xml)

    def check(self, code, *expected, args=('--base', 'main')):
        r = self.run_script(SCRIPT, args)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        for text in expected:
            self.assertIn(text, r.stdout + r.stderr)
        return r

    def test_nothing_changed(self):
        self.check(0)

    def test_new_field_without_a_raise(self):
        write(self.entity, entity(fields=('CTOCode', 'CTOColour')))
        self.check(1, 'Contoso Assets', '1.0.0.0', 'ctoWidgets: field CTOColour added')
        self.commit()
        self.check(1)

    def test_new_field_with_a_raise(self):
        write(self.entity, entity(fields=('CTOCode', 'CTOColour')))
        self.version('1.1.0.0')
        self.check(0, '1.0.0.0 to 1.1.0.0')

    def test_versions_compare_as_numbers(self):
        self.version('1.9.0.0')
        self.commit()
        self.git('branch', '-f', 'main', 'work')
        write(self.entity, entity(method=ACTION))
        self.version('1.10.0.0')
        self.check(0)
        self.version('1.8.0.0')
        self.check(1, 'lower')

    def test_new_action_and_new_untracked_entity(self):
        write(self.entity, entity(method=ACTION))
        self.check(1, 'ctoWidgets: action release added')
        write(self.entity, entity())
        write(self.folder / 'AxDataEntityView' / 'CTOÉtatEntity.xml', entity('CTOÉtatEntity'))
        self.check(1, 'CTOÉtatEntity')

    def test_removed_entity_and_entity_no_longer_public(self):
        write(self.entity, entity(public='No'))
        self.check(1, 'removed')
        self.entity.unlink()
        self.check(1, 'removed')

    def test_new_service_operation(self):
        write(self.folder / 'AxService' / 'CTOWidgetService.xml', object_xml('AxService', 'CTOWidgetService', '<Class>CTOWidgetService</Class><ServiceOperations><AxServiceOperation><Name>take</Name><Method>take</Method></AxServiceOperation></ServiceOperations>'))
        self.check(1, 'service CTOWidgetService: operation take added')

    def test_changes_that_publish_nothing_new(self):
        write(self.entity, entity() + '\n')
        write(self.folder / 'AxClass' / 'CTOHelper.xml', object_xml('AxClass', 'CTOHelper'))
        write(self.folder / 'AxDataEntityView' / 'CTOPrivateEntity.xml', entity('CTOPrivateEntity', public='No'))
        self.check(0)

    def test_work_on_the_base_after_the_branch_is_not_ours(self):
        write(self.folder / 'AxClass' / 'CTOHelper.xml', object_xml('AxClass', 'CTOHelper'))
        self.commit()
        self.git('checkout', '-q', 'main')
        write(self.entity, entity(fields=('CTOCode', 'CTOColour')))
        self.commit()
        self.git('checkout', '-q', 'work')
        self.check(0)

    def test_new_model_has_no_earlier_version(self):
        other = package(self.root / 'ContosoFleet', 'Contoso Fleet')
        write(other / 'AxDataEntityView' / 'CTOWidgetEntity.xml', entity())
        self.check(0, 'Contoso Fleet', 'new')

    def test_cannot_check_is_not_a_pass(self):
        self.check(2, 'no-such-ref', args=('--base', 'no-such-ref'))
        write(self.entity, '<AxDataEntityView><broken')
        self.check(2, 'CTOWidgetEntity.xml')

    def test_second_operation_of_a_service(self):
        service = self.folder / 'AxService' / 'CTOWidgetService.xml'
        xml = """<AxService xmlns:i="http://www.w3.org/2001/XMLSchema-instance">
	<Name>CTOWidgetService</Name>
	<Class>CTOWidgetService</Class>
	<ServiceOperations>
		<AxServiceOperation>
			<Name>take</Name>
			<Method>take</Method>
		</AxServiceOperation>{0}
	</ServiceOperations>
</AxService>"""
        write(service, xml.format(''))
        self.commit()
        self.git('branch', '-f', 'main', 'work')
        self.check(0, 'Nothing published')
        write(service, xml.format('<AxServiceOperation><Name>release</Name><Method>release</Method></AxServiceOperation>'))
        self.check(1, 'operation release added')

    def test_a_commented_out_action_is_not_published(self):
        write(self.entity, entity(method=ACTION.replace('[SysOData', '// [SysOData')))
        self.check(0, 'Nothing published')
        write(self.entity, entity(method=ACTION.replace('[SysOData', '/* [SysOData').replace('true)]', 'true)] */')))
        self.check(0, 'Nothing published')

    def test_a_string_is_not_a_comment(self):
        write(self.entity, entity(method=ACTION.replace('[[Sys', '[// it\'s any type\nconst str Any = "*/*"; [Sys').replace('() {}', '() { str any = "*/*"; }')))
        self.check(1, 'action')

    def test_a_private_field_is_not_published(self):
        write(self.entity, entity(private=('CTOSecretary',)))
        self.check(0, 'Nothing published')
        write(self.entity, entity(fields=(), private=('CTOCode',)))
        self.check(1, 'field CTOCode removed')

    def test_microsoft_packages_are_skipped(self):
        theirs = package(self.root / 'TheirSuite', 'Their Suite', 'Microsoft Corporation')
        path = theirs / 'AxDataEntityView' / 'CTOTheirEntity.xml'
        write(path, entity('CTOTheirEntity'))
        self.commit()
        self.git('branch', '-f', 'main', 'work')
        write(path, entity('CTOTheirEntity', fields=('CTOCode', 'CTOColour')))
        self.check(0)

    def test_two_branches_that_take_the_same_number(self):
        write(self.entity, entity(fields=('CTOCode', 'CTOColour')))
        self.version('1.1.0.0')
        self.commit()
        self.check(0)
        self.git('checkout', '-q', 'main')
        write(self.folder / 'AxDataEntityView' / 'CTOOtherEntity.xml', entity('CTOOtherEntity'))
        self.version('1.1.0.0')
        self.commit()
        self.git('checkout', '-q', 'work')
        self.check(1, 'main is already at 1.1.0.0')
        self.version('1.2.0.0')
        self.check(0, '1.0.0.0 to 1.2.0.0')

    def test_a_change_that_landed_already(self):
        """After a squash merge the base has this branch's content and its number, and more besides."""
        write(self.entity, entity(fields=('CTOCode', 'CTOColour')))
        self.version('1.1.0.0')
        self.commit()
        self.git('checkout', '-q', 'main')
        self.git('checkout', 'work', '--', '.')
        write(self.root / 'README.md', 'x')         # else it could be the very same commit
        self.commit()
        self.git('checkout', '-q', 'work')
        self.check(0)
        self.git('checkout', '-q', 'main')
        write(self.folder / 'AxDataEntityView' / 'CTOOtherEntity.xml', entity('CTOOtherEntity'))
        self.version('1.2.0.0')
        self.commit()
        self.git('checkout', '-q', 'work')
        self.check(0)
        write(self.entity, entity(fields=('CTOCode', 'CTOColour', 'CTOSize')))      # a branch stacked on it
        self.check(1, 'main is already at 1.2.0.0')

    def test_a_copied_package_is_a_new_model(self):
        shutil.copytree(self.root / 'ContosoAssets', self.root / 'ContosoCopy')
        self.version('2.0.0.0', pkg='ContosoCopy')
        self.check(0, 'a new model, 2.0.0.0')
        write(self.entity, entity(fields=('CTOCode', 'CTOColour')))
        self.check(1, 'still 1.0.0.0', 'field CTOColour added')

    def test_a_copy_under_a_new_name_is_a_new_model(self):
        """It keeps the <Id>, but the first one is still there."""
        path = self.root / 'ContosoAssets' / 'Descriptor' / 'Contoso Assets.xml'
        write(path, path.read_text().replace('<Name>', '<Id>896000001</Id><Name>', 1))
        self.commit()
        self.git('branch', '-f', 'main', 'work')
        folder = package(self.root / 'ContosoTwo', 'Contoso Two')
        write(self.root / 'ContosoTwo' / 'Descriptor' / 'Contoso Two.xml', path.read_text().replace('<Name>Contoso Assets<', '<Name>Contoso Two<'))
        write(folder / 'AxDataEntityView' / 'CTOTwoEntity.xml', entity('CTOTwoEntity'))
        self.check(0, 'Contoso Two: a new model')

    def test_a_model_renamed_in_its_descriptor(self):
        """No <Id>, and the Descriptor file keeps its name: the path says that it's the same model."""
        path = self.root / 'ContosoAssets' / 'Descriptor' / 'Contoso Assets.xml'
        write(path, path.read_text().replace('<Name>Contoso Assets<', '<Name>Contoso Things<'))
        folder = self.folder.rename(self.root / 'ContosoAssets' / 'Contoso Things')
        self.check(0, 'Nothing published')
        write(folder / 'AxDataEntityView' / 'CTOWidgetEntity.xml', entity(fields=('CTOCode', 'CTOColour')))
        self.check(1, 'Contoso Things', 'still 1.0.0.0')

    def test_a_repaired_version_with_nothing_published(self):
        self.version('x')
        self.commit()
        self.git('branch', '-f', 'main', 'work')
        self.version('1')
        self.check(0, 'Nothing published')
        write(self.entity, entity(fields=('CTOCode', 'CTOColour')))
        self.check(2, "the version isn't four numbers")

    def test_a_renamed_descriptor_is_the_same_model(self):
        folder = self.root / 'ContosoAssets' / 'Descriptor'
        (folder / 'Contoso Assets.xml').rename(folder / 'Assets.xml')
        write(self.entity, entity(fields=('CTOCode', 'CTOColour')))
        self.check(1, 'still 1.0.0.0', 'Assets.xml')
        self.version('1.1.0.0', name='Assets')
        self.check(0, 'raised from 1.0.0.0')

    def rename_model(self, model_id=''):
        """Contoso Assets becomes Contoso Things, its Descriptor file too."""
        pkg = self.root / 'ContosoAssets'
        old = pkg / 'Descriptor' / 'Contoso Assets.xml'
        if model_id:
            write(old, old.read_text().replace('<Name>', f'<Id>{model_id}</Id><Name>', 1))
            self.commit()
            self.git('branch', '-f', 'main', 'work')
        write(pkg / 'Descriptor' / 'Contoso Things.xml', old.read_text().replace('<Name>Contoso Assets<', '<Name>Contoso Things<'))
        old.unlink()
        self.folder.rename(pkg / 'Contoso Things')
        return pkg / 'Contoso Things' / 'AxDataEntityView' / 'CTOWidgetEntity.xml'

    def test_a_renamed_model_is_the_same_model(self):
        path = self.rename_model('896000001')
        self.check(0, 'Nothing published')
        write(path, entity(fields=('CTOCode', 'CTOColour')))
        r = self.check(1, 'Contoso Things', 'still 1.0.0.0', 'field CTOColour added')
        self.assertNotIn('CTOCode', r.stdout, 'only what changed')

    def test_a_renamed_package_folder(self):
        (self.root / 'ContosoAssets').rename(self.root / 'ContosoStuff')
        self.check(0, 'Nothing published')
        write(self.root / 'ContosoStuff' / 'Contoso Assets' / 'AxDataEntityView' / 'CTOWidgetEntity.xml', entity(fields=()))
        self.check(1, 'still 1.0.0.0', 'field CTOCode removed')

    def second_model(self):
        path = package(self.root / 'ContosoFleet', 'Contoso Fleet') / 'AxDataEntityView' / 'CTOTruckEntity.xml'
        write(path, entity('CTOTruckEntity'))
        self.commit()
        self.git('branch', '-f', 'main', 'work')
        write(path, entity('CTOTruckEntity', fields=('CTOCode', 'CTOColour')))

    def test_a_removed_model_does_not_stop_the_next_one(self):
        self.second_model()
        shutil.rmtree(self.root / 'ContosoAssets')
        self.check(1, 'Contoso Assets: the model was removed', 'Contoso Fleet', 'still 1.0.0.0')
        self.version('1.1.0.0', 'Contoso Fleet', 'ContosoFleet')
        self.check(0)

    def test_a_model_that_cannot_be_read_does_not_stop_the_next_one(self):
        self.second_model()
        write(self.entity, '<AxDataEntityView><broken')
        self.check(1, 'CTOWidgetEntity.xml', 'Contoso Fleet', 'still 1.0.0.0')
        self.version('1.1.0.0', 'Contoso Fleet', 'ContosoFleet')
        self.check(2, 'CTOWidgetEntity.xml')
        write(self.entity, entity(fields=()))
        write(self.root / 'ContosoAssets' / 'Descriptor' / 'Contoso Assets.xml', '<AxModelInfo><broken')
        self.check(2, 'Contoso Assets', 'Contoso Fleet')

    def test_a_name_the_console_cannot_show(self):
        write(self.entity, entity(fields=('CTOCode', 'CTO部品')))
        r = subprocess.run([sys.executable, '-B', str(SCRIPTS / SCRIPT), '--base', 'main'], cwd=self.root, capture_output=True,
                           env=self.env | {'PYTHONIOENCODING': 'cp1252', 'PYTHONUTF8': '0'})
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn(b'field CTO', r.stdout)

    def test_an_encoding_the_parser_cannot_read(self):
        self.entity.write_bytes(('<?xml version="1.0" encoding="shift_jis"?>' + entity(fields=('CTOCode', 'CTOColour'))).encode('shift_jis'))
        self.check(2, 'CTOWidgetEntity.xml')

    def test_an_unexpected_error_is_not_a_version_that_was_not_raised(self):
        script = load('fno_test_model_version', SCRIPT)
        errors = io.StringIO()
        errors.reconfigure = lambda **_: None
        with patch.object(script, 'check', side_effect=RuntimeError('boom')), patch.object(sys, 'argv', [SCRIPT, '--base', 'main']), \
                patch.object(sys, 'stderr', errors), patch.object(sys, 'stdout', errors):
            self.assertEqual(script.main(), 2)
        self.assertIn('RuntimeError: boom', errors.getvalue())
