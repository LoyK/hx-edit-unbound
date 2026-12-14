"""A snapshot's colour in the Workbench (Nick, 2026-12-14: a snapshot can be renamed there, but not given a colour).
No editor process, no device: the page's code, the checks, the script in a fake Frida world, HX Edit.exe on disk."""
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'src'
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import focus_view  # noqa: E402
import workbench  # noqa: E402
from test_focus_view import NODE, FakePane, resources, run_js  # noqa: E402
from test_target_binding import FIXTURE, _reader  # noqa: E402

# HX Edit's snapshot colours, in its own order (appStrings snapshot.color.*, HelixControls.json footswitchLED)
COLORS = ['Auto Color', 'White', 'Red', 'Dark Orange', 'Light Orange', 'Yellow', 'Green', 'Turquoise', 'Blue', 'Violet',
          'Pink', 'Off']


def setUpModule():
    from unittest.mock import patch
    local = patch.object(focus_view, 'LOCAL_ART', {})
    local.start()
    unittest.addModuleCleanup(local.stop)


def page():
    return (ROOT / 'workbench.html').read_text(encoding='utf-8')


def script():
    return (ROOT / 'focus_view.js').read_text(encoding='utf-8')


def launcher():
    return (ROOT / 'start-hx-edit-nam.pyw').read_text(encoding='utf-8')


class SnapshotColorCheckTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.view = workbench.WorkbenchView(resources(folder.name), process_factory=lambda *a, **k: FakePane(a), exe='FocusView.exe', costs_file=None)
        self.addCleanup(self.view.close)
        self.view.state = {'preset': {'setlist': 3, 'number': 32, 'name': 'Spare'}, 'snapshots': ['Clean', 'Crunch', 'Lead', 'Ambient'],
                           'snapshotColors': [0, 2, None, 8]}

    def test_only_a_snapshot_of_the_loaded_preset_gets_one_of_hx_edits_colours(self):
        check = self.view.checked_snapshot_color
        self.assertEqual(check({'index': 1, 'color': 8}), {'action': 'snapColor', 'index': 1, 'color': 8})
        self.assertEqual(check({'index': 0, 'color': 11}), {'action': 'snapColor', 'index': 0, 'color': 11})   # Off
        self.assertEqual(check({'index': 3, 'color': 0}), {'action': 'snapColor', 'index': 3, 'color': 0})     # back to Auto
        for refused in ({'index': 4, 'color': 1},                        # the preset has 4 snapshots
                        {'index': -1, 'color': 1}, {'index': True, 'color': 1}, {'index': 1.0, 'color': 1},
                        {'index': 1, 'color': 12}, {'index': 1, 'color': -1}, {'index': 1, 'color': True},
                        {'index': 1, 'color': 2.0}, {'index': 1, 'color': '8'}, {'index': 1},
                        {'index': 1, 'color': 2},                        # the colour it has now
                        {'index': 2, 'color': 1},                        # no colour was read there: nothing to change
                        'Blue', None, 8):
            self.assertIsNone(check(refused), refused)

    def test_without_the_colours_read_nothing_is_asked(self):
        self.view.state = {'preset': {'setlist': 3, 'number': 32, 'name': 'Spare'}, 'snapshots': ['Clean', 'Crunch']}
        self.assertIsNone(self.view.checked_snapshot_color({'index': 1, 'color': 8}))
        self.view.state = None
        self.assertIsNone(self.view.checked_snapshot_color({'index': 1, 'color': 8}))


class SnapshotColorRouteTests(unittest.TestCase):
    def test_the_launcher_sends_the_checked_colour_to_the_script(self):
        source = launcher()
        self.assertIn("'splitType', 'ir', 'rename', 'snapColor', 'setlist'):", source)
        self.assertIn("'snapColor': view.checked_snapshot_color,", source)

    def test_the_script_reads_each_snapshots_colour_beside_its_name(self):
        source = script()
        self.assertIn("const color = targetBinding.peekGlobal(editor, 'snapshot' + index, '@ledcolor');", source)
        self.assertIn('snapshotColors.push(Number.isInteger(color) && color >= 0 && color <= 11 ? color : null);', source)
        self.assertIn('return {preset, snapshots, snapshotColors, presets, tempo:', source)
        self.assertIn('state.snapshots = header.snapshots; state.snapshotColors = header.snapshotColors;', source)

    def test_the_script_checks_the_command_again_and_writes_the_edit_buffer(self):
        source = script()
        self.assertIn("value.action === 'snapColor' && Number.isInteger(value.index) && value.index >= 0 && value.index <= 7 &&", source)
        self.assertIn('Number.isInteger(value.color) && value.color >= 0 && value.color <= 11 && writes.length < 32', source)
        self.assertIn('targetBinding.setSnapshotColor(editor, command.index, command.color);', source)
        # (a failure says so in the pane, as for any other change of the chain; a change follows the pane's reading)
        self.assertIn("'redo', 'ir', 'undo', 'rename', 'snapColor'].includes(command.action)) change(command);", source)
        self.assertIn("'redo', 'ir', 'undo', 'rename', 'snapColor'].includes(command.action)) send({type: 'dspNotice'", source)


class SnapshotColorBindingTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_colour_is_written_as_hx_edit_writes_it_with_one_undo_step_and_read_back(self):
        result = subprocess.run([shutil.which('node'), str(ROOT.parent / 'tests' / 'snapshot_color_probe.cjs')],
                                capture_output=True, text=True, timeout=30, cwd=ROOT)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('snapshot color probe passed', result.stdout)

    def test_the_write_keeps_to_hx_edits_own_snapshot_colour_write(self):
        source = (ROOT / 'target_binding.js').read_text(encoding='utf-8')
        body = source[source.index('function setSnapshotColor('):source.index('// HX Edit\'s IR blocks')]
        self.assertIn("parameter({editor, dsp: -1, blockName: group}, '@ledcolor')", body)
        self.assertIn('variant.writeU32(5); variant.add(8).writeU32(color);', body)
        self.assertIn('for (const flags of [WRITE_FLAGS.single, WRITE_FLAGS.refresh])', body)
        self.assertIn("fail('the snapshot kept its old colour')", body)
        self.assertIn('renameSnapshot, setSnapshotColor,', source)

    @unittest.skipIf(not FIXTURE.is_file(), 'pinned editor fixture unavailable')
    def test_hx_edits_own_set_snapshot_color_writes_ledcolor_as_a_whole_number_from_its_colour_table(self):
        # HX Edit 3.82 on disk (static study 2026-12-14): its snapshot control's Set Snapshot Color (0x26fbd3) takes the
        # chosen menu item's entry (+0x130) and its number (+0xc), then writes "@ledcolor" of "snapshot%d" (the current
        # snapshot) through +0x80 (+0x7c with flags 0) as Variant{5 (unsigned whole number), that number}.
        read = _reader(FIXTURE)
        assert read(0x8ea9a0, 10) == b'@ledcolor\0' and read(0x8ea9cc, 19) == b'snapshot.err.color\0'
        self.assertEqual(read(0x26fc00, 9), bytes.fromhex('8b8030010000' '8b400c'))      # item +0x130 -> entry, +0xc -> number
        self.assertEqual(read(0x26fc09, 3), bytes.fromhex('89450c'))                     # kept in [ebp+0xc]
        self.assertEqual(read(0x26fd22, 5), bytes.fromhex('6870e1cb00'))                 # push "snapshot%d"
        self.assertEqual(read(0x26fd2d, 3), bytes.fromhex('8b450c'))                     # the number
        self.assertEqual(read(0x26fd33, 10), bytes.fromhex('c7458c05000000' '894594'))   # Variant{type 5, the number}
        self.assertEqual(read(0x26fd3d, 5), bytes.fromhex('68a0a9ce00'))                 # push "@ledcolor"
        self.assertEqual(read(0x26fd73, 8), bytes.fromhex('6aff' 'ff9080000000'))        # dsp -1, call [eax+0x80]
        self.assertEqual(struct.unpack('<I', read(0x963dfc + 0x80, 4))[0], 0x9185a0)
        # The colour table (0xe48920): {key, label, swatch, number}, the number its place: 0 Auto ... 11 Off, the order
        # of HelixControls.json footswitchLED; the swatches the page draws.
        rgb = run_js(['workbench_layout.js'], 'WORKBENCH_SNAPSHOT_RGB') if NODE else None
        keys = ['auto', 'white', 'red', 'oranged', 'orangel', 'yellow', 'green', 'turquoise', 'blue', 'violet', 'pink', 'off']
        for number, key in enumerate(keys):
            entry = read(0xa48920 + 16 * number, 16)
            name_at, _, swatch, value = struct.unpack('<4I', entry)
            self.assertEqual(value, number)
            self.assertEqual(read(name_at - 0x400000, len('snapshot.color.' + key) + 1), ('snapshot.color.' + key).encode() + b'\0')
            if rgb is not None:
                self.assertEqual(rgb[number], None if key in ('auto', 'off') else '#%06x' % swatch)


class SnapshotColorPageTests(unittest.TestCase):
    @unittest.skipUnless(NODE, 'node is not installed')
    def test_each_colour_is_drawn_as_hx_edit_draws_it(self):
        led = lambda color: run_js(['workbench_layout.js'], f'workbenchSnapshotLed({color})')
        self.assertEqual(led(0), {'kind': 'auto', 'rgb': None})
        self.assertEqual(led(8), {'kind': 'lit', 'rgb': '#3c95fd'})
        self.assertEqual(led(6), {'kind': 'lit', 'rgb': '#28ff1b'})
        self.assertEqual(led(11), {'kind': 'off', 'rgb': None})
        for other in (12, -1, 1.5, 'null', '"8"', 'true'):
            self.assertIsNone(led(other), other)
        self.assertEqual(run_js(['workbench_layout.js'], 'WORKBENCH_SNAPSHOT_RGB.length'), len(COLORS))

    def test_the_names_are_hx_edits_own_colour_list(self):
        # (the same list as a footswitch's colour: HelixControls.json footswitchLED, catalog.ledColors)
        source = page()
        self.assertIn('const snapshotColorName = color => String((catalog && catalog.ledColors || [])[color] || \'\');', source)
        self.assertIn("if (!look || (catalog && catalog.ledColors || []).length !== WORKBENCH_SNAPSHOT_RGB.length) return null;", source)
        self.assertIn('const list = $(\'snapColors\'), rows = catalog.ledColors.map((name, color) => {', source)
        controls = Path(r'C:\Program Files (x86)\Line6\HX Edit\res\HelixControls.json')
        if controls.is_file():
            import json
            self.assertEqual(json.loads(controls.read_text(encoding='utf-8', errors='replace'))['footswitchLED']['format'], COLORS)

    def test_the_dot_on_a_snapshots_button_opens_the_list_and_a_choice_is_asked(self):
        source = page()
        self.assertIn('<div class="drop colors" id="snapColors" hidden></div>', source)
        self.assertIn("const color = snapshotColorShown(index), led = snapshotLed(color), num = el('b', 'num', String(index + 1));", source)
        self.assertIn("const pick = SNAP_LOOK === 'B' ? num : led;", source)     # (B: the number is the way in)
        self.assertIn("pick.onclick = e => { e.stopPropagation(); openSnapColors(index); };", source)
        self.assertIn("pick.ondblclick = e => e.stopPropagation();", source)     # (not a rename)
        self.assertIn("row.onclick = () => { closeSnapColors(); pickSnapColor(index, color); };", source)
        self.assertIn("ask('snapColor', {index, color});", source)
        self.assertIn("'Saved with the preset. Undo takes it back.'", source)
        # a click elsewhere or Esc closes it; another preset closes it; the tool window steps aside while it is open
        self.assertIn("if (!$('snapColors').hidden && !e.target.closest('#snapColors, #snaps .snapled, #snaps .num.pick')) closeSnapColors();", source)
        self.assertIn("if (e.key === 'Escape' && !$('snapColors').hidden) { e.preventDefault(); e.stopImmediatePropagation(); closeSnapColors(); }", source)
        self.assertIn("if (colorsFor && (colorsFor.preset !== presetWord() || !snapshotLed(snapshotColorShown(colorsFor.index)))) closeSnapColors();", source)
        self.assertIn("const topMenuOpen = () => !$('presetList').hidden || !$('menu').hidden || !$('snapColors').hidden ||", source)
        # (its own class: a block's light is ".led", 7 px, and stays so)
        self.assertEqual(re.findall(r'\n\s*(\.led[.:\w-]*)\s*\{', source), ['.led', '.led.off'])
        self.assertIn('  .led { width: 7px; height: 7px; border-radius: 50%;', source)

    def test_one_switch_picks_how_the_colour_is_drawn(self):
        # (Nick, 2026-12-14, after the live check: the look of the snapshot bar; three looks to choose from)
        source = page()
        switch = re.findall(r"^const SNAP_LOOK = '([ABC])';", source, re.M)
        self.assertEqual(len(switch), 1)
        self.assertIn("$('snaps').dataset.look = SNAP_LOOK;", source)
        for look in 'ABC':
            self.assertIn(f'.snaps[data-look="{look}"]', source)
        # the name keeps its room beside the dot (A), the pen its own at the end
        self.assertIn('.snaps[data-look="A"] button:not(.grp):not(.naming) { padding-left: 10px; max-width: 163px; }', source)
        self.assertIn('.snaps button { position: relative; padding-right: 24px; }', source)

    @unittest.skipUnless(NODE, 'node is not installed')
    def test_the_new_colour_shows_until_hx_edits_reading_has_it_or_says_it_did_not(self):
        source = page()
        start = source.index('let recolored = null, colorsFor = null;')
        piece = source[start:source.index('function openSnapColors(', start)]
        world = ("let state = {snapshotColors: [0, 2]}, catalog = {ledColors: " + repr(COLORS).replace("'", '"') + "};\n"
                 "const RENAME_WAIT_MS = 3000, presetWord = () => '3:32', toasts = [], toast = t => toasts.push(t);\n"
                 "const el = (tag, cls) => ({tag, cls, style: {setProperty() {}}});\n"
                 + (ROOT / 'workbench_layout.js').read_text(encoding='utf-8') + '\n' + piece)
        from test_focus_view import run_js_source
        self.assertEqual(run_js_source(world, '[snapshotColorShown(0), snapshotColorShown(1)]'), [0, 2])
        asked = "recolored = {index: 1, color: 8, preset: '3:32', until: Date.now() + 1000};"
        self.assertEqual(run_js_source(world + asked, '[snapshotColorShown(0), snapshotColorShown(1)]'), [0, 8])
        # HX Edit's reading has it: the reading again
        self.assertEqual(run_js_source(world + asked + 'state.snapshotColors = [0, 8];', '[snapshotColorShown(1), recolored]'), [8, None])
        # not in time: the old colour, and a word that it did not take
        late = "recolored = {index: 1, color: 8, preset: '3:32', until: Date.now() - 1};"
        # (the toast's words compared as code points: the console's own encoding would mangle the apostrophe)
        self.assertEqual(run_js_source(world + late, '[snapshotColorShown(1), toasts.map(t => [...t].map(c => c.codePointAt(0)))]'),
                         [2, [[ord(c) for c in 'HX Edit did not change snapshot 2’s colour. It is as it was.']]])
        # another preset: nothing of it is shown
        other = "recolored = {index: 1, color: 8, preset: '3:33', until: Date.now() + 1000};"
        self.assertEqual(run_js_source(world + other, 'snapshotColorShown(1)'), 2)
        # no dot without the colour names, or for anything that is not one of the colours
        self.assertEqual(run_js_source(world, '[!!snapshotLed(8), !!snapshotLed(null), !!snapshotLed(12)]'), [True, False, False])
        self.assertEqual(run_js_source(world + 'catalog = {ledColors: []};', '!!snapshotLed(8)'), False)


if __name__ == '__main__':
    unittest.main()
