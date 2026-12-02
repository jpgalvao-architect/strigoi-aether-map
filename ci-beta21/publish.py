from datetime import datetime, timezone
from hashlib import file_digest
import json
import os
from pathlib import Path
from shutil import copyfile
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile

REPOSITORY = "jpgalvao-architect/strigoi-aether-map"
VERSION = "0.10.0-beta.21"
TAG = f"v{VERSION}"
SOURCE = Path(os.environ["AZP_SOURCE"])
REVISION = os.environ["AZP_REVISION"]
BUILD = Path(os.environ["AZP_BUILD"])
RELEASES = f"repos/{REPOSITORY}/releases"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=SOURCE, text=True).strip()


def gh(*args):
    return subprocess.check_output(["gh", *args], cwd=SOURCE, encoding="utf-8").strip()


def api(*args):
    return json.loads(gh("api", *args))


def digest(path):
    with path.open("rb") as handle:
        return file_digest(handle, "sha256").hexdigest()


def file_info(path):
    return {"file": path.name, "bytes": path.stat().st_size, "sha256": digest(path)}


def check_assets(release, files):
    actual = {(item["name"], item["size"], item["digest"], item["state"])
              for item in release["assets"]}
    expected = {(item["file"], item["bytes"], f"sha256:{item['sha256']}", "uploaded")
                for item in files}
    if actual != expected:
        raise RuntimeError("Release assets differ from the verified artifacts")


assert os.environ["GITHUB_REPOSITORY"] == REPOSITORY
assert git("rev-parse", "HEAD") == REVISION
assert not git("ls-remote", "origin", f"refs/tags/{TAG}")
assert not any(r["tag_name"] == TAG for r in api(RELEASES, "--method", "GET", "-f", "per_page=100"))

package = BUILD / "release"
package.mkdir()
payload = BUILD / "dist" / "StrigoiAetherMap"
setup, portable, source = (
    package / f"StrigoiAetherMap-Setup-{VERSION}.exe",
    package / f"Azphelumbra-{VERSION}-windows-x64.zip",
    package / "strigoi-aether-map-source.zip",
)
copyfile(Path(os.environ["SETUP_PATH"]), setup)
copyfile(payload / "source" / source.name, source)
with ZipFile(portable, "w", ZIP_DEFLATED, compresslevel=6) as archive:
    for path in sorted(payload.rglob("*")):
        if path.is_file():
            archive.write(path, Path("Azphelumbra") / path.relative_to(payload))
with ZipFile(portable) as archive:
    assert archive.testzip() is None
    assert {"Azphelumbra/StrigoiAetherMap.exe",
            "Azphelumbra/_internal/PySide6/Qt6OpenGL.dll",
            "Azphelumbra/source/strigoi-aether-map-source.zip"} <= set(archive.namelist())
with ZipFile(source) as archive:
    assert archive.testzip() is None
    assert VERSION.encode() in archive.read("strigoi-aether-map/app/__init__.py")

files = [file_info(path) for path in (setup, portable, source)]
manifest = package / "delivery-manifest.json"
manifest.write_text(json.dumps({
    "version": VERSION,
    "source_commit": REVISION,
    "github_release_commit": REVISION,
    "created_utc": datetime.now(timezone.utc).isoformat(),
    "installer_workflow": f"https://github.com/{REPOSITORY}/actions/runs/{os.environ['GITHUB_RUN_ID']}",
    "installer_validation": "Passed clean install, 16-page smoke, reinstall, beta.20 upgrade with locked DLL recovery, and uninstall.",
    "files": files,
}, indent=2) + "\n", encoding="utf-8")
checksums = package / "SHA256SUMS.txt"
checksums.write_text("".join(f"{file['sha256']}  {file['file']}\n" for file in files), encoding="ascii")
paths = [setup, portable, source, checksums, manifest]
all_files = files + [file_info(path) for path in (checksums, manifest)]
notes = Path(__file__).resolve().with_name("release-notes.md")

tag_ref = api(f"repos/{REPOSITORY}/git/refs", "--method", "POST",
              "-f", f"ref=refs/tags/{TAG}", "-f", f"sha={REVISION}")
assert tag_ref["ref"] == f"refs/tags/{TAG}" and tag_ref["object"]["sha"] == REVISION
print(f"Tagged source commit {REVISION}", flush=True)
print(gh("release", "create", TAG, *(str(path) for path in paths),
         "--repo", REPOSITORY, "--verify-tag", "--draft", "--prerelease", "--latest=false",
         "--title", f"Azphelumbra {VERSION}", "--notes-file", str(notes)), flush=True)

matches = [release for release in api(RELEASES, "--method", "GET", "-f", "per_page=100")
           if release["tag_name"] == TAG]
draft, = matches
assert draft["draft"] and draft["prerelease"]
check_assets(draft, all_files)
published = api(f"{RELEASES}/{draft['id']}", "--method", "PATCH",
                "-F", "draft=false", "-F", "prerelease=true", "-f", "make_latest=false")
assert published["tag_name"] == TAG and not published["draft"] and published["published_at"]
check_assets(published, all_files)
print(f"Release published and SHA-256 verified at {published['html_url']}", flush=True)
