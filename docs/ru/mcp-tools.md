# Инструменты MCP

Собрано из `tool_schema()`, чтобы поля совпадали с сервером.

Количество: 39.

Машиночитаемый список: [docs/mcp-tools.json](../mcp-tools.json). Его собирает `python scripts/build_mcp_catalog.py` из схемы сервера и [docs/mcp-tool-notes.json](../mcp-tool-notes.json).

## `printers_list`

Назначение на английском в описании схемы ниже; краткая роль: List the configured printers. The list does not mean a device is ready.

Полномочие: `printers.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": []
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `printer_status`

Назначение на английском в описании схемы ниже; краткая роль: Queue status for one printer. Acceptance by the queue is not paper-out.

Полномочие: `printers.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "printer": {
      "type": "string",
      "enum": [
        "tsc-te200",
        "canon-mp495"
      ],
      "description": "tsc-te200 для этикеток, canon-mp495 для листов."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "printer"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `printer_capabilities`

Назначение на английском в описании схемы ниже; краткая роль: Allowed sizes and the example speed, density and shift. Arbitrary printer commands are not available.

Полномочие: `printers.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "printer": {
      "type": "string",
      "enum": [
        "tsc-te200",
        "canon-mp495"
      ],
      "description": "tsc-te200 для этикеток, canon-mp495 для листов."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "printer"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `media_status`

Назначение на английском в описании схемы ниже; краткая роль: The recorded TE200 roll. Not a gap measurement.

Полномочие: `printers.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": []
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `media_set`

Назначение на английском в описании схемы ниже; краткая роль: Record the roll the operator says is installed. No calibration and no print.

Полномочие: `labels.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "printer": {
      "type": "string",
      "enum": [
        "tsc-te200"
      ],
      "description": "Только TSC TE200."
    },
    "media": {
      "type": "string",
      "enum": [
        "100x50",
        "75x120",
        "100×50",
        "75×120"
      ],
      "description": "Формат, который владелец назвал установленным."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "printer",
    "media",
    "idempotency_key"
  ]
}
```

Побочный эффект: Записывает рулон и строку аудита. Гасит неиспользованные токены другого формата. Принтер не вызывается.

Идемпотентность: Тот же ключ и тот же запрос возвращают сохранённый результат и не записывают состояние второй раз.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `consumables_status`

Назначение на английском в описании схемы ниже; краткая роль: What the server actually knows about supplies. Cartridge levels are not invented.

Полномочие: `printers.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": []
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `templates_list`

Назначение на английском в описании схемы ниже; краткая роль: Shared templates. Empty and demo templates can sit on the archive shelf.

Полномочие: `templates.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "shelf": {
      "type": "string",
      "enum": [
        "work",
        "archive",
        "all"
      ]
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": []
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `template_get`

Назначение на английском в описании схемы ниже; краткая роль: One shared template.

Полномочие: `templates.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "template_id": {
      "type": "string"
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "template_id"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `template_preview`

Назначение на английском в описании схемы ниже; краткая роль: Server raster of a template.

Полномочие: `templates.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "template_id": {
      "type": "string"
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "template_id"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `template_create`

Назначение на английском в описании схемы ниже; краткая роль: Create a shared template. Requires templates.write.

Полномочие: `templates.write`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "document": {
      "type": "object"
    },
    "revision": {
      "type": "integer",
      "minimum": 1,
      "description": "Текущая версия черновика. После правки она меняется."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "document"
  ]
}
```

Побочный эффект: Inserts a template.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `template_update`

Назначение на английском в описании схемы ниже; краткая роль: Update a shared template. Requires templates.write.

Полномочие: `templates.write`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "template_id": {
      "type": "string"
    },
    "document": {
      "type": "object"
    },
    "revision": {
      "type": "integer",
      "minimum": 1,
      "description": "Текущая версия черновика. После правки она меняется."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "template_id",
    "document",
    "revision"
  ]
}
```

Побочный эффект: Updates a template.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `label_create`

Назначение на английском в описании схемы ниже; краткая роль: Create a draft. The requested size does not change the recorded roll.

Полномочие: `labels.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "media": {
      "type": "string",
      "enum": [
        "100x50",
        "75x120",
        "100×50",
        "75×120"
      ],
      "description": "Размер этикетки в миллиметрах."
    },
    "name": {
      "type": "string"
    },
    "lines": {
      "type": "array",
      "maxItems": 12,
      "items": {
        "type": "object"
      }
    },
    "layout": {
      "type": "object",
      "description": "placement=center, margin_mm, gap_mm, lines[{text,bold,role}]"
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "media"
  ]
}
```

Побочный эффект: Inserts a draft.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `label_layout`

Назначение на английском в описании схемы ниже; краткая роль: Server-side placement. The client does not have to send coordinates.

Полномочие: `labels.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "media": {
      "type": "string",
      "enum": [
        "100x50",
        "75x120",
        "100×50",
        "75×120"
      ],
      "description": "Размер этикетки в миллиметрах."
    },
    "name": {
      "type": "string"
    },
    "placement": {
      "type": "string",
      "enum": [
        "center"
      ]
    },
    "margin_mm": {
      "type": "number",
      "minimum": 0,
      "maximum": 20
    },
    "gap_mm": {
      "type": "number",
      "minimum": 0,
      "maximum": 20
    },
    "lines": {
      "type": "array",
      "maxItems": 8,
      "items": {
        "type": "object",
        "properties": {
          "text": {
            "type": "string"
          },
          "bold": {
            "type": "boolean"
          },
          "role": {
            "type": "string",
            "enum": [
              "primary",
              "secondary",
              "body"
            ]
          },
          "font": {
            "type": "string"
          }
        }
      }
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "media",
    "lines"
  ]
}
```

Побочный эффект: Updates the draft and its revision.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `label_update`

Назначение на английском в описании схемы ниже; краткая роль: Edit a draft. The revision changes. Older print tokens no longer match.

Полномочие: `labels.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "draft_id": {
      "type": "string",
      "description": "Идентификатор черновика, который вернул label_create."
    },
    "revision": {
      "type": "integer",
      "minimum": 1,
      "description": "Текущая версия черновика. После правки она меняется."
    },
    "operations": {
      "type": "array",
      "maxItems": 20,
      "items": {
        "type": "object"
      }
    },
    "reject_overlap": {
      "type": "boolean",
      "description": "Вернуть ошибку, если после правки блоки пересекаются."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "draft_id",
    "revision",
    "operations"
  ]
}
```

Побочный эффект: Updates the draft and its revision.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `label_preview`

Назначение на английском в описании схемы ниже; краткая роль: Server PNG of the draft.

Полномочие: `labels.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "draft_id": {
      "type": "string",
      "description": "Идентификатор черновика, который вернул label_create."
    },
    "revision": {
      "type": "integer",
      "minimum": 1,
      "description": "Текущая версия черновика. После правки она меняется."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "draft_id",
    "revision"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `label_validate`

Назначение на английском в описании схемы ниже; краткая роль: Check the draft against the recorded roll and the layout rules.

Полномочие: `labels.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "draft_id": {
      "type": "string",
      "description": "Идентификатор черновика, который вернул label_create."
    },
    "revision": {
      "type": "integer",
      "minimum": 1,
      "description": "Текущая версия черновика. После правки она меняется."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "draft_id",
    "revision"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `label_batch_prepare`

Назначение на английском в описании схемы ниже; краткая роль: Prepare several copies or rows. Each job still needs its own confirmation.

Полномочие: `labels.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "draft_id": {
      "type": "string",
      "description": "Идентификатор черновика, который вернул label_create."
    },
    "revision": {
      "type": "integer",
      "minimum": 1,
      "description": "Текущая версия черновика. После правки она меняется."
    },
    "rows": {
      "type": "array",
      "maxItems": 50
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "draft_id",
    "rows"
  ]
}
```

Побочный эффект: Creates jobs waiting for confirmation.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `document_search`

Назначение на английском в описании схемы ниже; краткая роль: Search the JSON catalog. Synthetic entries only, unless the operator opts in.

Полномочие: `documents.search`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "query": {
      "type": "string",
      "description": "Короткий текст на этикетке."
    },
    "kind": {
      "type": "string",
      "description": "Короткий текст на этикетке."
    },
    "number": {
      "type": "string",
      "description": "Короткий текст на этикетке."
    },
    "date": {
      "type": "string",
      "description": "Короткий текст на этикетке."
    },
    "counterparty": {
      "type": "string",
      "description": "Короткий текст на этикетке."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": []
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `document_get_metadata`

Назначение на английском в описании схемы ниже; краткая роль: Metadata for one catalog entry.

Полномочие: `documents.search`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "document_id": {
      "type": "string"
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "document_id"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `document_preview`

Назначение на английском в описании схемы ниже; краткая роль: Preview a catalog page.

Полномочие: `documents.preview`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "document_id": {
      "type": "string"
    },
    "page": {
      "type": "integer",
      "minimum": 1
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "document_id"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `document_prepare`

Назначение на английском в описании схемы ниже; краткая роль: Prepare an A4 CUPS job. Does not print.

Полномочие: `print.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "document_id": {
      "type": "string"
    },
    "pages": {
      "type": "array",
      "items": {
        "type": "integer"
      },
      "maxItems": 20
    },
    "copies": {
      "type": "integer",
      "minimum": 1,
      "maximum": 20
    },
    "printer": {
      "type": "string",
      "enum": [
        "tsc-te200",
        "canon-mp495"
      ],
      "description": "tsc-te200 для этикеток, canon-mp495 для листов."
    },
    "color": {
      "type": "boolean"
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "document_id",
    "pages"
  ]
}
```

Побочный эффект: Creates a document job waiting for confirmation.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `print_prepare`

Назначение на английском в описании схемы ниже; краткая роль: Render, hash and issue a one-time token. Does not print.

Полномочие: `print.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "draft_id": {
      "type": "string",
      "description": "Идентификатор черновика, который вернул label_create."
    },
    "revision": {
      "type": "integer",
      "minimum": 1,
      "description": "Текущая версия черновика. После правки она меняется."
    },
    "copies": {
      "type": "integer",
      "minimum": 1,
      "maximum": 50
    },
    "printer": {
      "type": "string",
      "enum": [
        "tsc-te200",
        "canon-mp495"
      ],
      "description": "tsc-te200 для этикеток, canon-mp495 для листов."
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "draft_id",
    "revision"
  ]
}
```

Побочный эффект: Создаёт задание и одноразовый токен. `lp` не вызывается.

Идемпотентность: Тот же ключ и тот же запрос не создают второе задание.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `print_execute`

Назначение на английском в описании схемы ниже; краткая роль: Submit the token's job once. confirmed=true is rejected.

Полномочие: `print.execute`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "print_token": {
      "type": "string"
    },
    "job_id": {
      "type": "string"
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": []
}
```

Побочный эффект: Один раз отправляет подготовленные байты, если токен совпал. Файловый транспорт пишет файл.

Идемпотентность: Повтор не отправляет второе физическое задание.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `print_status`

Назначение на английском в описании схемы ниже; краткая роль: Stored job status. paper_out_confirmed is true only after recorded acceptance.

Полномочие: `print.prepare`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "job_id": {
      "type": "string"
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "job_id"
  ]
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `print_cancel`

Назначение на английском в описании схемы ниже; краткая роль: Cancel a job that has not been sent. A sent job is not declared cancelled on paper.

Полномочие: `print.cancel`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "job_id": {
      "type": "string"
    },
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": [
    "job_id"
  ]
}
```

Побочный эффект: Отменяет неотправлённое задание и гасит его токен.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.

## `print_history`

Назначение на английском в описании схемы ниже; краткая роль: Recent label jobs. Not proof of paper-out.

Полномочие: `printers.read`.

Схема:

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "idempotency_key": {
      "type": "string",
      "maxLength": 80,
      "description": "Ключ повтора. Тот же ключ и тот же запрос не создают второе задание."
    }
  },
  "required": []
}
```

Побочный эффект: Нет. Вызов не печатает и записанный рулон не меняет.

Идемпотентность: Чтение можно повторять. Задание оно не создаёт.

Ошибки: нет полномочия, плохой аргумент, нет черновика, рулон не совпал, очередь занята или токен просрочен. Ошибка принтер не запускает.
