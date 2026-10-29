import csv
from dataclasses import fields
from pathlib import Path


def write_csv(path: Path | str, cls: type, rows: list) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", newline="", encoding="utf-8") as file:
        names = [field.name for field in fields(cls)]
        writer = csv.writer(file)
        writer.writerow(names)

        for row in rows:
            values = [getattr(row, name) for name in names]
            writer.writerow(
                "" if value is None else str(value)
                for value in values
            )