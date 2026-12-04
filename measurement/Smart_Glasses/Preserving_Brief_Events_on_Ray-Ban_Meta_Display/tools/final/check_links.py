#!/usr/bin/env python3
"""Checks that every relative file path / markdown link and every backticked repository path in the given markdown files exists. Usage: python3 -I check_links.py FILE.md [...]"""
import os, re, sys
bad = 0
for f in sys.argv[1:]:
    base = os.path.dirname(os.path.abspath(f)); txt = open(f).read()
    refs = set(re.findall(r"\]\(([^)#]+)\)", txt)) | set(re.findall(r"`((?:docs|tools|app|gradle)/[A-Za-z0-9_./*-]+)`", txt))
    for r in sorted(refs):
        if r.startswith(("http", "mailto")) or "*" in r or r.endswith("/") and False:
            continue
        cands = [os.path.join(base, r), os.path.join(os.getcwd(), r)]
        if not any(os.path.exists(c) for c in cands):
            print(f"MISSING in {f}: {r}"); bad += 1
print("link check:", "OK" if not bad else f"{bad} missing")
sys.exit(1 if bad else 0)
