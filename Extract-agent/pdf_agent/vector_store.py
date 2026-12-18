import time

from pinecone import Pinecone, ServerlessSpec
from pinecone.exceptions import NotFoundException

from .config import Settings

UPSERT_BATCH = 100


class PineconeStore:
    def __init__(self, settings: Settings, dimension: int):
        if not settings.pinecone_api_key:
            raise ValueError("PINECONE_API_KEY is not set. Add it to your .env file.")
        self.settings = settings
        self.namespace = settings.pinecone_namespace
        self.pc = Pinecone(api_key=settings.pinecone_api_key)
        self._ensure_index(dimension)
        self.index = self.pc.Index(settings.pinecone_index)

    def _ensure_index(self, dimension: int) -> None:
        name = self.settings.pinecone_index
        if not self.pc.has_index(name):
            self.pc.create_index(
                name=name,
                dimension=dimension,
                metric="cosine",
                spec=ServerlessSpec(cloud=self.settings.pinecone_cloud, region=self.settings.pinecone_region),
            )
            while not self.pc.describe_index(name).status["ready"]:
                time.sleep(1)
        else:
            existing = self.pc.describe_index(name).dimension
            if existing != dimension:
                raise ValueError(
                    f"Pinecone index '{name}' has dimension {existing}, but the embedding model "
                    f"'{self.settings.embed_model}' produces {dimension}. Use a different index "
                    "name or the same embedding model the index was built with."
                )

    def upsert(self, vectors: list[dict]) -> None:
        for i in range(0, len(vectors), UPSERT_BATCH):
            self.index.upsert(vectors=vectors[i : i + UPSERT_BATCH], namespace=self.namespace)

    def query(self, vector: list[float], top_k: int = 5, doc_id: str | None = None):
        flt = {"doc_id": {"$eq": doc_id}} if doc_id else None
        result = self.index.query(
            vector=vector,
            top_k=top_k,
            include_metadata=True,
            namespace=self.namespace,
            filter=flt,
        )
        return result.matches

    def delete_document(self, doc_id: str) -> None:
        # Vector ids are prefixed with the doc id, so list by prefix and delete.
        for ids in self.index.list(prefix=f"{doc_id}-", namespace=self.namespace):
            if ids:
                self.index.delete(ids=ids, namespace=self.namespace)

    def delete_all(self) -> None:
        """Delete every vector in this app's namespace. The index and other namespaces are kept."""
        try:
            self.index.delete(delete_all=True, namespace=self.namespace)
        except NotFoundException:  # the namespace is already empty
            pass


PINECONE = "pinecone"
PGVECTOR = "pgvector"
STORE_NAMES = {PINECONE: "Pinecone", PGVECTOR: "PostgreSQL (pgvector)"}


class VectorStores:
    """The vector databases in use, written to together: Pinecone, and PostgreSQL when it is switched on.

    Every page is stored in each of them with the same ids and metadata. Questions are answered from one of them,
    `search`. `names` lists the databases connected now, in order.
    """

    def __init__(self, stores: dict, search: str = PINECONE):
        if not stores:
            raise ValueError("No vector database is connected.")
        self.stores = stores
        self.search = search if search in stores else next(iter(stores))

    @property
    def names(self) -> list[str]:
        return list(self.stores)

    def upsert(self, vectors: list[dict], only: list[str] | None = None) -> None:
        """Store the vectors in every database, or only in those named in `only`."""
        for name, store in self.stores.items():
            if only is None or name in only:
                store.upsert(vectors)

    def query(self, vector: list[float], top_k: int = 5, doc_id: str | None = None):
        return self.stores[self.search].query(vector, top_k=top_k, doc_id=doc_id)

    def delete_document(self, doc_id: str) -> None:
        for store in self.stores.values():
            store.delete_document(doc_id)

    def delete_all(self) -> None:
        for store in self.stores.values():
            store.delete_all()
