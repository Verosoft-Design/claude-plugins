"""XPP022 to XPP025: what F&O skips without a word, a lock read the cache answers, set-based tables."""
import json
import re
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree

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

    def test_an_empty_late_element_loses_nothing(self):
        for empty in ('<Fields />', '<Fields></Fields>', '<Fields>\n</Fields>'):
            body = f'<DataSources><AxFormDataSource xmlns=""><Name>A</Name><Index>CodeIdx</Index>{empty}</AxFormDataSource></DataSources>'
            self.assertEqual(self.lint('XPP022', 'AxForm', 'CTOAssets', body), [], empty)
        self.assertEqual(len(self.lint('XPP022', 'AxForm', 'CTOAssets', body.replace('</Fields>', '<AxFormDataSourceField><DataField>B</DataField></AxFormDataSourceField></Fields>'))), 1)

    def test_a_repeated_tag_is_a_list(self):
        # as in a list of names: the second one isn't a property that comes too late
        order = {'CTOThing': {('A', 'B')}}
        with patch.object(linter, 'PROPERTY_ORDER', order):
            self.assertEqual(self.lint('XPP022', 'AxForm', 'CTOAssets', '<CTOThing><A>1</A><B>1</B><A>2</A></CTOThing>'), [])
            self.assertEqual(len(self.lint('XPP022', 'AxForm', 'CTOAssets', '<CTOThing><B>1</B><A>2</A></CTOThing>')), 1)

    def test_where_a_control_sits(self):
        control = '<Design><Controls xmlns=""><AxFormControl xmlns="" i:type="AxFormGroupControl"><Name>G</Name>{0}</AxFormControl></Controls></Design>'
        place, kind, space = '<ElementPosition>9</ElementPosition>', '<Type>Group</Type>', '<VerticalSpacing>0</VerticalSpacing>'
        self.assertEqual(self.lint('XPP022', 'AxForm', 'CTOAssets', control.format(place + kind + space)), [])
        self.assertIn('<ElementPosition> comes after <Type>', self.lint('XPP022', 'AxForm', 'CTOAssets', control.format(kind + place))[0])
        self.assertIn('<Type> comes after <VerticalSpacing>', self.lint('XPP022', 'AxForm', 'CTOAssets', control.format(space + kind))[0])

    def test_every_control_has_its_position_before_its_type(self):
        placed = [kind for kind, pairs in linter.PROPERTY_ORDER.items() if any('ElementPosition' in pair for pair in pairs) and kind.startswith('AxForm')]
        self.assertEqual(len(placed), 19, placed)
        for kind in placed:
            for first, second in (('Name', 'ElementPosition'), ('ElementPosition', 'Type'), ('FilterExpression', 'Type'), ('Type', 'VerticalSpacing')):
                self.assertTrue(linter.comes_before(kind, first, second), f'{kind}: {first} before {second}')
                self.assertFalse(linter.comes_before(kind, second, first), f'{kind}: {second} before {first}')

    def test_the_order_of_a_table(self):
        """Written out here, so that a swapped pair in the facts shows."""
        order = ('Name SourceCode DeveloperDocumentation FormRef Label SingularLabel TableGroup TitleField1 TitleField2 '
                 'AllowRowVersionChangeTracking CacheLookup ClusteredIndex CreatedBy CreatedDateTime ModifiedBy ModifiedDateTime '
                 'PrimaryIndex ReplacementKey SaveDataPerCompany DeleteActions FieldGroups Fields FullTextIndexes Indexes Mappings '
                 'Relations StateMachines').split()
        for i, first in enumerate(order):
            for second in order[i + 1:]:
                self.assertTrue(linter.comes_before('AxTable', first, second), f'{first} before {second}')
                self.assertFalse(linter.comes_before('AxTable', second, first), f'{second} before {first}')

    def test_no_type_has_two_orders(self):
        for kind, pairs in linter.PROPERTY_ORDER.items():
            for name in {n for pair in pairs for n in pair}:
                self.assertFalse(linter.comes_before(kind, name, name), f'{kind}: {name} comes before itself')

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

    def test_methods_beside_the_metadata(self):
        """Where the properties of a data source, a field and a control are: F&O reads no methods there."""
        source = '<DataSources><AxFormDataSource xmlns=""><Name>W</Name><Table>CTOWidget</Table>{0}</AxFormDataSource></DataSources>'
        field = '<Fields><AxFormDataSourceField><DataField>Code</DataField>{0}</AxFormDataSourceField></Fields>'
        control = '<Design><Controls xmlns=""><AxFormControl xmlns="" i:type="AxFormButtonControl"><Name>Ok</Name>{0}</AxFormControl></Controls></Design>'
        for body, place in ((source, 'DataSources/AxFormDataSource/Methods'), (source.format(field), 'AxFormDataSource/Fields/AxFormDataSourceField/Methods'),
                            (control, 'Design/Controls/AxFormControl/Methods')):
            with self.subTest(place=place):
                found = self.lint('XPP023', 'AxForm', 'CTOAssets', body.format(self.METHOD))
                self.assertEqual(len(found), 1, found)
                self.assertIn(place, found[0])
                self.assertEqual(self.lint('XPP023', 'AxForm', 'CTOAssets', body.format('<Methods />')), [])

    def test_what_the_compiler_writes_is_not_a_form(self):
        path = write(self.folder / 'AxForm' / 'CTOAssets.xml', f'<anyType xmlns:i="http://www.w3.org/2001/XMLSchema-instance"><Name>CTOAssets</Name>{self.METHOD}</anyType>')
        self.assertFalse([f for f in linter.lint(path) if 'XPP023' in f])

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
        self.assertIn('CTOWidget has CacheLookup', self.locks('void run(int _i, CTOWidget _w = null) { select pessimisticLock _w; }')[0])
        for member in ('CTOWidget w;', 'int a; private CTOWidget v, w;', 'protected static CTOWidget w;'):
            found = self.locks('void run() { select pessimisticLock w; }', 'public class CTOService { ' + member + ' }')
            self.assertIn('CTOWidget has CacheLookup NotInTTS', found[0], member)

    def test_a_member_that_another_method_sets(self):
        declaration = 'public class CTOService { CTOWidget w; }'
        body = source('void run() { select pessimisticLock w; }', declaration)
        init = '<Method><Name>init</Name><Source><![CDATA[void init() { w.disableCache(true); }]]></Source></Method></Methods>'
        self.assertTrue(self.lint('XPP024', 'AxClass', 'CTOService', body))
        self.assertEqual(self.lint('XPP024', 'AxClass', 'CTOService', body.replace('</Methods>', init)), [])

        # another method's own local of that name, or a cache that is switched on, says nothing about the member
        for other in ('CTOWidget w; w.disableCache(true);', 'w.disableCache(false);'):
            self.assertTrue(self.lint('XPP024', 'AxClass', 'CTOService', body.replace('</Methods>', init.replace('w.disableCache(true);', other))), other)

    def test_declarations_after_a_macro_or_a_value(self):
        for declaration in ('#OCCRetryCount\nCTOWidget w;', '#define.Max(5)\n  CTOWidget w;', '#OCCRetryCount;\nCTOWidget w;',
                            'CTOWidget v = CTOWidget::find(1, 2), w;', 'CTOWidget v = a, u, w = CTOWidget::find([1, 2]);'):
            found = self.locks('void run()\n{\n' + declaration + '\nselect pessimisticLock w;\n}')
            self.assertEqual(len(found), 1, declaration)
        self.table('CTOPlain', '')
        self.assertEqual(self.locks('void run(CTOWidget _v = null, CTOPlain _w = null) { select pessimisticLock _w; }'), [])

    def test_a_table_cached_whole(self):
        self.table('CTOWidget', 'EntireTable')
        found = self.locks('void run() { CTOWidget w; select pessimisticLock w where w.Colour == 1; }')
        self.assertIn('the whole table is cached', found[0])
        self.assertNotIn('answer only a select on a unique key', found[0])

    def test_the_closest_declaration_counts(self):
        self.table('CTOPlain', '')
        self.assertEqual(self.locks('void run() { CTOPlain w; select pessimisticLock w; }', 'public class CTOService { CTOWidget w; }'), [])

    def test_no_keyword_is_a_table(self):
        self.assertEqual(self.locks('void run() { if (true) { return w; } throw w; delete w; next w; select pessimisticLock w; }'), [])
        found = self.locks('CTOWidget run() { CTOWidget w; if (x) { return w; } else return w; select pessimisticLock w; }')
        self.assertIn('CTOWidget has CacheLookup', found[0])

    def test_a_buffer_nobody_declares_here_is_left_alone(self):
        self.assertEqual(self.locks('void run() { select pessimisticLock w; }', 'public class CTOService extends CTOBase { }'), [])
        self.assertEqual(self.locks('void run() { select pessimisticLock CTOWidget; }'), [])

    def test_the_buffers_of_a_form(self):
        def form(name, declaration=''):
            return ('<SourceCode><Methods xmlns=""><Method><Name>classDeclaration</Name><Source><![CDATA[public class CTOAssets extends FormRun { '
                    + declaration + ' }]]></Source></Method><Method><Name>lock</Name><Source><![CDATA[void lock() { select pessimisticLock '
                    + name + '; }]]></Source></Method></Methods></SourceCode><DataSources><AxFormDataSource xmlns=""><Name>Widgets</Name>'
                    '<Table>CTOWidget</Table></AxFormDataSource></DataSources>')
        self.assertIn('CTOWidget has', self.lint('XPP024', 'AxForm', 'CTOAssets', form('widgets'))[0])
        self.assertIn('CTOWidget has', self.lint('XPP024', 'AxForm', 'CTOAssets', form('w', 'CTOWidget w;'))[0])

    def test_other_cache_settings_were_not_tried(self):
        code = 'void run() { CTOWidget w; select pessimisticLock w where w.RecId == 1; }'
        self.assertNotIn("wasn't tried", self.locks(code)[0])
        self.table('CTOWidget', 'Found')
        self.assertIn("Found wasn't tried", self.locks(code)[0])

    def test_table_names_ignore_case(self):
        for table in ('ctowidget', 'CtoWIDGET'):
            self.assertIn('CacheLookup NotInTTS', self.locks(f'void run() {{ {table} w; select pessimisticLock w; }}')[0])
        self.table('CTONone', 'None')
        self.assertEqual(self.locks('void run() { ctonone n; select pessimisticLock n; }'), [])

    def test_only_a_select_on_a_unique_key_is_certain(self):
        def index(name, fields, more=''):
            return (f'<AxTableIndex><Name>{name}</Name>{more}<Fields>' + ''.join(f'<AxTableIndexField><DataField>{f}</DataField></AxTableIndexField>' for f in fields)
                    + '</Fields></AxTableIndex>')
        write(self.folder / 'AxTable' / 'CTOWidget.xml', object_xml('AxTable', 'CTOWidget', '<CacheLookup>NotInTTS</CacheLookup><Indexes>'
              + index('CodeSiteIdx', ('Code', 'Site')) + index('ColourIdx', ('Colour',), '<AllowDuplicates>Yes</AllowDuplicates>') + '</Indexes>'))
        self.table('CTOShared', 'NotInTTS')
        write(self.folder / 'AxTable' / 'CTOShared.xml', object_xml('AxTable', 'CTOShared', '<CacheLookup>NotInTTS</CacheLookup><Indexes>'
              + index('CodeIdx', ('dataAreaId', 'Code')) + '</Indexes>'))
        self.assertIn('is on a unique key: when', self.locks('void run() { CTOShared w; select pessimisticLock w where w.Code == c; }')[0],
                      'the company is always in the where clause')
        for where, unique in (('w.RecId == 1', True), ('w.Code == c && w.Site == s', True), ('s == w.site && w.Code == c && w.Qty > 0', True),
                              ('w.Code == c', False), ('w.Colour == c', False), ('w.RecId > 1', False), ('w.RecId == 1 || w.RecId == 2', False),
                              ('!(w.RecId == 1)', False)):
            with self.subTest(where=where):
                found = self.locks(f'void run() {{ CTOWidget w; select pessimisticLock w where {where}; }}')
                self.assertEqual(len(found), 1, found)
                self.assertEqual('on a unique key: when the transaction' in found[0], unique, found[0])
                self.assertEqual('precaution' in found[0], not unique, found[0])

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
        found, blocks, unreadable = [], 0, []
        for doc in sorted([*root.glob('skills/**/*.md'), *root.glob('reference/*.md')]):
            text = doc.read_text(encoding='utf-8')
            for match in re.finditer(r'^[ \t]*```xml\n(.*?)^[ \t]*```', text, re.S | re.M):
                blocks += 1
                xml = re.sub(r'<\?xml.*?\?>', '', match.group(1))
                lint = linter.Linter(root / 'AxForm' / 'Sample.xml', None)
                kind = (re.match(r'\s*<(AxForm|AxClass|AxTable|AxQuery|AxService|AxDataEntityView)\s', xml) or ['', 'part'])[1]
                if re.match(r'\s*<DataControls', xml):
                    xml = '<SourceCode>' + xml + '</SourceCode>'
                if kind != 'AxForm':    # a part of a form, or one or more other objects
                    xml = '<AxForm xmlns:i="i">' + xml + '</AxForm>'
                try:
                    ElementTree.fromstring(xml)
                except ElementTree.ParseError:
                    unreadable.append(doc.name)
                lint.check_elements(xml, 'AxForm' if kind == 'part' else kind)
                found += [f'{doc.name}, block at line {text[:match.start()].count(chr(10)) + 1}: {f}' for f in lint.findings]
        self.assertGreater(blocks, 50)
        # an opening tag on its own, and the samples that show XML F&O can't read: nothing checks these
        self.assertEqual(sorted(unreadable), ['xpp-errors.md', 'xpp-forms.md', 'xpp-forms.md', 'xpp-templates.md', 'xpp-templates.md'])
        self.assertFalse(found, '\n'.join(found))
