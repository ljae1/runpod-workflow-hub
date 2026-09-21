from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import MANIFEST_DIR


@dataclass(frozen=True)
class Manifest:
    path: Path
    data: dict[str, Any]

    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def name(self) -> str:
        return self.data.get("name", self.id)


def load_manifests() -> list[Manifest]:
    manifests: list[Manifest] = []
    for path in sorted(MANIFEST_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        manifests.append(Manifest(path=path, data=data))
    return manifests


def get_manifest(pack_id: str) -> Manifest:
    for manifest in load_manifests():
        if manifest.id == pack_id:
            return manifest
    raise KeyError(pack_id)
