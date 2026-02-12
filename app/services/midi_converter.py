"""music21 を使って MusicXML から MIDI を生成する。"""

import os


def convert_to_midi(musicxml_path: str, output_path: str) -> str | None:
    if not os.path.exists(musicxml_path):
        return None

    try:
        from music21 import converter

        score = converter.parse(musicxml_path)
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        score.write("midi", fp=output_path)

        if os.path.exists(output_path):
            return output_path
        return None
    except Exception:
        return None


def get_midi_info(midi_path: str) -> dict | None:
    if not os.path.exists(midi_path):
        return None

    try:
        from music21 import chord, converter, note

        score = converter.parse(midi_path)
        info = {
            "file_path": midi_path,
            "file_size_bytes": os.path.getsize(midi_path),
            "parts_count": len(score.parts),
            "part_names": [p.partName or f"Part {i + 1}" for i, p in enumerate(score.parts)],
            "total_notes": 0,
            "total_rests": 0,
            "duration_quarter_lengths": score.duration.quarterLength,
        }

        for part in score.parts:
            for elem in part.flatten().notesAndRests:
                if isinstance(elem, note.Note):
                    info["total_notes"] += 1
                elif isinstance(elem, chord.Chord):
                    info["total_notes"] += len(elem.pitches)
                elif isinstance(elem, note.Rest):
                    info["total_rests"] += 1

        return info
    except Exception:
        return None
