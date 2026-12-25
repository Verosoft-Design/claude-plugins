import json
import os
from pathlib import Path
from unittest.mock import patch

from fixtures import TempTest, load, write

config = load('fno_config', 'fno_config.py')

EDMX = '''<?xml version="1.0" encoding="utf-8"?>
<edmx:Edmx Version="4.0" xmlns:edmx="http://docs.oasis-open.org/odata/ns/edmx">
  <edmx:DataServices>
    <Schema Namespace="Microsoft.NAV" xmlns="http://docs.oasis-open.org/odata/ns/edm">
      <EntityType Name="widget"><Key><PropertyRef Name="id"/></Key><Property Name="id" Type="Edm.Guid"/></EntityType>
      <Action Name="release" IsBound="true"><Parameter Name="bindingParameter" Type="Microsoft.NAV.widget"/></Action>
      <EntityContainer Name="NAV"><EntitySet Name="widgets" EntityType="Microsoft.NAV.widget"/></EntityContainer>
    </Schema>
  </edmx:DataServices>
</edmx:Edmx>'''


class ConfigTests(TempTest):
    def test_nothing_denied_by_default(self):
        # Microsoft's maintenance objects are a project's own decision: off until it turns the option on.
        cfg = config.load(self.root / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertEqual((cfg.deny_prefixes, cfg.deny_modules), ([], []))
        self.assertEqual((cfg.contract_paths, cfg.contract_prefix), ([], ''))

    def test_option_denies_microsoft_maintenance(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyMicrosoftMaintenance': True}))
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset'])
        self.assertEqual(cfg.deny_modules, ['EnterpriseAssetManagementAppSuite'])
        self.assertIn('denyMicrosoftMaintenance', cfg.deny_origin)
        self.assertEqual(cfg.errors, [])

    def test_option_adds_to_deny_prefixes(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyMicrosoftMaintenance': True, 'denyPrefixes': ['Foo', 'entasset']}))
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual(cfg.deny_prefixes, ['Foo', 'entasset'], 'a prefix the project already lists is not doubled')
        self.assertIn('denyPrefixes', cfg.deny_origin)
        self.assertIn('denyMicrosoftMaintenance', cfg.deny_origin)
        write(self.root / '.fno-xpp.json', json.dumps({'denyMicrosoftMaintenance': False, 'denyPrefixes': ['Foo']}))
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual((cfg.deny_prefixes, cfg.deny_modules), (['Foo'], []))

    def test_set_based_tables(self):
        self.assertEqual(config.load(self.root / 'a' / 'b.xml').set_based_tables, [])
        write(self.root / '.fno-xpp.json', json.dumps({'setBasedTables': ['CTOWidgetLedger', ' CTOLog ', '']}))
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual((cfg.set_based_tables, cfg.errors), (['CTOWidgetLedger', 'CTOLog'], []))
        for value in ('CTOLog', True, [1], None):
            with self.subTest(value=value):
                write(self.root / '.fno-xpp.json', json.dumps({'setBasedTables': value}))
                cfg = config.load(self.root / 'a' / 'b.xml')
                self.assertTrue(any('setBasedTables must be a list of table names' in e for e in cfg.errors), cfg.errors)

    def test_option_must_be_a_boolean(self):
        for value in ('yes', 1, None, []):
            with self.subTest(value=value):
                write(self.root / '.fno-xpp.json', json.dumps({'denyMicrosoftMaintenance': value}))
                cfg = config.load(self.root / 'a' / 'b.xml')
                self.assertTrue(any('denyMicrosoftMaintenance must be true or false' in e for e in cfg.errors), cfg.errors)
                self.assertEqual(cfg.deny_prefixes, [])

    def test_option_from_the_environment_wins(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyMicrosoftMaintenance': True}))
        with patch.dict(os.environ, {'FNO_XPP_DENY_MICROSOFT_MAINTENANCE': '0'}):
            self.assertEqual(config.load(self.root / 'a' / 'b.xml').deny_prefixes, [])
        write(self.root / '.fno-xpp.json', json.dumps({}))
        with patch.dict(os.environ, {'FNO_XPP_DENY_MICROSOFT_MAINTENANCE': '1'}):
            cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset'])
        self.assertIn('FNO_XPP_DENY_MICROSOFT_MAINTENANCE', cfg.deny_origin)
        with patch.dict(os.environ, {'FNO_XPP_DENY_MICROSOFT_MAINTENANCE': 'maybe'}):
            cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertTrue(any('FNO_XPP_DENY_MICROSOFT_MAINTENANCE' in e for e in cfg.errors), cfg.errors)

    def test_contract_prefix_and_several_files(self):
        write(self.root / '.fno-xpp.json', json.dumps({'contract': ['api/contract.json', 'api/fno-only.json'], 'contractPrefix': 'cto'}))
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual(cfg.contract_paths, [self.root / 'api' / 'contract.json', self.root / 'api' / 'fno-only.json'])
        self.assertEqual(cfg.contract_prefix, 'cto')
        for bad in ({'contract': ['a.json', 3]}, {'contract': 7}, {'contractPrefix': 'my-'}, {'contractPrefix': 3}):
            with self.subTest(bad=bad):
                write(self.root / '.fno-xpp.json', json.dumps(bad))
                self.assertTrue(config.load(self.root / 'a' / 'b.xml').errors)

    def test_unknown_setting_is_reported_with_the_one_meant(self):
        # A misspelled setting must not read as "off": the ban is off by default, so nothing else would say so.
        for key in ('denyMicrosoftMaintainance', 'denymicrosoftmaintenance'):
            with self.subTest(key=key):
                write(self.root / '.fno-xpp.json', json.dumps({key: True}))
                cfg = config.load(self.root / 'a' / 'b.xml')
                self.assertEqual(len(cfg.errors), 1, cfg.errors)
                self.assertIn(f"unknown setting '{key}'", cfg.errors[0])
                self.assertIn('did you mean denyMicrosoftMaintenance', cfg.errors[0])
                self.assertEqual(cfg.deny_prefixes, [])
        write(self.root / '.fno-xpp.json', json.dumps({'colour': 'red'}))
        error = config.load(self.root / 'a' / 'b.xml').errors[0]
        self.assertNotIn('did you mean', error)
        self.assertIn('contractPrefix', error, 'names the settings that exist')

    def test_a_key_that_starts_with_dollar_or_underscore_is_a_note(self):
        # JSON has no comments, so people write "$schema" and "_comment".
        write(self.root / '.fno-xpp.json', json.dumps({'$schema': 'x.json', '_comment': 'why', 'denyPrefixes': ['Foo']}))
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual((cfg.errors, cfg.deny_prefixes), ([], ['Foo']))

    def test_a_null_contract_is_reported(self):
        write(self.root / '.fno-xpp.json', json.dumps({'contract': None}))
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertTrue(any('contract must be a path or a list of paths' in e for e in cfg.errors), cfg.errors)
        self.assertEqual((cfg.contract_paths, cfg.contract_decided), ([], False))

    def test_contract_prefix_without_a_contract_is_reported(self):
        write(self.root / '.fno-xpp.json', json.dumps({'contractPrefix': 'cto'}))
        self.assertTrue(any('contractPrefix does nothing without contract' in e for e in config.load(self.root / 'a' / 'b.xml').errors))
        with patch.dict(os.environ, {'FNO_XPP_CONTRACT': 'api/contract.json'}):
            self.assertEqual(config.load(self.root / 'a' / 'b.xml').errors, [], 'the contract may come from the environment')

    def test_says_whether_each_optional_check_was_decided(self):
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual((cfg.maintenance_decided, cfg.contract_decided), (False, False))
        write(self.root / '.fno-xpp.json', json.dumps({'denyMicrosoftMaintenance': False, 'contract': []}))
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual((cfg.maintenance_decided, cfg.contract_decided), (True, True))
        self.assertEqual((cfg.deny_prefixes, cfg.contract_paths, cfg.errors), ([], [], []))
        write(self.root / '.fno-xpp.json', json.dumps({'denyMicrosoftMaintenance': 'yes'}))
        self.assertFalse(config.load(self.root / 'a' / 'b.xml').maintenance_decided, 'a wrong value decides nothing')

    def test_config_file_found_upwards(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['EntAsset', 'Foo'], 'contract': 'api/contract.json'}))
        cfg = config.load(self.root / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset', 'Foo'])
        self.assertEqual(cfg.contract_paths, [self.root / 'api' / 'contract.json'])
        self.assertEqual(cfg.source, self.root / '.fno-xpp.json')

    def test_nearest_config_wins_and_stops_at_git_root(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['Outer']}))
        (self.root / 'repo' / '.git').mkdir(parents=True)
        cfg = config.load(self.root / 'repo' / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertEqual(cfg.deny_prefixes, [], 'a config above the repository root must not apply')
        write(self.root / 'repo' / 'Pkg' / '.fno-xpp.json', json.dumps({'denyPrefixes': ['Inner']}))
        cfg = config.load(self.root / 'repo' / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertEqual(cfg.deny_prefixes, ['Inner'])

    def test_stops_at_worktree_root_where_git_is_a_file(self):
        # In a git worktree or submodule, .git is a file pointing at the real git folder.
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['Outer']}))
        write(self.root / 'wt' / '.git', 'gitdir: /elsewhere/.git/worktrees/wt\n')
        cfg = config.load(self.root / 'wt' / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertIsNone(cfg.source)
        self.assertEqual(cfg.deny_prefixes, [], 'a config above a worktree root must not apply')

    def test_relative_path_searches_from_its_real_folder(self):
        (self.root / 'repo' / '.git').mkdir(parents=True)
        write(self.root / 'repo' / '.fno-xpp.json', json.dumps({'denyPrefixes': ['Foo']}))
        (self.root / 'repo' / 'Metadata').mkdir()
        old = os.getcwd()
        os.chdir(self.root / 'repo' / 'Metadata')
        try:
            cfg = config.load(Path('Pkg') / 'Model' / 'AxTable' / 'X.xml')
        finally:
            os.chdir(old)
        self.assertEqual(cfg.source, (self.root / 'repo' / '.fno-xpp.json').resolve())
        self.assertEqual(cfg.deny_prefixes, ['Foo'])

    def test_docstring_example_is_valid_json(self):
        # The example in fno_config's docstring is what people copy: it must parse as plain JSON.
        doc = config.__doc__
        start = doc.index('{', doc.index('.fno-xpp.json'))
        end = doc.index('}', start) + 1
        data = json.loads(doc[start:end])
        self.assertEqual(sorted(data), ['contract', 'contractPrefix', 'denyMicrosoftMaintenance', 'denyPrefixes', 'setBasedTables'])

    def test_empty_list_disables(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': []}))
        self.assertEqual(config.load(self.root / 'a' / 'b.xml').deny_prefixes, [])

    def test_utf8_bom_config(self):
        (self.root / '.fno-xpp.json').write_bytes(b'\xef\xbb\xbf' + json.dumps({'denyPrefixes': ['Bom']}).encode())
        self.assertEqual(config.load(self.root / 'a' / 'b.xml').deny_prefixes, ['Bom'])

    def test_invalid_config_reports_error_and_keeps_defaults(self):
        write(self.root / '.fno-xpp.json', '{not json')
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual(cfg.deny_prefixes, [])
        self.assertTrue(cfg.errors)

    def test_env_overrides(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['FromFile'], 'contract': 'x.json'}))
        with patch.dict(os.environ, {'FNO_XPP_DENY_PREFIXES': 'EntAsset, Bar ,', 'FNO_XPP_CONTRACT': str(self.root / 'env.edmx')}):
            cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset', 'Bar'])
        self.assertEqual(cfg.contract_paths, [self.root / 'env.edmx'])
        with patch.dict(os.environ, {'FNO_XPP_DENY_PREFIXES': ''}):
            self.assertEqual(config.load(self.root / 'a' / 'b.xml').deny_prefixes, [])


class ContractTests(TempTest):
    def test_json_contract(self):
        p = write(self.root / 'c.json', json.dumps({'entities': [
            {'entityName': 'widget', 'entitySetName': 'widgets', 'actions': ['release']},
            {'entityName': 'part', 'entitySetName': 'parts'},
        ], 'actions': ['ping']}))
        c = config.load_contract(p)
        self.assertEqual(c.entity_types, {'widget', 'part'})
        self.assertEqual(c.entity_sets, {'widgets', 'parts'})
        self.assertEqual(c.actions, {'release', 'ping'})

    def test_edmx_contract(self):
        c = config.load_contract(write(self.root / 'metadata.xml', EDMX))
        self.assertEqual((c.entity_types, c.entity_sets, c.actions), ({'widget'}, {'widgets'}, {'release'}))

    def test_json_contract_pairs_names_per_entity(self):
        p = write(self.root / 'c.json', json.dumps({'entities': [
            {'entityName': 'widget', 'entitySetName': 'widgets', 'actions': ['release']},
            {'entityName': 'part', 'entitySetName': 'parts', 'actions': ['archive']},
        ], 'actions': ['ping']}))
        c = config.load_contract(p)
        self.assertEqual(c.sets_of_type, {'widget': {'widgets'}, 'part': {'parts'}})
        self.assertEqual(c.actions_of_type, {'widget': {'release'}, 'part': {'archive'}})
        self.assertEqual(c.unbound_actions, {'ping'})

    def test_edmx_contract_pairs_sets_and_bound_actions(self):
        c = config.load_contract(write(self.root / 'metadata.xml', EDMX))
        self.assertEqual(c.sets_of_type, {'widget': {'widgets'}})
        self.assertEqual(c.actions_of_type, {'widget': {'release'}})
        self.assertEqual(c.unbound_actions, set())

    def test_documented_example_contract_parses(self):
        example = Path(__file__).resolve().parents[1] / 'reference' / 'api-contract.example.json'
        c = config.load_contract(example)
        self.assertEqual((c.entity_types, c.entity_sets, c.actions), ({'widget'}, {'widgets'}, {'release'}))

    def test_documented_fno_only_example_joins_the_contract(self):
        # The second file takes the contract's plain names too: contractPrefix adds the prefix to both files.
        reference = Path(__file__).resolve().parents[1] / 'reference'
        c = config.load_contracts([reference / 'api-contract.example.json', reference / 'api-contract.fno-only.example.json'], prefix='cto')
        self.assertEqual(c.sets_of_type, {'ctoWidget': {'ctoWidgets'}, 'ctoWidgetUsage': {'ctoWidgetUsages'}})
        self.assertEqual(c.actions_of_type, {'ctoWidget': {'release', 'nextPage'}})

    def test_json_that_is_not_a_contract_is_an_error(self):
        # A file of another shape must not read as an empty contract: every name would look wrong.
        with self.assertRaisesRegex(config.ContractError, "'entities'"):
            config.load_contract(write(self.root / 'other.json', json.dumps({'entitySets': [{'name': 'widgets'}]})))
        c = config.load_contract(write(self.root / 'actions.json', json.dumps({'actions': ['widgetPage']})))
        self.assertEqual((c.entity_types, c.unbound_actions), (set(), {'widgetPage'}))

    def test_several_files_are_one_contract(self):
        a = write(self.root / 'a.json', json.dumps({'entities': [{'entityName': 'widget', 'entitySetName': 'widgets', 'actions': ['release']}]}))
        b = write(self.root / 'b.json', json.dumps({'entities': [
            {'entityName': 'widget', 'actions': ['hold']}, {'entityName': 'colour', 'entitySetName': 'colours'}], 'actions': ['widgetPage']}))
        c = config.load_contracts([a, b])
        self.assertEqual(c.sets_of_type, {'widget': {'widgets'}, 'colour': {'colours'}})
        self.assertEqual(c.actions_of_type, {'widget': {'release', 'hold'}})
        self.assertEqual(c.unbound_actions, {'widgetPage'})
        with self.assertRaises(config.ContractError):
            config.load_contracts([a, self.root / 'missing.json'])

    def test_files_that_disagree_on_an_entity_set_are_an_error(self):
        # Merged, both names would pass, and the entity could be published under either.
        a = write(self.root / 'a.json', json.dumps({'entities': [{'entityName': 'widget', 'entitySetName': 'widgets'}]}))
        b = write(self.root / 'b.json', json.dumps({'entities': [{'entityName': 'widget', 'entitySetName': 'widgetList'}]}))
        with self.assertRaisesRegex(config.ContractError, "widget.*widgets.*widgetList"):
            config.load_contracts([a, b])
        cased = write(self.root / 'cased.json', json.dumps({'entities': [{'entityName': 'Widget', 'entitySetName': 'widgetList'}]}))
        with self.assertRaises(config.ContractError, msg='with a prefix, widget and Widget are published as one name'):
            config.load_contracts([a, cased], prefix='cto')
        same = write(self.root / 'same.json', json.dumps({'entities': [{'entityName': 'widget', 'entitySetName': 'widgets', 'actions': ['hold']}]}))
        self.assertEqual(config.load_contracts([a, same]).sets_of_type, {'widget': {'widgets'}})

    def test_prefix_applies_to_entity_and_set_names_not_actions(self):
        p = write(self.root / 'c.json', json.dumps({'entities': [
            {'entityName': 'widget', 'entitySetName': 'widgets', 'actions': ['release']}], 'actions': ['ping']}))
        c = config.load_contracts([p], prefix='cto')
        self.assertEqual((c.entity_types, c.entity_sets), ({'ctoWidget'}, {'ctoWidgets'}))
        self.assertEqual(c.sets_of_type, {'ctoWidget': {'ctoWidgets'}})
        self.assertEqual(c.actions_of_type, {'ctoWidget': {'release'}})
        self.assertEqual((c.actions, c.unbound_actions), ({'release', 'ping'}, {'ping'}))

    def test_missing_and_broken_contracts(self):
        with self.assertRaises(config.ContractError):
            config.load_contract(self.root / 'nope.json')
        with self.assertRaises(config.ContractError):
            config.load_contract(write(self.root / 'bad.json', '{"entities": 3}'))
        with self.assertRaises(config.ContractError):
            config.load_contract(write(self.root / 'bad.edmx', '<Edmx><unclosed>'))
