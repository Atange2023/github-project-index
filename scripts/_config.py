# -*- coding: utf-8 -*-
"""Shared helpers for the github-project-index skill."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config.json"


def load_config(path=None):
    p = Path(path) if path else DEFAULT_CONFIG
    if not p.exists():
        raise SystemExit("Config not found: %s" % p)
    cfg = json.loads(p.read_text(encoding="utf-8"))
    cfg["work_dir"] = Path(cfg["work_dir"])
    cfg["out_dir"] = Path(cfg["out_dir"])
    return cfg


def run(cmd, check=True, input_text=None):
    r = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        input=input_text,
    )
    if check and r.returncode != 0:
        raise SystemExit(
            "COMMAND FAILED: %s\n%s" % (" ".join(map(str, cmd)), (r.stderr or r.stdout or "")[:900])
        )
    return r


def gh(args, check=True):
    return run(["gh"] + args, check=check)


def ssh_base(cfg):
    site = cfg["site"]
    return [
        "ssh",
        "-i", site["ssh_key"],
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=15",
        "-o", "StrictHostKeyChecking=yes",
        "-o", "UserKnownHostsFile=%s" % site["known_hosts"],
        site["ssh_host"],
    ]


def scp_base(cfg):
    site = cfg["site"]
    return [
        "scp",
        "-i", site["ssh_key"],
        "-o", "BatchMode=yes",
        "-o", "ConnectTimeout=15",
        "-o", "StrictHostKeyChecking=yes",
        "-o", "UserKnownHostsFile=%s" % site["known_hosts"],
    ]


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
