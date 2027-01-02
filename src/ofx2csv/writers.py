import csv
from pathlib import Path
from tempfile import NamedTemporaryFile

import simplejson

from .converter import Row


def write_table(path: Path, rows: list[Row]) -> bool:
    if path.suffix == ".csv" and not rows:
        return False

    temporary = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False
        ) as file:
            temporary = Path(file.name)
            if path.suffix == ".csv":
                columns = dict.fromkeys(key for row in rows for key in row)
                writer = csv.DictWriter(file, fieldnames=list(columns))
                writer.writeheader()
                writer.writerows(rows)
            else:
                simplejson.dump(rows, file, use_decimal=True)
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return True
