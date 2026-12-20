"""비밀값 탐지 정확도 벤치마크(pytest 가 모으지 않는다).

라벨 출처(둘 다 공개 소스의 시험 표본이다)
- gitleaks v8.30.1 cmd/generate/config/rules/*.go 의 tps(잡아야 할 값), fps(잡으면 안 되는 값) 글자 그대로의 값(MIT).
  함수로 만드는 값(utils.GenerateSampleSecret 등)은 뺀다. fps 중 다른 규칙의 tps 에 있는 값은 뺀다.
- detect-secrets v1.5.0 tests/plugins/*_test.py 의 pytest.mark.parametrize (글, 잡아야 하는지) 표본(Apache-2.0).

비교 대상
- 키지기 규칙: masking.find_secrets(gitleaks 규칙 중 generic 을 뺀 제공사 규칙 + 접두어 기본 패턴)
- 키지기 전체: 규칙 + 출력 재검사의 고엔트로피 토큰(security.detect.looks_random, 4.2비트)
- 키지기 정밀: security.secret_rules.precise_findings(같은 규칙 파일, gitleaks 와 같은 엔트로피와 허용 목록, 접두어 기본 패턴 없음)
- gitleaks 단독: gitleaks dir(내장 기본 설정), 표본 1건을 파일 1개로

쓰는 법: python tests/security/bench_secrets.py --gitleaks-src DIR --detect-secrets-src DIR --gitleaks-bin .tools/gitleaks
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess  # nosec B404
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
OUT = Path(__file__).parent / "data"
LIT = re.compile(r'"((?:[^"\\\n]|\\.)*)"|`([^`]*)`', re.S)


def _go_unquote(s: str) -> str:
    try:
        return json.loads('"' + s + '"')
    except json.JSONDecodeError:
        return s.encode().decode("unicode_escape", errors="ignore")


def _block(src: str, name: str) -> list[str]:
    out = []
    for m in re.finditer(rf"\b{name}\s*:?=\s*\[\]string\s*\{{", src):
        i, depth, paren = m.end(), 1, 0
        start = i
        while i < len(src) and depth:
            c = src[i]
            if c in "\"`":
                lm = LIT.match(src, i)
                if lm:
                    prev = src[start:i].rstrip()
                    after = src[lm.end():].lstrip()
                    standalone = paren == 0 and (not prev or prev[-1] in "{,") and after[:1] in (",", "}")
                    if standalone and "+" not in after[:2]:
                        out.append(_go_unquote(lm.group(1)) if lm.group(1) is not None else lm.group(2))
                    i = lm.end()
                    continue
            elif c == "/" and src[i:i + 2] == "//":
                j = src.find("\n", i)
                src = src[:i] + " " * (j - i) + src[j:]
                continue
            elif c == "(":
                paren += 1
            elif c == ")":
                paren -= 1
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
            i += 1
    return out


def gitleaks_samples(src_dir: Path) -> list[dict]:
    tps, fps = [], []
    for f in sorted((src_dir / "cmd" / "generate" / "config" / "rules").glob("*.go")):
        s = f.read_text(encoding="utf-8")
        tps += [(f.stem, x) for x in _block(s, "tps")]
        fps += [(f.stem, x) for x in _block(s, "fps")]
    tp_set = {x for _, x in tps}
    out = [{"src": "gitleaks", "file": r, "text": x, "label": True} for r, x in tps]
    out += [{"src": "gitleaks", "file": r, "text": x, "label": False} for r, x in fps if x not in tp_set]
    return out


def detect_secrets_samples(src_dir: Path) -> list[dict]:
    out = []
    for f in sorted((src_dir / "tests" / "plugins").glob("*_test.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "parametrize" and len(node.args) >= 2):
                continue
            if not isinstance(node.args[1], (ast.List, ast.Tuple)):
                continue
            for el in node.args[1].elts:
                if not isinstance(el, ast.Tuple):
                    continue
                vals = []
                for e in el.elts:
                    try:
                        vals.append(ast.literal_eval(e))
                    except ValueError:
                        vals.append(None)
                strs = [v for v in vals if isinstance(v, str)]
                bools = [v for v in vals if isinstance(v, bool)]
                if strs and len(bools) == 1:
                    out.append({"src": "detect-secrets", "file": f.stem, "text": strs[0], "label": bools[0]})
    return out


def run_gitleaks(samples: list[dict], binary: str) -> list[bool]:
    with tempfile.TemporaryDirectory() as d:
        for i, s in enumerate(samples):
            Path(d, f"s{i:05d}.txt").write_text(s["text"] + "\n", encoding="utf-8")
        rep = Path(d) / "report.json"
        subprocess.run([binary, "dir", d, "--report-format", "json", "--report-path", str(rep), "--no-banner", "--log-level", "error",
                        "--exit-code", "0"], check=False, capture_output=True)  # nosec B603
        hits = {Path(x["File"]).name for x in json.loads(rep.read_text() or "[]")}
    return [f"s{i:05d}.txt" in hits for i in range(len(samples))]


def metrics(pred: list[bool], gold: list[bool]) -> dict:
    tp = sum(p and g for p, g in zip(pred, gold))
    fp = sum(p and not g for p, g in zip(pred, gold))
    fn = sum(g and not p for p, g in zip(pred, gold))
    tn = sum(not p and not g for p, g in zip(pred, gold))
    prec = tp / (tp + fp) if tp + fp else 0.0
    rec = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * prec * rec / (prec + rec) if prec + rec else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--gitleaks-src", required=True)
    ap.add_argument("--detect-secrets-src", required=True)
    ap.add_argument("--gitleaks-bin", default=str(ROOT / ".tools" / "gitleaks"))
    a = ap.parse_args()
    from agent_core.masking import find_secrets
    from agent_core.masking import GITLEAKS_TOML
    from agent_core.security.detect import TOKEN_RX, looks_random
    from agent_core.security.secret_rules import load_rules, precise_findings, rules_report
    prules, pglob = load_rules(GITLEAKS_TOML)
    corpora = {"gitleaks": gitleaks_samples(Path(a.gitleaks_src)), "detect-secrets": detect_secrets_samples(Path(a.detect_secrets_src))}
    res = {}
    misses = {}
    for name, ss in corpora.items():
        seen, uniq = set(), []
        for s in ss:
            k = (s["text"], s["label"])
            if s["text"] and k not in seen:
                seen.add(k)
                uniq.append(s)
        gold = [s["label"] for s in uniq]
        kr = [bool(find_secrets(s["text"])) for s in uniq]
        kf = [r or any(looks_random(m.group(0), 4.2) for m in TOKEN_RX.finditer(s["text"])) for r, s in zip(kr, uniq)]
        gl = run_gitleaks(uniq, a.gitleaks_bin)
        kp = [bool(precise_findings(s["text"], prules, pglob)) for s in uniq]
        res[name] = {"samples": len(uniq), "positives": sum(gold), "negatives": len(gold) - sum(gold),
                     "keyjigi_rules": metrics(kr, gold), "keyjigi_full": metrics(kf, gold), "keyjigi_precise": metrics(kp, gold), "gitleaks": metrics(gl, gold),
                     "keyjigi_rules_or_gitleaks": metrics([x or y for x, y in zip(kr, gl)], gold)}
        misses[name] = {"keyjigi_fn_rules": sorted({s["file"] for s, p, g in zip(uniq, kr, gold) if g and not p}),
                        "keyjigi_fp_rules": sorted({s["file"] for s, p, g in zip(uniq, kr, gold) if p and not g}),
                        "keyjigi_full_fp": sorted({s["file"] for s, p, g in zip(uniq, kf, gold) if p and not g}),
                        "gitleaks_fn": sorted({s["file"] for s, p, g in zip(uniq, gl, gold) if g and not p})}
    allm = {"precise_rules": rules_report()}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    (OUT / "bench_secrets_summary.json").write_text(json.dumps({"results": res, "miss_files": misses, **allm}, ensure_ascii=False, indent=1),
                                                    encoding="utf-8")


if __name__ == "__main__":
    main()
