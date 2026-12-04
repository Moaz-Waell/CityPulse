#!/usr/bin/env python3
"""CityPulse design-token generator.

Reads  frontend/design-tokens/design-tokens.json
Writes frontend/web/src/shared/design-system/tokens.css
       frontend/mobile/lib/core/design_system/tokens.g.dart

Usage (repo root):  python3 frontend/design-tokens/build_tokens.py [--check]
--check exits 1 if the generated files are stale (used in CI).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "frontend/design-tokens/design-tokens.json"
CSS_OUT = ROOT / "frontend/web/src/shared/design-system/tokens.css"
DART_OUT = ROOT / "frontend/mobile/lib/core/design_system/tokens.g.dart"
HEADER = "GENERATED FILE — do not edit. Source: frontend/design-tokens/design-tokens.json"


def kebab(s: str) -> str:
    out = ""
    for ch in s:
        out += ("-" + ch.lower()) if ch.isupper() else ch
    return out.replace("_", "-").lower()


def camel(*parts: str) -> str:
    words: list[str] = []
    for p in parts:
        for w in p.replace("-", "_").split("_"):
            if w:
                words.append(w)
    first, rest = words[0].lower(), words[1:]
    return first + "".join(w[:1].upper() + w[1:].lower() for w in rest)


def build_css(t: dict) -> str:
    # Light values on :root AND [data-theme="light"], so a light panel can sit inside a dark page.
    lines = [f"/* {HEADER} */", ':root,\n[data-theme="light"] {']
    for scale, steps in t["color"].items():
        for step, hexv in steps.items():
            lines.append(f"  --cp-{scale}-{step}: {hexv};")
    for name, val in t["semantic"]["light"].items():
        lines.append(f"  --cp-{kebab(name)}: {val};")
    for name, val in t["elevation"]["light"].items():
        lines.append(f"  --cp-shadow-{name}: {val};")
    for k, v in t["space"].items():
        lines.append(f"  --cp-space-{k.replace('_', '-')}: {v}px;")
    for k, v in t["radius"].items():
        lines.append(f"  --cp-radius-{k}: {v}px;")
    fam = t["typography"]["family"]
    lines.append(f"  --cp-font-sans: \"{fam['sans']}\", \"{fam['sansArabic']}\", system-ui, sans-serif;")
    lines.append(f"  --cp-font-mono: \"{fam['mono']}\", ui-monospace, monospace;")
    for name, s in t["typography"]["scale"].items():
        k = kebab(name)
        lines += [
            f"  --cp-text-{k}-size: {s['size']}px;",
            f"  --cp-text-{k}-line: {s['line']}px;",
            f"  --cp-text-{k}-weight: {s['weight']};",
        ]
    for k, v in t["motion"]["durationMs"].items():
        lines.append(f"  --cp-duration-{kebab(k)}: {v}ms;")
    for k, v in t["motion"]["easing"].items():
        lines.append(f"  --cp-ease-{k}: {v};")
    # status colours (light)
    for group in ("ticket", "emergency", "priority"):
        for state, spec in t["status"][group].items():
            fg, bg = spec["light"]
            key = f"{group}-{state.lower().replace('_', '-')}"
            lines += [f"  --cp-status-{key}-fg: {fg};", f"  --cp-status-{key}-bg: {bg};"]
    for state, spec in t["status"]["receipt"].items():
        fg, bg = spec["light"]
        key = f"receipt-{state.lower()}"
        lines += [f"  --cp-status-{key}-fg: {fg};", f"  --cp-status-{key}-bg: {bg};"]
    for br, spec in t["status"]["branch"].items():
        lines += [f"  --cp-branch-{br.lower()}: {spec['color']};", f"  --cp-branch-{br.lower()}-on: {spec['on']};"]
    for cat, c in t["dataviz"]["category"].items():
        lines.append(f"  --cp-cat-{cat.lower()}: {c};")
    for i, c in enumerate(t["dataviz"]["heatRamp"]):
        lines.append(f"  --cp-heat-{i}: {c};")
    lines.append("}")
    lines.append('[data-theme="dark"] {')
    for name, val in t["semantic"]["dark"].items():
        lines.append(f"  --cp-{kebab(name)}: {val};")
    for name, val in t["elevation"]["dark"].items():
        lines.append(f"  --cp-shadow-{name}: {val};")
    for group in ("ticket", "emergency", "priority", "receipt"):
        for state, spec in t["status"][group].items():
            if "dark" in spec:
                fg, bg = spec["dark"]
                key = f"{group}-{state.lower().replace('_', '-')}"
                lines += [f"  --cp-status-{key}-fg: {fg};", f"  --cp-status-{key}-bg: {bg};"]
    lines.append("}")
    lines.append("@media (prefers-reduced-motion: reduce) { :root { --cp-duration-pulse: 0ms; } }")
    return "\n".join(lines) + "\n"


def dart_color(hexv: str) -> str:
    return f"Color(0xFF{hexv.lstrip('#').upper()})"


def build_dart(t: dict) -> str:
    L = [f"// {HEADER}", "// ignore_for_file: constant_identifier_names, non_constant_identifier_names", "",
         "import 'package:flutter/painting.dart';", ""]
    L.append("abstract final class CpPalette {")
    for scale, steps in t["color"].items():
        for step, hexv in steps.items():
            L.append(f"  static const {scale}{step} = {dart_color(hexv)};")
    L.append("}\n")
    for mode in ("light", "dark"):
        cls = "CpSemanticLight" if mode == "light" else "CpSemanticDark"
        L.append(f"abstract final class {cls} {{")
        for name, val in t["semantic"][mode].items():
            L.append(f"  static const {name} = {dart_color(val)};")
        L.append("}\n")
    L.append("/// Status colours: (foreground, background) per mode.")
    L.append("class CpStatusPair {\n  const CpStatusPair(this.fg, this.bg);\n  final Color fg;\n  final Color bg;\n}\n")
    for group in ("ticket", "emergency", "priority", "receipt"):
        cls = "CpStatus" + group.capitalize()
        L.append(f"abstract final class {cls} {{")
        for state, spec in t["status"][group].items():
            fg, bg = spec["light"]
            L.append(f"  static const {camel(state)}Light = CpStatusPair({dart_color(fg)}, {dart_color(bg)});")
            if "dark" in spec:
                fg, bg = spec["dark"]
                L.append(f"  static const {camel(state)}Dark = CpStatusPair({dart_color(fg)}, {dart_color(bg)});")
            if "label" in spec:
                L.append(f"  static const {camel(state)}Label = '{spec['label']}';")
            if "icon" in spec:
                L.append(f"  static const {camel(state)}Icon = '{spec['icon']}';")
        L.append("}\n")
    L.append("abstract final class CpBranch {")
    for br, spec in t["status"]["branch"].items():
        L.append(f"  static const {camel(br)} = {dart_color(spec['color'])};")
        L.append(f"  static const {camel(br)}Label = '{spec['label']}';")
    L.append("}\n")
    L.append("abstract final class CpSpace {")
    for k, v in t["space"].items():
        L.append(f"  static const double s{k} = {float(v)};")
    L.append("}\n")
    L.append("abstract final class CpRadius {")
    for k, v in t["radius"].items():
        L.append(f"  static const double {k} = {float(v)};")
    L.append("}\n")
    fam = t["typography"]["family"]
    L.append("abstract final class CpFont {")
    L.append(f"  static const sans = '{fam['sans']}';")
    L.append(f"  static const sansArabic = '{fam['sansArabic']}';")
    L.append(f"  static const mono = '{fam['mono']}';")
    L.append("}\n")
    L.append("class CpTypeSpec {\n  const CpTypeSpec(this.size, this.line, this.weight, this.tracking);\n"
             "  final double size;\n  final double line;\n  final int weight;\n  final double tracking;\n}\n")
    L.append("abstract final class CpType {")
    for name, s in t["typography"]["scale"].items():
        L.append(f"  static const {name} = CpTypeSpec({float(s['size'])}, {float(s['line'])}, {s['weight']}, {float(s['tracking'])});")
    L.append(f"  static const double arabicLineHeightExtra = {float(t['typography']['arabicLineHeightExtra'])};")
    L.append("}\n")
    L.append("abstract final class CpMotion {")
    for k, v in t["motion"]["durationMs"].items():
        L.append(f"  static const {k} = Duration(milliseconds: {v});")
    L.append("}\n")
    L.append("abstract final class CpSize {")
    for k, v in t["size"].items():
        L.append(f"  static const double {k} = {float(v)};")
    L.append("}\n")
    L.append("abstract final class CpDataviz {")
    for cat, c in t["dataviz"]["category"].items():
        L.append(f"  static const {camel(cat)} = {dart_color(c)};")
    L.append("  static const heatRamp = [" + ", ".join(dart_color(c) for c in t["dataviz"]["heatRamp"]) + "];")
    L.append(f"  static const ratingStar = {dart_color(t['dataviz']['ratingStar'])};")
    L.append("}")
    return "\n".join(L) + "\n"


def main() -> int:
    t = json.loads(SRC.read_text(encoding="utf-8"))
    outputs = {CSS_OUT: build_css(t), DART_OUT: build_dart(t)}
    check = "--check" in sys.argv
    stale = False
    for path, content in outputs.items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if check:
            if current != content:
                print(f"STALE: {path.relative_to(ROOT)}")
                stale = True
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
            print(f"wrote {path.relative_to(ROOT)}")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
