from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
from shutil import copyfile
from subprocess import check_output, run
from tempfile import TemporaryDirectory
from zipfile import ZipFile


REPO = "jpgalvao-architect/strigoi-aether-map"
TAG = "v0.10.0-beta.20"
SOURCE = "4fda0353bd84479aa00e29930bb3cb0023819f4d"
RELEASE = 465363373
ARCHIVE_SHA256 = "4b520d7bc9c42c222da27fb292962ff6b5346fc20918cc70e06e597d8ca02531"
ASSETS = {
    "Azphelumbra-0.10.0-beta.20-windows-x64.zip": (819017595, 287876767, "6cb02c5950a09cedf136b99f4fa262e6a885ccb95cdb49d2bd3cee4a705839c1"),
    "StrigoiAetherMap-Setup-0.10.0-beta.20.exe": (819017596, 303214094, "f7cbf4d0d58485399581bb739ef0185483a4cd7fa33a715ffd95e23d1f0e01c0"),
    "strigoi-aether-map-source.zip": (819017597, 88206225, "a9e8ebd3d11509167735a5f3d7484e48a6229c909a1e43bf14ad2199d1895d8e"),
    "delivery-manifest.json": (819017599, 1260, "321188c58515da34631c2485a274ec6b2e38b1602257f7adcb75f32fd0f4cf9f"),
    "SHA256SUMS.txt": (819017600, 316, "ddec54022afe7d7ab8ab05ead1f8c30cb506d9fbeb87d4048d966b9ef8bf4f28"),
}


def read_release(*args):
    release = json.loads(check_output(["gh", "api", f"repos/{REPO}/releases/{RELEASE}", *args]))
    assert release["tag_name"] == TAG and release["prerelease"]
    observed = {
        a["name"]: (a["id"], a["size"], a["digest"], a["state"])
        for a in release["assets"]
    }
    expected = {
        name: (asset_id, size, f"sha256:{digest}", "uploaded")
        for name, (asset_id, size, digest) in ASSETS.items()
    }
    assert observed == expected, "The draft no longer contains the original validated files."
    return release


def download_verified(package, asset):
    name, (asset_id, size, digest) = asset
    path = package / name
    with path.open("wb") as output:
        run(
            ["gh", "api", "-H", "Accept: application/octet-stream",
             f"repos/{REPO}/releases/assets/{asset_id}"],
            stdout=output,
            check=True,
        )
    with path.open("rb") as file:
        assert path.stat().st_size == size and file_digest(file, "sha256").hexdigest() == digest, name
    print(f"Verified {name}", flush=True)


assert os.environ["GITHUB_REPOSITORY"] == REPO
assert check_output(["git", "rev-parse", f"refs/tags/{TAG}^{{commit}}"], text=True).strip() == SOURCE
with TemporaryDirectory(prefix="beta20-finalize-", dir=os.environ["RUNNER_TEMP"]) as temp:
    root = Path(temp)
    raw_inputs = b"".join(path.read_bytes() for path in sorted(Path("ci-beta20").glob("payload.*")))
    assert sha256(raw_inputs).hexdigest() == ARCHIVE_SHA256
    bundle = root / "pipeline.zip"
    bundle.write_bytes(raw_inputs)
    inputs = root / "inputs"
    with ZipFile(bundle) as archive:
        archive.extractall(inputs)

    package = root / "release"
    package.mkdir()
    release = read_release()
    with ThreadPoolExecutor(max_workers=3) as executor:
        list(executor.map(lambda asset: download_verified(package, asset), ASSETS.items()))

    manifest = json.loads((package / "delivery-manifest.json").read_text(encoding="utf-8"))
    assert manifest["source_commit"] == SOURCE and manifest["github_release_commit"] == SOURCE
    assert {entry["file"]: (entry["bytes"], entry["sha256"]) for entry in manifest["files"]} == {
        name: (size, digest)
        for name, (_, size, digest) in ASSETS.items()
        if name not in {"delivery-manifest.json", "SHA256SUMS.txt"}
    }

    if release["draft"]:
        release = read_release("--method", "PATCH", "-F", "draft=false", "-F", "prerelease=true",
                               "-f", "make_latest=false")
    assert not release["draft"] and release["published_at"]
    print(f"Release verified: {release['html_url']}", flush=True)

    run(["git", "switch", "--detach", SOURCE], check=True)
    for image in (inputs / "site-assets").glob("*.webp"):
        copyfile(image, Path("website/assets") / image.name)
    run(["python", str(inputs / "prepare-release-site.py"), "website", str(package), release["published_at"]],
        check=True)
    run(["node", "--check", "website/site.js"], check=True)
    run(["git", "add", "--", "website"], check=True)
    run(["git", "-c", "user.name=github-actions[bot]",
         "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
         "commit", "-m", "Publish downloads and Siege Command updates for 0.10.0-beta.20"], check=True)
    run(["git", "push", "origin", "HEAD:refs/heads/beta20-site-ready"], check=True)
