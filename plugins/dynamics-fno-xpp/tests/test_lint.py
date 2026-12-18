import json
import os
import subprocess
import sys
from unittest.mock import patch
from fixtures import SCRIPTS, TempTest, linter, object_xml, package, project, write


def source(body, declaration='public class CTOWidget {}', method='run'):
    return f'<SourceCode><Declaration><![CDATA[{declaration}]]></Declaration><Methods><Method><Name>{method}</Name><Source><![CDATA[{body}]]></Source></Method></Methods></SourceCode>'


class LintTests(TempTest):
    def setUp(self):
        super().setUp()
        self.fixture()

    def check(self, code, body='', kind='AxTable', name='CTOWidget', present=True, severity='error', attrs=None, raw=None):
        p = write(self.folder / kind / (name + '.xml'), raw if raw is not None else object_xml(kind, name, body, attrs))
        findings = linter.lint(p)
        matching = [f for f in findings if code in f]
        if present:
            self.assertTrue(matching, findings)
            self.assertTrue(all(f'{code} {severity}:' in f for f in matching), matching)
        else:
            self.assertEqual(matching, [], findings)
        return matching

    def test_xpp001_line_number(self):
        findings = self.check('XPP001', raw='<AxTable>\n<Name>CTOWidget</Name>\n</Wrong>')
        self.assertIn(':3: XPP001', findings[0])

    def test_xpp012_missing_registration(self):
        project(self.pkg, ())
        self.check('XPP012', severity='warning')

    def test_xpp012_registered(self):
        project(self.pkg)
        self.check('XPP012', present=False)

    def test_xpp012_no_project(self):
        self.check('XPP012', present=False)

    def test_xpp015_microsoft_package(self):
        pkg = self.root / 'AosService' / 'PackagesLocalDirectory' / 'ApplicationSuite'
        folder = package(pkg, 'Foundation', 'Microsoft Corporation')
        project(pkg, ())
        write(folder / 'AxTable' / 'CTOWidget.xml', object_xml())
        p = write(folder / 'AxTable' / 'CustTable.xml', object_xml(name='CustTable'))
        findings = linter.lint(p)
        self.assertTrue(any('XPP015 error:' in f for f in findings), findings)
        self.assertFalse(any('XPP012' in f or 'XPP013' in f for f in findings), findings)

    def test_xpp015_own_package(self):
        self.check('XPP015', present=False)


# Each row becomes its own named unittest, with a fresh temporary model.
CASES = [
    ('001_clean', 'XPP001', {}, False),
    ('002_bad_cdata', 'XPP002', {'raw': '<AxTable><![CDATA>broken</AxTable>'}, True),
    ('002_valid_cdata', 'XPP002', {'body': '<Source><![CDATA[true]]></Source>'}, False),
    ('003_wrong_root', 'XPP003', {'raw': object_xml('AxClass')}, True),
    ('003_correct_root', 'XPP003', {}, False),
    ('004_mismatch', 'XPP004', {'raw': object_xml(name='CTOOther')}, True),
    ('004_case_only', 'XPP004', {'raw': object_xml(name='ctowidget')}, False),
    ('005_edt_namespace', 'XPP005', {'kind': 'AxEdt', 'attrs': 'xmlns:i="http://www.w3.org/2001/XMLSchema-instance" xmlns="Microsoft.Dynamics.AX.Metadata.V6" i:type="AxEdtInt64"'}, True),
    ('005_edt_missing_type', 'XPP005', {'kind': 'AxEdt', 'attrs': ''}, True),
    ('005_edt_clean', 'XPP005', {'kind': 'AxEdt'}, False),
    ('005_form_missing_namespace', 'XPP005', {'kind': 'AxForm', 'attrs': ''}, True),
    ('005_form_clean', 'XPP005', {'kind': 'AxForm'}, False),
    ('006_tf_wrong', 'XPP006', {'body': '<IsExtensible>Yes</IsExtensible>'}, True),
    ('006_tf_clean', 'XPP006', {'body': '<IsExtensible>true</IsExtensible>'}, False),
    ('006_yn_wrong', 'XPP006', {'body': '<Mandatory>true</Mandatory>'}, True),
    ('006_yn_clean', 'XPP006', {'body': '<Mandatory>Yes</Mandatory>'}, False),
    ('006_unknown', 'XPP006', {'body': '<Foo>true</Foo>'}, False),
    ('006_source_ignored', 'XPP006', {'kind': 'AxClass', 'body': source('boolean enabled = true; // <Mandatory>true</Mandatory>')}, False),
    ('007_bad_control', 'XPP007', {'kind': 'AxForm', 'body': '<Controls><AxFormControl i:type="AxFormIntControl"><Name>Number</Name></AxFormControl></Controls>'}, True),
    ('007_valid_control', 'XPP007', {'kind': 'AxForm', 'body': '<Controls><AxFormControl i:type="AxFormIntegerControl"><Name>Number</Name></AxFormControl></Controls>'}, False),
    ('008_bad_command', 'XPP008', {'kind': 'AxForm', 'body': '<Command>SaveAndClose</Command>'}, True),
    ('008_bad_close_command', 'XPP008', {'kind': 'AxForm', 'body': '<Command>SystemDefinedCloseButton</Command>'}, True),
    ('008_valid_command', 'XPP008', {'kind': 'AxForm', 'body': '<Command>CloseForm</Command>'}, False),
    ('009_bad_pattern', 'XPP009', {'kind': 'AxForm', 'body': '<Pattern>DetailsFormMaster</Pattern>'}, True),
    ('009_valid_version', 'XPP009', {'kind': 'AxForm', 'body': '<Pattern>SimpleList</Pattern><PatternVersion>1.1</PatternVersion>'}, False),
    ('009_unknown_version', 'XPP009', {'kind': 'AxForm', 'body': '<Pattern>SimpleList</Pattern><PatternVersion>9.9</PatternVersion>', 'severity': 'warning'}, True),
    ('010_enumvalue', 'XPP010', {'kind': 'AxEnum', 'body': '<EnumValues><AxEnumValue><Name>Ready</Name><EnumValue>1</EnumValue></AxEnumValue></EnumValues>'}, True),
    ('010_missing_values', 'XPP010', {'kind': 'AxEnum', 'body': '<EnumValues><AxEnumValue><Name>Ready</Name></AxEnumValue><AxEnumValue><Name>Done</Name></AxEnumValue></EnumValues>'}, True),
    ('010_first_implicit', 'XPP010', {'kind': 'AxEnum', 'body': '<EnumValues><AxEnumValue><Name>Ready</Name></AxEnumValue><AxEnumValue><Name>Done</Name><Value>1</Value></AxEnumValue></EnumValues>'}, False),
    ('011_delete_missing_table', 'XPP011', {'body': '<DeleteActions><AxTableDeleteAction><Name>Related</Name></AxTableDeleteAction></DeleteActions>'}, True),
    ('011_delete_valid', 'XPP011', {'body': '<DeleteActions><AxTableDeleteAction><Name>Related</Name><Table>CTOOther</Table></AxTableDeleteAction></DeleteActions>'}, False),
    ('011_duplicate_primary', 'XPP011', {'body': '<PrimaryIndex>WidgetIdx</PrimaryIndex><Indexes><AxTableIndex><Name>WidgetIdx</Name><AllowDuplicates>Yes</AllowDuplicates></AxTableIndex></Indexes>'}, True),
    ('011_unique_primary', 'XPP011', {'body': '<PrimaryIndex>WidgetIdx</PrimaryIndex><Indexes><AxTableIndex><Name>WidgetIdx</Name><AllowDuplicates>No</AllowDuplicates></AxTableIndex></Indexes>'}, False),
    ('013_unprefixed_object', 'XPP013', {'name': 'Widget', 'severity': 'warning'}, True),
    ('013_prefixed_object', 'XPP013', {}, False),
    ('013_extension_no_dot', 'XPP013', {'kind': 'AxTableExtension', 'name': 'CustTable', 'severity': 'warning'}, True),
    ('013_extension_field', 'XPP013', {'kind': 'AxTableExtension', 'name': 'CustTable.ContosoAssets', 'body': '<Fields><AxTableField><Name>Foo</Name></AxTableField></Fields>', 'severity': 'warning'}, True),
    ('013_prefixed_extension_field', 'XPP013', {'kind': 'AxTableExtension', 'name': 'CustTable.ContosoAssets', 'body': '<Fields><AxTableField><Name>CTOFoo</Name></AxTableField></Fields>'}, False),
    ('014_wrong_class_name', 'XPP014', {'kind': 'AxClass', 'name': 'CTOCustTableExt', 'body': source('', '[ExtensionOf(tableStr(CustTable))] final class CTOCustTableExt {}')}, True),
    ('014_valid_class_name', 'XPP014', {'kind': 'AxClass', 'name': 'CTOCustTable_Extension', 'body': source('', '[ExtensionOf(tableStr(CustTable))] final class CTOCustTable_Extension {}')}, False),
    ('014_commented_attribute', 'XPP014', {'kind': 'AxClass', 'body': source('', '// [ExtensionOf(tableStr(CustTable))]\npublic class CTOWidget {}')}, False),
]
for suffix, code, options, present in CASES:
    def test(self, code=code, options=options, present=present):
        result = self.check(code, present=present, **options)
        if code == 'XPP007' and present:
            self.assertIn('AxFormIntegerControl', result[0])
    setattr(LintTests, 'test_xpp' + suffix, test)

for suffix, body, present in [
    ('default_wrapper', 'public void initFromX(Foo _foo = this.Foo) { next initFromX(_foo); }', True),
    ('wrapper_without_default', 'public void initFromX(Foo _foo) { next initFromX(_foo); }', False),
    ('new_method_default', 'public void initFromX(Foo _foo = this.Foo) { this.Foo = _foo; }', False),
]:
    def test(self, body=body, present=present):
        self.check('XPP016', kind='AxClass', name='CTOCustTable_Extension', body=source(body, '[ExtensionOf(tableStr(CustTable))] final class CTOCustTable_Extension {}', 'initFromX'), present=present, severity='warning')
    setattr(LintTests, 'test_xpp016_' + suffix, test)

for suffix, code, body, present in [
    ('count', 'XPP017', 'int count;', True),
    ('index', 'XPP017', 'CustTable index = CustTable::find();', True),
    ('field_allowed', 'XPP017', 'TAGField field;', False),
    ('desc_allowed', 'XPP017', 'select x order by Name desc;', False),
    ('comment_ignored', 'XPP017', '// int count;\nint recordCount;', False),
    ('wrong_order', 'XPP018', 'select x where x.A == 1 order by B;', True),
    ('valid_order', 'XPP018', 'select x order by B where x.A == 1;', False),
    ('join_segments', 'XPP018', 'select a order by F where a.A == 1 join b where b.A == a.A;', False),
]:
    def test(self, code=code, body=body, present=present):
        self.check(code, kind='AxClass', body=source(body), present=present, severity='warning' if code == 'XPP018' else 'error')
    setattr(LintTests, 'test_' + code.lower() + '_' + suffix, test)


class HookCliTests(TempTest):
    def setUp(self):
        super().setUp()
        self.fixture()
        self.clean = self.folder / 'AxTable' / 'CTOWidget.xml'
        self.bad = write(self.folder / 'AxTable' / 'CTOBroken.xml', object_xml(name='Wrong'))

    def hook(self, path, **kwargs):
        return self.run_script('xpp-xml-lint.py', payload=json.dumps({'tool_input': {'file_path': str(path)}}), **kwargs)

    def test_hook_findings_json(self):
        r = self.hook(self.bad)
        self.assertEqual(r.returncode, 0)
        output = json.loads(r.stdout)['hookSpecificOutput']
        self.assertEqual(output['hookEventName'], 'PostToolUse')
        self.assertIn('XPP004 error:', output['additionalContext'])
        self.assertIn(str(self.bad), output['additionalContext'])

    def test_hook_clean_silent(self):
        r = self.hook(self.clean)
        self.assertEqual((r.returncode, r.stdout), (0, ''))

    def test_hook_non_aot_silent(self):
        for name in ('README.md', 'other.xml', 'Axios/config.xml'):
            with self.subTest(name=name):
                r = self.hook(write(self.root / name, 'not XML'))
                self.assertEqual((r.returncode, r.stdout), (0, ''))

    def test_hook_disabled(self):
        r = self.hook(self.bad, env={'FNO_XPP_LINT': '0'})
        self.assertEqual((r.returncode, r.stdout), (0, ''))

    def test_hook_invalid_json(self):
        r = self.run_script('xpp-xml-lint.py', payload='{invalid')
        self.assertEqual((r.returncode, r.stdout), (0, ''))

    def test_cli_findings(self):
        r = self.run_script('xpp-xml-lint.py', [self.bad])
        self.assertEqual(r.returncode, 1)
        self.assertIn('XPP004 error:', r.stdout)

    def test_cli_clean(self):
        r = self.run_script('xpp-xml-lint.py', [self.clean])
        self.assertEqual((r.returncode, r.stdout), (0, ''))


def entity_xml(name='CTOWidgetEntity', public='Yes', entity='Widget', collection='Widgets', methods=''):
    return (f'<AxDataEntityView xmlns:i="http://www.w3.org/2001/XMLSchema-instance"><Name>{name}</Name>'
            f'<SourceCode><Declaration><![CDATA[public class {name} extends common {{}}]]></Declaration><Methods>{methods}</Methods></SourceCode>'
            f'<IsPublic>{public}</IsPublic><PublicCollectionName>{collection}</PublicCollectionName>'
            f'<PublicEntityName>{entity}</PublicEntityName></AxDataEntityView>')


def odata_action(public_name, method='doIt'):
    return (f'<Method><Name>{method}</Name><Source><![CDATA[[SysODataActionAttribute("{public_name}", true)]\n'
            f'public str {method}() {{ return ""; }}]]></Source></Method>')


class DenyListTests(TempTest):
    """XPP019: objects and references whose names start with a denied prefix, and model references to a
    denied module. Microsoft's maintenance objects are denied when the project turns the option on."""

    def setUp(self):
        super().setUp()
        self.fixture()
        write(self.root / '.fno-xpp.json', json.dumps({'denyMicrosoftMaintenance': True}))

    def descriptor(self, *modules, publisher='Contoso', package_name='Contoso'):
        refs = ''.join(f'<d2p1:string>{m}</d2p1:string>' for m in modules)
        return write(self.root / package_name / 'Descriptor' / f'{package_name}.xml', (
            '<AxModelInfo xmlns:i="http://www.w3.org/2001/XMLSchema-instance">\n'
            f'<ModelModule>{package_name}</ModelModule>\n'
            f'<ModuleReferences xmlns:d2p1="http://schemas.microsoft.com/2003/10/Serialization/Arrays">\n{refs}</ModuleReferences>\n'
            f'<Name>{package_name}</Name><Publisher>{publisher}</Publisher></AxModelInfo>'))

    def test_off_until_the_project_turns_it_on(self):
        for settings in (None, {}, {'denyMicrosoftMaintenance': False}):
            with self.subTest(settings=settings):
                (self.root / '.fno-xpp.json').unlink(missing_ok=True)
                if settings is not None:
                    write(self.root / '.fno-xpp.json', json.dumps(settings))
                self.assertEqual(self.lint('AxTableExtension', 'EntAssetObjectTable.ContosoAssets',
                                           object_xml('AxTableExtension', 'EntAssetObjectTable.ContosoAssets')), [])
                self.assertEqual(linter.lint(self.descriptor('EnterpriseAssetManagementAppSuite')), [])

    def test_message_names_the_option(self):
        found = self.lint('AxClass', 'CTOService', object_xml('AxClass', 'CTOService', source('EntAssetObjectTable o;')))
        self.assertIn('denyMicrosoftMaintenance', found[0])

    def test_model_reference_to_the_maintenance_package(self):
        found = linter.lint(self.descriptor('ApplicationPlatform', 'EnterpriseAssetManagementAppSuite'))
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP019 error:', found[0])
        self.assertIn('EnterpriseAssetManagementAppSuite', found[0])
        self.assertIn('.xml:4:', found[0], 'the finding points at the reference')
        self.assertEqual(linter.lint(self.descriptor('ApplicationPlatform', 'ApplicationSuite')), [])

    def test_microsoft_descriptor_not_flagged(self):
        p = self.descriptor('EnterpriseAssetManagementAppSuite', publisher='Microsoft Corporation', package_name='SomeMicrosoftSuite')
        self.assertEqual(linter.lint(p), [])

    def lint(self, kind, name, raw):
        return [f for f in linter.lint(write(self.folder / kind / (name + '.xml'), raw)) if 'XPP019' in f]

    def test_extension_of_denied_table(self):
        found = self.lint('AxTableExtension', 'EntAssetObjectTable.ContosoAssets', object_xml('AxTableExtension', 'EntAssetObjectTable.ContosoAssets'))
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP019 error:', found[0])
        self.assertIn('EntAssetObjectTable', found[0])

    def test_reference_in_relation_and_code(self):
        body = ('<Relations><AxTableRelation><RelatedTable>EntAssetObjectTable</RelatedTable></AxTableRelation></Relations>'
                + source('EntAssetWorkOrderTable wo = EntAssetWorkOrderTable::find(x);\nEntAssetObjectTable o;'))
        found = self.lint('AxTable', 'CTOWidget', object_xml('AxTable', 'CTOWidget', body))
        self.assertEqual(len(found), 1, found)
        self.assertIn('EntAssetObjectTable', found[0])
        self.assertIn('EntAssetWorkOrderTable', found[0])

    def test_comments_and_longer_names_ignored(self):
        body = source('// EntAssetObjectTable is not used\n/* EntAssetWorkOrderTable */ CTOEntAssetMap m;') + '<!-- EntAssetObjectTable -->'
        self.assertEqual(self.lint('AxClass', 'CTOService', object_xml('AxClass', 'CTOService', body)), [])

    def test_clean_object(self):
        self.assertEqual(self.lint('AxTable', 'CTOWidget', object_xml()), [])

    def test_config_extends_and_disables(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['Cust']}))
        found = self.lint('AxTable', 'CTOWidget', object_xml(body='<Relations><AxTableRelation><RelatedTable>CustTable</RelatedTable></AxTableRelation></Relations>'))
        self.assertTrue(found and 'CustTable' in found[0], found)
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': []}))
        self.assertEqual(self.lint('AxTableExtension', 'EntAssetObjectTable.ContosoAssets', object_xml('AxTableExtension', 'EntAssetObjectTable.ContosoAssets')), [])

    def test_identifiers_are_case_insensitive(self):
        # X++ identifiers ignore case, so a lower-case reference is the same object.
        found = self.lint('AxTable', 'CTOWidget', object_xml('AxTable', 'CTOWidget', source('entassetobjecttable o;')))
        self.assertEqual(len(found), 1, found)
        self.assertIn('entassetobjecttable', found[0])

    def test_plain_string_literals_ignored_label_ids_kept(self):
        body = source('info("EntAssetObjectTable is gone");\nstr s = \'EntAssetWorkOrderTable\';')
        self.assertEqual(self.lint('AxClass', 'CTOService', object_xml('AxClass', 'CTOService', body)), [])
        found = self.lint('AxClass', 'CTOService', object_xml('AxClass', 'CTOService', source('str s = "@EntAssetLabels:Foo";')))
        self.assertEqual(len(found), 1, found)

    def test_names_passed_to_lookup_functions_kept(self):
        # A string handed to tableName2Id, className2Id or new MenuFunction names an object.
        for code, name in (('TableId t = tableName2Id("EntAssetObjectTable");', 'EntAssetObjectTable'),
                           ("ClassId c = className2Id( 'EntAssetWorkOrderService' );", 'EntAssetWorkOrderService'),
                           ('MenuFunction m = new  MenuFunction("EntAssetWorkOrder", MenuItemType::Display);', 'EntAssetWorkOrder')):
            with self.subTest(code=code):
                found = self.lint('AxClass', 'CTOService', object_xml('AxClass', 'CTOService', source(code)))
                self.assertEqual(len(found), 1, found)
                self.assertIn(name, found[0])

    def test_verbatim_string_ends_at_its_quote(self):
        # In @"..." a backslash is plain text, so the reference after the path is code.
        found = self.lint('AxClass', 'CTOService', object_xml('AxClass', 'CTOService', source('str p = @"C:\\temp\\"; EntAssetObjectTable o;')))
        self.assertEqual(len(found), 1, found)
        self.assertIn('EntAssetObjectTable', found[0])
        # A verbatim string may span lines and hold a doubled quote; its text is still blanked.
        body = source('str q = @"first ""EntAssetObjectTable""\nEntAssetWorkOrderTable"; CTOWidget w;')
        self.assertEqual(self.lint('AxClass', 'CTOService', object_xml('AxClass', 'CTOService', body)), [])

    def test_unreadable_settings_get_their_own_code(self):
        # A file copied with // comments isn't JSON: report it as XPP000, not as a deny-list hit.
        write(self.root / '.fno-xpp.json', '{\n  "denyPrefixes": [],   // off\n  "contract": "c.json"\n}')
        findings = linter.lint(write(self.folder / 'AxTable' / 'CTOWidget.xml', object_xml()))
        self.assertTrue(any('XPP000 warning:' in f and '.fno-xpp.json' in f for f in findings), findings)
        self.assertFalse(any('XPP019' in f for f in findings), findings)

    def test_cli_relative_path_finds_repository_settings(self):
        (self.root / '.git').mkdir()
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': []}))
        p = write(self.folder / 'AxTableExtension' / 'EntAssetObjectTable.ContosoAssets.xml',
                  object_xml('AxTableExtension', 'EntAssetObjectTable.ContosoAssets'))
        sub = self.folder.parent
        r = subprocess.run([sys.executable, '-B', str(SCRIPTS / 'xpp-xml-lint.py'), str(p.relative_to(sub))],
                           text=True, capture_output=True, cwd=sub, env=self.env, timeout=20)
        self.assertNotIn('XPP019', r.stdout)

    def test_microsoft_package_not_flagged(self):
        pkg = self.root / 'AosService' / 'PackagesLocalDirectory' / 'EnterpriseAssetManagementAppSuite'
        folder = package(pkg, 'Enterprise Asset Management', 'Microsoft Corporation')
        p = write(folder / 'AxTable' / 'EntAssetObjectTable.xml', object_xml(name='EntAssetObjectTable'))
        findings = linter.lint(p)
        self.assertFalse(any('XPP019' in f for f in findings), findings)


class ContractLintTests(TempTest):
    """XPP020/XPP021: a public data entity's names and OData actions must exist in the configured contract."""

    def setUp(self):
        super().setUp()
        self.fixture()
        write(self.root / 'api' / 'contract.json', json.dumps({'entities': [
            {'entityName': 'widget', 'entitySetName': 'widgets', 'actions': ['release']}]}))
        write(self.root / '.fno-xpp.json', json.dumps({'contract': 'api/contract.json'}))

    def lint(self, raw, name='CTOWidgetEntity'):
        return [f for f in linter.lint(write(self.folder / 'AxDataEntityView' / (name + '.xml'), raw)) if 'XPP02' in f]

    def prefixed(self, **extra):
        write(self.root / '.fno-xpp.json', json.dumps({'contract': 'api/contract.json', 'contractPrefix': 'cto', **extra}))

    def test_prefixed_names_match(self):
        # Standard entities own some public names, so a project may publish the contract's names with a prefix.
        self.prefixed()
        self.assertEqual(self.lint(entity_xml(entity='ctoWidget', collection='ctoWidgets', methods=odata_action('release'))), [])

    def test_prefix_missing_or_misspelled(self):
        self.prefixed()
        found = self.lint(entity_xml(entity='widget', collection='ctowidgets'))
        self.assertEqual(len(found), 2, found)
        self.assertIn("the contract's 'widget' is published as 'ctoWidget'", found[0])
        self.assertIn("it differs only in case from 'ctoWidgets'", found[1])

    def test_platform_only_names_in_a_second_file(self):
        write(self.root / 'api' / 'fno-only.json', json.dumps({'actions': ['ctoWidgetPage']}))
        raw = entity_xml(entity='ctoWidget', collection='ctoWidgets', methods=odata_action('ctoWidgetPage'))
        self.prefixed()
        self.assertTrue(any('XPP021' in f for f in self.lint(raw)))
        self.prefixed(contract=['api/contract.json', 'api/fno-only.json'])
        self.assertEqual(self.lint(raw), [])

    def test_json_of_another_shape_warns_once(self):
        write(self.root / 'api' / 'contract.json', json.dumps({'entitySets': []}))
        found = self.lint(entity_xml(entity='widget', collection='widgets'))
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP020 warning:', found[0])

    def test_names_in_contract(self):
        self.assertEqual(self.lint(entity_xml(entity='widget', collection='widgets', methods=odata_action('release'))), [])

    def test_entity_and_collection_missing(self):
        found = self.lint(entity_xml(entity='Widget', collection='Gadgets'))
        self.assertEqual(len(found), 2, found)
        self.assertTrue(all('XPP020 error:' in f for f in found), found)
        self.assertTrue(any("differs only in case" in f and "'widget'" in f for f in found), found)

    def test_short_attribute_name(self):
        # X++ lets the Attribute suffix be dropped: [SysODataAction(...)] is the same attribute.
        method = ('<Method><Name>doIt</Name><Source><![CDATA[[SysODataAction("archive", true)]\n'
                  'public str doIt() { return ""; }]]></Source></Method>')
        found = self.lint(entity_xml(entity='widget', collection='widgets', methods=method))
        self.assertEqual(len(found), 1, found)
        self.assertIn("XPP021 warning: OData action 'archive'", found[0])

    def test_names_checked_per_entity(self):
        write(self.root / 'api' / 'contract.json', json.dumps({'entities': [
            {'entityName': 'widget', 'entitySetName': 'widgets'},
            {'entityName': 'part', 'entitySetName': 'parts', 'actions': ['archive']}], 'actions': ['ping']}))
        found = self.lint(entity_xml(entity='widget', collection='parts'))
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP020 error: PublicCollectionName', found[0])
        self.assertIn("'widgets'", found[0])
        found = self.lint(entity_xml(entity='widget', collection='widgets', methods=odata_action('archive')))
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP021 warning:', found[0])
        self.assertIn("'part'", found[0])
        self.assertEqual(self.lint(entity_xml(entity='widget', collection='widgets', methods=odata_action('ping'))), [])

    def test_edmx_names_checked_per_entity(self):
        (self.root / '.fno-xpp.json').unlink()
        edmx = write(self.root / 'metadata.xml', '<Edmx><DataServices><Schema Namespace="NAV">'
                     '<EntityType Name="widget"/><EntityType Name="part"/>'
                     '<Action Name="archive" IsBound="true"><Parameter Name="bindingParameter" Type="NAV.part"/></Action>'
                     '<EntityContainer><EntitySet Name="widgets" EntityType="NAV.widget"/><EntitySet Name="parts" EntityType="NAV.part"/>'
                     '</EntityContainer></Schema></DataServices></Edmx>')
        with patch.dict(os.environ, {'FNO_XPP_CONTRACT': str(edmx)}):
            self.assertEqual(len(self.lint(entity_xml(entity='widget', collection='parts'))), 1)
            self.assertEqual(len(self.lint(entity_xml(entity='widget', collection='widgets', methods=odata_action('archive')))), 1)
            self.assertEqual(self.lint(entity_xml(entity='part', collection='parts', methods=odata_action('archive'))), [])

    def test_action_missing_is_warning(self):
        found = self.lint(entity_xml(entity='widget', collection='widgets', methods=odata_action('archive')))
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP021 warning:', found[0])
        self.assertIn("'archive'", found[0])

    def test_private_entity_skipped(self):
        self.assertEqual(self.lint(entity_xml(public='No', entity='Other', collection='Others')), [])

    def test_no_contract_configured(self):
        (self.root / '.fno-xpp.json').unlink()
        self.assertEqual(self.lint(entity_xml(entity='Other', collection='Others')), [])

    def test_unreadable_contract_warns_once(self):
        write(self.root / '.fno-xpp.json', json.dumps({'contract': 'api/missing.json'}))
        found = self.lint(entity_xml())
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP020 warning:', found[0])
        self.assertIn('missing.json', found[0])

    def test_edmx_contract_via_env(self):
        (self.root / '.fno-xpp.json').unlink()
        edmx = write(self.root / 'metadata.xml', '<Edmx><DataServices><Schema><EntityType Name="widget"/>'
                     '<Action Name="release" IsBound="true"/><EntityContainer><EntitySet Name="widgets" EntityType="NAV.widget"/>'
                     '</EntityContainer></Schema></DataServices></Edmx>')
        with patch.dict(os.environ, {'FNO_XPP_CONTRACT': str(edmx)}):
            self.assertEqual(self.lint(entity_xml(entity='widget', collection='widgets', methods=odata_action('release'))), [])
            self.assertEqual(len(self.lint(entity_xml(entity='widget', collection='widgets', methods=odata_action('post')))), 1)
