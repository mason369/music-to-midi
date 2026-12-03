"""Progress transport and compact piano roll for the Gradio frontends."""

import html
import queue
import tempfile
import threading
from contextvars import copy_context
from pathlib import Path

from src.core.transcription_stream import append_jsonl_event, read_new_jsonl_events


class ProgressRelay:
    """Only the event path crosses the Space GPU process boundary."""

    def __init__(self, path):
        self.path = path
        self._last_preview = None

    def __call__(self, value, desc="", stage_key=None, note_preview=None):
        event = {"fraction": float(value or 0), "message": str(desc or ""), "stage": stage_key}
        if note_preview is not None and note_preview is not self._last_preview:
            event["notes"] = note_preview
            self._last_preview = note_preview
        append_jsonl_event(self.path, event)


def stream_job_events(job):
    """Yield pending events before the terminal result, including fast jobs."""
    directory = tempfile.TemporaryDirectory(prefix="midi-progress-")
    path = Path(directory.name) / "progress.jsonl"
    done = queue.Queue()
    reader_finished = threading.Event()

    def _worker():
        try:
            done.put(("result", job(ProgressRelay(path))))
        except BaseException as exc:
            done.put(("error", exc))
        finally:
            reader_finished.wait()
            directory.cleanup()

    worker = threading.Thread(target=copy_context().run, args=(_worker,), daemon=True, name="midi-progress")
    worker.start()
    offset = 0
    try:
        while True:
            try:
                terminal = done.get(timeout=0.12)
            except queue.Empty:
                terminal = None
            events, offset = read_new_jsonl_events(path, offset)
            for event in events:
                yield "progress", event
            if terminal:
                yield terminal
                return
    finally:
        reader_finished.set()


def note_preview_svg(preview):
    start, end = preview["start"], preview["end"]
    width = max(0.1, end - start)
    bars = []
    for pitch, onset, offset in preview["notes"]:
        x = (onset - start) * 1000 / width
        length = max(1, (offset - onset) * 1000 / width)
        bars.append(f"M{x:.1f} {127 - pitch}h{length:.1f}")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" aria-hidden="true" viewBox="0 0 1000 128" preserveAspectRatio="none" '
        'style="display:block;width:100%;height:8rem;background:#15243a">'
        '<rect width="1000" height="128" fill="#15243a"/>'
        f'<path stroke="#74cdfa" stroke-width="1.5" d="{" ".join(bars)}"/></svg>'
    )


def note_preview_caption(preview, translate):
    return translate("transcription_result.live_window", count=preview["count"],
                     start=f'{preview["start"]:.1f}', end=f'{preview["end"]:.1f}')


def note_preview_html(preview, translate):
    if not preview or not preview["count"]:
        return ""
    caption = html.escape(note_preview_caption(preview, translate))
    return f'<figure style="margin:.5rem 0"><figcaption>{caption}</figcaption>{note_preview_svg(preview)}</figure>'
