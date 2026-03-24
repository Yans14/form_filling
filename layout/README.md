Drop legal `.docx` templates in this folder.

On app startup:

- each `.docx` is checked for a sibling `.json` schema
- if the `.json` already exists, it is reused
- if it is missing, the app extracts placeholders with `python-docx`, asks the LLM to describe them, and writes the `.json` once

Each generated schema includes placeholder metadata plus runtime keys:

- `value`
- `found`
- `confidence`
