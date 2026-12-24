"""Integra Print MCP. Streamable HTTP, stateless JSON-RPC.

The print decisions live in integra-print-studio. This process checks the
client, the network and the scope, then calls those functions.
"""
from __future__ import annotations

import hashlib
import ipaddress
import json
import os
import sys
import threading
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

STUDIO = Path(os.environ.get("INTEGRA_PRINT_HOME", Path(__file__).resolve().parents[1]))
if str(STUDIO) not in sys.path:
    sys.path.insert(0, str(STUDIO))

from studio.mcpapi import SCOPES, approve_by_client, dispatch
from studio.web import host_name, peer_address

PROTOCOL = "2025-06-18"
SESSIONS = {}
PENDING = {}
def mcp_networks():
    nets = [
        ipaddress.ip_network("127.0.0.0/8"),
        ipaddress.ip_network("::1/128"),
    ]
    extra = os.environ.get("INTEGRA_PRINT_ALLOW", "")
    for part in extra.replace(";", ",").split(","):
        part = part.strip()
        if part:
            nets.append(ipaddress.ip_network(part, strict=False))
    return nets
ALL_SCOPES = [
    "printers.read", "templates.read", "templates.write", "labels.prepare",
    "documents.search", "documents.preview", "print.prepare", "print.execute", "print.cancel",
]
RATE = {}


def load_clients() -> dict:
    path = Path(os.environ.get("PRINT_MCP_AUTH", ""))
    if not path.is_file():
        return {}
    payload = json.loads(path.read_text())
    clients = {}
    for item in payload.get("clients") or []:
        if item.get("sha256") and item.get("id"):
            clients[item["sha256"]] = item
    return clients


def tool_schema() -> list[dict]:
    def obj(props, required):
        return {"type": "object", "additionalProperties": False, "properties": props, "required": required}

    text = {"type": "string", "description": "Короткий текст на этикетке."}
    printer = {
        "type": "string",
        "pattern": "^[a-z0-9][a-z0-9-]{0,40}$",
        "description": "Идентификатор из printers_list. В комплекте есть образцы tsc-te200 и canon-mp495. Другие принтеры задаёт оператор в printers.json.",
    }
    draft = {"type": "string", "description": "Идентификатор черновика, который вернул label_create."}
    revision = {"type": "integer", "minimum": 1, "description": "Текущая версия черновика. После правки она меняется."}
    idem = {"type": "string", "maxLength": 80, "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."}
    media = {"type": "string", "enum": ["100x50", "75x120", "100×50", "75×120"], "description": "Размер этикетки в миллиметрах."}
    common = {"idempotency_key": idem}
    line_fields = {
        "text": {"type": "string", "maxLength": 500, "description": "Текст строки."},
        "size_pt": {"type": "number", "description": "Размер шрифта в пунктах."},
        "bold": {"type": "boolean"},
        "italic": {"type": "boolean"},
        "x_mm": {"type": "number"},
        "y_mm": {"type": "number"},
        "w_mm": {"type": "number"},
        "h_mm": {"type": "number"},
        "align": {"type": "string", "enum": ["left", "center", "right"]},
        "valign": {"type": "string", "enum": ["top", "middle", "bottom"]},
        "font": {"type": "string", "description": "Имя шрифта сервера, например PT Sans."},
        "autofit": {"type": "boolean"},
        "min_pt": {"type": "number"},
        "line_height": {"type": "number"},
        "padding_mm": {"type": "number"},
        "letter_spacing_mm": {"type": "number"},
        "color": {"type": "string", "enum": ["black", "white"]},
    }
    role = {
        "type": "string",
        "enum": ["primary", "secondary", "body"],
        "description": "Роль строки: primary, secondary или body. Значение title не принимается.",
    }
    layout_line = {
        "type": "object",
        "additionalProperties": False,
        "properties": {**line_fields, "role": role},
    }
    raw_line = {"type": "object", "additionalProperties": False, "properties": line_fields}
    batch_item = {
        "type": "object",
        "additionalProperties": False,
        "required": ["draft_id", "copies"],
        "properties": {
            "draft_id": {"type": "string", "description": "Черновик из label_create."},
            "revision": {"type": "integer", "minimum": 1},
            "copies": {"type": "integer", "minimum": 1, "maximum": 50},
        },
    }
    return [
        _tool("printers_list", "Принтеры из комплекта и из printers.json. Запись в списке не означает, что устройство готово печатать.", obj(common, []), True),
        _tool("printer_status", "Честный статус одного принтера. Передача в очередь не означает, что лист или этикетка вышли.", obj({"printer": printer, **common}, ["printer"]), True),
        _tool("printer_capabilities", "Разрешённые размеры, скорость, плотность и сдвиг. Произвольные команды принтера недоступны.", obj({"printer": printer, **common}, ["printer"]), True),
        _tool("media_status", "Какой рулон записан на TE200. Это записанное состояние, не измерение зазора.", obj(common, []), True),
        _tool(
            "media_set",
            "Записать рулон TE200 после сообщения владельца о физической замене. Допустимы 100x50 и 75x120. Это не показание датчика, не калибровка и не печать. Размер нового макета сам рулон не меняет. Повтор с тем же ключом не записывает состояние второй раз.",
            obj({
                "printer": {"type": "string", "enum": ["tsc-te200"], "description": "Только TSC TE200."},
                "media": {"type": "string", "enum": ["100x50", "75x120", "100×50", "75×120"], "description": "Формат, который владелец назвал установленным."},
                "idempotency_key": idem,
            }, ["printer", "media", "idempotency_key"]),
            False,
        ),
        _tool("consumables_status", "Что сервер реально знает о расходниках. Уровни картриджей и датчик ленты здесь не выдумываются.", obj(common, []), True),
        _tool("templates_list", "Общие шаблоны студии. Пустые и демонстрационные лежат на полке archive.", obj({"shelf": {"type": "string", "enum": ["work", "archive", "all"]}, **common}, []), True),
        _tool("template_get", "Один общий шаблон целиком.", obj({"template_id": {"type": "string"}, **common}, ["template_id"]), True),
        _tool("template_preview", "Точный PNG шаблона из серверного растра, не генеративная картинка.", obj({"template_id": {"type": "string"}, **common}, ["template_id"]), True),
        _tool("template_create", "Сохранить новый общий шаблон.", obj({"document": {"type": "object"}, "revision": revision, **common}, ["document"]), False),
        _tool("template_update", "Обновить общий шаблон. Нужна текущая версия.", obj({"template_id": {"type": "string"}, "document": {"type": "object"}, "revision": revision, **common}, ["template_id", "document", "revision"]), False),
        _tool(
            "label_create",
            "Создать черновик этикетки. Координаты, align, font, autofit и padding из lines применяются. Неизвестный параметр возвращает ошибку, а не молчаливый пропуск. layout с placement=center считает геометрию сервер. Не передавайте lines и layout вместе.",
            obj({
                "media": media,
                "name": {"type": "string"},
                "lines": {"type": "array", "maxItems": 12, "items": raw_line, "description": "Строки с координатами. Поле role здесь не используется."},
                "layout": {
                    "type": "object",
                    "additionalProperties": False,
                    "description": "placement=center. Роль каждой строки: primary, secondary или body.",
                    "properties": {
                        "placement": {"type": "string", "enum": ["center"]},
                        "margin_mm": {"type": "number", "minimum": 0, "maximum": 20},
                        "gap_mm": {"type": "number", "minimum": 0, "maximum": 20},
                        "lines": {"type": "array", "maxItems": 8, "items": layout_line},
                    },
                },
                **common,
            }, ["media"]),
            False,
        ),
        _tool(
            "label_layout",
            "Собрать этикетку по намерению: строки по центру безопасного поля, первая крупная роль primary, остальные secondary или body. Сервер сам считает координаты, ширину, высоту и подгоняет шрифт. Модель не вычисляет миллиметры.",
            obj({
                "media": media,
                "name": {"type": "string"},
                "placement": {"type": "string", "enum": ["center"]},
                "margin_mm": {"type": "number", "minimum": 0, "maximum": 20},
                "gap_mm": {"type": "number", "minimum": 0, "maximum": 20},
                "lines": {
                    "type": "array",
                    "maxItems": 8,
                    "items": {
                        "type": "object",
                        "properties": {
                            "text": {"type": "string"},
                            "bold": {"type": "boolean"},
                            "role": {"type": "string", "enum": ["primary", "secondary", "body"]},
                            "font": {"type": "string"},
                        },
                    },
                },
                **common,
            }, ["media", "lines"]),
            False,
        ),
        _tool(
            "label_update",
            "Изменить черновик. Операции: add_text, add_qr, add_barcode, add_logo, move (x_mm/y_mm абсолютные, dx_mm/dy_mm относительные, вместе на одной оси нельзя), style, center, align, distribute, autofit, resize, duplicate. Неизвестный параметр — ошибка. Старое разрешение на печать гасится.",
            obj({
                "draft_id": draft,
                "revision": revision,
                "operations": {
                    "type": "array",
                    "maxItems": 20,
                    "description": "Операции add_text, add_qr, add_barcode, add_logo, move, style, center, align, distribute, autofit, resize, duplicate.",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["op"],
                        "properties": {
                            "op": {"type": "string", "enum": ["add_text", "add_qr", "add_barcode", "add_logo", "move", "style", "center", "align", "distribute", "autofit", "resize", "duplicate"]},
                            **line_fields,
                            "value": {"type": "string"},
                            "corner": {"type": "string"},
                            "ecc": {"type": "string"},
                            "symbology": {"type": "string"},
                            "human": {"type": "boolean"},
                            "name": {"type": "string"},
                            "object_id": {"type": "string"},
                            "object_ids": {"type": "array", "items": {"type": "string"}},
                            "type": {"type": "string"},
                            "dx_mm": {"type": "number"},
                            "dy_mm": {"type": "number"},
                            "axis": {"type": "string"},
                            "edge": {"type": "string"},
                            "gap_mm": {"type": "number"},
                            "fill": {"type": "boolean"},
                            "copies": {"type": "integer", "minimum": 1, "maximum": 20},
                        },
                    },
                },
                "reject_overlap": {"type": "boolean", "description": "Вернуть ошибку, если после правки блоки пересекаются."},
                **common,
            }, ["draft_id", "revision", "operations"]),
            False,
        ),
        _tool("label_preview", "Показать PNG именно того макета, который можно подготовить к печати.", obj({"draft_id": draft, "revision": revision, **common}, ["draft_id", "revision"]), True),
        _tool("label_validate", "Разделить правильность макета и готовность к физической печати. Пустой макет печатать нельзя.", obj({"draft_id": draft, "revision": revision, **common}, ["draft_id", "revision"]), True),
        _tool("label_batch_prepare", "Подготовить несколько строк партии в файл задания. На принтер партия сама не уходит.", obj({"draft_id": draft, "revision": revision, "rows": {"type": "array", "maxItems": 50, "items": {"type": "object", "additionalProperties": False, "properties": {"copies": {"type": "integer", "minimum": 1, "maximum": 50}, "data": {"type": "object", "description": "Значения полей этого шаблона."}}}}, **common}, ["draft_id", "rows"]), False),
        _tool("document_search", "Поиск только по разрешённому каталогу. Если документов несколько, нужно выбрать id. Весь архив не открыт.", obj({"query": text, "kind": text, "number": text, "date": text, "counterparty": text, **common}, []), True),
        _tool("document_get_metadata", "Метаданные одного разрешённого документа.", obj({"document_id": {"type": "string"}, **common}, ["document_id"]), True),
        _tool("document_preview", "PNG одной страницы из каталога. Произвольный путь и произвольный URL не принимаются.", obj({"document_id": {"type": "string"}, "page": {"type": "integer", "minimum": 1}, **common}, ["document_id"]), True),
        _tool("document_prepare", "Подготовить выбранные страницы на Canon. Цветной режим возвращает предупреждение о неисправности и сам не печатает.", obj({"document_id": {"type": "string"}, "pages": {"type": "array", "items": {"type": "integer"}, "maxItems": 20}, "copies": {"type": "integer", "minimum": 1, "maximum": 20}, "printer": printer, "color": {"type": "boolean"}, **common}, ["document_id", "pages"]), False),
        _tool("print_prepare", "Подготовить этикетку и вернуть PNG, хеш и ссылку подтверждения. На принтер ничего не отправляется.", obj({"draft_id": draft, "revision": revision, "copies": {"type": "integer", "minimum": 1, "maximum": 50}, "printer": printer, **common}, ["draft_id", "revision"]), False),
        _tool("print_execute", "Исполнить уже подтверждённое человеком задание. confirmed=true, фраза и код из аргумента не являются согласием. Если клиент умеет elicitation, сервер показывает карточку в том же чате. Иначе остаётся резервная страница. Повтор не печатает второй раз.", obj({"print_token": {"type": "string"}, "job_id": {"type": "string"}, **common}, []), False, True),
        _tool("print_status", "Статус задания. HTTP-успех и статус очереди не подтверждают выход бумаги.", obj({"job_id": {"type": "string"}, **common}, ["job_id"]), True),
        _tool("print_cancel", "Отменить ещё не отправленное задание. Если данные уже могли уйти на устройство, повтор не создаётся.", obj({"job_id": {"type": "string"}, **common}, ["job_id"]), False, True),
        _tool("print_history", "Последние задания студии без содержимого документов.", obj(common, []), True),
        _tool(
            "document_import",
            "Import bytes the client already holds. One shot uses pdf_base64 or content_base64. A large file uses chunk_id, chunk_index, chunk_count and chunk_base64, at most 8 parts and 8 MiB. PDF, text, Markdown, HTML, PNG, JPEG, TIFF and office files are accepted. Office files become PDF only through local LibreOffice with macros disabled. The server does not open a URL or sign in to a cloud drive. JavaScript and embedded files in a PDF are rejected. sha256 is the original bytes. print_sha256 is the bytes that would be printed. source is client_bytes.",
            obj({
                "pdf_base64": {"type": "string"},
                "content_base64": {"type": "string"},
                "display_name": {"type": "string", "maxLength": 80},
                "media_type": {"type": "string", "maxLength": 120},
                "mime": {"type": "string", "maxLength": 120},
                "chunk_id": {"type": "string", "maxLength": 64},
                "chunk_index": {"type": "integer", "minimum": 0, "maximum": 7},
                "chunk_count": {"type": "integer", "minimum": 1, "maximum": 8},
                "chunk_base64": {"type": "string"},
                "title": text,
                **common,
            }, []),
            False,
        ),
        _tool(
            "document_create",
            "Build black-and-white A4 pages from the supplied text, including Cyrillic, headings, paragraphs, a simple table and page numbers. At most 20 pages. Nothing is sent to a printer.",
            obj({"text": {"type": "string", "maxLength": 8000}, "title": text, **common}, ["text"]),
            False,
        ),
        _tool("document_delete", "Delete the caller's temporary import when it has not been handed to a printer.", obj({"document_id": {"type": "string"}, **common}, ["document_id"]), False, True),
        _tool("document_import_status", "Status of an import. The operation is synchronous. There is no separate upload queue.", obj({"document_id": {"type": "string"}, **common}, ["document_id"]), True),
        _tool(
            "print_batch_create",
            "Assemble one label batch for one printer and one size. Nothing is sent to a printer.",
            obj({
                "name": text,
                "printer": {"type": "string", "enum": ["tsc-te200"]},
                "media": media,
                "items": {"type": "array", "maxItems": 12, "items": batch_item},
                **common,
            }, ["media", "items"]),
            False,
        ),
        _tool("print_batch_preview", "Preview each layout in the batch and the total number of copies. This does not print.", obj({"batch_id": {"type": "string"}, **common}, ["batch_id"]), True),
        _tool(
            "print_batch_prepare",
            "Prepare the whole batch and issue one permission. One human confirmation covers every layout. Repeating the same idempotency key does not create a second batch.",
            obj({
                "batch_id": {"type": "string"},
                "name": text,
                "printer": {"type": "string", "enum": ["tsc-te200"]},
                "media": media,
                "items": {"type": "array", "maxItems": 12, "items": batch_item},
                **common,
            }, []),
            False,
        ),
        _tool(
            "print_batch_execute",
            "Execute a batch a person has already confirmed. Copies already handed off are not printed again. Unknown delivery needs an operator decision.",
            obj({"print_token": {"type": "string"}, "batch_id": {"type": "string"}, **common}, []),
            False,
            True,
        ),
        _tool("print_batch_status", "Overall batch status and the status of each job. A queue update does not prove that paper came out.", obj({"batch_id": {"type": "string"}, **common}, ["batch_id"]), True),
        _tool("print_batch_cancel", "Cancel batch jobs that have not been handed off. Copies already sent are not repeated.", obj({"batch_id": {"type": "string"}, **common}, ["batch_id"]), False, True),
        _tool("print_batch_list", "Recent batches for this client, without layout contents.", obj(common, []), True),
        _tool(
            "print_consent_refresh",
            "Void an expired permission and issue a new one for the same jobs. The old token stops working. The server does not extend a permission without a new confirmation.",
            obj({"print_token": {"type": "string"}, "batch_id": {"type": "string"}, **common}, []),
            False,
        ),
        _tool(
            "print_physical_confirm",
            "Return the URL of a page where a person confirms that paper came out. The person types the acceptance phrase and a copy count on that page. This tool does not set owner_verified, and it does not accept a phrase, a count, or confirmed. Calling it again does not print. A queued or file status is handoff, not acceptance.",
            obj({
                "job_id": {"type": "string", "description": "One label or document job. Do not send this together with batch_id."},
                "batch_id": {"type": "string", "description": "The whole batch. Do not send this together with job_id."},
                **common,
            }, []),
            False,
        ),
    ]


def _tool(name, description, schema, read_only, destructive=False):
    return {
        "name": name,
        "description": description,
        "inputSchema": schema,
        "annotations": {
            "readOnlyHint": read_only,
            "destructiveHint": destructive,
            "idempotentHint": name in {"print_execute", "print_cancel", "printers_list", "media_set", "print_physical_confirm", "print_batch_execute"},
            "openWorldHint": False,
        },
    }


def mcp_peer_allowed(value: str) -> bool:
    """Loopback only, plus CIDRs listed in INTEGRA_PRINT_ALLOW."""
    ip = peer_address(value or "")
    return bool(ip is not None and any(ip in net for net in mcp_networks()))


def mcp_host_allowed(value: str) -> bool:
    name = host_name(value)
    return name == "localhost" or mcp_peer_allowed(name)


def bearer(header: str) -> str:
    if not header.startswith("Bearer "):
        return ""
    return header[7:].strip()


class Handler(BaseHTTPRequestHandler):
    server_version = "integra-print-mcp"

    def log_message(self, fmt, *args):
        return

    def _send(self, code: int, payload: dict | None, extra=None):
        raw = b"" if payload is None else json.dumps(payload, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if raw and self.command != "HEAD":
            self.wfile.write(raw)

    def _guard(self):
        peer = self.client_address[0]
        if not mcp_peer_allowed(peer):
            self._send(403, {"error": "MCP принимает только localhost, пока INTEGRA_PRINT_ALLOW не задан."})
            return None
        if not mcp_host_allowed(self.headers.get("Host", "")):
            self._send(403, {"error": "Имя узла не принято."})
            return None
        clients = load_clients()
        token = bearer(self.headers.get("Authorization", ""))
        digest = hashlib.sha256(token.encode()).hexdigest() if token else ""
        client = clients.get(digest)
        if not client:
            self._send(401, {"error": "Нужен действующий ключ MCP."})
            return None
        return client

    def do_GET(self):
        if self.path.split("?", 1)[0] != "/mcp":
            self._send(404, {"error": "Нет такого адреса."})
            return
        client = self._guard()
        if not client:
            return
        self._send(405, {"error": "Сервер отвечает на POST одним JSON-RPC. Поток SSE не открывается."})

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/mcp":
            self._send(404, {"error": "Нет такого адреса."})
            return
        client = self._guard()
        if not client:
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 12_000_000:
            self._send(400, {"error": "Размер запроса не принят."})
            return
        try:
            message = json.loads(self.rfile.read(length).decode())
        except (UnicodeError, json.JSONDecodeError):
            self._send(400, {"error": "Нужен один JSON-RPC объект."})
            return
        if not isinstance(message, dict):
            self._send(400, {"error": "Нужен один JSON-RPC объект."})
            return
        if "method" not in message and message.get("id") in PENDING:
            pending = PENDING[message["id"]]
            if pending.get("client_id") != client["id"]:
                self._send(403, {"error": "Чужое подтверждение не принято."})
                return
            pending["payload"] = message.get("result") if isinstance(message.get("result"), dict) else {}
            pending["event"].set()
            self._send(202, None)
            return
        self._extra = {}
        response = self._rpc(client, message)
        if response is None:
            self._send(202, None)
            return
        if isinstance(response, dict) and response.get("__sse__"):
            self._sse_elicit(response)
            return
        self._send(200, response, self._extra)

    def _rpc(self, client: dict, message: dict):
        method = message.get("method")
        msg_id = message.get("id")
        if msg_id is None and isinstance(method, str) and method.startswith("notifications/"):
            return None
        if method == "initialize":
            params = message.get("params") or {}
            version = params.get("protocolVersion") or PROTOCOL
            chosen = version if version in {"2025-06-18", "2025-03-26"} else PROTOCOL
            caps = params.get("capabilities") or {}
            sid = str(uuid.uuid4())
            SESSIONS[sid] = {"elicitation": isinstance(caps.get("elicitation"), dict)}
            self._extra["Mcp-Session-Id"] = sid
            return _result(msg_id, {
                "protocolVersion": chosen,
                "capabilities": {"tools": {"listChanged": False}, "elicitation": {}},
                "serverInfo": {"name": "integra-print", "version": "1.5.0"},
                "instructions": "The server computes layout: use label_layout or layout with placement=center. A line role is only primary, secondary or body. Show the returned PNG, the printer, the size and the copy count. Words from the user are not consent. Do not send confirmed, a code, or a phrase. print_execute does not print twice. print_physical_confirm only returns a page URL and never sets owner_verified. The human types the acceptance phrase on that page.",
            })
        if method == "tools/list":
            allowed = set(client.get("scopes") or [])
            tools = [item for item in tool_schema() if SCOPES[item["name"]] in allowed]
            return _result(msg_id, {"tools": tools})
        if method == "tools/call":
            params = message.get("params") or {}
            name = str(params.get("name") or "")
            args = params.get("arguments") or {}
            if not isinstance(args, dict):
                return _error(msg_id, -32602, "Аргументы инструмента должны быть объектом.")
            need = SCOPES.get(name)
            if need is None:
                return _error(msg_id, -32602, "Неизвестный инструмент.")
            if need not in set(client.get("scopes") or []):
                return _result(msg_id, {"content": [{"type": "text", "text": "Этому ключу не хватает полномочия " + need + "."}], "isError": True})
            if not _rate(client["id"]):
                return _result(msg_id, {"content": [{"type": "text", "text": "Слишком много запросов. Подождите минуту."}], "isError": True})
            body = dispatch(client["id"], name, args)
            if name == "print_execute" and self._wants_elicit(body):
                token = str(body.get("print_token") or body.get("job_id") or (args.get("print_token") or args.get("job_id") or ""))
                return {"__sse__": True, "msg_id": msg_id, "client_id": client["id"], "body": body, "token": token, "arguments": args}
            content = [{"type": "text", "text": json.dumps({k: v for k, v in body.items() if k != "png_base64"}, ensure_ascii=False)}]
            if body.get("png_base64"):
                content.append({"type": "image", "data": body["png_base64"], "mimeType": "image/png"})
            structured = {k: v for k, v in body.items() if k != "png_base64"}
            return _result(msg_id, {"content": content, "structuredContent": structured, "isError": not body.get("ok")})
        if method == "ping":
            return _result(msg_id, {})
        return _error(msg_id, -32601, "Метод не поддерживается.")

    def _wants_elicit(self, body: dict) -> bool:
        if os.environ.get("PRINT_MCP_ELICIT", "1") == "0":
            return False
        if not isinstance(body, dict) or body.get("status") != "AWAITING_CONFIRMATION" or body.get("sent") is not False:
            return False
        if "text/event-stream" not in (self.headers.get("Accept") or ""):
            return False
        session = SESSIONS.get(self.headers.get("Mcp-Session-Id", ""))
        return bool(session and session.get("elicitation"))

    def _sse_elicit(self, spec: dict) -> None:
        elicit_id = str(uuid.uuid4())
        box = {"event": threading.Event(), "payload": None, "client_id": spec["client_id"]}
        PENDING[elicit_id] = box
        request = {
            "jsonrpc": "2.0",
            "id": elicit_id,
            "method": "elicitation/create",
            "params": {
                "mode": "form",
                "message": "Подтвердите печать именно этого подготовленного задания. Модель не может подтвердить его сама.",
                "requestedSchema": {
                    "type": "object",
                    "properties": {
                        "approve": {
                            "type": "boolean",
                            "title": "Напечатать это задание",
                            "description": "Да — только это задание. Нет — ничего не печатать.",
                        }
                    },
                    "required": ["approve"],
                },
            },
        }
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        session_id = self.headers.get("Mcp-Session-Id", "")
        if session_id:
            self.send_header("Mcp-Session-Id", session_id)
        self.end_headers()
        self.wfile.write(b"event: message\ndata: " + json.dumps(request, ensure_ascii=False).encode() + b"\n\n")
        self.wfile.flush()
        box["event"].wait(90)
        payload = box.get("payload") or {}
        PENDING.pop(elicit_id, None)
        body = spec["body"]
        accepted = payload.get("action") == "accept" and (payload.get("content") or {}).get("approve") is True
        if accepted:
            from studio.mcpapi import data_dir
            problem = approve_by_client(data_dir(), spec["token"], spec["client_id"])
            if problem is None:
                follow = {"print_token": spec["token"]} if spec["body"].get("print_token") else {"job_id": spec["token"]}
                key = str((spec.get("arguments") or {}).get("idempotency_key") or "")
                if key:
                    follow["idempotency_key"] = key
                body = dispatch(spec["client_id"], "print_execute", follow)
        content = [{"type": "text", "text": json.dumps({k: v for k, v in body.items() if k != "png_base64"}, ensure_ascii=False)}]
        if body.get("png_base64"):
            content.append({"type": "image", "data": body["png_base64"], "mimeType": "image/png"})
        structured = {k: v for k, v in body.items() if k != "png_base64"}
        result = _result(spec["msg_id"], {"content": content, "structuredContent": structured, "isError": not body.get("ok")})
        self.wfile.write(b"event: message\ndata: " + json.dumps(result, ensure_ascii=False).encode() + b"\n\n")
        self.wfile.flush()


def _result(msg_id, result):
    return {"jsonrpc": "2.0", "id": msg_id, "result": result}


def _error(msg_id, code, message):
    return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}


def _rate(client_id: str) -> bool:
    import time
    now_s = time.time()
    bucket = [stamp for stamp in RATE.get(client_id, []) if now_s - stamp < 60]
    if len(bucket) >= 60:
        RATE[client_id] = bucket
        return False
    bucket.append(now_s)
    RATE[client_id] = bucket
    return True


def main():
    port = int(os.environ.get("PRINT_MCP_PORT", "8092"))
    bind = os.environ.get("PRINT_MCP_BIND", "").strip()
    hosts = [item.strip() for item in bind.split(",") if item.strip()] if bind else [os.environ.get("PRINT_MCP_HOST", "127.0.0.1")]
    servers = []
    for host in hosts:
        httpd = ThreadingHTTPServer((host, port), Handler)
        servers.append(httpd)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        for httpd in servers:
            httpd.shutdown()


if __name__ == "__main__":
    main()
