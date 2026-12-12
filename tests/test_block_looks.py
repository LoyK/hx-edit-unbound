"""Per-block looks on the Floor (hx-unbound-floor CONTRACT 7, its block table): a block's own look inside one preset.

The look kept ("default": the default for its kind even in a preset with a background), what goes to the Floor tools
(floor_send.stored_blocks, only with tools and firmware that have the table: blocks_on), the draft (floor_live's two
looks), the one panel for the selected block in Focus Mode and the Workbench, and its words (floor_packs.js tabNote).
No HX Edit, no Floor."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import floor_live  # noqa: E402
import floor_send  # noqa: E402
import focus_view  # noqa: E402
from focus_view import DRAFT_KEY, LOOKS_KEY  # noqa: E402
import test_workbench_floor_send as packs_tests  # noqa: E402
from test_workbench_floor_send import run_js_source  # noqa: E402

SCENES = {'studio': {}, 'dusk': {}, 'aurora': {}}
PICTURES = {'model:amp_a.png': {}, 'capture:tweed_bassman': {}}
MODELS = {'HD2_AmpA': {'key': 'amp'}, 'HD2_DelayTest': {'key': 'delay'}}
PRESET = {'setlist': 0, 'number': 5, 'name': 'Clean'}
HERE = {'setlist': 0, 'number': 5}


def change(settings, **asked):
    return focus_view.look_change(settings, dict({'scope': 'block', 'preset': HERE, 'key': 'HD2_AmpA'}, **asked), PRESET,
                                  SCENES, PICTURES, MODELS)


def keep(settings, **asked):
    got = change(settings, **asked)
    return dict(settings, **got)


class KeptTests(unittest.TestCase):
    def test_the_kind_default_inside_a_preset_with_a_background(self):
        whole = {LOOKS_KEY: {'0:5': {'name': 'Clean', 'scene': 'dusk', 'blocks': {}}}}
        settings = keep(whole, default=True)
        self.assertEqual(settings[LOOKS_KEY]['0:5']['blocks'], {'HD2_AmpA': {'default': True}})
        settings = keep(settings, scene='aurora')                 # its own: no longer the default
        self.assertEqual(settings[LOOKS_KEY]['0:5']['blocks'], {'HD2_AmpA': {'scene': 'aurora'}})
        settings = keep(settings, default=True)
        settings = keep(settings, scene=None)                     # back to the preset's: nothing of its own
        self.assertEqual(settings[LOOKS_KEY]['0:5']['blocks'], {})

    def test_the_default_says_nothing_without_a_preset_background(self):
        self.assertEqual(change({}, default=True), {})            # (it is what the block has anyway)
        self.assertEqual(focus_view._choice({'default': True, 'scene': 'dusk'}), {'scene': 'dusk'})
        self.assertEqual(focus_view._choice({'default': 'yes'}), {})


class SentTests(unittest.TestCase):
    LOOKS = {LOOKS_KEY: {'0:5': {'name': 'Clean', 'scene': 'dusk', 'blocks': {
        'HD2_AmpA': {'default': True, 'picture': 'model:amp_a.png'}, 'slot:21': {'scene': 'aurora', 'picture': 'capture:tweed_bassman'},
        'HD2_DelayTest': {'picture': 'model:gone.png'}}}}}

    def test_stored_blocks_as_the_floor_tools_take_them(self):
        with mock.patch.object(floor_send, 'hx_edit_res', return_value=Path('res')), \
                mock.patch.object(focus_view, 'picture_symbols', return_value={'amp_a.png': 'HD2_AmpA'}):
            got = floor_send.stored_blocks(self.LOOKS)
        self.assertEqual(got, {'5': {'HD2_AmpA': {'default': True, 'picture': 'model:HD2_AmpA'},
                                     'slot:21': {'scene': 'aurora', 'picture': 'capture:tweed_bassman'}}})

    def test_the_draft_is_shown_not_saved(self):
        settings = dict(self.LOOKS, **{DRAFT_KEY: {'key': '0:5', 'look': {'name': 'Clean', 'blocks': {'HD2_AmpA': {'scene': 'studio'}}}}})
        with mock.patch.object(floor_send, 'hx_edit_res', return_value=None):
            self.assertEqual(floor_send.stored_blocks(settings, shown=True), {'5': {'HD2_AmpA': {'scene': 'studio'}}})
            saved = floor_send.stored_blocks(settings)
        self.assertEqual(saved['5']['slot:21'], {'scene': 'aurora', 'picture': 'capture:tweed_bassman'})

    def test_blocks_go_only_with_tools_and_firmware_that_have_the_table(self):
        good = {'firmware': {'artPacks': True, 'version': 2}}
        for contract, seen, want in ((7, good, True), (6, good, False), (7, {'firmware': {'artPacks': True, 'version': 1}}, False),
                                     (7, {'firmware': {'artPacks': False, 'version': 2}}, False), (7, {}, False),
                                     (7, {'firmware': None}, False)):
            with mock.patch.object(floor_send, 'tools_root', return_value='root'), \
                    mock.patch.object(floor_send, 'tools_contract', return_value=contract):
                self.assertEqual(floor_send.blocks_on({}, seen), want, (contract, seen))
        with mock.patch.object(floor_send, 'tools_root', return_value=None):
            self.assertFalse(floor_send.blocks_on({}, good))

    def test_the_live_look_shows_a_block_draft(self):
        settings = dict(self.LOOKS, **{DRAFT_KEY: {'key': '0:5', 'look': {'name': 'Clean', 'scene': 'dusk', 'blocks': {'HD2_AmpA': {'scene': 'studio'}}}}})
        store = {'backgrounds': {'assign': {'scenes': list(SCENES), 'stored': {'5': 'dusk'}, 'blocks': floor_send.stored_blocks(self.LOOKS)}}}
        shown = floor_live.LiveLook._shown.__get__(floor_live.LiveLook.__new__(floor_live.LiveLook))
        with mock.patch.object(floor_send, 'tools_root', return_value='root'), \
                mock.patch.object(floor_send, 'tools_contract', return_value=7), \
                mock.patch.object(floor_send, 'hx_edit_res', return_value=None):
            got = shown(store, settings)
            self.assertEqual(got['backgrounds']['assign']['blocks'], {'5': {'HD2_AmpA': {'scene': 'studio'}}})
            no_blocks = {'backgrounds': {'assign': {'scenes': list(SCENES), 'stored': {'5': 'dusk'}}}}
            self.assertIsNone(shown(no_blocks, settings), "tools or firmware without the table: no block draft to show")


class PanelTests(unittest.TestCase):
    def source(self):
        return packs_tests.PacksTests.DOC + (ROOT / 'floor_packs.js').read_text(encoding='utf-8') + packs_tests.PacksTests.HELP

    def test_the_words(self):
        cases = [['block', {'blocks': True, 'drafts': True, 'draft': True, 'live': True}],
                 ['block', {'blocks': True, 'drafts': True, 'draft': False, 'live': True}],
                 ['block', {'blocks': True, 'drafts': True, 'draft': True}],
                 ['block', {'drafts': True, 'draft': True}], ['block', {'drafts': True}], ['block', None]]
        notes = run_js_source(self.source(), f'{json.dumps(cases)}.map(([t, s]) => P.tabNote(t, s))')
        self.assertEqual(notes, ['On your Floor now · save the preset to keep it.', 'On your Floor · saved with the preset.',
                                 'Save the preset to keep it · on your Floor when HX Edit closes.',
                                 'Shown here only: your Floor’s firmware can’t show a look for one block. Save the preset to keep it.',
                                 'Shown here only: your Floor’s firmware can’t show a look for one block. Saved with the preset.',
                                 'Shown here only: your Floor’s firmware can’t show a look for one block.'])

    def test_one_panel_in_both_pages(self):
        for page in ('focus_view.html', 'workbench.html'):
            body = (ROOT / page).read_text(encoding='utf-8')
            self.assertNotIn('>This preset</button>', body, page)
            self.assertNotIn('>Defaults</button>', body, page)
            self.assertNotIn("['preset', 'This preset']", body, page)
            for words in ('This block’s background comes from', "'This preset'", "'Its own'", "'Use for the whole preset'",
                          "{default: true}", "'Pick one below'"):
                self.assertIn(words, body, (page, words))
        focus = (ROOT / 'focus_view.html').read_text(encoding='utf-8')
        self.assertIn("every: 'Use for every ' + found[1].toLowerCase()", focus)
        self.assertIn("if (ownLook(block).default) return {name: defaultScene(block), from: 'default'};", focus)
        bench = (ROOT / 'workbench.html').read_text(encoding='utf-8')
        self.assertIn("button('Use for every ' + kindWords", bench)


if __name__ == '__main__':
    unittest.main()
