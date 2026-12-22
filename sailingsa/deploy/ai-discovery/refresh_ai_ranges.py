#!/usr/bin/env python3
"""Refresh verified AI search/user-fetcher IP ranges without broadening training access."""
import argparse
import fcntl
import ipaddress
import json
import os
from pathlib import Path
import subprocess
import tempfile
import urllib.request

FEEDS = {
 "openai-search": "https://openai.com/searchbot.json",
 "openai-user": "https://openai.com/chatgpt-user.json",
 "claude": "https://claude.com/crawling/bots.json",
 "perplexity-search": "https://www.perplexity.ai/perplexitybot.json",
 "perplexity-user": "https://www.perplexity.ai/perplexity-user.json",
}
ROOT = Path("/etc/nginx/ssa-bot-ranges")

def fetch(url):
    req=urllib.request.Request(url, headers={"User-Agent":"SailingSA-Search-Range-Refresh/1.0"})
    with urllib.request.urlopen(req, timeout=12) as resp:
        d=json.loads(resp.read(2_000_000))
    networks=set()
    for item in d["prefixes"]:
        value=item.get("ipv4Prefix") or item.get("ipv6Prefix")
        if not value:
            raise ValueError("prefix missing")
        n=ipaddress.ip_network(value, strict=True)
        if not n.is_global or n.prefixlen < (8 if n.version==4 else 24):
            raise ValueError("unsafe prefix")
        networks.add(n)
    if not networks or len(networks)>10000:
        raise ValueError("invalid range count")
    return "".join(str(n)+" 1;\n" for n in sorted(networks,key=lambda n:(n.version,int(n.network_address),n.prefixlen))).encode()

def atomic(path, contents):
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".ai-ranges-")
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(contents)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp,0o644)
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--initial",action="store_true")
    args=parser.parse_args()
    with open("/run/lock/sailingsa-ai-ranges.lock","w") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        updates={}; previous={}
        for key,url in FEEDS.items():
            path=ROOT/("ai-"+key+".geo")
            try:
                data=fetch(url)
            except Exception as exc:
                if args.initial and not path.exists(): raise
                print(key,"kept last known ranges:",type(exc).__name__,flush=True)
                continue
            before=path.read_bytes() if path.exists() else None
            if data!=before:
                updates[path]=data;previous[path]=before
        if not updates: return
        try:
            for path,data in updates.items(): atomic(path,data)
            if not args.initial:
                subprocess.run(["/usr/sbin/nginx","-t"],check=True)
                subprocess.run(["/bin/systemctl","reload","nginx"],check=True)
        except Exception:
            for path,data in previous.items():
                if data is None: path.unlink(missing_ok=True)
                else: atomic(path,data)
            raise
        print("Updated",len(updates),"AI range feeds",flush=True)
if __name__=="__main__": main()
