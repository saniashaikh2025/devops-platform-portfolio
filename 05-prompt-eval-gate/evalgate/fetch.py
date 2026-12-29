"""python -m evalgate.fetch URL SHA256 FILE. Downloads the model and checks its checksum."""

import hashlib
import os
import sys
from pathlib import Path

import httpx


def fetch(client: httpx.Client, url: str, sha256: str, target: Path) -> None:
    digest = hashlib.sha256()
    part = target.with_suffix(".part")
    with client.stream("GET", url) as reply, part.open("wb") as out:
        reply.raise_for_status()
        for chunk in reply.iter_bytes(1 << 20):
            digest.update(chunk)
            out.write(chunk)
            # Unwritten data counts towards the container's memory limit.
            os.fdatasync(out.fileno())
    if digest.hexdigest() != sha256:
        part.unlink()
        raise SystemExit(f"checksum is {digest.hexdigest()}, expected {sha256}")
    part.rename(target)


if __name__ == "__main__":
    url, sha256, target = sys.argv[1:]
    with httpx.Client(follow_redirects=True, timeout=60) as client:
        fetch(client, url, sha256, Path(target))
    print(f"{target} is ready")
