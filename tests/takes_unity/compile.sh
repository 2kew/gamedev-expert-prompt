# Compiles runtime, game code and Unity tests with Unity's compiler and assemblies, for every kind of build and with the
# Input System and uGUI packages present and absent. A package's assembly is only referenced where its define is set.
cd "$(dirname "$0")/../.." && mkdir -p .local/takes-unity/offline && cd .local/takes-unity/offline
D="C:/Program Files/Unity/Hub/Editor/6000.3.25f1/Editor/Data"; T=../../../tests/takes_unity; R=../../../skills/takes/unity
LC=$(ls -d "$D"/Resources/PackageManager/ProjectTemplates/libcache/com.unity.template.3d-cross*/ScriptAssemblies)
comp(){ local o=$1 defs=$2; shift 2
 { echo "-nostdlib+ -langversion:9 -target:library -warn:4 -deterministic"; echo "-out:$o.dll"; echo "-define:$defs"
   echo "-r:\"$D/NetStandard/ref/2.1.0/netstandard.dll\""
   for f in "$D"/Managed/UnityEngine/Unity*.dll; do echo "-r:\"$f\""; done
   case "$defs" in *TAKES_INPUT_SYSTEM*) echo "-r:\"$LC/Unity.InputSystem.dll\"";; esac
   case "$defs" in *TAKES_UGUI*) echo "-r:\"$LC/UnityEngine.UI.dll\"";; esac
   printf '%s\n' "$@"; } > $o.rsp
 dotnet "$D/DotNetSdkRoslyn/csc.dll" -noconfig -nologo @$o.rsp && echo "$o ok"; }
one(){ n=${1%%:*}; d=${1#*:}; mkdir -p $n
 comp $n/Takes "$d" $R/*.cs; comp $n/Game "$d" -r:$n/Takes.dll $T/Game/*.cs
 if [ "${n#Editor}" != "$n" ]; then
  N="-r:\"$D/Resources/PackageManager/BuiltInPackages/com.unity.ext.nunit/net40/unity-custom/nunit.framework.dll\" -r:\"$LC/UnityEngine.TestRunner.dll\" -r:\"$LC/UnityEditor.TestRunner.dll\" -r:\"$D/NetStandard/compat/2.1.0/shims/netfx/mscorlib.dll\""
  comp $n/Takes.Tests "$d" -r:$n/Takes.dll "$N" $T/Play/*.cs; comp $n/Takes.EditorTests "$d" -r:$n/Takes.dll "$N" $T/Editor/*.cs; comp $n/Tools "$d" $T/Tools/*.cs
 fi
 python - $n <<'P'
import sys;n=sys.argv[1];t=open(n+'/Takes.dll','rb').read();g=open(n+'/Game.dll','rb').read();u=lambda s:s.encode('utf-16le')
print(n,'runtime in Takes.dll:',u('replies.jsonl') in t,b'TakesDriver' in t,'| Bind in game:',u('demo_speed') in g,'| bytes',len(t))
P
}
E="UNITY_EDITOR;UNITY_EDITOR_WIN;UNITY_STANDALONE_WIN;UNITY_INCLUDE_TESTS;TAKES_UITK"; W="DEVELOPMENT_BUILD;UNITY_STANDALONE_WIN;TAKES_UITK"
NEW="ENABLE_INPUT_SYSTEM;TAKES_INPUT_SYSTEM"; OLD="ENABLE_LEGACY_INPUT_MANAGER"
for v in "Editor:$E;$NEW;TAKES_UGUI" "EditorOld:$E;$OLD" "EditorBoth:$E;$NEW;$OLD;TAKES_UGUI" "EditorNoPackage:$E;ENABLE_INPUT_SYSTEM" "EditorPackageOff:$E;$OLD;TAKES_INPUT_SYSTEM;TAKES_UGUI" \
 "Dev:$W;$OLD;TAKES_UGUI" "DevBare:DEVELOPMENT_BUILD;UNITY_STANDALONE_WIN;$OLD" "Il2cppDev:$W;$NEW;ENABLE_IL2CPP" "MacDev:DEVELOPMENT_BUILD;UNITY_STANDALONE_OSX;$OLD" \
 "Release:UNITY_STANDALONE_WIN;$NEW;TAKES_UGUI;TAKES_UITK" "ReleaseOld:UNITY_STANDALONE_WIN;$OLD"; do one "$v" > log.${v%%:*} 2>&1 & done; wait
for l in log.*; do cat $l; grep -q "error\|warning" $l && bad=1; done; exit ${bad:-0}
