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
    def test_default_deny_list(self):
        cfg = config.load(self.root / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset'])
        self.assertIsNone(cfg.contract_path)

    def test_config_file_found_upwards(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['EntAsset', 'Foo'], 'contract': 'api/contract.json'}))
        cfg = config.load(self.root / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset', 'Foo'])
        self.assertEqual(cfg.contract_path, self.root / 'api' / 'contract.json')
        self.assertEqual(cfg.source, self.root / '.fno-xpp.json')

    def test_nearest_config_wins_and_stops_at_git_root(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['Outer']}))
        (self.root / 'repo' / '.git').mkdir(parents=True)
        cfg = config.load(self.root / 'repo' / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset'], 'a config above the repository root must not apply')
        write(self.root / 'repo' / 'Pkg' / '.fno-xpp.json', json.dumps({'denyPrefixes': ['Inner']}))
        cfg = config.load(self.root / 'repo' / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertEqual(cfg.deny_prefixes, ['Inner'])

    def test_stops_at_worktree_root_where_git_is_a_file(self):
        # In a git worktree or submodule, .git is a file pointing at the real git folder.
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['Outer']}))
        write(self.root / 'wt' / '.git', 'gitdir: /elsewhere/.git/worktrees/wt\n')
        cfg = config.load(self.root / 'wt' / 'Pkg' / 'Model' / 'AxTable' / 'X.xml')
        self.assertIsNone(cfg.source)
        self.assertEqual(cfg.deny_prefixes, ['EntAsset'], 'a config above a worktree root must not apply')

    def test_relative_path_searches_from_its_real_folder(self):
        (self.root / 'repo' / '.git').mkdir(parents=True)
        write(self.root / 'repo' / '.fno-xpp.json', json.dumps({'denyPrefixes': []}))
        (self.root / 'repo' / 'Metadata').mkdir()
        old = os.getcwd()
        os.chdir(self.root / 'repo' / 'Metadata')
        try:
            cfg = config.load(Path('Pkg') / 'Model' / 'AxTable' / 'X.xml')
        finally:
            os.chdir(old)
        self.assertEqual(cfg.source, (self.root / 'repo' / '.fno-xpp.json').resolve())
        self.assertEqual(cfg.deny_prefixes, [])

    def test_docstring_example_is_valid_json(self):
        # The example in fno_config's docstring is what people copy: it must parse as plain JSON.
        doc = config.__doc__
        start = doc.index('{', doc.index('.fno-xpp.json'))
        end = doc.index('}', start) + 1
        data = json.loads(doc[start:end])
        self.assertEqual(sorted(data), ['contract', 'denyPrefixes'])

    def test_empty_list_disables(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': []}))
        self.assertEqual(config.load(self.root / 'a' / 'b.xml').deny_prefixes, [])

    def test_utf8_bom_config(self):
        (self.root / '.fno-xpp.json').write_bytes(b'\xef\xbb\xbf' + json.dumps({'denyPrefixes': ['Bom']}).encode())
        self.assertEqual(config.load(self.root / 'a' / 'b.xml').deny_prefixes, ['Bom'])

    def test_invalid_config_reports_error_and_keeps_defaults(self):
        write(self.root / '.fno-xpp.json', '{not json')
        cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset'])
        self.assertTrue(cfg.errors)

    def test_env_overrides(self):
        write(self.root / '.fno-xpp.json', json.dumps({'denyPrefixes': ['FromFile'], 'contract': 'x.json'}))
        with patch.dict(os.environ, {'FNO_XPP_DENY_PREFIXES': 'EntAsset, Bar ,', 'FNO_XPP_CONTRACT': str(self.root / 'env.edmx')}):
            cfg = config.load(self.root / 'a' / 'b.xml')
        self.assertEqual(cfg.deny_prefixes, ['EntAsset', 'Bar'])
        self.assertEqual(cfg.contract_path, self.root / 'env.edmx')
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

    def test_missing_and_broken_contracts(self):
        with self.assertRaises(config.ContractError):
            config.load_contract(self.root / 'nope.json')
        with self.assertRaises(config.ContractError):
            config.load_contract(write(self.root / 'bad.json', '{"entities": 3}'))
        with self.assertRaises(config.ContractError):
            config.load_contract(write(self.root / 'bad.edmx', '<Edmx><unclosed>'))
