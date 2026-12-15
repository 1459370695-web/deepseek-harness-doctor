#!/usr/bin/env python3
"""Read-only diagnostics for DeepSeek Harness. Never import plugins or evaluate YAML."""
import argparse
import json
import re
import stat
from pathlib import Path

# Top-level patch IDs verified against macOS 0.3.0-rc.2, not runtime service names.
CORE = ("commands", "file-upload", "session-controller", "session", "ui-workspace", "ui-conversation")


def read_text(path):
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 16 * 1024 * 1024:
        raise ValueError
    return path.read_text(encoding="utf-8")


def read_json(path):
    def unique(items):
        result = dict(items)
        if len(result) != len(items):
            raise ValueError
        return result
    return json.loads(read_text(path), object_pairs_hook=unique)


def state(path, kind):
    try:
        mode = path.stat().st_mode
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return "inaccessible"
    return "ok" if kind(mode) else "wrong_type"


def patch(path):
    text = read_text(path)
    try:
        import yaml
    except ImportError:
        return {"status": "needs_pyyaml"}
    try:
        root = yaml.compose(text, Loader=yaml.SafeLoader)
    except (yaml.YAMLError, RecursionError):
        return {"status": "invalid_yaml"}
    if not isinstance(root, yaml.SequenceNode):
        raise ValueError
    overrides = {}
    review = False
    for item in root.value:
        if not isinstance(item, yaml.MappingNode):
            raise ValueError
        fields = {}
        for key, val in item.value:
            if not isinstance(key, yaml.ScalarNode) or key.value in fields or key.value == "<<":
                raise ValueError
            fields[key.value] = val
        target = fields.get("id")
        if not isinstance(target, yaml.ScalarNode) or target.tag != "tag:yaml.org,2002:str":
            review = True
            continue
        if target.value not in CORE:
            continue
        flag = fields.get("disabled")
        if target.value in overrides:
            overrides[target.value] = "ambiguous"
        elif flag is None:
            overrides[target.value] = "no_disable_flag"
        elif (isinstance(flag, yaml.ScalarNode) and flag.style is None
              and flag.tag == "tag:yaml.org,2002:bool" and flag.value in ("true", "false")):
            overrides[target.value] = "disabled" if flag.value == "true" else "not_disabled"
        else:
            overrides[target.value] = "ambiguous"
    return {"status": "manual_review" if review or "ambiguous" in overrides.values()
            else "parsed", "overrides": overrides}


def index(path):
    data = read_json(path)
    rows = data["tables"]["workspaces"]
    default = data["global"]["defaultWorkspaceId"]
    if not isinstance(rows, dict) or not isinstance(default, str):
        raise ValueError
    pairs = set()
    duplicates = 0
    for key, row in rows.items():
        ids = row["sessionIds"]
        if not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids):
            raise ValueError
        duplicates += len(ids) - len(set(ids))
        pairs.update((key, i) for i in ids)
    return rows, default, pairs, duplicates


def workspace(snapshot):
    rows, default, pairs, duplicates = snapshot
    issues = []
    default_state = "unregistered"
    for number, (key, row) in enumerate(rows.items(), 1):
        value = row.get("path")
        folder = Path(value) if isinstance(value, str) else None
        status = state(folder, stat.S_ISDIR) if folder and folder.is_absolute() else "manual_review"
        if key == default:
            default_state = status
        if status != "ok":
            issues.append({"row": number, "default": key == default, "state": status})
    return {"workspace_count": len(rows), "default_directory": default_state,
            "indexed_sessions": len(pairs), "duplicate_entries": duplicates,
            "directory_issues": issues}


def bundles(profile, show_names):
    package = read_json(profile / "package.json")
    names = package["dsh"]["profile"]["bundles"]
    deps = package.get("dependencies", {})
    if not isinstance(names, list) or not isinstance(deps, dict):
        raise ValueError
    result = []
    for number, name in enumerate(names, 1):
        if not isinstance(name, str) or not re.fullmatch(r"(?:@[\w-]+/)?[\w-][\w.-]*", name):
            raise ValueError
        spec = deps.get(name, "")
        if not isinstance(spec, str):
            raise ValueError
        if not spec.startswith("link:"):
            continue
        if not spec[5:]:
            raise ValueError
        source = profile / spec[5:] / "package.json"
        installed = profile / "node_modules" / name / "package.json"
        item = {"position": number, "source_manifest": state(source, stat.S_ISREG),
                "installed_manifest": state(installed, stat.S_ISREG)}
        if item["source_manifest"] == item["installed_manifest"] == "ok":
            item["same_file"] = source.samefile(installed)
        if show_names:
            item["bundle"] = name
        result.append(item)
    return {"registered": len(names), "duplicate_entries": len(names) - len(set(names)),
            "links": result}


def checked(operation):
    try:
        return operation()
    except FileNotFoundError:
        return {"status": "missing"}
    except OSError:
        return {"status": "inaccessible"}
    except (ValueError, KeyError, TypeError, RecursionError):
        return {"status": "manual_review"}


def audit(home, before=None, show_names=False):
    profile = home / "profiles" / "desktop"
    current = checked(lambda: index(home / "storages" / "workspace.json"))
    work = workspace(current) if isinstance(current, tuple) else current
    plugins = checked(lambda: bundles(profile, show_names))
    config = checked(lambda: patch(profile / "cordis.patch.yml"))
    report = {"workspace": work, "plugins": plugins, "patch": config}
    findings = []
    if before:
        old = checked(lambda: index(before))
        if isinstance(current, tuple) and isinstance(old, tuple):
            a, b = old[2], current[2]
            report["comparison"] = {"retained": len(a & b), "missing": len(a - b),
                                    "added": len(b - a)}
            if a - b:
                findings.append("STOP_INDEX_CHANGED")
        else:
            report["comparison"] = {"status": "unavailable"}
            findings.append("CHECK_BASELINE")
    if any(value == "disabled" for value in config.get("overrides", {}).values()):
        findings.append("CHECK_CORE_OVERRIDE")
    if work.get("directory_issues") or work.get("default_directory") == "unregistered":
        findings.append("CHECK_WORKSPACE_PATH")
    if any(item.get("same_file") is not True for item in plugins.get("links", [])):
        findings.append("CHECK_PLUGIN_LINK")
    if work.get("duplicate_entries") or plugins.get("duplicate_entries"):
        findings.append("CHECK_DUPLICATES")
    for key, section in (("INDEX", work), ("PLUGINS", plugins), ("PATCH", config)):
        if section.get("status", "parsed") != "parsed":
            findings.append("REVIEW_" + key)
    report["findings"] = findings
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home() / ".dsh")
    parser.add_argument("--before", type=Path, help="Previous workspace.json (comparison only)")
    parser.add_argument("--show-names", action="store_true", help="Show linked package names locally")
    parser.add_argument("--strict", action="store_true", help="Exit 1 for findings or incomplete checks")
    args = parser.parse_args()
    report = audit(args.home, args.before, args.show_names)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(args.strict and bool(report["findings"]))


if __name__ == "__main__":
    raise SystemExit(main())
