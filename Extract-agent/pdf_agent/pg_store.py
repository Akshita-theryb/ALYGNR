"""The same vectors as Pinecone, stored in PostgreSQL with the pgvector extension.

One table holds every chunk: its id (the same id as in Pinecone), the metadata Pinecone keeps, and the embedding.
Searches use cosine distance, and the score is 1 - distance, like Pinecone's cosine score.
"""

from dataclasses import dataclass

import psycopg
from pgvector.psycopg import register_vector
from psycopg import sql

from .config import Settings

HNSW_MAX_DIMENSION = 2000  # pgvector cannot build an HNSW index on longer vectors; search is then exact
METADATA = ("doc_id", "file_name", "page", "label", "chunk_index", "total_chunks", "text")


@dataclass
class Match:
    """A search result shaped like Pinecone's, so the rest of the app reads both the same way."""
    id: str
    score: float
    metadata: dict


class PgVectorStore:
    def __init__(self, settings: Settings, dimension: int):
        if not settings.pgvector_url:
            raise ValueError("PGVECTOR_URL is not set. Add it to your .env file.")
        self.url = settings.pgvector_url
        self.table = sql.Identifier(settings.pgvector_table)
        self.table_name = settings.pgvector_table
        self.dimension = dimension
        self._ensure_table()

    def _connect(self) -> psycopg.Connection:
        # A new connection per call: the app runs on several threads, and a dropped connection cannot linger.
        conn = psycopg.connect(self.url, autocommit=True, connect_timeout=10)
        register_vector(conn)
        return conn

    def _ensure_table(self) -> None:
        with psycopg.connect(self.url, autocommit=True, connect_timeout=10) as conn:
            try:
                conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
            except psycopg.Error as e:
                raise ValueError("The pgvector extension is not installed in this PostgreSQL server, or this user "
                                 f"may not enable it: {e}".strip()) from e
            register_vector(conn)
            existing = conn.execute(
                "SELECT atttypmod FROM pg_attribute WHERE attrelid = to_regclass(%s) AND attname = 'embedding'",
                (self.table_name,)).fetchone()
            if existing and existing[0] != self.dimension:
                raise ValueError(
                    f"PostgreSQL table '{self.table_name}' holds vectors of dimension {existing[0]}, but the embedding "
                    f"model produces {self.dimension}. Use a different table name (PGVECTOR_TABLE) or the embedding "
                    "model the table was built with.")
            conn.execute(sql.SQL("""
                CREATE TABLE IF NOT EXISTS {t} (
                    id           text PRIMARY KEY,
                    doc_id       text NOT NULL,
                    file_name    text NOT NULL,
                    page         integer NOT NULL,
                    label        text NOT NULL DEFAULT '',
                    chunk_index  integer NOT NULL,
                    total_chunks integer NOT NULL,
                    text         text NOT NULL,
                    embedding    vector({dim}) NOT NULL,
                    created      timestamptz NOT NULL DEFAULT now()
                )""").format(t=self.table, dim=sql.Literal(self.dimension)))
            conn.execute(sql.SQL("CREATE INDEX IF NOT EXISTS {i} ON {t} (doc_id)").format(
                i=sql.Identifier(f"{self.table_name}_doc_id_idx"), t=self.table))
            if self.dimension <= HNSW_MAX_DIMENSION:
                conn.execute(sql.SQL("CREATE INDEX IF NOT EXISTS {i} ON {t} USING hnsw (embedding vector_cosine_ops)")
                             .format(i=sql.Identifier(f"{self.table_name}_embedding_idx"), t=self.table))

    def upsert(self, vectors: list[dict]) -> None:
        if not vectors:
            return
        rows = [(v["id"], *(v["metadata"][k] for k in METADATA), v["values"]) for v in vectors]
        query = sql.SQL("""
            INSERT INTO {t} (id, doc_id, file_name, page, label, chunk_index, total_chunks, text, embedding)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector)
            ON CONFLICT (id) DO UPDATE SET
                doc_id = EXCLUDED.doc_id, file_name = EXCLUDED.file_name, page = EXCLUDED.page,
                label = EXCLUDED.label, chunk_index = EXCLUDED.chunk_index, total_chunks = EXCLUDED.total_chunks,
                text = EXCLUDED.text, embedding = EXCLUDED.embedding, created = now()""").format(t=self.table)
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            cur.executemany(query, rows)

    def query(self, vector: list[float], top_k: int = 5, doc_id: str | None = None) -> list[Match]:
        where = sql.SQL("WHERE doc_id = %(doc)s") if doc_id else sql.SQL("")
        query = sql.SQL("""
            SELECT id, 1 - (embedding <=> %(v)s::vector) AS score, {cols}
            FROM {t} {where}
            ORDER BY embedding <=> %(v)s::vector
            LIMIT %(k)s""").format(cols=sql.SQL(", ").join(map(sql.Identifier, METADATA)), t=self.table, where=where)
        with self._connect() as conn:
            rows = conn.execute(query, {"v": vector, "doc": doc_id, "k": top_k}).fetchall()
        return [Match(row[0], float(row[1]), dict(zip(METADATA, row[2:]))) for row in rows]

    def delete_document(self, doc_id: str) -> None:
        with self._connect() as conn:
            conn.execute(sql.SQL("DELETE FROM {t} WHERE doc_id = %s").format(t=self.table), (doc_id,))

    def delete_all(self) -> None:
        """Delete every row of this app's table. The table itself is kept."""
        with self._connect() as conn:
            conn.execute(sql.SQL("TRUNCATE {t}").format(t=self.table))

    def count(self, doc_id: str | None = None) -> int:
        where = sql.SQL("WHERE doc_id = %s") if doc_id else sql.SQL("")
        with self._connect() as conn:
            return conn.execute(sql.SQL("SELECT count(*) FROM {t} {w}").format(t=self.table, w=where),
                                (doc_id,) if doc_id else ()).fetchone()[0]
