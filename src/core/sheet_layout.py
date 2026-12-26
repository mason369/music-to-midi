"""Reflow MuseScore's MIDI import after restoring the notation timeline."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from fractions import Fraction

import mido


def _bar_start_attributes(measure: ET.Element) -> ET.Element:
    # A clef change may be the only attributes block and follow several notes.
    # Divisions and tempo moves are relative to the start of the measure.
    for child in measure:
        if child.tag == "attributes":
            return child
        if child.tag in {"note", "forward", "backup"}:
            break
    attributes = ET.Element("attributes")
    measure.insert(0, attributes)
    return attributes


def _split_piano(part: ET.Element) -> None:
    """Move two clearly separated voices intact, including chords, rests and ties."""
    initial = part.find("measure/attributes")
    if initial is None or initial.find("clef") is None:
        return
    if any(item.text != "1" for item in part.iter("staves")):
        return
    for clef in part.iter("clef"):
        if (clef.findtext("sign"), clef.findtext("line")) not in {
            ("G", "2"),
            ("F", "4"),
        } or clef.find("clef-octave-change") is not None:
            return

    voices: dict[str, str] = {}
    for note in part.iter("note"):
        voice = note.findtext("voice", "1")
        if note.findtext("staff", "1") != "1" or note.find("unpitched") is not None:
            return
        voices.setdefault(voice, "")
        pitch = note.find("pitch")
        if pitch is None:
            continue
        # Use the written register. Never split a single voice at middle C.
        staff = "1" if int(pitch.findtext("octave")) >= 4 else "2"
        if voices[voice] and voices[voice] != staff:
            return
        voices[voice] = staff
    if sorted(voices.values()) != ["1", "2"]:
        return

    first = initial.find("clef")
    staves = initial.find("staves")
    if staves is None:
        staves = ET.Element("staves")
        initial.insert(list(initial).index(first), staves)
    staves.text = "2"
    index = list(initial).index(first)
    for measure in part.findall("measure"):
        for attributes in measure.findall("attributes"):
            for clef in attributes.findall("clef"):
                attributes.remove(clef)
            if not len(attributes):
                measure.remove(attributes)
    for number, sign, line in (("1", "G", "2"), ("2", "F", "4")):
        clef = ET.Element("clef", number=number)
        ET.SubElement(clef, "sign").text = sign
        ET.SubElement(clef, "line").text = line
        initial.insert(index, clef)
        index += 1

    for note in part.iter("note"):
        staff = voices[note.findtext("voice", "1")]
        for old in note.findall("stem") + note.findall("staff"):
            note.remove(old)
        # MusicXML places staff after time-modification and before beams/notations.
        node = ET.Element("staff")
        node.text = staff
        before = {"beam", "notations", "lyric", "play", "listen"}
        pos = next((i for i, child in enumerate(note) if child.tag in before), len(note))
        note.insert(pos, node)
        for child in note.iter():
            child.attrib.pop("default-y", None)
            child.attrib.pop("default-x", None)


def reflow_imported_score(tree: ET.ElementTree) -> None:
    """Discard automatic breaks from the intermediate MIDI layout, never user edits."""
    definitions = {p.get("id"): p for p in tree.findall("part-list/score-part")}
    for part in tree.findall("part"):
        for measure in part.findall("measure"):
            measure.attrib.pop("width", None)
            for layout in measure.findall("print"):
                measure.remove(layout)
        definition = definitions.get(part.get("id"))
        if definition is None:
            continue
        instruments = definition.findall("midi-instrument")
        if len(instruments) != 1:
            continue
        instrument = instruments[0]
        if instrument.findtext("midi-channel") != "10" and instrument.findtext("midi-program") in {
            "1",
            "2",
            "3",
            "4",
            "5",
            "6",
        }:
            _split_piano(part)


def piano_pedal_events(tree: ET.ElementTree, midi: mido.MidiFile) -> dict[str, dict[Fraction, str]]:
    """Match complete CC64 gestures to an unambiguous piano channel."""
    channels = {}
    programs = {}
    controls = {}
    tick = 0
    for event in mido.merge_tracks(midi.tracks):
        tick += event.time
        if event.type == "program_change":
            programs[event.channel] = event.program
        elif event.type == "note_on" and event.velocity:
            channels.setdefault(event.channel, set()).add(programs.get(event.channel, 0))
        elif event.type == "control_change" and event.control == 64:
            controls.setdefault(event.channel, {})[tick] = event.value >= 64
    if not controls:
        return {}

    parts = {}
    for definition in tree.findall("part-list/score-part"):
        instruments = definition.findall("midi-instrument")
        if len(instruments) != 1:
            continue
        instrument = instruments[0]
        channel = int(instrument.findtext("midi-channel", "0")) - 1
        program = int(instrument.findtext("midi-program", "0")) - 1
        if channel != 9 and 0 <= program < 6:
            parts.setdefault(program, []).append((channel, definition.get("id")))

    result = {}
    for channel, changes in controls.items():
        used = channels.get(channel, set())
        if channel == 9 or len(used) != 1:
            continue
        program = next(iter(used))
        candidates = parts.get(program, [])
        sources = [ch for ch, values in channels.items() if ch != 9 and program in values]
        if len(sources) == 1 and len(candidates) == 1:
            # MIDI import can renumber an isolated, non-default channel.
            target = candidates[0][1]
        else:
            matches = [pid for ch, pid in candidates if ch == channel]
            if len(matches) != 1:
                continue
            target = matches[0]
        marks = {}
        start = None
        for tick, down in changes.items():
            if down and start is None:
                start = tick
            elif not down and start is not None:
                marks[Fraction(start, midi.ticks_per_beat)] = "start"
                marks[Fraction(tick, midi.ticks_per_beat)] = "stop"
                start = None
        if marks:
            result[target] = marks
    return result
