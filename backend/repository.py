"""Persistência provisória em JSON. Substituível por repositório SQL futuramente."""

from contextlib import contextmanager
from copy import deepcopy
from pathlib import Path
import json
import os
import tempfile
import threading

from .domain import seed_data


class DemoRepository:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.uploads = self.directory / "uploads"
        self.uploads.mkdir(exist_ok=True)
        self.path = self.directory / "demo.json"
        self.lock = threading.RLock()
        if self.path.exists():
            with self.path.open(encoding="utf-8") as handle:
                self.data = json.load(handle)
            if self.data.get("schema_version") != 1:
                raise ValueError("Versão do arquivo de demonstração não suportada.")
        else:
            self.data = seed_data()
            self.save()

    def save(self):
        descriptor, temporary = tempfile.mkstemp(dir=self.directory, prefix=".demo-", suffix=".json")
        try:
            with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
                json.dump(self.data, handle, ensure_ascii=False, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    @contextmanager
    def transaction(self):
        with self.lock:
            previous = deepcopy(self.data)
            try:
                yield self.data
                self.save()
            except Exception:
                self.data = previous
                raise

    def snapshot(self):
        with self.lock:
            return deepcopy(self.data)
