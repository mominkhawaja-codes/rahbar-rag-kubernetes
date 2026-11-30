"""Restrict the indexer's Chroma interface in candidate-only mode."""

from __future__ import annotations

from typing import Any

from .config import CANDIDATE_COLLECTION


class CollectionWriteError(RuntimeError):
    """The indexer attempted to use a collection outside its write scope."""


def _check_name(name: str) -> None:
    if name != CANDIDATE_COLLECTION:
        raise CollectionWriteError(
            f"candidate-only mode rejected collection {name!r}; allowed: {CANDIDATE_COLLECTION}"
        )


class CandidateCollection:
    def __init__(self, collection: Any) -> None:
        _check_name(collection.name)
        self._collection = collection

    @property
    def metadata(self) -> Any:
        return self._collection.metadata

    def get(self, **kwargs: Any) -> Any:
        return self._collection.get(**kwargs)

    def count(self) -> int:
        return self._collection.count()

    def add(self, **kwargs: Any) -> None:
        _check_name(self._collection.name)
        self._collection.add(**kwargs)

    def upsert(self, **kwargs: Any) -> None:
        _check_name(self._collection.name)
        self._collection.upsert(**kwargs)

    def update(self, **kwargs: Any) -> None:
        _check_name(self._collection.name)
        self._collection.update(**kwargs)

    def delete(self, **kwargs: Any) -> None:
        _check_name(self._collection.name)
        self._collection.delete(**kwargs)

    def modify(self, *, name: str | None = None, metadata: Any = None) -> None:
        _check_name(self._collection.name)
        if name is not None:
            _check_name(name)
        self._collection.modify(name=name, metadata=metadata)


class CandidateClient:
    """Expose only the collection operations the indexer needs."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def get_collection(self, name: str) -> CandidateCollection:
        _check_name(name)
        return CandidateCollection(self._client.get_collection(name))

    def create_collection(self, name: str, **kwargs: Any) -> CandidateCollection:
        _check_name(name)
        return CandidateCollection(self._client.create_collection(name, **kwargs))

    def delete_collection(self, name: str) -> None:
        _check_name(name)
        self._client.delete_collection(name)
