"""Structural PDF gate.

Names are read from dictionaries and from decoded object streams. Bytes inside
ordinary content streams are not treated as actions. A name is decoded, including
#HH escapes, and must match in full: /AAAAAA is a font subset, not /AA.
"""
from __future__ import annotations

import re
import zlib
from dataclasses import dataclass, field

MAX_OBJECTS = 8000
MAX_STREAMS = 2000
MAX_OBJSTM = 2_000_000
MAX_NAME = 1024
MAX_PDF_BYTES = 8 * 1024 * 1024

DANGEROUS = {
    "/JS",
    "/JavaScript",
    "/Launch",
    "/RichMedia",
    "/RichMediaContent",
    "/EmbeddedFile",
    "/EmbeddedFiles",
    "/XFA",
    "/SubmitForm",
    "/ImportData",
    "/GoToR",
    "/GoToE",
    "/Movie",
    "/Rendition",
    "/SetOCGState",
}
DANGEROUS_FOLDED = {name.casefold() for name in DANGEROUS}
_WS = b"\x00\t\n\x0c\r "
_DELIM = _WS + b"()<>[]{}/%"
_OBJ = re.compile(rb"\d+\s+\d+\s+obj\b")
_PDF_WS = b"\x00\t\n\x0c\r "
_PDF_DELIM = _PDF_WS + b"()<>[]{}/%"


class PdfGateError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class PdfInspection:
    pages: int
    names: set[str] = field(default_factory=set)
    dangerous: list[str] = field(default_factory=list)
    encrypted: bool = False


def _skip_streams(blob: bytes) -> tuple[bytes, list[bytes]]:
    """Return dictionary bytes and decoded object-stream bodies."""
    parts: list[bytes] = []
    objects: list[bytes] = []
    index = 0
    search = 0
    size = len(blob)
    streams = 0
    while True:
        found = blob.find(b"stream", search)
        if found < 0:
            parts.append(blob[index:])
            break
        if streams >= MAX_STREAMS:
            raise PdfGateError("PDF_INVALID", "PDF содержит слишком много потоков.")
        before = found > 0 and blob[found - 1] in b"\r\n \t>"
        after = blob[found + 6:found + 8]
        if not before or not (after.startswith(b"\n") or after.startswith(b"\r\n")):
            search = found + 1
            continue
        dictionary = _dictionary(blob[index:found])
        data_at = _data_offset(blob, found)
        objstm, filters, length, indirect = _stream_facts(dictionary, blob)
        if length is None:
            if indirect:
                raise PdfGateError("PDF_INVALID", "Длина потока PDF задана ссылкой и числом сразу.")
            end = _find_keyword(blob, data_at, b"endstream")
            if end < 0:
                raise PdfGateError("PDF_INVALID", "Поток PDF оборван.")
            if _hidden_object(blob, data_at, end):
                raise PdfGateError("PDF_INVALID", "Длина потока PDF прячет следующий объект.")
            parts.append(blob[index:found])
            if objstm:
                objects.append(_object_stream(filters, blob[data_at:end], strip_eol=True))
            index = end + len(b"endstream")
            search = index
            streams += 1
            continue
        data_end = data_at + length
        if length < 0 or data_end > size or not _has_endstream(blob, data_end):
            raise PdfGateError("PDF_INVALID", "Длина потока PDF не сходится.")
        if _hidden_object(blob, data_at, data_end):
            raise PdfGateError("PDF_INVALID", "Длина потока PDF прячет следующий объект.")
        parts.append(blob[index:found])
        if objstm:
            objects.append(_object_stream(filters, blob[data_at:data_end], strip_eol=False))
        index = data_end
        tail = _find_keyword(blob, index, b"endstream")
        if tail < 0 or tail > index + 16:
            raise PdfGateError("PDF_INVALID", "После потока нет endstream.")
        index = tail + len(b"endstream")
        search = index
        streams += 1
    return b"".join(parts), objects


def _dictionary(region: bytes) -> bytes:
    matches = list(_OBJ.finditer(region))
    if not matches:
        raise PdfGateError("PDF_INVALID", "Поток PDF без объекта.")
    return region[matches[-1].end():]


def _data_offset(blob: bytes, found: int) -> int:
    data_at = found + 6
    if blob[data_at:data_at + 2] == b"\r\n":
        return data_at + 2
    if blob[data_at:data_at + 1] in (b"\n", b"\r"):
        return data_at + 1
    return data_at


def _has_endstream(blob: bytes, at: int) -> bool:
    window = blob[at:at + 16]
    index = 0
    while index < len(window) and window[index] in b"\r\n \t":
        index += 1
    return window[index:index + 9] == b"endstream"


def _find_keyword(blob: bytes, start: int, word: bytes) -> int:
    pos = start
    while True:
        at = blob.find(word, pos)
        if at < 0:
            return -1
        prev_ok = at == 0 or blob[at - 1] in b"\r\n \t>"
        if prev_ok:
            return at
        pos = at + 1


def _skip_pdf_gap(blob: bytes, pos: int, end: int) -> int:
    """PDF whitespace, including NUL and form-feed, plus % comments."""
    while pos < end:
        byte = blob[pos]
        if byte in _PDF_WS:
            pos += 1
            continue
        if byte != 0x25:
            break
        pos += 1
        while pos < end and blob[pos] not in b"\n\r":
            pos += 1
    return pos


def _pdf_int(blob: bytes, pos: int, end: int) -> int | None:
    if pos < end and blob[pos] in b"+-":
        pos += 1
    if pos >= end or not 48 <= blob[pos] <= 57:
        return None
    stop = pos + 1
    while stop < end and stop - pos < 40 and 48 <= blob[stop] <= 57:
        stop += 1
    return stop


def _keyword_at(blob: bytes, pos: int, end: int, word: bytes) -> bool:
    stop = pos + len(word)
    if stop > end or blob[pos:stop] != word:
        return False
    if stop < end and blob[stop] not in _PDF_DELIM:
        return False
    return True


def _find_pdf_keyword(blob: bytes, start: int, end: int, word: bytes) -> int:
    pos = start
    while pos < end:
        at = blob.find(word, pos, end)
        if at < 0:
            return -1
        prev_ok = at == start or blob[at - 1] in _PDF_DELIM
        if prev_ok and _keyword_at(blob, at, end, word):
            return at
        pos = at + 1
    return -1


def _hidden_object(blob: bytes, data_at: int, data_end: int) -> bool:
    """A declared stream must not contain another object.

    The header may sit mid-line, after NUL or form-feed, or with a % comment
    between the object number, the generation and obj. A line-start regex
    left those objects inside the skipped span.
    """
    pos = data_at
    while pos < data_end:
        at = _find_pdf_keyword(blob, pos, data_end, b"endstream")
        if at < 0:
            break
        if _find_pdf_keyword(blob, at + 9, data_end, b"endobj") >= 0:
            return True
        pos = at + 9
    pos = data_at
    while pos < data_end:
        signed = blob[pos] in b"+-" and pos + 1 < data_end and 48 <= blob[pos + 1] <= 57
        digit = 48 <= blob[pos] <= 57
        prev_ok = pos == data_at or blob[pos - 1] not in b"0123456789+-"
        if (digit or signed) and prev_ok:
            after_num = _pdf_int(blob, pos, data_end)
            if after_num is not None:
                gap = _skip_pdf_gap(blob, after_num, data_end)
                # A sign may sit against the object number: "5+0 obj".
                # Requiring whitespace there skipped the generation and missed the header.
                after_gen = _pdf_int(blob, gap, data_end)
                if after_gen is not None:
                    word = _skip_pdf_gap(blob, after_gen, data_end)
                    if word > after_gen and _keyword_at(blob, word, data_end, b"obj"):
                        if _find_pdf_keyword(blob, word + 3, data_end, b"endobj") >= 0:
                            return True
                        # endobj may sit after this stream's endstream. The dictionary
                        # is still inside the skipped span, so a later name scan misses it.
                        brace = _skip_pdf_gap(blob, word + 3, data_end)
                        if blob[brace:brace + 2] == b"<<":
                            return True
        pos += 1
    return False


def _stream_facts(dictionary: bytes, blob: bytes) -> tuple[bool, list[str], int | None, bool]:
    tokens = _tokens(dictionary)
    lengths: list[int] = []
    indirect = False
    filters: list[str] = []
    objstm = False
    index = 0
    while index < len(tokens):
        kind, value = tokens[index]
        if kind == "name" and value.casefold() == "/objstm":
            objstm = True
        if kind == "name" and value.casefold() == "/type":
            resolved = _type_name(tokens, index + 1, blob)
            if resolved is None:
                raise PdfGateError("PDF_INVALID", "Тип потока PDF не разобран.")
            if resolved.casefold() == "/objstm":
                objstm = True
        if kind == "name" and value.casefold() == "/length":
            nxt = tokens[index + 1] if index + 1 < len(tokens) else None
            third = tokens[index + 2] if index + 2 < len(tokens) else None
            fourth = tokens[index + 3] if index + 3 < len(tokens) else None
            if (
                nxt and nxt[0] == "number"
                and third and third[0] == "number"
                and fourth and fourth[0] == "word" and fourth[1] == "R"
            ):
                indirect = True
            elif nxt and nxt[0] == "number" and isinstance(nxt[1], int):
                lengths.append(nxt[1])
            else:
                indirect = True
        if kind == "name" and value.casefold() == "/filter":
            filters.extend(_filter_names(tokens, index + 1))
        index += 1
    unique = set(lengths)
    if len(unique) > 1:
        raise PdfGateError("PDF_INVALID", "В потоке PDF несколько разных длин.")
    if indirect and unique:
        raise PdfGateError("PDF_INVALID", "Длина потока PDF задана ссылкой и числом сразу.")
    length = lengths[-1] if lengths else None
    if _has_object_stream_keys(tokens):
        objstm = True
    if objstm:
        _reject_predictor(tokens)
    if objstm and not filters:
        raise PdfGateError("PDF_INVALID", "Поток объектов PDF без фильтра не принимается.")
    return objstm, filters, length, indirect


def _type_name(tokens: list[tuple[str, object]], start: int, blob: bytes) -> str | None:
    if start >= len(tokens):
        return None
    kind, value = tokens[start]
    if kind == "name":
        return str(value)
    third = tokens[start + 1] if start + 1 < len(tokens) else None
    fourth = tokens[start + 2] if start + 2 < len(tokens) else None
    if not (kind == "number" and third and third[0] == "number" and fourth and fourth[0] == "word" and fourth[1] == "R"):
        return None
    return _lookup_object_name(blob, int(value), int(third[1]))


def _lookup_object_name(blob: bytes, number: int, generation: int) -> str | None:
    needle = f"{number} {generation} obj".encode("ascii")
    pos = 0
    while True:
        at = blob.find(needle, pos)
        if at < 0:
            return None
        if at == 0 or blob[at - 1] in b"\r\n \t":
            break
        pos = at + 1
    kind, value, index = _one_token(blob, at + len(needle))
    if kind == "name":
        return str(value)
    if not (kind == "word" and value == "<<"):
        return None
    window = blob[index:index + 4000]
    inner = _tokens(window)
    depth = 1
    cursor = 0
    while cursor < len(inner) and depth:
        item = inner[cursor]
        if item[0] == "word" and item[1] == "<<":
            depth += 1
        elif item[0] == "word" and item[1] == ">>":
            depth -= 1
        elif depth == 1 and item[0] == "name" and str(item[1]).casefold() == "/type":
            nxt = inner[cursor + 1] if cursor + 1 < len(inner) else None
            if nxt and nxt[0] == "name":
                return str(nxt[1])
            return None
        cursor += 1
    return None


def _has_object_stream_keys(tokens: list[tuple[str, object]]) -> bool:
    has_count = has_first = False
    for index, (kind, value) in enumerate(tokens):
        nxt = tokens[index + 1] if index + 1 < len(tokens) else None
        if kind == "name" and value == "/N" and nxt and nxt[0] == "number" and isinstance(nxt[1], int):
            has_count = True
        if kind == "name" and value == "/First" and nxt and nxt[0] == "number" and isinstance(nxt[1], int):
            has_first = True
    return has_count and has_first


def _reject_predictor(tokens: list[tuple[str, object]]) -> None:
    for index, (kind, value) in enumerate(tokens):
        if not (kind == "name" and str(value).casefold() == "/decodeparms"):
            continue
        nxt = tokens[index + 1] if index + 1 < len(tokens) else None
        if nxt and nxt[0] == "name" and str(nxt[1]).casefold() == "/null":
            continue
        if not nxt or not (nxt[0] == "word" and nxt[1] == "<<"):
            raise PdfGateError("PDF_INVALID", "Параметры фильтра потока объектов не разбираются.")
        depth = 1
        cursor = index + 2
        while cursor < len(tokens) and depth:
            item = tokens[cursor]
            if item[0] == "word" and item[1] == "<<":
                depth += 1
            elif item[0] == "word" and item[1] == ">>":
                depth -= 1
            elif depth == 1 and item[0] == "name" and str(item[1]).casefold() == "/predictor":
                number = tokens[cursor + 1] if cursor + 1 < len(tokens) else None
                if not number or number[0] != "number" or number[1] != 1:
                    raise PdfGateError("PDF_INVALID", "Параметры фильтра потока объектов не поддерживаются.")
            cursor += 1
        if depth:
            raise PdfGateError("PDF_INVALID", "Параметры фильтра потока объектов не разбираются.")


def _filter_names(tokens: list[tuple[str, object]], start: int) -> list[str]:
    if start >= len(tokens):
        raise PdfGateError("PDF_INVALID", "Фильтр потока PDF не указан.")
    kind, value = tokens[start]
    if kind == "name":
        return [str(value)]
    if kind == "word" and value == "[":
        found = []
        cursor = start + 1
        while cursor < len(tokens) and not (tokens[cursor][0] == "word" and tokens[cursor][1] == "]"):
            if tokens[cursor][0] == "name":
                found.append(str(tokens[cursor][1]))
            cursor += 1
        if not found:
            raise PdfGateError("PDF_INVALID", "Фильтр потока PDF не указан.")
        return found
    raise PdfGateError("PDF_INVALID", "Фильтр потока PDF не разбирается.")


def _object_stream(filters: list[str], payload: bytes, strip_eol: bool) -> bytes:
    raw = payload
    if strip_eol:
        if raw.endswith(b"\r\n"):
            raw = raw[:-2]
        elif raw.endswith(b"\n") or raw.endswith(b"\r"):
            raw = raw[:-1]
    for name in filters:
        folded = name.casefold()
        if folded == "/flatedecode":
            raw = _inflate(raw)
        elif folded == "/asciihexdecode":
            raw = _asciihex(raw)
        else:
            raise PdfGateError("PDF_INVALID", "Фильтр потока объектов PDF не поддерживается.")
    if len(raw) > MAX_OBJSTM:
        raise PdfGateError("PDF_INVALID", "Поток объектов PDF слишком большой.")
    return raw


def _inflate(raw: bytes) -> bytes:
    decoder = zlib.decompressobj()
    out = bytearray()
    pending = raw
    try:
        while pending and not decoder.eof:
            piece = decoder.decompress(pending, MAX_OBJSTM - len(out) + 1)
            out += piece
            if len(out) > MAX_OBJSTM:
                raise PdfGateError("PDF_INVALID", "Поток объектов PDF слишком большой.")
            pending = decoder.unconsumed_tail
            if not pending and not decoder.eof:
                break
        if not decoder.eof:
            raise PdfGateError("PDF_INVALID", "Поток объектов PDF не читается.")
    except zlib.error as exc:
        raise PdfGateError("PDF_INVALID", "Поток объектов PDF не читается.") from exc
    return bytes(out)


def _asciihex(raw: bytes) -> bytes:
    out = bytearray()
    nibbles: list[str] = []
    for byte in raw:
        if byte == 0x3E:
            break
        if byte in b"\x00\t\n\x0c\r ":
            continue
        char = chr(byte)
        if char not in "0123456789abcdefABCDEF":
            raise PdfGateError("PDF_INVALID", "Поток объектов PDF не читается.")
        nibbles.append(char)
        if len(nibbles) == 2:
            out.append(int("".join(nibbles), 16))
            nibbles = []
            if len(out) > MAX_OBJSTM:
                raise PdfGateError("PDF_INVALID", "Поток объектов PDF слишком большой.")
    if nibbles:
        out.append(int(nibbles[0] + "0", 16))
    return bytes(out)


def _tokens(blob: bytes) -> list[tuple[str, object]]:
    found: list[tuple[str, object]] = []
    index = 0
    size = len(blob)
    while index < size:
        kind, value, index = _one_token(blob, index)
        if kind:
            found.append((kind, value))
    return found


def _names(blob: bytes) -> list[str]:
    found: list[str] = []
    index = 0
    size = len(blob)
    while index < size:
        kind, value, index = _one_token(blob, index)
        if kind == "name":
            found.append(str(value))
            if len(found) > MAX_OBJECTS:
                raise PdfGateError("PDF_INVALID", "В PDF слишком много имён.")
    return found


def _one_token(blob: bytes, index: int) -> tuple[str, object, int]:
    size = len(blob)
    while index < size and blob[index] in _WS:
        index += 1
    if index >= size:
        return "", None, index
    byte = blob[index]
    if byte == 0x25:
        end = blob.find(b"\n", index)
        return "", None, size if end < 0 else end + 1
    if byte == 0x28:
        return "", None, _skip_literal(blob, index)
    if byte == 0x3C:
        if index + 1 < size and blob[index + 1] == 0x3C:
            return "word", "<<", index + 2
        return "", None, _skip_hex(blob, index)
    if byte == 0x3E and index + 1 < size and blob[index + 1] == 0x3E:
        return "word", ">>", index + 2
    if byte in b"[]{}>":
        return "word", chr(byte), index + 1
    if byte == 0x2F:
        name, index = _read_name(blob, index)
        return "name", name, index
    if byte in b"+-.0123456789":
        return _read_number(blob, index)
    start = index
    while index < size and blob[index] not in _DELIM:
        index += 1
    return "word", blob[start:index].decode("latin-1"), index


def _read_name(blob: bytes, index: int) -> tuple[str, int]:
    index += 1
    size = len(blob)
    chars = bytearray()
    while index < size and blob[index] not in _DELIM:
        if blob[index] == 0x23:
            pair = blob[index + 1:index + 3]
            if len(pair) != 2 or any(chr(item) not in "0123456789abcdefABCDEF" for item in pair):
                raise PdfGateError("PDF_INVALID", "Имя PDF записано с обрывом.")
            chars.append(int(pair, 16))
            index += 3
        else:
            chars.append(blob[index])
            index += 1
        if len(chars) > MAX_NAME:
            raise PdfGateError("PDF_INVALID", "Имя PDF слишком длинное.")
    if not chars:
        raise PdfGateError("PDF_INVALID", "Пустое имя PDF.")
    return "/" + chars.decode("latin-1"), index


def _read_number(blob: bytes, index: int) -> tuple[str, object, int]:
    start = index
    size = len(blob)
    index += 1
    while index < size and chr(blob[index]) in "0123456789.":
        index += 1
    text = blob[start:index].decode("ascii", "ignore")
    if text in {"+", "-", ".", "+.", "-."} or text.count(".") > 1:
        raise PdfGateError("PDF_INVALID", "Число PDF не разбирается.")
    if "." in text:
        return "number", float(text), index
    return "number", int(text), index


def _skip_literal(blob: bytes, index: int) -> int:
    index += 1
    depth = 1
    size = len(blob)
    while index < size and depth:
        byte = blob[index]
        if byte == 0x5C:
            index += 2
            continue
        if byte == 0x28:
            depth += 1
        elif byte == 0x29:
            depth -= 1
        index += 1
    if depth:
        raise PdfGateError("PDF_INVALID", "Строка PDF оборвана.")
    return index


def _skip_hex(blob: bytes, index: int) -> int:
    end = blob.find(b">", index + 1)
    if end < 0:
        raise PdfGateError("PDF_INVALID", "Шестнадцатеричная строка PDF оборвана.")
    return end + 1


def _page_count(names: list[str]) -> int:
    return sum(1 for left, right in zip(names, names[1:]) if left == "/Type" and right == "/Page")


def inspect_pdf(blob: bytes) -> PdfInspection:
    if not blob.startswith(b"%PDF-"):
        raise PdfGateError("PDF_INVALID", "Файл не является PDF.")
    outside, nested = _skip_streams(blob)
    names = _names(outside)
    for body in nested:
        names.extend(_names(body))
    if len(names) > MAX_OBJECTS:
        raise PdfGateError("PDF_INVALID", "В PDF слишком много имён.")
    dangerous = sorted({name for name in names if name.casefold() in DANGEROUS_FOLDED})
    encrypted = any(name.casefold() == "/encrypt" for name in names)
    return PdfInspection(
        pages=_page_count(names),
        names=set(names),
        dangerous=dangerous,
        encrypted=encrypted,
    )


def legacy_byte_hits(blob: bytes) -> list[str]:
    """Old whole-file substring hits. Diagnostic only; it does not decide."""
    folded = blob.lower()
    tokens = (
        b"/javascript", b"/js", b"/launch", b"/openaction", b"/aa",
        b"/embeddedfile", b"/richmedia", b"/submitform", b"/encrypt",
    )
    return [token.decode("ascii") for token in tokens if token in folded]
