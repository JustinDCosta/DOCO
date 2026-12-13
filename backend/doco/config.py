"""Settings read from the environment. Everything has a sensible local default."""
import os
from pathlib import Path


class Config:
    def __init__(self) -> None:
        self.data_dir = Path(os.getenv("DOCO_DATA", "data")).resolve()
        # "name=/path,name=/path": extra copies, ideally one per physical disk.
        self.mirrors = _parse_mirrors(os.getenv("DOCO_MIRRORS", ""))
        # On a server the library folder must carry the volume marker, as the mirrors do.
        self.require_marker = os.getenv("DOCO_REQUIRE_MARKER") == "1"
        self.ocr_langs = os.getenv("DOCO_OCR_LANGS", "eng")
        self.web_dir = Path(os.getenv("DOCO_WEB", "../frontend/dist")).resolve()
        self.public_url = os.getenv("DOCO_PUBLIC_URL", "").rstrip("/")
        self.max_upload = int(os.getenv("DOCO_MAX_UPLOAD_MB", "60")) * 1024 * 1024
        self.worker = os.getenv("DOCO_WORKER", "1") == "1"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "doco.db"

    @property
    def originals(self) -> Path:
        return self.data_dir / "originals"

    @property
    def archive(self) -> Path:
        return self.data_dir / "archive"

    @property
    def scans(self) -> Path:
        return self.data_dir / "scans"

    @property
    def previews(self) -> Path:
        return self.data_dir / "previews"

    def prepare(self) -> None:
        for d in (self.data_dir, self.originals, self.archive, self.scans, self.previews):
            d.mkdir(parents=True, exist_ok=True)


def _parse_mirrors(raw: str) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for item in filter(None, (p.strip() for p in raw.split(","))):
        name, _, path = item.partition("=")
        if path:
            out[name.strip()] = Path(path.strip())
    return out


config = Config()
