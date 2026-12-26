"""Copies the app and the large files of published lessons from the website to the release "files", and writes which ones are here."""
import base64, datetime, hashlib, json, os, re, subprocess, sys, tempfile, time, urllib.error, urllib.request

SITE = "https://aralverse-studio.onrender.com/lessons/"
LARGE = 256 * 1024          # the website gives smaller files itself
LIST = "have.json"
RELEASE = "files"
SHA = re.compile(r"[0-9a-f]{64}")
TRIES = 4


def get(path):
    """Opens a file of the website. A free website that sleeps needs about a minute to wake up."""
    for left in range(TRIES - 1, -1, -1):
        try:
            return urllib.request.urlopen(SITE + path, timeout=120)
        except urllib.error.HTTPError as e:
            if e.code < 500 or not left: raise
        except (urllib.error.URLError, TimeoutError):
            if not left: raise
        time.sleep(20)


def wanted(read):
    """Name here -> (address on the website, SHA-256, size) of every file that phones need now."""
    feed = json.loads(base64.b64decode(json.loads(read("feed.json"))["payload"]))
    files, app = {}, feed.get("app")
    if app: files[app["sha256"] + ".apk"] = ("app.apk", app["sha256"], app["size"])
    for lesson in feed["lessons"]:
        if lesson["state"] != "live": continue
        for f in json.loads(read("f/" + lesson["manifest"]))["files"]:
            if f["size"] > LARGE: files[f["sha256"] + ".bin"] = ("f/" + f["sha256"], f["sha256"], f["size"])
    bad = [n for n, (_, sha, _) in files.items() if not SHA.fullmatch(sha)]
    if bad: raise ValueError(f"names that are not a SHA-256: {bad}")
    return files


def fetch(address, sha, size, into):
    digest, got = hashlib.sha256(), 0
    with get(address) as r, open(into, "wb") as out:
        while block := r.read(1 << 20):
            digest.update(block); got += len(block); out.write(block)
    if digest.hexdigest() != sha or got != size: raise OSError(f"{address} did not arrive whole")


class Release:
    def _gh(self, *args): return subprocess.run(["gh", "release", *args], check=True, capture_output=True, text=True).stdout
    def names(self):
        try: return {a["name"] for a in json.loads(self._gh("view", RELEASE, "--json", "assets"))["assets"] if a["state"] == "uploaded"}
        except subprocess.CalledProcessError as e:
            if "not found" not in e.stderr: raise
            self._gh("create", RELEASE, "--title", "Files for phones", "--notes", "The app and the large files of published lessons.")
            return set()
    def add(self, path): self._gh("upload", RELEASE, path, "--clobber")
    def remove(self, name): self._gh("delete-asset", RELEASE, name, "--yes")


def copy(release, read, fetch, before, month):
    """Returns the new list. A file that is not needed any more leaves the list first and is removed at the next look: a phone may be on its way to it."""
    need, here, missing = wanted(read), release.names(), 0
    for name in here - set(need) - set(before["files"]): release.remove(name)
    for name, (address, sha, size) in need.items():
        if name in here: continue
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, name)
            try: fetch(address, sha, size, path)
            except OSError as e:      # the storage gives no more today, or the website sleeps: the next look tries again
                print(f"::warning::{address} is not here yet: {e}"); missing += 1; continue
            release.add(path)
        here.add(name); print("copied", name, size)
    print(f"{len(need) - missing} of {len(need)} files are here")
    # The month changes the list at least once a month: GitHub stops the look after 60 days without a change.
    return {"month": month, "files": sorted(set(need) & here)}


def main():
    before = json.load(open(LIST)) if os.path.exists(LIST) else {"files": []}
    def read(path):
        with get(path) as r: return r.read()
    try: after = copy(Release(), read, fetch, before, datetime.date.today().isoformat()[:7])
    except urllib.error.URLError as e:
        print(f"::warning::The website gives nothing now: {e}"); return
    with open(LIST, "w") as f: json.dump(after, f, indent=1)


if __name__ == "__main__": sys.exit(main())
