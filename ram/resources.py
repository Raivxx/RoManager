"""Pfade zu Dateien, die mit der App mitgeliefert werden (Icon usw.).

Im Quelltext liegen sie im Projektordner, in der gebauten EXE im entpackten Bereich (sys._MEIPASS)."""
import os
import sys


def resource_path(*parts: str) -> str:
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, *parts)
