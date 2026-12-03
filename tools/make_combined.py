"""Builds the combined FOMOD: LoS II Dynamic Lantern Lighting (main mod, WhiteRun add-ons, Embers XD ISL + its patches)
plus LoS2 Control (SKSE plugin, updated LoS2-DLL.esp + Light Placer json, optional menu translations).

    python tools/make_combined.py <version> <LoS2 Control release zip> <LoS II Dynamic Lantern Lighting 3.x zip> <LoS II DLL Embers XD zip>

The three inputs are the published zips (nothing is rebuilt here, nothing is uploaded). Output: dist/LoS2-Combined.<version>.zip.
"""
import hashlib
import os
import sys
import xml.dom.minidom
import zipfile
from xml.sax.saxutils import escape

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
version, ctl_zip, base_zip, emb_zip = sys.argv[1:5]
for p in (ctl_zip, base_zip, emb_zip):
    assert os.path.isfile(p), f"missing: {p}"
out = os.path.join(root, "dist", f"LoS2-Combined.{version}.zip")

files = {}


def take(zpath, src_prefix, dst_prefix, skip=()):
    n = 0
    with zipfile.ZipFile(zpath) as z:
        for name in z.namelist():
            if name.endswith("/") or not name.startswith(src_prefix):
                continue
            if any(name.startswith(s) for s in skip):
                continue
            files[dst_prefix + name[len(src_prefix):]] = z.read(name)
            n += 1
    assert n, f"nothing taken from {zpath} {src_prefix}"


# --- main mod (littlefot / Julio005) ---
take(base_zip, "_main/", "main/")
take(base_zip, "Always ON/", "sched-always/")
take(base_zip, "Night Only/", "sched-night/")
take(base_zip, "Weather-dependent/", "sched-weather/")
take(base_zip, "WhiteRun GuardTower Lanterns/", "whiterun-guardtower/")
take(base_zip, "WhiteRun Lanterns/", "whiterun/")
take(base_zip, "FOMOD/IMAGES/", "fomod/images/")
# --- Embers XD ISL ---
take(emb_zip, "meshes/", "embers/meshes/")
take(emb_zip, "LightPlacer/EmbersXD/", "embers/LightPlacer/EmbersXD/")
take(emb_zip, "LightPlacer/based_lighting/", "embers-basedlighting/LightPlacer/based_lighting/")
take(emb_zip, "LightPlacer/Simple Lighting Overhaul/", "embers-slo/LightPlacer/Simple Lighting Overhaul/")
# --- LoS2 Control ---
take(ctl_zip, "core/", "control-core/")
take(ctl_zip, "addon/", "control-addon/")
# the repository copy of the addon files (addon/) is the co-author's current one and wins over the release zip
_ad = os.path.join(root, "addon")
for _d, _, _fs in os.walk(_ad):
    for _f in _fs:
        _p = os.path.join(_d, _f)
        files["control-addon/" + os.path.relpath(_p, _ad).replace(os.sep, "/")] = open(_p, "rb").read()
take(ctl_zip, "dll-ng/", "control-dll-ng/")
take(ctl_zip, "dll-legacy/", "control-dll-legacy/")
take(ctl_zip, "lang-", "control-lang-")  # lang-<language>/...
for n in ("LICENSE", "NOTICE", "README.md"):
    with zipfile.ZipFile(ctl_zip) as z:
        files["LoS2-Control-" + n] = z.read(n)

langs = sorted({n.split("/")[0][len("control-lang-"):] for n in files if n.startswith("control-lang-")})


def plugin(name, desc, folders, kind="Optional", flag=None, image=None, dep=None):
    fl = "".join(f'<folder source="{s}" destination="" priority="{p}"/>' for s, p in folders)
    fl = f"<files>{fl}</files>" if fl else "<files/>"
    cf = f'<conditionFlags><flag name="{flag[0]}">{flag[1]}</flag></conditionFlags>' if flag else ""
    img = f'<image path="{image}"/>' if image else ""
    if dep:  # (version, type when >= version, type otherwise)
        td = (f'<typeDescriptor><dependencyType><defaultType name="{dep[2]}"/><patterns><pattern><dependencies>'
              f'<gameDependency version="{dep[0]}"/></dependencies><type name="{dep[1]}"/></pattern></patterns>'
              f'</dependencyType></typeDescriptor>')
    else:
        td = f'<typeDescriptor><type name="{kind}"/></typeDescriptor>'
    return f'<plugin name="{escape(name)}"><description>{escape(desc)}</description>{img}{cf}{fl}{td}</plugin>'


def group(name, kind, plugins):
    return f'<group name="{escape(name)}" type="{kind}"><plugins order="Explicit">{"".join(plugins)}</plugins></group>'


def step(name, groups, visible=None):
    vis = ""
    if visible:
        vis = f'<visible><dependencies operator="And"><flagDependency flag="{visible[0]}" value="{visible[1]}"/></dependencies></visible>'
    return f'<installStep name="{escape(name)}">{vis}<optionalFileGroups order="Explicit">{"".join(groups)}</optionalFileGroups></installStep>'


steps = []
# 1 main + schedule
steps.append(step("Installation", [
    group("Main Plugin and meshes", "SelectAny", [plugin(
        "LoS II Dynamic Lantern Lighting",
        "Main plugin and the ISL lantern meshes.\n\nメインプラグイン\n\nCreated by littlefot", [("main", 0)], kind="Required")]),
    group("How to Light a Lantern", "SelectExactlyOne", [
        plugin("Always ON", "Always on.\n\n常にオン\n\nCreated by littlefot", [("sched-always", 0)]),
        plugin("Night Only", "On only at night. (Lighting hours: 7:00 PM to 7:00 AM the following day)\n\n夜間のみオン。（点灯時間は夜間時間19時～翌日７時）\n\nCreated by littlefot", [("sched-night", 0)]),
        plugin("Weather-dependent", "On only at night (Lighting hours: 7:00 PM to 7:00 AM the following day); if registered inclement weather is detected during the daytime off-hours, the light will remain on or turn on.\n\n夜間のみオン（点灯時間は夜間時間19時～翌日７時）の日中の消灯時間中に、登録された悪天候が確認されると継続点灯、または点灯します。\n\nCreated by littlefot", [("sched-weather", 0)]),
        plugin("LoS2 Control (SKSE plugin): schedule and menu",
               "Replaces the fixed schedule with an in-game menu (SKSE Menu Framework, page LoS2 Control): night hours or sunrise/sunset, an editable weather list, Always on / Always off, and Brightness and Distance sliders. Installs the SKSE plugin, an updated LoS2-DLL.esp (adds the LoS2C_LightsOn global) and updated Light Placer json files whose conditions read it. Needs SKSE Menu Framework and Address Library.\n\nThe next page lets you pick the plugin build.",
               [("control-core", 0), ("control-addon", 10)], flag=("control", "on")),
    ]),
    group("Options", "SelectAny", [
        plugin("WhiteRun GuardTower Lanterns", "Add lanterns to the White Run Guard Tower, both on the outside and inside.\nIf you have made significant modifications to Whiterun, there will be no compatibility.\n\nホワイトランガードタワーに外側と内側からランタンを追加します。\nホワイトランを大きく改変している場合互換性はありません。\n\nCreated by littlefot",
               [("whiterun-guardtower", 0)], image="fomod/images/WhiteRun GuardTower Lanterns.jpg"),
        plugin("WhiteRun Lanterns", "Adds lanterns inside Whiterun.\nThis mod is not compatible if you have made significant modifications to Whiterun.\n\nホワイトラン内部にランタンを追加します。\nホワイトランを大きく改変している場合、互換性はありません。\n\nCreated by Julio005",
               [("whiterun", 0)], image="fomod/images/Whiterun Lanterns.jpg"),
        plugin("Embers XD ISL", "Inverse Square Lighting for Embers XD fires, torches and campfires (meshes and the Light Placer json). Needs Embers XD. The next page offers the compatibility patches.",
               [("embers", 0)], flag=("embers", "on")),
    ]),
]))
# 2 DLL build (only with LoS2 Control)
steps.append(step("LoS2 Control: plugin build", [group("Plugin (DLL)", "SelectExactlyOne", [
    plugin("Skyrim SE / AE 1.6.1170 and newer", "The current build (alandtse CommonLibSSE-NG). Pick this for Skyrim SE/AE 1.6.1170 and newer, including 1.7.x.",
           [("control-dll-ng", 0)], dep=("1.6.1170.0", "Recommended", "Optional")),
    plugin("Skyrim VR / 1.6.1130 and older", "The older build (CharmedBaryon CommonLibSSE-NG): Skyrim VR, SE 1.5.97 and AE up to 1.6.1130 (for example 1.6.1160). The VR build is untested in the headset.",
           [("control-dll-legacy", 0)], dep=("1.6.1170.0", "Optional", "Recommended")),
])], visible=("control", "on")))
# 3 menu language
if langs:
    steps.append(step("LoS2 Control: menu language", [group("Menu language (optional)", "SelectAny", [
        plugin(l.capitalize(), f"Menu translation ({l}). The menu follows the language the game runs in. Needs the {l} font switched on in SKSEMenuFramework.ini, under [Fonts].",
               [(f"control-lang-{l}", 0)]) for l in langs])], visible=("control", "on")))
# 4 Embers patches
steps.append(step("Embers XD ISL: compatibility patches", [
    group("Based Lighting Configs", "SelectAtMostOne", [
        plugin("No, I don't use Based Lighting Configs", "Skip this patch. Choose this if you don't have the \"Based Lighting Configs\" mod installed.", [], kind="Recommended"),
        plugin("Yes, patch Based Lighting Configs", "Installs a trimmed override of Based Lighting Configs' fire.json and torches.json that removes only the mesh entries already lit by this mod, preventing duplicate/stacked shadow-casting lights on the same fire, torch, and brazier meshes.\n\nIMPORTANT: this mod must be placed BELOW \"Based Lighting Configs\" in your mod list (Mod Organizer 2 left pane), otherwise the original files win and the fix does not apply.",
               [("embers-basedlighting", 0)]),
    ]),
    group("Simple Lighting Overhaul / Dancing Lights", "SelectAtMostOne", [
        plugin("No, I don't use Simple Lighting Overhaul or Dancing Lights", "Skip this patch. Choose this if you don't have \"Simple Lighting Overhaul\" or \"Dancing Lights\" installed.", [], kind="Recommended"),
        plugin("Yes, patch Simple Lighting Overhaul / Dancing Lights", "Installs a trimmed override of SLO's \"SLO - Embers ISL.json\" that removes only the mesh entries already lit by this mod, preventing a duplicate shadow-casting light on the same meshes. Applies to both Simple Lighting Overhaul and its Dancing Lights copy.\n\nIMPORTANT: this mod must be placed BELOW both in your mod list, otherwise the original file wins and the fix does not apply.",
               [("embers-slo", 0)]),
    ]),
], visible=("embers", "on")))

cfg = ('<?xml version="1.0" encoding="utf-8"?>\n<config xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
       'xsi:noNamespaceSchemaLocation="http://qconsulting.ca/fo3/ModConfig5.0.xsd">'
       '<moduleName>LoS II Dynamic Lantern Lighting</moduleName>'
       f'<installSteps order="Explicit">{"".join(steps)}</installSteps></config>')
xml.dom.minidom.parseString(cfg.encode("utf-8"))
info = (f'<?xml version="1.0" encoding="utf-8"?>\n<fomod><Name>LoS II Dynamic Lantern Lighting</Name>'
        f'<Author>littlefot and Julio005</Author><Version>{version}</Version>'
        '<Website>https://www.nexusmods.com/skyrimspecialedition/mods/183596</Website><Groups>Miscellaneous</Groups>'
        '<Game>skyrimSpecialEdition</Game></fomod>')
xml.dom.minidom.parseString(info.encode("utf-8"))
files["fomod/ModuleConfig.xml"] = cfg.encode("utf-8")
files["fomod/info.xml"] = info.encode("utf-8")

# every folder the config names must exist; every image too
import re
for s in set(re.findall(r'source="([^"]+)"', cfg)):
    assert any(n.startswith(s + "/") for n in files), f"empty source folder: {s}"
for i in set(re.findall(r'<image path="([^"]+)"', cfg)):
    assert i in files, f"missing image {i}"

os.makedirs(os.path.dirname(out), exist_ok=True)
if os.path.exists(out):
    os.remove(out)
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for n in sorted(files):
        z.writestr(n, files[n])
print(f"{len(files)} files, {os.path.getsize(out)} bytes")
print(out)
print("sha256", hashlib.sha256(open(out, "rb").read()).hexdigest())
