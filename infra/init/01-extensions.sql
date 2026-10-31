-- Runs once, as the superuser, when the data volume is empty.

-- Vector similarity search (embeddings for RAG).
CREATE EXTENSION IF NOT EXISTS vector;

-- Accent-insensitive matching, e.g. supplier names like "Café Nero" vs "Cafe Nero".
CREATE EXTENSION IF NOT EXISTS unaccent;

-- Trigram similarity: fuzzy matching of product and supplier names from invoices.
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Equality (=) on scalar columns such as uuid inside GiST indexes: required by EXCLUDE
-- constraints that mix = with range overlap (&&), e.g. non-overlapping supplier price periods.
CREATE EXTENSION IF NOT EXISTS btree_gist;
