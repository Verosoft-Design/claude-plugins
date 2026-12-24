"""XPP022 to XPP025: what F&O skips without a word, a lock read the cache answers, set-based tables."""
import json
import re
from pathlib import Path

from fixtures import TempTest, linter, object_xml, write
from test_lint import source


class Checks(TempTest):
    def setUp(self):
        super().setUp()
        self.fixture()

    def lint(self, code, kind, name, body, folder=None):
        path = write((folder or self.folder) / kind / f'{name}.xml', object_xml(kind, name, body))
        return [f for f in linter.lint(path) if f' {code} ' in f]


def data_source(*properties):
    return ('<DataSources>\n<AxFormDataSource xmlns="">\n<Name>CTOWidget</Name>\n<Table>CTOWidget</Table>\n<Fields />\n'
            '<ReferencedDataSources />\n' + '\n'.join(properties) + '\n</AxFormDataSource>\n</DataSources>')


class PropertyOrderTests(Checks):
    def test_a_property_that_comes_too_late(self):
        found = self.lint('XPP022', 'AxForm', 'CTOAssets', data_source('<Index>CodeIdx</Index>', '<AllowCreate>No</AllowCreate>'))
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP022 error: <AllowCreate> comes after <Index>', found[0])
        self.assertIn('.xml:8:', found[0], 'the finding points at the property that is skipped')

    def test_the_order_the_platform_writes(self):
        self.assertEqual(self.lint('XPP022', 'AxForm', 'CTOAssets', data_source('<AllowCreate>No</AllowCreate>', '<Index>CodeIdx</Index>')), [])

    def test_an_order_that_follows_from_two_others(self):
        # Name before Fields and Fields before Index: Index before Name is wrong too
        found = self.lint('XPP022', 'AxForm', 'CTOAssets', '<DataSources><AxFormDataSource xmlns=""><Index>CodeIdx</Index><Name>A</Name></AxFormDataSource></DataSources>')
        self.assertIn('<Name> comes after <Index>', found[0])

    def test_the_type_attribute_decides(self):
        late = ('<Fields><AxTableField xmlns="" i:type="AxTableFieldString"><Name>CTOCode</Name>'
                '<Label>Code</Label><AllowEdit>No</AllowEdit></AxTableField></Fields>')
        self.assertIn('AxTableFieldString', self.lint('XPP022', 'AxTable', 'CTOWidget', late)[0])

    def test_unknown_types_and_properties_are_left_alone(self):
        for body in ('<Things><CTOThing><B>1</B><A>1</A></CTOThing></Things>',
                     data_source('<Index>CodeIdx</Index>', '<NotAProperty>1</NotAProperty>')):
            self.assertEqual(self.lint('XPP022', 'AxForm', 'CTOAssets', body), [])

    def test_xml_inside_the_source_is_not_metadata(self):
        code = 'str s = "<AxTableIndex><AllowDuplicates>No</AllowDuplicates><Name>x</Name></AxTableIndex>";'
        self.assertEqual(self.lint('XPP022', 'AxClass', 'CTOService', source(code)), [])


def form_code(inside_field):
    return ('<SourceCode><Methods xmlns="" /><DataSources xmlns=""><DataSource><Name>CTOWidget</Name><Methods />'
            f'<Fields>{inside_field}</Fields></DataSource></DataSources><DataControls xmlns="" /><Members xmlns="" /></SourceCode>')


class FormMethodPlaceTests(Checks):
    METHOD = '<Methods>\n<Method><Name>modified</Name><Source><![CDATA[public void modified() { super(); }]]></Source></Method></Methods>'

    def test_method_in_an_element_the_platform_does_not_read(self):
        found = self.lint('XPP023', 'AxForm', 'CTOAssets', form_code(f'<DataField><Name>Code</Name>{self.METHOD}</DataField>'))
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP023 error: method modified', found[0])
        self.assertIn('DataSources/DataSource/Fields/DataField', found[0])

    def test_methods_in_their_places(self):
        self.assertEqual(self.lint('XPP023', 'AxForm', 'CTOAssets', form_code(f'<Field><DataField>Code</DataField>{self.METHOD}</Field>')), [])
        control = f'<SourceCode><DataControls xmlns=""><Control><Name>Ok</Name><Type>Button</Type>{self.METHOD}</Control></DataControls></SourceCode>'
        self.assertEqual(self.lint('XPP023', 'AxForm', 'CTOAssets', control), [])

    def test_only_forms(self):
        self.assertEqual(self.lint('XPP023', 'AxClass', 'CTOService', source('public void run() {}')), [])


class LockReadTests(Checks):
    def setUp(self):
        super().setUp()
        self.table('CTOWidget', 'NotInTTS')

    def table(self, name, cache, folder=None):
        write((folder or self.folder) / 'AxTable' / f'{name}.xml', object_xml('AxTable', name, f'<CacheLookup>{cache}</CacheLookup>' if cache else ''))

    def locks(self, body, declaration='public class CTOService {}'):
        return self.lint('XPP024', 'AxClass', 'CTOService', source(body, declaration))

    def test_lock_read_of_a_cached_table(self):
        found = self.locks('void run(RefRecId _id)\n{\nCTOWidget w;\nselect firstonly pessimisticLock w where w.RecId == _id;\n}')
        self.assertEqual(len(found), 1, found)
        self.assertIn('XPP024 warning', found[0])
        self.assertIn('CacheLookup NotInTTS', found[0])
        self.assertIn('w.disableCache(true)', found[0])

    def test_cache_disabled_before_the_select(self):
        self.assertEqual(self.locks('void run() { CTOWidget w; w.disableCache(true); select pessimisticLock w where w.RecId == 1; }'), [])

    def test_last_setting_counts(self):
        self.assertTrue(self.locks('void run() { CTOWidget w; w.disableCache(true); w.disableCache(false); select pessimisticLock w; }'))
        self.assertTrue(self.locks('void run() { CTOWidget w; select pessimisticLock w; w.disableCache(true); }'))

    def test_an_assignment_replaces_the_buffer(self):
        found = self.locks('void run() { CTOWidget w; w.disableCache(true); w = CTOWidget::find(1); select pessimisticLock w; }')
        self.assertIn('assigned', found[0])
        self.assertEqual(self.locks('void run() { CTOWidget w; w = CTOWidget::find(1); w.disableCache(true); w.Qty = 1; if (w == null) {} select pessimisticLock w; }'), [])

    def test_table_without_a_cache(self):
        self.table('CTOPlain', '')
        self.table('CTONone', 'None')
        self.assertEqual(self.locks('void run() { CTOPlain p; CTONone n; select pessimisticLock p; select pessimisticLock n; }'), [])

    def test_only_the_locked_buffer_of_a_join(self):
        self.table('CTOPlain', '')
        self.assertEqual(self.locks('void run() { CTOPlain p; CTOWidget w; select pessimisticLock p join w where w.RecId == p.Widget; }'), [])
        self.assertTrue(self.locks('void run() { CTOPlain p; CTOWidget w; select p join pessimisticLock w where w.RecId == p.Widget; }'))

    def test_field_list_expression_and_while_select(self):
        for select in ('select firstonly pessimisticLock Qty, RecId from w where w.RecId == 1;',
                       'RefRecId r = (select firstonly pessimisticLock w).RecId;',
                       'while select pessimisticLock w order by RecId { }',
                       'select pessimisticLock crosscompany w index hint CodeIdx where w.RecId == 1;'):
            with self.subTest(select=select):
                found = self.locks('void run() { CTOWidget w; ' + select + ' }')
                self.assertEqual(len(found), 1, found)
                self.assertIn('w.disableCache(true)', found[0])

    def test_parameter_and_class_member(self):
        self.assertTrue(self.locks('void run(CTOWidget _w) { select pessimisticLock _w; }'))
        self.assertTrue(self.locks('void run() { select pessimisticLock w; }', 'public class CTOService { CTOWidget w; }'))

    def test_comments_strings_and_other_selects(self):
        self.assertEqual(self.locks('void run() { CTOWidget w; // select pessimisticLock w;\n str s = "select pessimisticLock w;"; select forupdate w; }'), [])

    def test_table_of_another_package_beside_this_one(self):
        other = self.root / 'ApplicationSuite' / 'Foundation'
        self.table('CustThing', 'Found', other)
        self.assertIn('CacheLookup Found', self.locks('void run() { CustThing t; select pessimisticLock t; }')[0])

    def test_table_that_is_not_on_disk_says_so(self):
        found = self.locks('void run() { SomeStandardTable t; select pessimisticLock t; }')
        self.assertIn("SomeStandardTable isn't on this disk", found[0])

    def test_a_table_method(self):
        body = source('static void take() { CTOWidget w; select pessimisticLock w; }', 'public class CTOWidget extends common {}') + '<CacheLookup>Found</CacheLookup>'
        self.assertTrue(self.lint('XPP024', 'AxTable', 'CTOWidget', body))


class SetBasedTableTests(Checks):
    HANDLER = '[DataEventHandler(tableStr({0}), DataEventType::{1})]\npublic static void on(Common _s, DataEventArgs _e) {{ }}'

    def handler(self, table='CTOWidget', event='Inserted', settings=('CTOWidget',)):
        (self.root / '.fno-xpp.json').unlink(missing_ok=True)
        if settings is not None:
            write(self.root / '.fno-xpp.json', json.dumps({'setBasedTables': list(settings)}))
        return self.lint('XPP025', 'AxClass', 'CTOService', source(self.HANDLER.format(table, event)))

    def test_off_until_the_project_lists_tables(self):
        self.assertEqual(self.handler(settings=None), [])
        self.assertEqual(self.handler(settings=()), [])

    def test_handler_on_a_listed_table(self):
        for event in ('Inserted', 'Updated'):
            found = self.handler(event=event)
            self.assertIn('XPP025 warning', found[0])
            self.assertIn('update_recordset', found[0])
            self.assertIn('setBasedTables', found[0])
        self.assertTrue(self.handler(table='ctowidget'), 'X++ names ignore case')

    def test_other_tables_and_events(self):
        self.assertEqual(self.handler(table='CTOOther'), [])
        for event in ('ValidatedWrite', 'InitializedRecord', 'Deleted'):
            self.assertEqual(self.handler(event=event), [], event)

    def test_attribute_suffix_and_comment(self):
        self.handler()
        body = self.HANDLER.format('CTOWidget', 'Updated')
        self.assertTrue(self.lint('XPP025', 'AxClass', 'CTOService', source(body.replace('DataEventHandler', 'DataEventHandlerAttribute'))))
        self.assertEqual(self.lint('XPP025', 'AxClass', 'CTOService', source('// ' + body)), [])

    def test_wrong_value_is_reported(self):
        write(self.root / '.fno-xpp.json', json.dumps({'setBasedTables': {'CTOWidget': True}}))
        found = self.lint('XPP000', 'AxClass', 'CTOService', source('public void run() {}'))
        self.assertIn('setBasedTables must be a list of table names', found[0])


class SqlTextTests(Checks):
    """SQL in a string literal is text: a computed column's code is full of it."""

    def test_keywords_and_order_in_a_string(self):
        body = ("return strFmt('CAST(%1 AS INT) = 1', x) + 'SELECT 1 FROM T WHERE A = 1 ORDER BY B; ';")
        for code in ('XPP017', 'XPP018'):
            self.assertEqual(self.lint(code, 'AxClass', 'CTOService', source(body)), [], code)
        self.assertTrue(self.lint('XPP017', 'AxClass', 'CTOService', source("str s = 'x'; int count;")))


class OwnSamplesTests(TempTest):
    """The plugin's own XML samples keep the order the lint asks for: agents copy them."""

    def test_every_xml_block_in_the_docs(self):
        root = Path(__file__).resolve().parent.parent
        found, blocks = [], 0
        for doc in sorted([*root.glob('skills/**/*.md'), *root.glob('reference/*.md')]):
            text = doc.read_text(encoding='utf-8')
            for match in re.finditer(r'^[ \t]*```xml\n(.*?)^[ \t]*```', text, re.S | re.M):
                blocks += 1
                xml = re.sub(r'<\?xml.*?\?>', '', match.group(1))
                lint = linter.Linter(root / 'AxForm' / 'Sample.xml', None)
                lint.check_elements('<Root xmlns:i="i">' + xml + '</Root>', 'AxForm')
                found += [f'{doc.name}, block at line {text[:match.start()].count(chr(10)) + 1}: {f}' for f in lint.findings]
        self.assertGreater(blocks, 50)
        self.assertFalse(found, '\n'.join(found))
