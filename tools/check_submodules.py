#!/usr/bin/env python3
"""子模块一致性 + 环境自检（结构改造 P2 引入）。

校验项
  1. .gitmodules 声明了四个子模块（flows/fir2pyc / designs/rocket/rocketchip / workload/benchmarks
     / designs/boom/riscv-boom）
  2. 子模块已初始化：目录存在且非空
  3. gitlink（index 中 mode 160000 的 commit）与子模块工作树 HEAD 一致
  4. gitlink 与 .gitmodules 声明分支的远端尖端一致（无网络时降级为告警）；固定到某一提交的
     子模块（branch 为 PINNED）改与所属设计的 spec.json 比对
  5. 环境：python3.11 可用、FIRTOOL 指向 1.62.0、firtool --version 实际版本

结构/一致性问题返回非 0；环境缺项只告警（本期构建尚不依赖它们）。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

PINNED = "(pinned)"
EXPECTED_SUBMODULES = (
    ("flows/fir2pyc", "main"),
    ("designs/rocket/rocketchip", "main"),
    ("workload/benchmarks", "master"),
    ("designs/boom/riscv-boom", PINNED),
)
PINNED_SPEC = {"designs/boom/riscv-boom": "designs/boom/spec.json"}
EXPECTED_FIRTOOL = "1.62.0"
EXPECTED_PYTHON = "python3.11"
FIX_HINT = "git submodule update --init --recursive"


def run(args: list[str], cwd: Path | None = None, timeout: int = 30) -> tuple[int, str]:
    try:
        p = subprocess.run(
            args, cwd=str(cwd) if cwd else None, capture_output=True,
            text=True, timeout=timeout,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, str(exc)
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def repo_root() -> Path:
    rc, out = run(["git", "rev-parse", "--show-toplevel"])
    if rc == 0 and out.strip():
        return Path(out.strip())
    return Path(__file__).resolve().parents[1]


def gitmodules_entries(root: Path) -> dict[str, dict[str, str]]:
    """解析 .gitmodules（git config 语法），键为 path。"""
    rc, out = run([
        "git", "config", "-f", ".gitmodules", "--get-regexp",
        r"^submodule\..*\.(path|url|branch)$",
    ], cwd=root)
    if rc != 0 and not out.strip():
        return {}
    entries: dict[str, dict[str, str]] = {}
    for line in out.splitlines():
        line = line.strip()
        if not line:
            continue
        key, _, value = line.partition(" ")
        m = re.match(r"^submodule\.(.+)\.(path|url|branch)$", key)
        if not m:
            continue
        name, field = m.group(1), m.group(2)
        entries.setdefault(name, {})[field] = value
    by_path: dict[str, dict[str, str]] = {}
    for name, fields in entries.items():
        if "path" in fields:
            fields = dict(fields)
            fields.setdefault("name", name)
            by_path[fields["path"]] = fields
    return by_path


def gitlink(root: Path, path: str) -> str | None:
    """index 中该路径的 gitlink commit（mode 160000），无则 None。

    读 index 而非 HEAD：git submodule add 之后（提交前）gitlink 已在 index 里。
    """
    rc, out = run(["git", "ls-files", "--stage", "--", path], cwd=root)
    if rc != 0:
        return None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "160000":
            return parts[1]
    return None


def dir_non_empty(path: Path) -> tuple[bool, int]:
    if not path.is_dir():
        return False, 0
    count = 0
    for _dirpath, dirnames, filenames in os.walk(path):
        dirnames[:] = [d for d in dirnames if d != ".git"]
        count += len(filenames)
        if count > 0:
            return True, count
    return False, 0


def remote_tip(path: Path, branch: str) -> str | None:
    rc, out = run(["git", "ls-remote", "origin", f"refs/heads/{branch}"], cwd=path, timeout=60)
    if rc != 0:
        return None
    for line in out.splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[1] == f"refs/heads/{branch}":
            return parts[0]
    return None


def short(sha: str | None) -> str:
    return (sha or "-")[:12]


def check_submodules(root: Path, check_remote: bool) -> tuple[bool, list[str]]:
    ok = True
    problems: list[str] = []
    declared = gitmodules_entries(root)
    print("== [check-submodules] gitlink / 目录 / 远端一致 ==")
    print(f"{'path':<26} {'branch':<8} {'gitlink':<14} {'HEAD':<14} {'remote':<14} status")
    for path, branch in EXPECTED_SUBMODULES:
        sub = root / path
        entry = declared.get(path)
        if entry is None:
            ok = False
            problems.append(f"{path}: .gitmodules 未声明")
            print(f"{path:<26} {branch:<8} {'-':<14} {'-':<14} {'-':<14} MISSING(.gitmodules)")
            continue
        link = gitlink(root, path)
        if not link:
            ok = False
            problems.append(f"{path}: 无 gitlink（未 git submodule add）")
            print(f"{path:<26} {branch:<8} {'-':<14} {'-':<14} {'-':<14} MISSING(gitlink)")
            continue
        nonempty, nfiles = dir_non_empty(sub)
        head = None
        if nonempty:
            rc, out = run(["git", "rev-parse", "HEAD"], cwd=sub)
            head = out.strip() if rc == 0 and out.strip() else None
        pin = None
        if branch == PINNED:
            spec = json.loads((root / PINNED_SPEC[path]).read_text())
            pin = spec["source"]["upstream"].split("@")[1]
        tip = remote_tip(sub, branch) if (check_remote and nonempty and pin is None) else None
        status = "ok"
        if not nonempty:
            ok = False
            status = "EMPTY"
            problems.append(f"{path}: 目录不存在或为空")
        else:
            if head != link:
                ok = False
                status = "HEAD!=gitlink"
                problems.append(
                    f"{path}: 工作树 HEAD {short(head)} != gitlink {short(link)}"
                )
            if tip is None:
                if check_remote and pin is None:
                    status = "warn(offline?)" if status == "ok" else status
                if pin is not None and link != pin:
                    ok = False
                    status = "SPEC-DRIFT"
                    problems.append(f"{path}: gitlink {short(link)} != spec.json {short(pin)}")
            elif tip != link:
                ok = False
                status = "REMOTE-DRIFT"
                problems.append(
                    f"{path}: gitlink {short(link)} != origin/{branch} {short(tip)}"
                )
        print(f"{path:<26} {branch:<8} {short(link):<14} {short(head):<14} "
              f"{short(tip):<14} {status}")
    return ok, problems


def check_env() -> list[str]:
    warn: list[str] = []
    print("== [check-submodules] 环境（缺项仅告警，本期构建不依赖） ==")

    py311 = shutil.which(EXPECTED_PYTHON)
    if py311:
        rc, out = run([py311, "--version"])
        print(f"ok   {EXPECTED_PYTHON}: {out.strip() or 'found'}")
        rc, out = run(
            [py311, "-c", "import importlib.metadata as m; print(m.version('circt'))"],
            timeout=20)
        if rc == 0 and out.strip() == EXPECTED_FIRTOOL:
            print(f"ok   circt (py3.11): {out.strip()}")
        elif rc == 0:
            warn.append(f"circt 版本 {out.strip()}，期望 {EXPECTED_FIRTOOL}")
            print(f"WARN circt (py3.11): {out.strip()}（期望 {EXPECTED_FIRTOOL}）")
        else:
            warn.append("python3.11 中 import circt 失败（fir2pyc 需要 circt 1.62.0）")
            print("WARN circt (py3.11): 未安装")
    else:
        warn.append("缺少 python3.11（circt 只装在 3.11）")
        print(f"WARN {EXPECTED_PYTHON}: 未找到")

    firtool_env = os.environ.get("FIRTOOL", "").strip()
    firtool_bin = firtool_env or shutil.which("firtool") or ""
    if not firtool_env:
        warn.append(f"FIRTOOL 未设置（期望指向 firtool {EXPECTED_FIRTOOL}）")
        print("WARN FIRTOOL: 未设置")
    elif not Path(firtool_env).is_file():
        warn.append(f"FIRTOOL 指向的文件不存在: {firtool_env}")
        print(f"WARN FIRTOOL: 不存在 {firtool_env}")
    else:
        print(f"ok   FIRTOOL: {firtool_env}")
    if firtool_bin and Path(firtool_bin).is_file():
        rc, out = run([firtool_bin, "--version"], timeout=20)
        text = out.strip()
        version = next(
            (ln.strip() for ln in text.splitlines() if "firtool-" in ln), "")
        if rc == 0 and f"firtool-{EXPECTED_FIRTOOL}" in version:
            print(f"ok   firtool: {version}")
        else:
            shown = version or (text.splitlines()[0].strip() if text else "")
            warn.append(f"firtool 版本 {shown or '未知'}，期望 {EXPECTED_FIRTOOL}")
            print(f"WARN firtool: {shown or '未知'}（期望 {EXPECTED_FIRTOOL}）")
    else:
        print("WARN firtool: 可执行文件未找到")
    return warn


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="校验子模块一致性与环境（python3.11 / FIRTOOL 1.62.0）",
    )
    ap.add_argument("--repo", default=None, help="仓库根（默认自动探测）")
    ap.add_argument("--no-remote", action="store_true",
                    help="跳过远端尖端比对（离线环境）")
    ap.add_argument("--env-only", action="store_true", help="只查环境")
    ap.add_argument("--submodules-only", action="store_true", help="只查子模块")
    args = ap.parse_args(argv)

    root = Path(args.repo).resolve() if args.repo else repo_root()
    if not root.is_dir():
        print(f"FAIL 仓库根不存在: {root}", file=sys.stderr)
        return 2

    sub_ok = True
    problems: list[str] = []
    if not args.env_only:
        sub_ok, problems = check_submodules(root, check_remote=not args.no_remote)
    warns: list[str] = [] if args.submodules_only else check_env()

    if problems:
        print("\nFAIL 子模块不一致：")
        for p in problems:
            print(f"  - {p}")
        print(f"\n修复：\n  {FIX_HINT}")
    if warns:
        print("\nWARN 环境缺项（不阻塞 make check）：")
        for w in warns:
            print(f"  - {w}")
        print("  提示：fir2pyc 需要 python3.11 + circt 1.62.0 + FIRTOOL=firtool-1.62.0")
    if sub_ok:
        print(f"\ncheck-submodules: PASS（gitlink 与 .gitmodules 声明一致）"
              if not warns else "\ncheck-submodules: PASS（有环境告警）")
        return 0
    print("\ncheck-submodules: FAIL")
    return 1


if __name__ == "__main__":
    sys.exit(main())
