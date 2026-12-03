"""Prepare Tsumugi-Chords and its official beat and key tracker for offline inference."""

from src.utils.tsumugi_runtime import prepare_tsumugi

if __name__ == "__main__":
    print(prepare_tsumugi())
