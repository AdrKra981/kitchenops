-- Runs once, as the superuser, when the data volume is empty.

-- Vector similarity search (embeddings for RAG).
CREATE EXTENSION IF NOT EXISTS vector;

-- Accent-insensitive matching, e.g. supplier names like "Café Nero" vs "Cafe Nero".
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Trigram similarity: fuzzy matching of product and supplier names from invoices.
CREATE EXTENSION IF NOT EXISTS pg_trgm;
