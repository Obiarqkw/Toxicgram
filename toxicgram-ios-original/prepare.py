#!/usr/bin/env python3
"""Deterministic overlay on the pinned Telegram-iOS source tree.
Only the Toxicgram delegate runs; the stock MTProto account bootstrap is not used.
"""
import json, pathlib, sys, struct, zlib, binascii, shutil
root=pathlib.Path(sys.argv[1]).resolve()
overlay=pathlib.Path(__file__).resolve().parent

def edit(path, old, new, expected_count=1, replace_count=-1):
    p=root/path
    s=p.read_text()
    if s.count(old)!=expected_count:
        raise RuntimeError(f"Upstream anchor changed: {path}: {old[:120]}")
    p.write_text(s.replace(old,new,replace_count),encoding="utf-8")

def main():
    import subprocess
    expected=(overlay/"upstream.txt").read_text().strip()
    if subprocess.check_output(["git","rev-parse","HEAD"],cwd=root,text=True).strip()!=expected:
        raise RuntimeError("Unexpected upstream revision")
    app=root/"Telegram/Telegram-iOS"
    shutil.copyfile(overlay/"ToxicgramNative.swift",app/"ToxicgramNative.swift")
    edit("Telegram/Telegram-iOS/main.m",'@"AppDelegate"','@"ToxicgramPortDelegate"')
    edit("Telegram/BUILD",'        "Telegram-iOS/Application.swift",','        "Telegram-iOS/Application.swift",\n        "Telegram-iOS/ToxicgramNative.swift",')
    edit("Telegram/BUILD",'        "//submodules/TelegramUI:TelegramUI",\n        "//third-party/boringssl:crypto",','        "//submodules/TelegramUI:TelegramUI",\n        "//submodules/Display:Display",\n        "//submodules/SolidRoundedButtonNode:SolidRoundedButtonNode",\n        "//submodules/AnimatedStickerNode:AnimatedStickerNode",\n        "//submodules/TelegramAnimatedStickerNode:TelegramAnimatedStickerNode",\n        "//third-party/boringssl:crypto",')
    edit("Telegram/BUILD",'minimum_os_version = "15.0"','minimum_os_version = "17.0"')
    edit("Telegram/BUILD",'<key>CFBundleDisplayName</key>\n    <string>Telegram</string>','<key>CFBundleDisplayName</key>\n    <string>Toxicgram</string>',2)
    edit("Telegram/BUILD",'<key>CFBundleName</key>\n    <string>Telegram</string>','<key>CFBundleName</key>\n    <string>Toxicgram</string>',7)
    # Localized display names must not override the independent app's branding.
    for p in app.glob("*.lproj/InfoPlist.strings"):
        raw=p.read_bytes()
        enc="utf-16" if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
        s=raw.decode(enc)
        import re
        s=re.sub(r'(?m)^(\s*"?CFBundleDisplayName"?\s*=\s*)"[^"]*"\s*;',r'\1"Toxicgram";',s)
        p.write_bytes(s.encode(enc))
    # No stock app icon or alternate Telegram icons in this target.
    icons=app/"ToxicgramIcon.xcassets"/"AppIcon.appiconset"
    icons.mkdir(parents=True,exist_ok=True)
    (icons.parent/"Contents.json").write_text(json.dumps({"info":{"author":"xcode","version":1}}))
    (icons/"Contents.json").write_text(json.dumps({"images":[{"filename":"Icon.png","idiom":"universal","platform":"ios","size":"1024x1024"}],"info":{"author":"xcode","version":1}}))
    def chunk(t,d):
        return struct.pack(">I",len(d))+t+d+struct.pack(">I",binascii.crc32(t+d)&0xffffffff)
    n=1024
    rows=[]
    for y in range(n):
        row=bytearray([0])
        for x in range(n):
            # Own blue chat emblem, not a paper plane.
            a=0.65*x/n+0.35*y/n
            rgb=(int(15+21*a),int(83+77*a),int(163+63*a))
            bubble=((x-512)/325)**2+((y-450)/250)**2<=1
            tail=470<=x<=640 and 625<=y<=785 and x<=640-(y-625)*0.8
            if bubble or tail:rgb=(248,252,255)
            if (350<=x<=674 and 350<=y<=410) or (482<=x<=542 and 410<=y<=580):rgb=(23,114,208)
            row.extend(rgb)
        rows.append(bytes(row))
    (icons/"Icon.png").write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",n,n,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(b"".join(rows),9))+chunk(b"IEND",b""))
    edit("Telegram/BUILD",'    app_icons = [ ":{}_icon".format(name) for name in composer_icon_folders ],\n    alternate_icons = [\n        ":{}".format(name) for name in alternate_icon_folders\n    ],','    app_icons = glob(["Telegram-iOS/ToxicgramIcon.xcassets/**/*"]),\n    alternate_icons = [],')
    # iOS 17 deployment target: replace deprecated diagnostic-only Mach-O APIs.
    edit("submodules/BuildConfigExtra/Sources/BuildConfigExtra.m",
         "    const NXArchInfo *archInfo = NXGetArchInfoFromCpuType(swap32(header->cputype), swap32(header->cpusubtype));\n    if (archInfo != NULL) {\n        printf(\"Architecture: %s\\n\", archInfo->name);\n    }",
         "    // Log the Mach-O CPU fields directly; NXArchInfo was removed from supported iOS APIs.\n    printf(\"Architecture: CPU type %u, subtype %u\\n\", (unsigned)swap32(header->cputype), (unsigned)swap32(header->cpusubtype));")
    # The pinned rules_apple unconditionally embeds a device profile even when
    # upstream's disableProvisioningProfiles flag is set. Only skip this step
    # for the explicitly unsigned CI artifact; signed builds keep validation.
    edit("build-system/bazel-rules/rules_apple/apple/internal/ios_rules.bzl",
         "    if platform_prerequisites.platform.is_device:\n        processor_partials.append(\n            partials.provisioning_profile_partial(\n                actions = actions,\n                profile_artifact = provisioning_profile,",
         "    if platform_prerequisites.platform.is_device and (provisioning_profile or \"disable_legacy_signing\" not in features):\n        processor_partials.append(\n            partials.provisioning_profile_partial(\n                actions = actions,\n                profile_artifact = provisioning_profile,",5,1)
    # iOS 17 deployment makes old UIKit API warnings fatal in upstream modules.
    # Preserve these diagnostics, but do not promote deprecations alone to errors.
    # Keep building independent targets to collect real failures in one CI log.
    edit("build-system/Make/Make.py", "        self.common_build_args = [\n        ]", "        self.common_build_args = [\n            '--copt=-Wno-error=deprecated-declarations',\n            '--cxxopt=-Wno-error=deprecated-declarations',\n            '--keep_going',\n        ]")
    # Explicitly disable unported extensions and real provisioning for development.
    edit("build-system/Make/Make.py","        if self.disable_provisioning_profiles:\n            combined_arguments += ['--//Telegram:disableProvisioningProfiles']\n\n        combined_arguments += self.common_args\n        combined_arguments += self.common_build_args","        if self.disable_provisioning_profiles:\n            combined_arguments += ['--//Telegram:disableProvisioningProfiles']\n        combined_arguments += ['--//Telegram:disableExtensions', '--features=disable_legacy_signing']\n\n        combined_arguments += self.common_args\n        combined_arguments += self.common_build_args",2)
    edit("build-system/Make/Make.py","    bazel_command_line.set_split_swiftmodules(arguments.enableParallelSwiftmoduleGeneration)\n\n    bazel_command_line.invoke_build()","    bazel_command_line.set_split_swiftmodules(arguments.enableParallelSwiftmoduleGeneration)\n    bazel_command_line.set_disable_provisioning_profiles()\n\n    bazel_command_line.invoke_build()")
    config={"bundle_id":"com.toxicgram.ios","api_id":"0","api_hash":"0"*32,"team_id":"0000000000","app_center_id":"","is_internal_build":"true","is_appstore_build":"false","appstore_id":"0","app_specific_url_scheme":"toxicgram","premium_iap_product_id":"","enable_siri":False,"enable_icloud":False}
    (root/"build-system/toxicgram-configuration.json").write_text(json.dumps(config,indent=2))
    print("Applied Toxicgram original-source development overlay",expected)
if __name__=="__main__":main()
