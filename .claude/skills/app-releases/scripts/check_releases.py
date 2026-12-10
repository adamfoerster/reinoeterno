#!/usr/bin/env python3
"""Compara as versões publicadas no site com as dos projetos dos apps.

Lê ../apps.json, a nota de downloads de cada app no vault (frontmatter
`platforms:` e `version:`, embeds de instaladores e títulos "### x.y.z" das
novidades) e o projeto de cada app (primeira versão do CHANGELOG.md e os
instaladores gerados no build).

Sem opções só relata, sem mudar nada. Opções:
  --apply              copia para o vault cada instalador mais novo de uma
                       plataforma que a nota já lista, troca o embed e atualiza
                       `platforms:` e `version:`
  --add APP:PLAT       com --apply, publica também uma plataforma que a nota
                       ainda não lista (ex.: mdbible:windows)
  --set APP:PLAT=VER   grava a versão de uma plataforma de loja (android, web),
                       que não tem arquivo para conferir
  --json               saída em JSON

Nunca apaga arquivos: os instaladores antigos que nenhuma nota usa mais são
só listados em "orphans".
"""
import argparse
import glob
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = json.load(open(os.path.join(HERE, "..", "apps.json"), encoding="utf-8"))
# APP_RELEASES_VAULT troca o vault (para testar numa cópia).
VAULT = os.environ.get("APP_RELEASES_VAULT", CONFIG["vault"])
ASSETS = CONFIG["assetsDir"]
ASSETS_ABS = os.path.join(VAULT, ASSETS)
INSTALLER_EXT = (".msi", ".exe", ".dmg", ".pkg", ".deb", ".rpm", ".AppImage")
VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")


def vtuple(v):
    m = VERSION_RE.search(str(v or ""))
    return tuple(int(x) for x in m.groups()) if m else None


def vstr(t):
    return ".".join(str(x) for x in t) if t else None


def changelog_version(repo):
    path = os.path.join(repo, "CHANGELOG.md")
    if not os.path.exists(path):
        return None
    for line in open(path, encoding="utf-8"):
        m = re.match(r"^##\s+\[?v?(\d+\.\d+\.\d+)", line)
        if m:
            return m.group(1)
    return None


def split_note(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise SystemExit("nota sem frontmatter")
    return m.group(1), text[m.end():]


def read_platforms(front):
    plats, inside = {}, False
    for line in front.split("\n"):
        if line.startswith("platforms:"):
            inside = True
            continue
        if inside:
            m = re.match(r'^\s+([\w-]+):\s*"?([^"\s]+)"?\s*$', line)
            if m:
                plats[m.group(1)] = m.group(2)
                continue
            inside = False
    return plats


def write_platform(front, plat, ver):
    pat = re.compile(rf'^(\s+){re.escape(plat)}:.*$', re.M)
    block = re.search(r"^platforms:\n((?:\s+.*\n?)*)", front, re.M)
    if block and pat.search(block.group(0)):
        start, end = block.span()
        new_block = pat.sub(rf'\g<1>{plat}: "{ver}"', block.group(0), count=1)
        return front[:start] + new_block + front[end:]
    if block:
        return front[:block.end(0)].rstrip("\n") + f'\n  {plat}: "{ver}"\n' + front[block.end(0):].lstrip("\n")
    return front + f'\nplatforms:\n  {plat}: "{ver}"'


def newest_note_heading(body):
    found = [vtuple(m.group(1)) for m in re.finditer(r"^###\s+v?(\d+\.\d+\.\d+)", body, re.M)]
    found = [f for f in found if f]
    return max(found) if found else None


def embeds(body):
    """[(linha inteira, caminho no vault)] dos embeds de instaladores."""
    out = []
    for m in re.finditer(r"^!\[\[([^|\]]+)(?:\|[^\]]*)?\]\][ \t]*$", body, re.M):
        if m.group(1).strip().endswith(INSTALLER_EXT):
            out.append((m.group(0), m.group(1).strip()))
    return out


def find_installer(repo, spec, offset):
    best = None
    for pattern in spec["globs"]:
        for path in glob.glob(os.path.join(repo, pattern)):
            t = vtuple(os.path.basename(path))
            if not t:
                continue
            app_t = (t[0] - offset,) + t[1:]
            if best is None or app_t > best[0]:
                best = (app_t, path)
    return best


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--add", action="append", default=[])
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--json", action="store_true")
    ap.add_argument("apps", nargs="*", help="só estes apps (chaves do apps.json)")
    args = ap.parse_args()

    adds = {tuple(a.lower().split(":", 1)) for a in args.add}
    sets = {}
    for s in args.set:
        key, ver = s.split("=", 1)
        app, plat = key.lower().split(":", 1)
        sets[(app, plat)] = ver.strip()

    report, referenced = [], set()
    for key, app in CONFIG["apps"].items():
        if args.apps and key not in args.apps:
            continue
        note_path = os.path.join(ASSETS_ABS, app["note"])
        text = open(note_path, encoding="utf-8").read()
        front, body = split_note(text)
        plats = read_platforms(front)
        repo_ver = changelog_version(app["repo"])
        offset = app.get("installerMajorOffset", 0)
        r = {
            "app": key,
            "note": app["note"],
            "repoVersion": repo_ver,
            "platforms": dict(plats),
            "updates": [],
            "newPlatforms": [],
            "storeBehind": [],
            "releaseNotesMissing": None,
            "applied": [],
        }

        for plat, spec in app.get("installers", {}).items():
            found = find_installer(app["repo"], spec, offset)
            if not found:
                continue
            app_t, src = found
            current = vtuple(plats.get(plat))
            item = {"platform": plat, "version": vstr(app_t), "file": src,
                    "current": plats.get(plat)}
            if plat not in plats:
                if not (args.apply and (key, plat) in adds):
                    r["newPlatforms"].append(item)
                    continue
            elif current and app_t <= current:
                continue
            else:
                r["updates"].append(item)
            if not args.apply:
                continue

            # copia o instalador e troca (ou cria) o embed da plataforma
            name = os.path.basename(src)
            dest = os.path.join(ASSETS_ABS, name)
            shutil.copy2(src, dest)
            ext = os.path.splitext(name)[1]
            label = f"{spec['label']} ({ext}, versão {vstr(app_t)})"
            new_line = f"![[{ASSETS}/{name}|{label}]]"
            old = next((line for line, p in embeds(body)
                        if re.match(rf"^!\[\[[^|]*\|{re.escape(spec['label'])}\b", line)), None)
            if old:
                body = body.replace(old, new_line, 1)
            else:
                m = re.search(r'(<div class="downloads">.*?)(\n</div>)', body, re.S)
                if not m:
                    raise SystemExit(f"{app['note']}: sem <div class=\"downloads\"> para o novo link")
                body = body[:m.start(2)] + "\n" + new_line + "\n" + body[m.start(2):]
            front = write_platform(front, plat, vstr(app_t))
            plats[plat] = vstr(app_t)
            r["applied"].append(f"{plat} → {vstr(app_t)} ({name})")

        for plat in app.get("stores", []):
            if (key, plat) in sets:
                front = write_platform(front, plat, sets[(key, plat)])
                plats[plat] = sets[(key, plat)]
                r["applied"].append(f"{plat} → {sets[(key, plat)]} (--set)")
            cur = vtuple(plats.get(plat))
            if repo_ver and (cur is None or vtuple(repo_ver) > cur):
                r["storeBehind"].append({"platform": plat, "current": plats.get(plat),
                                         "repoVersion": repo_ver})

        newest_heading = newest_note_heading(body)
        latest = max((vtuple(v) for v in plats.values() if vtuple(v)), default=None)
        if latest and (newest_heading is None or latest > newest_heading):
            r["releaseNotesMissing"] = {"newestInNote": vstr(newest_heading),
                                        "publishedUpTo": vstr(latest)}

        if r["applied"]:
            if latest:
                front = re.sub(r"^version:.*$", f"version: {vstr(latest)}", front, count=1, flags=re.M)
            with open(note_path, "w", encoding="utf-8", newline="\n") as f:
                f.write(f"---\n{front}\n---\n{body}")
            r["platforms"] = dict(plats)
        for _, p in embeds(body):
            referenced.add(os.path.normcase(os.path.join(VAULT, p)))
        report.append(r)

    # instaladores no vault que nenhuma nota de downloads cita mais
    all_bodies = ""
    for app in CONFIG["apps"].values():
        all_bodies += open(os.path.join(ASSETS_ABS, app["note"]), encoding="utf-8").read()
    orphans = [f for f in sorted(os.listdir(ASSETS_ABS))
               if f.endswith(INSTALLER_EXT) and f not in all_bodies]

    out = {"apps": report, "orphans": orphans}
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return
    for r in report:
        print(f"== {r['app']}  (CHANGELOG: {r['repoVersion']})  {r['platforms']}")
        for u in r["updates"]:
            print(f"   instalador novo  {u['platform']}: {u['current']} → {u['version']}  {u['file']}")
        for u in r["newPlatforms"]:
            print(f"   plataforma fora do site  {u['platform']}: {u['version']}  {u['file']}")
        for s in r["storeBehind"]:
            print(f"   loja/web atrás do CHANGELOG  {s['platform']}: {s['current']} (projeto {s['repoVersion']})")
        if r["releaseNotesMissing"]:
            m = r["releaseNotesMissing"]
            print(f"   novidades faltando: nota vai até {m['newestInNote']}, publicado até {m['publishedUpTo']}")
        for a in r["applied"]:
            print(f"   APLICADO {a}")
    if orphans:
        print("== instaladores no vault sem link: " + ", ".join(orphans))


if __name__ == "__main__":
    sys.exit(main())
