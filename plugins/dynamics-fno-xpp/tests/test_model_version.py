"""xpp-model-version.py: what the model publishes changed, so its version must be higher than the base's."""
import subprocess

from fixtures import TempTest, object_xml, package, write

SCRIPT = 'xpp-model-version.py'


def entity(name='CTOWidgetEntity', fields=('CTOCode',), public='Yes', method=''):
    mapped = ''.join(f'<AxDataEntityViewField xmlns="" i:type="AxDataEntityViewMappedField"><Name>{f}</Name><DataField>{f}</DataField></AxDataEntityViewField>' for f in fields)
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
        write(self.folder / 'AxService' / 'CTOWidgetService.xml', object_xml('AxService', 'CTOWidgetService', '<Class>CTOWidgetService</Class><Operations><AxServiceOperation><Name>take</Name><Method>take</Method></AxServiceOperation></Operations>'))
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
