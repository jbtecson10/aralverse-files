"""python send_app.py <clone of aralverse-files> <apk> <code> <name> <what is new> [server.jar]
Puts a new app on GitHub in parts, waits until phones can download it there, and then lets the website tell every phone."""
import hashlib, json, os, pathlib, subprocess, sys, tempfile, time, urllib.request

SITE = "https://aralverse-studio.onrender.com"
LIST = "https://raw.githubusercontent.com/jbtecson10/aralverse-files/main/have.json"
PART = 90 * 1024 * 1024     # GitHub takes no file above 100 MB with git
WAIT_FOR_LIST = 30 * 60
SITE_LOOKS_EVERY = 6 * 60   # the website reads the list every 5 minutes


def git(folder, *args, **more):
    return subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True, text=True, **more).stdout.strip()


def push_parts(repo, apk):
    """A commit without a past on the branch "app", so that old apps do not pile up in the clone of everybody."""
    index = {**os.environ, "GIT_INDEX_FILE": str(pathlib.Path(tempfile.mkdtemp()) / "index")}
    digest, count = hashlib.sha256(), 0
    with open(apk, "rb") as f:
        while part := f.read(PART):
            digest.update(part)
            blob = subprocess.run(["git", "-C", str(repo), "hash-object", "-w", "--stdin"], input=part, check=True, capture_output=True).stdout.decode().strip()
            git(repo, "update-index", "--add", "--cacheinfo", f"100644,{blob},part{count}", env=index)
            count += 1
    commit = git(repo, "commit-tree", git(repo, "write-tree", env=index), "-m", "The app in parts")
    git(repo, "push", "-f", "origin", f"{commit}:refs/heads/app")
    return {"sha256": digest.hexdigest(), "size": os.path.getsize(apk), "parts": count, "commit": commit}


def wait_until_listed(name):
    end = time.time() + WAIT_FOR_LIST
    while time.time() < end:
        try:
            with urllib.request.urlopen(f"{LIST}?{int(time.time())}", timeout=30) as r:
                if name in json.load(r)["files"]: return
        except OSError as e: print("The list could not be read:", e)
        time.sleep(15)
    sys.exit("GitHub did not list the app in time. Nobody was told. See Actions in aralverse-files.")


def main(repo, apk, code, name, text, jar=None):
    git(repo, "pull", "-q", "--rebase")
    sent = push_parts(repo, apk)
    pathlib.Path(repo, "app.json").write_text(json.dumps(sent, indent=1) + "\n")
    git(repo, "add", "app.json")
    if git(repo, "status", "--porcelain", "app.json"):
        git(repo, "commit", "-qm", f"App {name}"); git(repo, "push", "-q", "origin", "main")
    wait_until_listed(sent["sha256"] + ".apk")
    print("On GitHub:", LIST.replace("raw.githubusercontent.com", "github.com").replace("main/have.json", f"releases/download/files/{sent['sha256']}.apk"), flush=True)
    if not jar: return
    time.sleep(SITE_LOOKS_EVERY)
    subprocess.run(["java", "-jar", jar, "--send-app", SITE, apk, code, name, text], check=True)


if __name__ == "__main__":
    if len(sys.argv) not in (6, 7): sys.exit(__doc__)
    main(*sys.argv[1:])
