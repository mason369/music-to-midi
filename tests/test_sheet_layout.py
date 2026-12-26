"""Notation layout keeps the original voices, meter and playback timeline."""

import os
import xml.etree.ElementTree as ET
from fractions import Fraction

import mido
import pytest

from src.core.sheet_layout import reflow_imported_score
from src.core.sheet_music import _restore_score_tempos, _run_musescore, convert_project_to_tablature
from src.utils.musescore_runtime import get_musescore_executable


def _piano():
    return ET.ElementTree(ET.fromstring("""
    <score-partwise>
      <part-list><score-part id="P1"><midi-instrument>
        <midi-channel>1</midi-channel><midi-program>1</midi-program>
      </midi-instrument></score-part></part-list>
      <part id="P1"><measure number="1" width="125">
        <print new-page="yes"/>
        <attributes><divisions>4</divisions><time><beats>4</beats><beat-type>4</beat-type></time>
          <clef><sign>F</sign><line>4</line></clef></attributes>
        <note><pitch><step>C</step><octave>4</octave></pitch><duration>8</duration>
          <voice>1</voice><stem>up</stem></note>
        <attributes><clef><sign>G</sign><line>2</line></clef></attributes>
        <note><rest/><duration>8</duration><voice>1</voice></note>
        <backup><duration>16</duration></backup>
        <note><pitch><step>G</step><octave>3</octave></pitch><duration>16</duration>
          <voice>2</voice><notations/></note>
        <note><chord/><pitch><step>C</step><octave>3</octave></pitch><duration>16</duration>
          <voice>2</voice></note>
      </measure></part>
    </score-partwise>
    """))


def test_split_separated_piano_voices_without_splitting_chords_or_rests():
    tree = _piano()
    reflow_imported_score(tree)
    m = tree.find("part/measure")
    assert m.find("print") is None and "width" not in m.attrib
    assert len(m.findall("attributes")) == 1
    assert m.findtext("attributes/staves") == "2"
    assert m.findtext("attributes/time/beats") == "4"
    assert [(c.get("number"), c.findtext("sign")) for c in m.findall("attributes/clef")] == [
        ("1", "G"),
        ("2", "F"),
    ]
    assert [n.findtext("staff") for n in m.findall("note")] == ["1", "1", "2", "2"]
    assert [n.findtext("duration") for n in m.findall("note")] == ["8", "8", "16", "16"]
    assert m.findall("note")[2][-1].tag == "notations"
    assert m.findall("note")[3].find("chord") is not None


@pytest.mark.parametrize("case", ["crossing", "drums", "guitar", "octave", "grand"])
def test_avoid_reassigning_ambiguous_or_non_piano_staves(case):
    tree = _piano()
    if case == "crossing":
        tree.findall(".//pitch/octave")[-1].text = "4"
    elif case == "drums":
        tree.find(".//midi-channel").text = "10"
    elif case == "guitar":
        tree.find(".//midi-program").text = "25"
    elif case == "octave":
        ET.SubElement(tree.find(".//clef"), "clef-octave-change").text = "-1"
    else:
        ET.SubElement(tree.find(".//attributes"), "staves").text = "2"
    reflow_imported_score(tree)
    assert tree.findall(".//note/staff") == []
    assert [c.text for c in tree.findall(".//clef/sign")] == ["F", "G"]


@pytest.mark.parametrize("count, expected", [(4, "TAB4"), (6, "TAB")])
def test_tab_clef_uses_correct_staff_after_grand_staff(tmp_path, count, expected):
    path = tmp_path / "tab.mscx"
    strings = "<string>40</string>" * count
    clef = "<Clef><isHeader>1</isHeader><concertClefType>F</concertClefType></Clef>"
    path.write_text(
        "<museScore><Score><Part><Staff/><Staff/><Instrument/></Part>"
        f"<Part><Staff/><Instrument><StringData>{strings}</StringData></Instrument></Part>"
        f"<Staff/><Staff><Measure><voice>{clef}</voice></Measure></Staff>"
        f"<Staff><Measure><voice>{clef}<Clef/></voice></Measure></Staff></Score></museScore>",
        encoding="utf-8",
    )
    assert convert_project_to_tablature(path) == [1]
    staves = ET.parse(path).findall("Score/Staff")
    assert staves[1].findtext(".//Clef/concertClefType") == "F"
    assert len(staves[2].findall(".//Clef")) == 1
    assert staves[2].findtext(".//Clef/concertClefType") == expected
    assert staves[2].findtext(".//Clef/transposingClefType") == expected


def _tempo_fixture(tmp_path):
    midi = mido.MidiFile(ticks_per_beat=960)
    midi.tracks.append(
        mido.MidiTrack(
            [
                mido.MetaMessage("set_tempo", tempo=500000),
                mido.MetaMessage("set_tempo", tempo=540000, time=3364),
                mido.MetaMessage("set_tempo", tempo=491803, time=8000),
                mido.MetaMessage("set_tempo", tempo=600000, time=463),
            ]
        )
    )
    path = tmp_path / "tempo.mid"
    midi.save(path)
    xml = tmp_path / "tempo.musicxml"
    body = """
    <note><pitch><step>C</step><octave>4</octave></pitch>
      <duration>512</duration><type>half</type></note>
    <attributes><clef><sign>F</sign><line>4</line></clef></attributes>
    <note><pitch><step>E</step><octave>3</octave></pitch>
      <duration>512</duration><type>half</type></note>
    """
    xml.write_text(
        '<score-partwise version="4.0"><part-list><score-part id="P1">'
        '<part-name>Piano</part-name></score-part></part-list><part id="P1">'
        '<measure number="1"><attributes><divisions>256</divisions>'
        "<time><beats>4</beats><beat-type>4</beat-type></time>"
        "<clef><sign>G</sign><line>2</line></clef></attributes>"
        + body
        + "</measure>"
        + "".join(f'<measure number="{i}">{body}</measure>' for i in range(2, 5))
        + "</part></score-partwise>",
        encoding="utf-8",
    )
    _restore_score_tempos(path, xml)
    return xml


def test_offbeat_tempos_do_not_inherit_a_mid_measure_clef_position(tmp_path):
    xml = _tempo_fixture(tmp_path)
    tempos = []
    for index, m in enumerate(ET.parse(xml).findall("part/measure")):
        cursor = Fraction(0)
        attacks = []
        for child in m:
            if child.find("divisions") is not None:
                assert cursor == 0
                divisions = int(child.findtext("divisions"))
            if child.tag == "direction":
                tempos.append(index * 4 + cursor)
            if child.tag == "note":
                attacks.append(cursor)
            if child.tag in {"backup", "forward", "note"}:
                sign = -1 if child.tag == "backup" else 1
                cursor += Fraction(sign * int(child.findtext("duration")), divisions)
                assert 0 <= cursor <= 4
        assert attacks == [0, 2] and cursor == 4
    assert tempos == [Fraction(tick, 960) for tick in (0, 3364, 11364, 11827)]


@pytest.mark.skipif(
    os.environ.get("MUSIC_TO_MIDI_TEST_MUSESCORE") != "1",
    reason="requires explicit real MuseScore acceptance",
)
def test_real_fine_tempo_cursor_round_trip(tmp_path):
    xml = _tempo_fixture(tmp_path)
    target = tmp_path / "reopened.mid"
    result = _run_musescore(
        get_musescore_executable(), ["-o", str(target), str(xml)], cancel_check=lambda: False
    )
    assert result.returncode == 0, result.stderr
    midi = mido.MidiFile(target)
    tempos, tick = [], 0
    for event in mido.merge_tracks(midi.tracks):
        tick += event.time
        if event.type == "set_tempo":
            tempos.append((Fraction(tick, midi.ticks_per_beat), event.tempo))
    assert [tempo for _, tempo in tempos] == [500000, 540000, 491803, 600000]
    for (beat, _), source_tick in zip(tempos, (0, 3364, 11364, 11827), strict=True):
        assert abs(beat - Fraction(source_tick, 960)) <= Fraction(1, midi.ticks_per_beat)


def _pedal_midi(tmp_path, channel=0, end=695):
    path = tmp_path / "pedals.mid"
    midi = mido.MidiFile(ticks_per_beat=480)
    midi.tracks.append(
        mido.MidiTrack(
            [
                mido.Message("note_on", channel=channel, note=60),
                mido.Message("control_change", channel=channel, control=64, value=95, time=24),
                mido.Message("control_change", channel=channel, control=64, value=125, time=35),
                mido.Message(
                    "control_change", channel=channel, control=64, value=63, time=end - 59
                ),
                mido.Message("control_change", channel=channel, control=64, value=0, time=1),
                mido.Message("note_off", channel=channel, note=60, time=1),
            ]
        )
    )
    midi.save(path)
    return path


@pytest.mark.parametrize("channel,end,expected", [(0, 695, 695), (3, 2520, 1920), (9, 695, None)])
def test_pedal_lines_keep_time_and_channel_without_changing_midi(tmp_path, channel, end, expected):
    source = _pedal_midi(tmp_path, channel, end)
    original = source.read_bytes()
    xml = tmp_path / "score.musicxml"
    _piano().write(xml, encoding="UTF-8")
    _restore_score_tempos(source, xml)
    assert original == source.read_bytes()
    measure = ET.parse(xml).find("part/measure")
    marks = [d for d in measure.findall("direction") if d.find(".//pedal") is not None]
    if expected is None:
        assert not marks
        return
    divisions = int(measure.findtext("attributes/divisions"))
    assert [d.find(".//pedal").get("type") for d in marks] == ["start", "stop"]
    assert [d.findtext("staff") for d in marks] == ["2", "2"]
    assert [Fraction(int(d.findtext("offset")), divisions) for d in marks] == [
        Fraction(24, 480),
        Fraction(expected, 480),
    ]
    assert [Fraction(int(n.findtext("duration")), divisions) for n in measure.findall("note")] == [
        2,
        2,
        4,
        4,
    ]


def test_ambiguous_piano_pedals_do_not_leak_to_other_parts(tmp_path):
    from copy import deepcopy
    from src.core.sheet_layout import piano_pedal_events

    tree = _piano()
    listed = tree.find("part-list")
    second = deepcopy(listed[0])
    second.set("id", "P2")
    listed.append(second)
    source = mido.MidiFile(_pedal_midi(tmp_path))
    assert piano_pedal_events(tree, source) == {}
    second.find(".//midi-channel").text = "2"
    assert list(piano_pedal_events(tree, source)) == ["P1"]
