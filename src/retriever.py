import hashlib
import uuid

from .schemas import Clause


class Index:
    def __init__(self, client, path=None):
        import chromadb
        from chromadb.config import Settings

        settings = Settings(anonymized_telemetry=False)
        self.db = (
            chromadb.PersistentClient(path=path, settings=settings)
            if path
            else chromadb.EphemeralClient(settings=settings)
        )
        self.name = "policy_clauses" if path else "audit_" + uuid.uuid4().hex
        self.col = self.db.get_or_create_collection(
            self.name, embedding_function=None, metadata={"hnsw:space": "cosine"}
        )
        self.client = client

    def embed(self, items):
        return [
            r.embedding
            for r in self.client.embeddings.create(
                model="text-embedding-3-small", input=[x.text for x in items]
            ).data
        ]

    def add(self, items):
        group = hashlib.sha256(
            str([i.model_dump() for i in items]).encode()
        ).hexdigest()
        for start in range(0, len(items), 64):
            batch = items[start : start + 64]
            self.col.upsert(
                ids=[f"{group}-{start + j}" for j in range(len(batch))],
                documents=[x.text for x in batch],
                embeddings=self.embed(batch),
                metadatas=[dict(x.source.model_dump(), group=group) for x in batch],
            )
        return group

    def search(self, b, group, k):
        hits = self.col.query(
            query_embeddings=self.embed([b]), where={"group": group}, n_results=k
        )
        for text, m in zip(hits["documents"][0], hits["metadatas"][0]):
            m.pop("group")
            yield Clause(text=text, source=m)
