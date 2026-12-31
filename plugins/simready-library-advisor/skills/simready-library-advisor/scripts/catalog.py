"""Public SimReady Central index and immutable, per-package metadata."""
from collections import defaultdict
import hashlib
import http.client
import json
import os
from pathlib import Path, PureWindowsPath
import re
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit, urlencode
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler

REPO = "NVIDIA-Omniverse/simready-central"
TREE = f"https://api.github.com/repos/{REPO}/git/trees/main?recursive=1"
RAW = f"https://raw.githubusercontent.com/{REPO}/"
HF = "https://huggingface.co/datasets/"
SPACE = "https://nvidia-simready-central.hf.space/search?"
PACKAGE = "com.nvidia.simready.packaging.json"
BOM = "com.nvidia.simready.packaging.bom.json"
ROOTS = "com.nvidia.simready.root_usds.json"
DEFAULT = "nvidia/simready-assets"
MIB = 1024**2
PART = r"[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,110}"
SHA = r"[0-9a-f]{40}"
CC = {"CC-BY-4.0": "https://creativecommons.org/licenses/by/4.0/",
      "CC0-1.0": "https://creativecommons.org/publicdomain/zero/1.0/"}


class Problem(Exception):
    pass


def require(condition, reason):
    if not condition:
        raise Problem(reason)


def safe_path(name):
    require(isinstance(name, str) and len(name) <= 220, "Invalid path length")
    for part in name.split("/"):
        require(re.fullmatch(r"[\w. +@()-]{1,125}", part, re.ASCII)
                and not part.endswith((" ", ".")) and not PureWindowsPath(part).is_reserved(),
                "Unsafe package path")
    return name


def local(base, name):
    path = base / safe_path(name)
    cursor = base
    for part in name.split("/"):
        cursor /= part
        require(not cursor.is_symlink() and not cursor.is_junction(), "Cache link rejected")
    return path


def atomic(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.close()
            os.replace(temp, path)
        finally:
            f.close()
            temp.unlink(missing_ok=True)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        dst = urlsplit(newurl)
        require(dst.scheme == "https" and dst.port in (None, 443) and not dst.username
                and (dst.hostname in {"huggingface.co", "cdn-lfs.huggingface.co"}
                     or (dst.hostname or "").endswith(".hf.co")), "Unexpected redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class Network:
    def __init__(self, offline=False):
        self.offline = offline
        self.bytes = self.requests = self.retries = 0

    def get(self, url, limit=4*MIB, sha=None):
        require(not self.offline, "Offline cache miss")
        require(url.startswith((HF, RAW, TREE, SPACE)), "Origin rejected")
        for attempt in range(3):
            try:
                self.requests += 1
                with build_opener(ProxyHandler({}), Redirects()).open(url, timeout=25) as r:
                    data = r.read(limit + 1)
                    self.bytes += len(data)
                    require(len(data) <= limit, "Response exceeds limit")
                    if sha and digest(data) != sha:
                        raise OSError("checksum")
                    return data
            except HTTPError as exc:
                if exc.code not in {408, 429, 500, 502, 503, 504} or attempt == 2:
                    raise Problem(f"Public endpoint HTTP {exc.code}") from None
            except (OSError, URLError, http.client.HTTPException):
                if attempt == 2:
                    raise Problem("Network or SHA-256 verification failed") from None
            self.retries += 1
            time.sleep(2**attempt)


def split_pin(pin):
    match = re.fullmatch(f"({PART}/{PART})/({PART})@({SHA})", pin)
    require(match, "Expected namespace/dataset/asset@40-hex-commit")
    dataset, asset, commit = match.groups()
    safe_path(dataset + "/" + asset)
    return dataset, asset, commit


def origin(pin):
    dataset, asset, commit = split_pin(pin)
    return f"{HF}{dataset}/resolve/{commit}/{asset}/"


def as_pin(url):
    match = re.fullmatch(re.escape(HF) + f"({PART}/{PART})/resolve/({SHA})/({PART})/"
                         + re.escape(PACKAGE), url)
    if match:
        dataset, commit, asset = match.groups()
        return f"{dataset}/{asset}@{commit}"


def categories(tree):
    result = defaultdict(list)

    def walk(nodes, parents):
        for node in nodes:
            if isinstance(node, dict):
                for key, children in node.items():
                    walk(children, parents + [key])
            elif isinstance(node, str) and node != "*":
                result[node].append("/".join(parents))
    walk(tree, [])
    return result


def index(net, cache, dataset, refresh=False):
    require(re.fullmatch(f"{PART}/{PART}", dataset), "Invalid dataset")
    safe_path(dataset)
    tree_path = local(cache, "catalog/tree.json") if cache else None
    if not tree_path or refresh or not tree_path.exists() or time.time() - tree_path.stat().st_mtime > 3600:
        raw = net.get(TREE)
        tree = json.loads(raw)
        require(not tree.get("truncated") and re.fullmatch(SHA, tree["sha"]), "Incomplete index")
        if tree_path:
            atomic(tree_path, raw)
    else:
        tree = json.loads(tree_path.read_bytes())
    rev = tree["sha"]
    require(re.fullmatch(SHA, rev), "Invalid index revision")
    files = {f["path"] for f in tree["tree"] if f["type"] == "blob"}
    datasets = sorted(p[12:] for p in files if p.startswith("submissions/"))
    require(dataset in datasets, "Dataset absent from official index")

    def read(key):
        if cache is None:
            return net.get(RAW + rev + "/" + key).decode("utf-8-sig")
        path = local(cache, f"catalog/{rev}/{key}")
        if not path.exists():
            atomic(path, net.get(RAW + rev + "/" + key))
        return path.read_text(encoding="utf-8-sig")

    key = "namespaces/" + dataset.split("/")[0] + ".categories.json"
    cats = categories(json.loads(read(key))) if key in files else defaultdict(list)
    lines = [s.strip() for s in read("submissions/" + dataset).splitlines() if s.strip()]
    pins = dict.fromkeys(p for url in lines if (p := as_pin(url)) and p.startswith(dataset + "/"))
    return pins, cats, {"index_commit": rev, "dataset": dataset, "category_tree": key in files,
                        "indexed": len(pins), "skipped_or_duplicate": len(lines)-len(pins),
                        "available_datasets": datasets}


def semantic(net, query):
    # Explicit opt-in. Use only identifiers, never follow a search result URL.
    body = net.get(SPACE + urlencode({"description": query, "limit": 32}))
    results = []
    for row in json.loads(body):
        match = re.match(re.escape(HF) + f"({PART}/{PART})/(?:blob|resolve)/({SHA})/({PART})/", row["url"])
        if match:
            dataset, commit, asset = match.groups()
            results.append(f"{dataset}/{asset}@{commit}")
    return results


def rank(pins, cats, query, category, hits=None):
    words = re.findall(r"\w+", query.lower().replace("_", " "))
    ranked = []
    for pin in pins:
        key = pin.split("@")[0]
        name = key.split("/")[-1].lower()
        labels = " ".join(cats.get(key, [])).lower()
        if category.lower() not in labels:
            continue
        if hits is not None:
            if pin not in hits:
                continue
            score = hits.index(pin)
        else:
            if not all(w in name or w in labels for w in words):
                continue
            score = (name != query.lower(), -sum(w in name for w in words), len(name))
        ranked.append((score, pin))
    return [pin for _, pin in sorted(ranked)]


def parse_files(bom):
    require(bom["format_version"] == "1.0" and 0 < len(bom["items"]) <= 1024, "Unsupported BOM")
    files, seen, sizes = {}, set(), {}
    for item in bom["items"]:
        name = safe_path(item["relative_path"])
        size, sha = item["size"], item["hash"]["sha256"]
        require(type(size) is int and size >= 0 and re.fullmatch("[0-9a-f]{64}", sha), "Bad BOM item")
        require(name.lower() not in seen, "Duplicate file")
        require(sizes.setdefault(sha, size) == size, "Conflicting sizes for one SHA-256")
        seen.add(name.lower())
        files[name] = (size, sha)
    return files


def is_thumbnail(name):
    path = Path(name.lower())
    if path.suffix not in {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif", ".bmp", ".tiff", ".tif"}:
        return False
    if {".thumbs", ".thumbnails", "thumbnails"}.intersection(path.parts[:-1]):
        return True
    return bool(re.fullmatch(r"(?:.*[_.-])?thumbnail(?:[_.-](?:light|dark|transparent|\d+x\d+))?",
                             path.stem))


def valid(path, size, sha):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == sha


def unique_sizes(files):
    return {sha: size for size, sha in files.values()}


def transfer_plan(folder, files):
    """One verified local copy satisfies every path with the same digest."""
    existing, missing = {}, {}
    for name, (size, sha) in files.items():
        if folder is not None and valid(path := local(folder, name), size, sha):
            existing[sha] = path
        else:
            missing[name] = (size, sha)
    needed = unique_sizes(missing)
    for sha in existing:
        needed.pop(sha, None)
    size = sum(needed.values())
    estimate = {"estimated_transfer_bytes": size,
                "estimated_transfer_mib": round(size / MIB, 2),
                "transfer_basis": "verified_cache" if folder is not None else "empty_cache",
                "transfer_files": len(needed)}
    return estimate, existing, missing


def details(net, cache, pin, listed=False):
    dataset, asset, commit = split_pin(pin)
    folder = local(cache, f"meta/{dataset}/{commit}/{asset}") if cache else None
    base = origin(pin)
    source = base + PACKAGE
    marker = local(folder, "listed.json") if folder else None
    if not listed and not (marker and marker.exists()):
        pins, _, _ = index(net, cache, dataset)
        require(pin in pins, "Pin absent from public index")
    def metadata(name, sha=None):
        if folder is None:
            return json.loads(net.get(base + name, sha=sha))
        path = local(folder, name)
        if path.is_file():
            data = path.read_bytes()
            if not sha or digest(data) == sha:
                return json.loads(data)
        data = net.get(base + name, sha=sha)
        obj = json.loads(data)
        atomic(path, data)
        return obj

    pkg = metadata(PACKAGE)
    if marker:
        signature = {"pin": pin, "package_sha256": digest((folder / PACKAGE).read_bytes())}
        if marker.exists():
            require(json.loads(marker.read_bytes()) == signature, "Cached package definition changed")
    require(pkg["format_version"] == "1.0", "Unsupported package")
    bom_hash = next((m["hash"]["sha256"] for m in pkg["metadata"] if m["name"] == BOM), None)
    require(bom_hash and re.fullmatch("[a-f0-9]{64}", bom_hash), "No verified BOM")
    files = parse_files(metadata(".metadata/" + BOM, bom_hash))
    raw_license = pkg.get("license") or "unknown"
    require(isinstance(raw_license, str), "Unrecognized license field")
    license_id = raw_license.strip().upper() if raw_license.isascii() else "UNKNOWN"
    thumbs = [n for n in files if is_thumbnail(n)]
    payload = {n: v for n, v in files.items() if n not in thumbs}
    require(payload, "Empty payload")
    if marker and not marker.exists():
        atomic(marker, json.dumps(signature).encode())
    return {
        "pin": pin, "package_id": pkg["package_id"], "source": source,
        "publisher": "NVIDIA" if dataset.startswith("nvidia/") else dataset.split("/")[0],
        "author": pkg.get("author"), "license": raw_license, "license_url": CC.get(license_id),
        "commercial_candidate": license_id in CC,
        "credit": ("Credit creator and source, retain notices, link license, indicate modifications."
                   if license_id == "CC-BY-4.0" else
                   "Preserve provenance; check third-party rights." if license_id == "CC0-1.0"
                   else "Excluded; check terms and attribution."),
        "thumbnail": base + quote(thumbs[0]) if thumbs else None,
        "bom": base + ".metadata/" + BOM, "bom_sha256": bom_hash,
        "payload_bytes": sum(v[0] for v in payload.values()),
        "unique_bytes": sum(unique_sizes(payload).values()),
        "payload_files": len(payload), "preview_files_skipped": len(thumbs),
        "dependencies": list(payload),
    }, payload


def describe(net, cache, pin, listed=False):
    """Keep transient cache estimates out of the immutable v0.1.0 receipt."""
    item, files = details(net, cache, pin, listed)
    dataset, asset, commit = split_pin(pin)
    folder = local(cache, f"assets/{dataset}/{commit}/{asset}") if cache else None
    estimate, _, _ = transfer_plan(folder, files)
    return {"pin": pin, **estimate, **item}


def search(net, cache, args):
    pins, cats, scope = index(net, cache, args.dataset, args.refresh)
    hits = semantic(net, args.query) if args.semantic else None
    matches = rank(pins, cats, args.query, args.category, hits)
    scope.pop("available_datasets")
    scope.update(matches=len(matches), semantic_hits=len(hits) if hits is not None else None)
    limit = args.limit
    chosen = matches[:limit if args.research else min(2*limit, 10)]

    def inspect(pin):
        try:
            item = describe(net, cache, pin, listed=True)
            item["categories"] = cats.get(pin.split("@")[0], [])
            if not args.research and not item["commercial_candidate"]:
                return None, "license excluded"
            return item, None
        except Problem as exc:
            return None, str(exc)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return None, "metadata unavailable or unsupported"

    rows = []
    for pin in chosen:
        rows.append(inspect(pin))
        if sum(item is not None for item, _ in rows) == limit:
            break
    failed = [{"pin": p, "reason": err} for p, (_, err) in zip(chosen, rows) if err]
    return {"scope": scope, "checked": len(rows), "excluded": failed,
            "results": [item for item, err in rows if not err][:limit]}
