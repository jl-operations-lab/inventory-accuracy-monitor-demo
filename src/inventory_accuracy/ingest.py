"""CSV ingestion without numeric inference (e.g. SKU 0001 must stay text)."""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, TextIO

from .models import InputRejected

CsvSource = bytes | str | Path | BinaryIO | TextIO


@dataclass(frozen=True)
class RawRow:
    line: int
    fields: dict[str, str]


@dataclass(frozen=True)
class CsvTable:
    name: str
    columns: tuple[str, ...]
    rows: tuple[RawRow, ...]
    delimiter: str
    encoding: str


def read_csv(source: CsvSource, name: str) -> CsvTable:
    """Read an uploaded byte stream or local path, explicitly identifying format."""
    try:
        if isinstance(source, (str, Path)):
            data = Path(source).read_bytes()
        elif isinstance(source, bytes):
            data = source
        else:
            data = source.read()
    except OSError as exc:
        raise InputRejected(name, "archivo", "no se pudo leer el CSV") from exc
    if isinstance(data, str):
        text, encoding = data.removeprefix("\ufeff"), "texto"
    else:
        try:
            text, encoding = data.decode("utf-8-sig"), "utf-8"
        except UnicodeDecodeError:
            try:
                text, encoding = data.decode("cp1252"), "windows-1252"
            except UnicodeDecodeError as exc:
                raise InputRejected(name, "archivo", "codificación inválida") from exc
    if "\x00" in text:
        raise InputRejected(name, "archivo", "CSV contiene bytes nulos")
    first = text.splitlines()[0] if text.splitlines() else ""
    delimiter = ";" if first.count(";") > first.count(",") else ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
    try:
        headers = tuple(c.strip() for c in next(reader, []))
        if not headers or any(not h for h in headers):
            raise InputRejected(name, "archivo", "encabezados ausentes o vacíos")
        if len(set(headers)) != len(headers):
            duplicate = next(h for h in headers if headers.count(h) > 1)
            raise InputRejected(name, duplicate, "columna repetida")
        rows: list[RawRow] = []
        while True:
            line = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            # Excel can leave blank records as empty fields separated by commas
            # or semicolons. The reader's physical line counter has already moved.
            if not any(cell.strip() for cell in cells):
                continue
            if len(cells) != len(headers):
                raise InputRejected(name, "archivo", f"fila {line}: número de campos distinto del encabezado")
            rows.append(RawRow(line, dict(zip(headers, (c.strip() for c in cells)))))
    except csv.Error as exc:
        raise InputRejected(name, "archivo", f"CSV mal formado cerca de fila {reader.line_num}") from exc
    return CsvTable(name, headers, tuple(rows), delimiter, encoding)
