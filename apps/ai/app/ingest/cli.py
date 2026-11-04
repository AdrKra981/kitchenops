import argparse
import psycopg
import os
from pathlib import Path
from app.embeddings import embed_documents
from app.ingest.chunking import chunk_text

BATCH_SIZE = 32

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Ingest a shared (EU or country) document.")
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--scope", choices=["eu", "country"], required=True)
    parser.add_argument("--country", default=None)
    parser.add_argument("--title", required=True)
    parser.add_argument("--source-url", default=None)
    return parser.parse_args()

def validate(args: argparse.Namespace) -> None:
    if args.country:
       args.country = args.country.upper()
    if args.scope == "country" and not args.country:
        raise SystemExit("--country is required for scope=country")
    if args.scope == "eu" and args.country:
        raise SystemExit("--country is not allowed for scope=eu")
    if not args.file.is_file():
        raise SystemExit(f"File not found: {args.file}")

def prepare(path: Path) -> list[tuple[str, list[float]]]:
    chunks = chunk_text(path.read_text(encoding="utf-8"))
    if not chunks:
        raise SystemExit(f"No text in {path}")

    vectors: list[list[float]] = []
    for start in range(0, len(chunks), BATCH_SIZE):
        vectors.extend(embed_documents(chunks[start : start + BATCH_SIZE]))

    return list(zip(chunks, vectors))

def to_vector_literal(vector: list[float]) -> str:
    return "[" + ",".join(str(x) for x in vector) + "]"

def save(args: argparse.Namespace, items: list[tuple[str, list[float]]]) -> None:
    dsn = os.environ.get("SEEDER_DATABASE_URL")
    if not dsn:
        raise SystemExit("Set SEEDER_DATABASE_URL (seeder role) to run the ingest")

    with psycopg.connect(dsn) as conn:
        with conn.transaction():
            #b) replace: same scope + country + title means the same document.
            # IS NOT DISTINCT FROM: EU documents have country_code NULL, and NULL = NULL is never true  
            deleted = conn.execute(
                """
                DELETE FROM documents
                WHERE scope = %s AND country_code IS NOT DISTINCT FROM %s AND title = %s
                RETURNING id
                """,
                (args.scope, args.country, args.title),
            ).fetchall()

            document_id = conn.execute(
                "INSERT INTO documents (scope, country_code, title, source_url) VALUES (%s, %s, %s, %s) RETURNING id",
                (args.scope, args.country, args.title, args.source_url),
            ).fetchone()[0]

            with conn.cursor() as cur:
                cur.executemany(
                    "INSERT INTO document_chunks (document_id, chunk_index, content, embedding) VALUES (%s, %s, %s, %s::vector)",
                    [(document_id, i, text, to_vector_literal(vec)) for i, (text, vec) in enumerate(items)],
                )

    if deleted:
        print(f"Replaced document(s) {[str(row[0]) for row in deleted]}")
    print(f"Document {document_id}: {len(items)} chunks")

def main() -> None:
    args = parse_args()
    validate(args)
    items = prepare(args.file)
    save(args, items)


if __name__ == "__main__":
    main()