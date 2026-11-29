"""Beschreibung eines GitHub-Releases aus CHANGELOG.md.

Der Workflow (.github/workflows/build.yml) ruft das Skript nach dem Bau des Installers auf:
    python tools/release_notes.py --version 2.15.0 --exe dist/RobloxAccountManager.exe --out notes.md

Die Beschreibung hat drei Teile:
- die Änderungen der Version, zwischen <!-- changelog --> und <!-- /changelog -->. Genau diesen Teil
  zeigt das Update-Fenster des Programms (ram/updater.py, display_notes),
- den Installationshinweis,
- die SHA-256-Prüfsumme des Installers. Das Programm prüft den Download damit (ram/updater.py, parse_setup_hash).

Nur die Standardbibliothek, damit das Skript ohne Installation auf dem Build-Rechner läuft."""
import argparse
import hashlib
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHANGELOG = os.path.join(ROOT, "CHANGELOG.md")
INSTALL_HINT = ("Installation: RobloxAccountManager.exe herunterladen und doppelklicken. "
                "Accounts, Cookies und Einstellungen bleiben erhalten.")
_HEADING = re.compile(r"## (\d+\.\d+\.\d+)(?=\s|$)")  # „## 2.15.0 (29.11.2026)“, nicht „### Neu“


def section(text, version):
    """Die Änderungen einer Version ohne Überschrift. None, wenn das Changelog diese Version nicht hat."""
    body, found = [], False
    for line in text.replace("\r\n", "\n").split("\n"):
        m = _HEADING.match(line)
        if m:
            if found:
                break
            found = m.group(1) == version
            continue
        if found:
            body.append(line)
    return "\n".join(body).strip() if found else None


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def warn(text):
    # Im GitHub-Lauf erscheint das als Hinweis am Schritt, sonst als normale Warnung.
    prefix = "::warning::" if os.environ.get("GITHUB_ACTIONS") else "Warnung: "
    sys.stderr.write(prefix + text + "\n")


def build_notes(version, changelog_text, setup_path):
    """Der Text der Release-Beschreibung für diese Version."""
    changes = section(changelog_text, version)
    if not changes:
        warn(f"CHANGELOG.md hat keinen Eintrag für {version}. Das Release hat dann keine Liste der Änderungen.")
    parts = []
    if changes:
        parts += ["<!-- changelog -->", changes, "<!-- /changelog -->", ""]
    parts += [INSTALL_HINT, "", f"SHA256: {sha256_of(setup_path)}", ""]
    return "\n".join(parts)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Release-Beschreibung aus CHANGELOG.md erzeugen.")
    ap.add_argument("--version", required=True, help="Versionsnummer, z. B. 2.15.0")
    ap.add_argument("--exe", required=True, help="Installer, dessen Prüfsumme in die Beschreibung kommt")
    ap.add_argument("--out", required=True, help="Datei, in die die Beschreibung geschrieben wird")
    ap.add_argument("--changelog", default=CHANGELOG, help="Changelog (Standard: CHANGELOG.md im Projektordner)")
    args = ap.parse_args(argv)
    version = args.version.strip().lstrip("vV")
    with open(args.changelog, encoding="utf-8") as f:
        text = f.read()
    notes = build_notes(version, text, args.exe)
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(notes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
