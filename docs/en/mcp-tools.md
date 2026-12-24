# MCP tools

Generated from `tool_schema()` so the fields match the server.

Count: 39.

The machine-readable catalog is [docs/mcp-tools.json](../mcp-tools.json). It is built from `tool_schema()` plus [docs/mcp-tool-notes.json](../mcp-tool-notes.json). Regenerate it with `python scripts/build_mcp_catalog.py`.

The 13 tools added in 1.4.1 have English descriptions in the server: `document_import`, `document_create`, `document_delete`, `document_import_status`, `print_batch_create`, `print_batch_preview`, `print_batch_prepare`, `print_batch_execute`, `print_batch_status`, `print_batch_cancel`, `print_batch_list`, `print_consent_refresh`, `print_physical_confirm`.

## `printers_list`

List the configured printers. The list does not mean a device is ready.

Scope: `printers.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `printer_status`

Queue status for one printer. Acceptance by the queue is not paper-out.

Scope: `printers.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `printer_capabilities`

Allowed sizes and the example speed, density and shift. Arbitrary printer commands are not available.

Scope: `printers.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `media_status`

The recorded TE200 roll. Not a gap measurement.

Scope: `printers.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `media_set`

Record the roll the operator says is installed. No calibration and no print.

Scope: `labels.prepare`.

Schema:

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

Side effects: Writes the recorded roll and an audit row. Voids unused tokens for the other format. Does not call the printer.

Idempotency: Same key and same request return the stored result and do not write again. A different request with the same key is rejected.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `consumables_status`

What the server actually knows about supplies. Cartridge levels are not invented.

Scope: `printers.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `templates_list`

Shared templates. Empty and demo templates can sit on the archive shelf.

Scope: `templates.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `template_get`

One shared template.

Scope: `templates.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `template_preview`

Server raster of a template.

Scope: `templates.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `template_create`

Create a shared template. Requires templates.write.

Scope: `templates.write`.

Schema:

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

Side effects: Inserts a template.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `template_update`

Update a shared template. Requires templates.write.

Scope: `templates.write`.

Schema:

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

Side effects: Updates a template.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `label_create`

Create a draft. The requested size does not change the recorded roll.

Scope: `labels.prepare`.

Schema:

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

Side effects: Inserts a draft.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `label_layout`

Server-side placement. The client does not have to send coordinates.

Scope: `labels.prepare`.

Schema:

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

Side effects: Updates the draft and its revision.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `label_update`

Edit a draft. The revision changes. Older print tokens no longer match.

Scope: `labels.prepare`.

Schema:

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

Side effects: Updates the draft and its revision.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `label_preview`

Server PNG of the draft.

Scope: `labels.prepare`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `label_validate`

Check the draft against the recorded roll and the layout rules.

Scope: `labels.prepare`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `label_batch_prepare`

Prepare several copies or rows. Each job still needs its own confirmation.

Scope: `labels.prepare`.

Schema:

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

Side effects: Creates jobs waiting for confirmation.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `document_search`

Search the JSON catalog. Synthetic entries only, unless the operator opts in.

Scope: `documents.search`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `document_get_metadata`

Metadata for one catalog entry.

Scope: `documents.search`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `document_preview`

Preview a catalog page.

Scope: `documents.preview`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `document_prepare`

Prepare an A4 CUPS job. Does not print.

Scope: `print.prepare`.

Schema:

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

Side effects: Creates a document job waiting for confirmation.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `print_prepare`

Render, hash and issue a one-time token. Does not print.

Scope: `print.prepare`.

Schema:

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

Side effects: Creates a job and a one-time token. Does not call lp.

Idempotency: Same key and same request do not create a second job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `print_execute`

Submit the token's job once. confirmed=true is rejected.

Scope: `print.execute`.

Schema:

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

Side effects: Submits the prepared bytes once when the token matches. File transport writes a file.

Idempotency: A repeated call does not submit a second physical job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `print_status`

Stored job status. paper_out_confirmed is true only after recorded acceptance.

Scope: `print.prepare`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `print_cancel`

Cancel a job that has not been sent. A sent job is not declared cancelled on paper.

Scope: `print.cancel`.

Schema:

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

Side effects: Cancels an unsent job and expires its unused token.

Idempotency: Repeating the cancel does not create a new job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.

## `print_history`

Recent label jobs. Not proof of paper-out.

Scope: `printers.read`.

Schema:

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

Side effects: None. The call does not print and does not change the recorded roll.

Idempotency: A read can be repeated. It does not create a job.

Errors: unknown scope, a bad argument, a missing draft, a roll mismatch, a busy queue, or an expired token. The error does not start a printer.
