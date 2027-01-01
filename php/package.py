"""Prepara lo zip da caricare su IONOS: codice PHP, vendor e sito compilato.

Uso, dalla cartella principale: python php/package.py
Prima servono `npm run build` in frontend/ e `php/vendor` (composer install --no-dev).
Il file .env non viene mai incluso: resta quello già presente sul server.

Con `--da VECCHIO.zip` (l'ultimo zip caricato online) crea anche
confetture-aggiornamento.zip, con i soli file nuovi o cambiati.
"""

import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

PHP = Path(__file__).resolve().parent
DIST = PHP.parent / "frontend" / "dist"
FILES = [
    ".htaccess",
    "composer.json",
    "composer.lock",
    "public/.htaccess",
    "public/index.php",
    "var/.htaccess",
]
FOLDERS = ["bin", "migrations", "resources", "src", "vendor"]
# Cache dei font: contiene percorsi del computer su cui è stata generata.
SKIP = (".mtx.php", ".cw.dat", ".cw127.php")


def main() -> None:
    if not (DIST / "index.html").is_file() or not (PHP / "vendor").is_dir():
        sys.exit("Manca frontend/dist o php/vendor: vedi le istruzioni in cima al file.")
    entries = {name: PHP / name for name in FILES}
    for folder in FOLDERS:
        for path in sorted((PHP / folder).rglob("*")):
            if path.is_file() and not path.name.endswith(SKIP):
                entries[path.relative_to(PHP).as_posix()] = path
    for path in sorted(DIST.rglob("*")):
        if path.is_file():
            entries["public/" + path.relative_to(DIST).as_posix()] = path
    if any(Path(name).name.startswith(".env") for name in entries):
        sys.exit("Trovato un file .env: lo zip non è stato creato.")

    target = PHP / "dist" / "confetture-ionos.zip"
    target.parent.mkdir(exist_ok=True)
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        for name, path in entries.items():
            archive.write(path, name)
    print(f"{target} ({len(entries)} file, {target.stat().st_size / 1e6:.1f} MB)")
    if sys.argv[1:2] == ["--da"]:
        write_update(entries, Path(sys.argv[2]))


def write_update(entries: dict[str, Path], previous: Path) -> None:
    with ZipFile(previous) as archive:
        old = {name: archive.read(name) for name in archive.namelist()}
    new = [name for name in entries if name not in old]
    changed = [
        name
        for name, path in entries.items()
        if name in old and old[name] != path.read_bytes()
    ]
    target = PHP / "dist" / "confetture-aggiornamento.zip"
    with ZipFile(target, "w", ZIP_DEFLATED) as archive:
        # index.html per ultimo: prima devono esserci i file che richiama.
        for name in sorted([*new, *changed], key="public/index.html".__eq__):
            archive.write(entries[name], name)
    print(f"{target}: {len(new)} nuovi, {len(changed)} da sovrascrivere")
    print("\n".join(f"  sovrascrive {name}" for name in changed))


if __name__ == "__main__":
    main()
