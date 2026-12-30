#!/usr/bin/env python3
"""Computer Wisdom CI-FIRST v0.1: deterministic static build and independent live parity.
Python stdlib only. No normalization, signing or evidence adjudication.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import re
import sys
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "bbp-pages-output"
BASE_URL = "https://press.jsonwisdom.com"
STATE_IDS = ("MN", "NY")
PREFIX = b"CW-STATE-LEAF-v0.1\0"
NODE_PREFIX = b"CW-MERKLE-NODE-v0.1\0"

def fail(message):
    raise SystemExit("CI_FIRST_FAIL " + message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"), allow_nan=False).encode("utf-8")

def verified_sources():
    docs = []
    for path in ("proof/site.json", "proof/states/MN.json", "proof/states/NY.json"):
        spec = json.loads((ROOT / path).read_text(encoding="utf-8"))
        source = ROOT / spec["source_path"]
        actual = sha(source.read_bytes())
        expected = spec["source_sha256"]
        if actual != expected:
            fail(f"{path} source SHA-256 mismatch expected={expected} actual={actual}")
        if spec.get("witness_signature") is not None:
            fail(f"{path} witness signature requires independent verification; not configured")
        if path.startswith("proof/states/"):
            state = Path(path).stem
            if spec.get("state") != state or spec.get("schema") != "cw-state-proof-v0.1":
                fail(f"{path} state/schema mismatch")
            if spec.get("evidence_status") not in ("HOLD", "UNKNOWN", "FAIL"):
                fail(f"{path} unsupported evidence claim (unsigned)")
            if spec.get("public_path") != f"/states/{state.lower()}/":
                fail(f"{path} public route mismatch")
        else:
            if spec.get("schema") != "cw-site-proof-v0.1" or spec.get("public_path") != "/":
                fail("Site manifest mismatch")
        docs.append((spec, source))
    if sorted(spec["state"] for spec, _ in docs if "state" in spec) != list(STATE_IDS):
        fail("state membership mismatch")
    return docs

def merkle_receipt(docs):
    leaves = []
    for spec, _ in docs:
        if "state" in spec:
            leaves.append((spec["state"], hashlib.sha256(PREFIX + canonical(spec)).digest()))
    leaves.sort(key=lambda x: x[0])
    level = [x[1] for x in leaves]
    while len(level) > 1:
        if len(level) % 2:
            level.append(level[-1])
        level = [hashlib.sha256(NODE_PREFIX + level[i] + level[i+1]).digest()
                 for i in range(0, len(level), 2)]
    return {"schema":"cw-merkle-preview-v0.1","states":[{"state":s,"leaf_sha256":h.hex()} for s,h in leaves],
            "root_sha256":level[0].hex(),"signature_status":"UNSIGNED_HOLD",
            "canonicalization":"Python json.dumps(sort_keys=True,ensure_ascii=False,separators,allow_nan=False) UTF-8",
            "purpose":"Integrity commitment only; no source authenticity or wrongdoing finding"}

def build_editorials(root, out):
    """Publish pinned editorial bytes, without promoting unresolved facts."""
    for receipt in sorted((root / "proof/editorials").glob("*.json")):
        slug = receipt.stem
        spec = json.loads(receipt.read_text(encoding="utf-8"))
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
            fail("Invalid editorial slug")
        if (spec.get("schema"), spec.get("case"), spec.get("authority"), spec.get("evidence_status")) != ("CW_EDITORIAL_PROOF_V1", slug, False, "UNSIGNED_HOLD"):
            fail("Invalid editorial manifest")
        unknowns = spec.get("unknowns")
        required = {"earliest_intrusion", "proven_exfiltration", "actual_losses", "hosting_vendor", "revenue_work_order_value", "swift_actual_payments", "notification_decision_authority", "subcontractors", "data_jurisdiction", "incident_cause"}
        if not isinstance(unknowns, dict) or not required.issubset(unknowns) or any(v is not None for v in unknowns.values()):
            fail("Editorial NULL register changed")
        routes = {"BLACK_BAR": ("investigations", ""), "GARBAGE": ("garbage", "-satire")}
        seen = set()
        for page in spec["pages"]:
            lane = page["lane"]
            if lane not in routes or lane in seen:
                fail("Editorial lane mismatch")
            seen.add(lane)
            route, suffix = routes[lane]
            source_path = f"site/editorials/{slug}{suffix}.html"
            public_path = f"/{route}/{slug}/"
            if page["source_path"] != source_path or page["public_path"] != public_path:
                fail("Editorial path mismatch")
            source = root / source_path
            data = source.read_bytes()
            if sha(data) != page["sha256"]:
                fail("Editorial SHA-256 mismatch: " + source_path)
            dest = out / public_path.lstrip("/") / "index.html"
            if dest.exists():
                fail("Editorial route collision")
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        if seen != set(routes):
            fail("Editorial lanes incomplete")
        dest = out / "proof/editorials" / receipt.name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(receipt, dest)
        print("EDITORIALS_BUILD_PASS", slug, len(seen), sha(receipt.read_bytes()))

        # A share page is optional and must have its own pin for this editorial.
        share = root / "proof/shares" / receipt.name
        if share.is_file():
            info = json.loads(share.read_bytes())
            path = f"site/blackbarpress/share/{slug}.html"
            route = f"/share/{slug}/"
            if (info.get("case") != slug or info.get("source_path") != path
                    or info.get("public_path") != route or info.get("authority") is not False
                    or info.get("evidence_status") != "UNSIGNED_HOLD"):
                fail("Invalid share receipt: " + slug)
            body = (root / path).read_bytes()
            if sha(body) != info.get("sha256"):
                fail("Share SHA-256 mismatch: " + slug)
            page_out = out / "share" / slug / "index.html"
            proof_out = out / "proof/shares" / receipt.name
            if page_out.exists() or proof_out.exists():
                fail("Share route collision: " + slug)
            page_out.parent.mkdir(parents=True, exist_ok=True)
            proof_out.parent.mkdir(parents=True, exist_ok=True)
            page_out.write_bytes(body)
            shutil.copyfile(share, proof_out)
            print("SHARE_BUILD_PASS", route, sha(body))


def build_editorial_index(root,out):
    import html
    from html.parser import HTMLParser

    class Title(HTMLParser):
        active=False
        value=""
        def handle_starttag(self,tag,attrs):
            if tag=="title": self.active=True
        def handle_endtag(self,tag):
            if tag=="title": self.active=False
        def handle_data(self,data):
            if self.active: self.value+=data

    groups={"BLACK_BAR":[],"GARBAGE":[]}
    for f in sorted((root/"proof/editorials").glob("*.json")):
        for page in json.loads(f.read_bytes())["pages"]:
            t=Title()
            t.feed((root/page["source_path"]).read_text(encoding="utf-8"))
            groups[page["lane"]].append(
                '<li><a href="'+html.escape(page["public_path"],quote=True)
                +'">'+html.escape(t.value or f.stem)+'</a></li>')
    for lane,route in [("BLACK_BAR","investigations"),("GARBAGE","garbage")]:
        dest=out/route/"index.html"
        if dest.exists(): fail("Index collision")
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(('<!doctype html><meta charset="utf-8">'
            '<h1>'+lane.replace("_"," ")+'</h1><ul>'
            +''.join(groups[lane])+'</ul>').encode())


def continuity_gate(policy, homepage, digest):
    if policy.get("girls_first") is not True or policy.get("joy_required") is not True:
        fail("Girls First / JOY required")
    if policy.get("public_pii") is not False or policy.get("authority") is not False:
        fail("Privacy / authority violation")
    if policy.get("hex64") != "^[0-9a-f]{64}$" or not re.fullmatch(r"[0-9a-f]{64}", digest):
        fail("Invalid HEX64")
    if 'href="/press-runs/"' not in homepage:
        fail("Archive route missing")

def verify_continuity():
    policy = json.loads((ROOT / "proof/continuity.json").read_bytes())
    spec = json.loads((ROOT / "proof/site.json").read_bytes())
    homepage = (ROOT / spec["source_path"]).read_bytes()
    continuity_gate(policy, homepage.decode("utf-8"), spec["source_sha256"])
    if sha(homepage) != spec["source_sha256"]:
        fail("Homepage checksum mismatch")
    if policy.get("approved_family_assets") is not None:
        fail("Family asset approval verification not configured")
    print("CONTINUITY_GATE_PASS; family assets HOLD")

def build():
    verify_continuity()
    docs = verified_sources()
    if OUT.exists():
        shutil.rmtree(OUT)
    for spec, source in docs:
        public = spec["public_path"]
        dest = OUT / public.lstrip("/") / "index.html"
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        if sha(dest.read_bytes()) != spec["source_sha256"]:
            fail(f"Build byte mismatch: {dest}")
    legacy = ROOT / "audits/ny/AF_NYC_JOSHUA005_ACT4_PUBLIC_CHECKPOINT_2026-11-20.json"
    if not legacy.is_file():
        fail("Previously published NY checkpoint missing")
    target = OUT / "audits/ny"
    target.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(legacy, target / legacy.name)
    shutil.copyfile(ROOT / "audits/ny/ny-sadc-oversight-2026.html",
                    target / "ny-sadc-oversight-2026.html")
    daily_source = ROOT / "site/blackbarpress/updates/2026-12-12.html"
    if not daily_source.is_file():
        fail("Daily update source missing")
    daily_dest = OUT / "updates/2026-12-12/index.html"
    daily_dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(daily_source, daily_dest)
    daily_sha256 = sha(daily_source.read_bytes())
    if daily_sha256 != sha(daily_dest.read_bytes()):
        fail("Daily update byte-parity failure")
    daily_manifest = {"schema":"CW-HEX64-DAILY-v0.1","date":"2026-12-12",
                      "source_path":"site/blackbarpress/updates/2026-12-12.html",
                      "public_path":"/updates/2026-12-12/",
                      "sha256":daily_sha256,"authority":False,
                      "signature_status":"UNSIGNED_HOLD","public_pii":False}
    (OUT / "proof").mkdir(exist_ok=True)
    (OUT / "proof/daily-update-2026-12-12.json").write_bytes(canonical(daily_manifest) + b"\n")
    receipt = merkle_receipt(docs)
    (OUT / "proof").mkdir(exist_ok=True)
    (OUT / "proof/merkle-preview.json").write_bytes(canonical(receipt) + b"\n")
    from cw_press_publish import build_press_runs
    build_press_runs(ROOT, OUT)
    build_editorials(ROOT, OUT)
    build_editorial_index(ROOT, OUT)
    print("CI_FIRST_BUILD_PASS",receipt["root_sha256"],"unsigned; evidence HOLD")
    return docs

def verify_live():
    docs = verified_sources()
    results = []
    for spec, source in docs:
        url = BASE_URL + spec["public_path"]
        request = urllib.request.Request(url, headers={
            "Accept-Encoding": "identity", "User-Agent": "ComputerWisdom-CI-First/0.1",
            "Cache-Control": "no-cache"})
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                status = response.status
                body = response.read()
                encoding = response.headers.get("Content-Encoding", "identity")
                content_type = response.headers.get("Content-Type","")
        except (urllib.error.URLError, TimeoutError) as e:
            fail(f"{url} fetch failure {e}")
        actual = sha(body)
        if status != 200 or encoding.lower() != "identity" or "text/html" not in content_type.lower():
            fail(f"{url} response invalid status={status} encoding={encoding} type={content_type}")
        if actual != spec["source_sha256"]:
            fail(f"{url} BYTE_PARITY_FAIL expected={spec['source_sha256']} actual={actual} bytes={len(body)}")
        results.append({"url":url,"source":str(source.relative_to(ROOT)),"sha256":actual,
                        "bytes":len(body),"status":"PASS"})
        print("CI_FIRST_LIVE_PASS", url, actual, len(body))
    print("CI_FIRST_ALL_PASS", len(results), "paths", "(unsigned manifests remain HOLD)")
    return results

def selftest():
    verify_continuity()
    assert sha(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert canonical({"z":1,"a":2}) == b'{"a":2,"z":1}'
    assert hashlib.sha256(PREFIX + canonical({"state":"NY"})).digest() != hashlib.sha256(PREFIX + canonical({"state":"MN"})).digest()
    docs = verified_sources()
    assert len(docs) == 3
    print("CI_FIRST_SELFTEST_PASS", "SHA256, canonicalization, domain separation, 3 pinned sources")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["build","verify-live","selftest"])
    args = parser.parse_args()
    {"build":build,"verify-live":verify_live,"selftest":selftest}[args.command]()
