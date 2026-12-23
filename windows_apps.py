"""Opt-in Windows package management. No filesystem or registry deletion."""
import json
import os
from pathlib import Path


NAMES = {
    "Microsoft.OutlookForWindows":"Outlook",
    "Microsoft.MicrosoftEdge.Stable":"Microsoft Edge",
    "Microsoft.Edge.GameAssist":"Edge Game Assist",
    "Microsoft.BingNews":"Microsoft News",
    "Microsoft.BingWeather":"Weather",
    "Microsoft.GetHelp":"Get Help",
    "Microsoft.Getstarted":"Tips",
    "Microsoft.MicrosoftOfficeHub":"Microsoft 365",
    "Microsoft.MicrosoftSolitaireCollection":"Microsoft Solitaire",
    "Microsoft.MicrosoftStickyNotes":"Sticky Notes",
    "Microsoft.People":"People",
    "Microsoft.PowerAutomateDesktop":"Power Automate",
    "Microsoft.Todos":"Microsoft To Do",
    "Microsoft.Windows.DevHome":"Dev Home",
    "Microsoft.WindowsFeedbackHub":"Feedback Hub",
    "Microsoft.WindowsMaps":"Maps",
    "Microsoft.YourPhone":"Phone Link",
    "Microsoft.ZuneMusic":"Media Player",
    "Microsoft.ZuneVideo":"Movies & TV",
    "Microsoft.XboxGamingOverlay":"Xbox Game Bar",
    "Microsoft.GamingApp":"Xbox",
    "MicrosoftTeams":"Teams Personal",
    "MSTeams":"Microsoft Teams",
    "Clipchamp.Clipchamp":"Clipchamp",
}


def orphan_profiles(state, local):
    """A profile can outlive its package. Never include WebView2 or classic Outlook."""
    present = {item["id"] for item in state["items"] if item["installed"]}
    profiles = []
    for name, rel in (("Microsoft.MicrosoftEdge.Stable",r"Microsoft\Edge\User Data"),
                      ("Microsoft.OutlookForWindows",r"Microsoft\Olk")):
        if name in present:
            continue
        if name == "Microsoft.MicrosoftEdge.Stable" and any(
            (Path(base)/r"Microsoft\Edge\Application\msedge.exe").is_file()
            for base in (local,os.environ["ProgramFiles"],os.environ.get("ProgramFiles(x86)",local))):
            continue
        p=Path(local,rel)
        if p.is_dir() and not p.is_junction() and not p.is_symlink() and p.resolve()==p:
            profiles.append(dict(id=name,name=NAMES[name],path=str(p)))
    return profiles

LIST = r"""
$ErrorActionPreference='Stop'
$all=@(Get-AppxPackage -PackageTypeFilter Main)
$prov=@()
try {$prov=@(Get-AppxProvisionedPackage -Online -ErrorAction Stop)} catch { 'NO_PROVISION' }
foreach($name in $names){
    $pkg=@($all | Where-Object {$_.Name -eq $name})
    $future=@($prov | Where-Object {$_.DisplayName -eq $name})
    if($pkg.Count -or $future.Count) {
        $locked=@($pkg | Where-Object {$_.NonRemovable -or $_.IsFramework -or $_.IsResourcePackage -or $_.IsPartOfSystem})
        '@@'+([ordered]@{id=$name;installed=($pkg.Count -gt 0);provisioned=($future.Count -gt 0);
            version=[string]($pkg|Select-Object -First 1).Version;locked=($locked.Count -gt 0)}|ConvertTo-Json -Compress)
    }
}
"""

REMOVE = r"""
$ErrorActionPreference='Stop'
$pkg=@(Get-AppxPackage -Name $name -PackageTypeFilter Main | Where-Object {$_.Name -eq $name})
if(@($pkg|Where-Object {$_.NonRemovable -or $_.IsFramework -or $_.IsResourcePackage -or $_.IsPartOfSystem}).Count){
    throw 'Windows protects this component'
}
foreach($item in $pkg){Remove-AppxPackage -Package $item.PackageFullName -ErrorAction Stop}
if($future){
    Get-AppxProvisionedPackage -Online | Where-Object {$_.DisplayName -eq $name} | ForEach-Object {
        Remove-AppxProvisionedPackage -Online -PackageName $_.PackageName -ErrorAction Stop | Out-Null
    }
}
"""


def inventory(run):
    code, out = run("$names=@('"+"','".join(NAMES)+"');"+LIST)
    if code:
        raise OSError(out[:500])
    items = [json.loads(line[2:]) for line in out.splitlines() if line.startswith("@@")]
    for row in items:
        row["name"]=NAMES[row["id"]]
    return dict(items=items,provision="NO_PROVISION" not in out)


def remove(run, name, future):
    if name not in NAMES or type(future) is not bool:
        raise ValueError("Unknown package or scope")
    state=inventory(run)
    row=next((r for r in state["items"] if r["id"]==name),None)
    if not row or row["locked"] or (future and not state["provision"]):
        raise ValueError("Package unavailable or protected")
    code,out=run("$name='"+name+"';$future=$"+str(future).lower()+";"+REMOVE)
    after=inventory(run)
    left=next((r for r in after["items"] if r["id"]==name),None)
    if code or (left and (left["installed"] or future and left["provisioned"])) or future and not after["provision"]:
        after["error"]=out[:500] or "Windows could not confirm removal"
    return after
