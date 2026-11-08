"""Inspect one raw Ollama response: uv run python -m scripts.debug_raw_extraction --model MODEL."""

import argparse
from pathlib import Path

import httpx
from pydantic import ValidationError

from app.config import get_settings
from app.invoices.llm import INVOICE_SCHEMA, SYSTEM_PROMPT, _build_user_message
from app.invoices.pdf_text import extract_visible_text
from app.invoices.schema import InvoiceExtraction


DEFAULT_PDF = (
    Path(__file__).resolve().parents[3]
    / "data-gen" / "src" / "output" / "invoices" / "invoice-002.pdf"
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Repeat invoice extraction and print full responses only for failed attempts.")
    parser.add_argument("--model", default=None, help="Ollama model; defaults to the configured model.")
    parser.add_argument("--pdf", type=Path, default=DEFAULT_PDF, help="Invoice PDF; defaults to invoice-002.pdf.")
    parser.add_argument("--repeat", type=int, default=1, help="Number of sequential attempts (default: 1).")
    args = parser.parse_args(argv)
    if args.repeat < 1:
        parser.error("--repeat must be at least 1")
    settings = get_settings()
    model = settings.ollama_chat_model if args.model is None else args.model
    text, warnings = extract_visible_text(args.pdf)
    print(f"PDF: {args.pdf}")
    print(f"Model: {model}")
    for warning in warnings:
        print(f"PDF warning: {warning}")

    schema_passed = 0
    for attempt in range(1, args.repeat + 1):
        print(f"\nAttempt {attempt}/{args.repeat}", flush=True)
        response = httpx.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/chat",
            json={
                "model": model,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": _build_user_message(text)},
                ],
                "format": INVOICE_SCHEMA,
                "stream": False,
                "think": False,
                "options": {"temperature": 0, "num_ctx": settings.ollama_num_ctx},
            },
            timeout=300.0,
        )
        response.raise_for_status()
        data = response.json()
        message = data.get("message", {})
        content = message.get("content", "")
        schema_valid = True
        schema_error = None
        try:
            InvoiceExtraction.model_validate_json(content)
        except ValidationError as exc:
            schema_valid = False
            first = exc.errors(include_input=False, include_context=False, include_url=False)[0]
            location = ".".join(str(part) for part in first["loc"]) or "root"
            schema_error = f"{location} ({first['type']})"
        schema_passed += schema_valid

        eval_count = data.get("eval_count")
        eval_duration = data.get("eval_duration")
        done_reason = data.get("done_reason")
        print(f"eval_count: {eval_count}")
        print(f"done_reason: {done_reason}")
        print(f"content_length: {len(content)}")
        print(f"schema_valid: {schema_valid}")
        if schema_error:
            print(f"schema_error: {schema_error}")
        print(f"eval_duration (ns): {eval_duration}")
        if eval_count is not None and eval_duration:
            print(f"Generation speed: {eval_count * 1_000_000_000 / eval_duration:.2f} tokens/s")
        else:
            print("Generation speed: n/a (missing eval_count or missing/zero eval_duration)")

        if not schema_valid or done_reason != "stop":
            print("\nmessage.content:")
            print(content)
            if "thinking" in message:
                print("\nmessage.thinking:")
                print(message["thinking"])
        print(flush=True)

    print(f"Schema validation passed: {schema_passed}/{args.repeat}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
