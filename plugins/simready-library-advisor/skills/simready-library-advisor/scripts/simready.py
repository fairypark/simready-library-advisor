"""SimReady Library Advisor. Python 3.12+, no third-party runtime packages."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import time
from catalog import (DEFAULT, MIB, Network, Problem, ROOTS, atomic, details, digest,
                     index, local, origin, quote, require, safe_path, search, split_pin)

ALLOWED = {".usd", ".usda", ".usdc", ".png", ".exr", ".jpg", ".jpeg", ".bmp",
           ".tga", ".tif", ".tiff", ".hdr", ".mdl", ".mtlx", ".json", ".txt"}


def cache_dir(value):
    base = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".cache")
    root = Path(value or os.getenv("SIMREADY_CACHE") or base / "SimReadyAdvisor").expanduser()
    require(root.is_absolute() and not str(root).startswith(("\\\\", "//")), "Use an absolute local cache")
    root = root.resolve()
    for parent in [root, *root.parents]:
        require(not (parent / ".git").exists() and not (parent / "plugins/simready-library-advisor").exists()
                and not list(parent.glob("*.uproject")), "Keep cache outside projects")
    require(not root.is_relative_to(Path(__file__).resolve().parents[3]), "Keep cache outside plugin")
    return root


def valid(path, size, sha):
    if not path.is_file() or path.stat().st_size != size:
        return False
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest() == sha


def transfer(net, folder, base, files, verify, cap):
    require(all(Path(n).suffix.lower() in ALLOWED for n in files), "Unsupported file type")
    total = sum(size for size, _ in files.values())
    require(total <= cap, "Payload exceeds --max-mib")
    existing, missing = {}, {}
    for name, (size, sha) in files.items():
        path = local(folder, name)
        if valid(path, size, sha):
            existing[sha] = path
        else:
            missing[name] = (size, sha)
    require(not verify or not missing, f"{len(missing)} missing or corrupt files")
    folder.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(folder).free
    require(not missing or free >= sum(size for size, _ in missing.values()) + 512*MIB,
            "Insufficient disk space (512 MiB reserve)")
    copies = fetched = count = 0
    for name, (size, sha) in missing.items():
        if sha in existing:
            data = existing[sha].read_bytes()
            copies += 1
        else:
            data = net.get(base + quote(name), size, sha)
            fetched += len(data)
            count += 1
        require(len(data) == size and digest(data) == sha, "Size or digest mismatch")
        path = local(folder, name)
        atomic(path, data)
        require(valid(path, size, sha), "Write verification failed")
        existing[sha] = path
    return {"cache_hit": not missing, "reused": len(files)-len(missing), "local_copies": copies,
            "downloaded_files": count, "payload_received": fetched, "free_before": free}


def fetch(net, cache, pin, verify, cap):
    dataset, asset, commit = split_pin(pin)
    item, files = details(net, cache, pin)
    require(item["commercial_candidate"], "License excluded by MVP")
    folder = local(cache, f"assets/{dataset}/{commit}/{asset}")
    base = origin(pin)
    meta = local(cache, f"meta/{dataset}/{commit}/{asset}")

    def extra(name):
        path = local(meta, ".metadata/" + name)
        if not path.is_file():
            atomic(path, net.get(base + ".metadata/" + name, MIB))
        return path.read_bytes()

    roots = json.loads(extra(ROOTS))["entries"]
    require(isinstance(roots, list) and roots and all(safe_path(n) in files and
            Path(n).suffix.lower() in {".usd", ".usda", ".usdc"} for n in roots), "Invalid USD roots")
    license_text = extra("LICENSE.txt")
    require(license_text.strip(), "Missing license notice")
    stats = transfer(net, folder, base, files, verify, cap)
    receipt = local(meta, "receipt.json")
    record = dict(item, roots=roots, changes="None to cached payload", notice_sha256=digest(license_text))
    if verify:
        require(json.loads(receipt.read_bytes()) == record, "Receipt mismatch")
    else:
        atomic(receipt, json.dumps(record, indent=2).encode())
    return dict(stats, pin=pin, package_id=item["package_id"], license=item["license"],
                payload_bytes=item["payload_bytes"], receipt=str(receipt),
                notice=str(meta/".metadata/LICENSE.txt"), roots=[str(folder/n) for n in roots])


def run():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", help="Absolute shared directory outside repositories")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("datasets")
    s = sub.add_parser("search")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("--dataset", default=DEFAULT)
    s.add_argument("--category", default="")
    s.add_argument("--limit", type=int, choices=range(1, 6), default=3)
    s.add_argument("--research", action="store_true", help="Show excluded licenses for inspection only")
    s.add_argument("--semantic", action="store_true", help="Send only the query to NVIDIA HF Space")
    s.add_argument("--refresh", action="store_true")
    for verb in ("show", "fetch", "verify"):
        parser = sub.add_parser(verb)
        parser.add_argument("pin")
        parser.add_argument("--max-mib", type=int, default=64)
    args = p.parse_args()
    net = Network(args.command == "verify")
    cache = cache_dir(args.cache)
    start = time.monotonic()
    if args.command == "datasets":
        result = index(net, cache, DEFAULT, True)[2]
    elif args.command == "search":
        require(args.query.strip() or args.category.strip(), "Provide keywords or category")
        require(not args.semantic or args.query.strip(), "Missing semantic query")
        result = search(net, cache, args)
    elif args.command == "show":
        result = details(net, cache, args.pin)[0]
    else:
        require(1 <= args.max_mib <= 256, "Use 1..256 MiB")
        result = fetch(net, cache, args.pin, net.offline, args.max_mib*MIB)
    result["metrics"] = {"seconds": round(time.monotonic()-start, 3), "response_bytes": net.bytes,
                         "requests": net.requests, "retries": net.retries}
    print(json.dumps(result, indent=2))
    if args.command == "search" and result["checked"] and all(
            row["reason"] != "license excluded" for row in result["excluded"]) and not result["results"]:
        raise SystemExit(2)


if __name__ == "__main__":
    try:
        run()
    except Problem as exc:
        sys.exit(f"simready: {exc}")
    except (OSError, KeyError, TypeError, ValueError, AttributeError, RecursionError) as exc:
        sys.exit(f"simready: {type(exc).__name__} reading local cache or public metadata")
