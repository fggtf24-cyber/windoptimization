"""NVIDIA public catalog, exact-version press coverage and interactive setup."""
import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse as url
import urllib.request as http
import xml.etree.ElementTree as ET
from pathlib import Path

SITE = "https://www.nvidia.com"
DRIVERS = SITE+"/en-us/geforce/drivers/"
lock = threading.Lock()
cache = {}
packages = {}
links = {DRIVERS}
install_lock = threading.Lock()


def fetch(address):
    request = http.Request(address,headers={"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with http.urlopen(request,timeout=12) as response:
        if url.urlparse(response.url).scheme!="https":
            raise ValueError("HTTPS required")
        data=response.read(3_000_001)
        if len(data)>3_000_000:
            raise ValueError("Response too large")
        return data


def product(card, xml):
    clean=lambda s:re.sub(r"^nvidia\s+","",s.strip().casefold())
    matches={(row.get("ParentID"),row.findtext("Value")) for row in ET.fromstring(xml).iter("LookupValue")
             if clean(row.findtext("Name",""))==clean(card["name"])}
    if len(matches)==1:
        series,model=matches.pop()
        if series and model and series.isdigit() and model.isdigit():
            return series,model
    raise ValueError("No exact GPU match")


def releases(page):
    results={}
    for chunk in re.split(r'class="gridItem driverName"',page)[1:]:
        head=chunk[:650]
        match=re.search(r"driverResults\.aspx/(\d+)/en-us[^>]*>(GeForce Game Ready Driver|NVIDIA Studio Driver)</a>.*?WHQL.*?>(\d{3}\.\d{2})<",head,re.S|re.I)
        if match:
            number,title,version=match.groups()
            branch="Studio" if "studio" in title.lower() else "Game Ready"
            if branch not in results or version>results[branch]["version"]:
                results[branch]=dict(id=number,branch=branch,version=version,page=SITE+"/en-us/drivers/details/"+number+"/")
    if not results:
        raise ValueError("No matching release")
    return list(results.values())


def package_url(address,version):
    return bool(re.fullmatch(r"https://(?:us|uk|international|de|eu)\.download\.nvidia\.com/Windows/"+re.escape(version)+
                             "/"+re.escape(version)+r"-[a-zA-Z0-9._-]+-whql\.exe",address))


def details(item):
    query=url.quote(json.dumps({"ddID":item["id"]},separators=(",",":")),safe="")
    api=SITE+"/services/com.nvidia.services/AEMDriversContent/getDownloadDetails?"+query
    d=json.loads(fetch(api))["driverDetails"]["IDS"][0]["downloadInfo"]
    if (d["Version"]!=item["version"] or str(d["IsWHQL"])!="1" or str(d["IsBeta"])!="0"
            or item["branch"] not in url.unquote(d["Name"]) or not package_url(d["DownloadURL"],d["Version"])):
        raise ValueError("Package mismatch")
    return d["DownloadURL"],d.get("DownloadURLFileSize","")


def articles(version,feed):
    # Headline signal only. Never count a fix, a question or a second headline from the same domain as new evidence.
    result=[]
    domains=set()
    for entry in ET.fromstring(feed).findall("./channel/item"):
        title=entry.findtext("title","").strip()
        address=entry.findtext("link","")
        source=entry.find("source")
        if source is None or not source.text or not re.fullmatch(r"https://news\.google\.com/rss/articles/[A-Za-z0-9_-]+(?:\?oc=\d+)?",address):
            continue
        domain=(url.urlparse(source.get("url","")).hostname or "").removeprefix("www.")
        if not domain or domain in domains or set(re.findall(r"(?<![\d.])\d{3}\.\d{2}(?!\d)",title))!={version}:
            continue
        if not re.search(r"\b(?:nvidia|geforce)\b",title,re.I):
            continue
        problem=bool(re.search(r"\b(?:crash\w*|stutter\w*|freez\w*|black screens?|performance (?:drops?|issues|regressions?)|fps drops?|write loops?|backlash|complaints)\b",title,re.I))
        if re.search(r"\b(?:fix\w*|resolv\w*|address\w*|solv\w*|prevents?|no more|without|hotfix|how to)\b|\?",title,re.I):
            problem=False
        result.append(dict(title=title[:230],source=source.text[:60],link=address,warning=problem))
        domains.add(domain)
    return sorted(result,key=lambda a:not a["warning"])[:6]


def coverage(version):
    address='https://news.google.com/rss/search?q=NVIDIA+%22'+version+'%22&hl=en-US&gl=US&ceid=US:en'
    return articles(version,fetch(address))


def catalog(cards,refresh=False):
    if not cards:
        return []
    key=tuple((c["name"],c["version"]) for c in cards)
    with lock:
        if not refresh and key in cache and time.time()-cache[key][0]<3600:
            return cache[key][1]
        xml=fetch(SITE+"/Download/API/lookupValueSearch.aspx?TypeID=3")
        osid=135 if sys.getwindowsversion().build>=22000 else 57
        data=[]
        for card in cards:
            try:
                series,model=product(card,xml)
                address=SITE+f"/Download/processFind.aspx?dtcid=1&lang=en-us&lid=1&osid={osid}&pfid={model}&psid={series}"
                choices=releases(fetch(address).decode("utf8","replace"))
            except (OSError,ValueError,ET.ParseError):
                data.append(dict(name=card["name"],choices=[],reports={}))
                continue
            versions={c["version"] for c in choices if c["version"]>=card["version"]}|{card["version"]}
            reports={}
            with concurrent.futures.ThreadPoolExecutor(5) as pool:
                news={v:pool.submit(coverage,v) for v in versions}
                jobs={item["id"]:pool.submit(details,item) for item in choices if item["version"]>card["version"]}
                for item in choices:
                    links.add(item["page"])
                    item["ready"]=False
                    if item["id"] in jobs:
                        try:
                            address,size=jobs[item["id"]].result()
                            packages[item["id"]]=(address,item["version"],card["name"],time.time())
                            item.update(ready=True,size=size)
                        except (OSError,ValueError,KeyError,IndexError,TypeError):
                            pass
                for v,future in news.items():
                    try:
                        reports[v]=future.result()
                        links.update(a["link"] for a in reports[v])
                    except (OSError,ValueError,ET.ParseError):
                        reports[v]=None
            data.append(dict(name=card["name"],choices=choices,reports=reports,stamp=time.time()))
        if all(d["choices"] for d in data):
            cache[key]=(time.time(),data)
        return data


def open_source(address):
    if address not in links:
        raise ValueError("Unrecognized source")
    os.startfile(address)


def verify(path):
    script=r"""
$s=Get-AuthenticodeSignature -LiteralPath $env:YAY_DRIVER
if($s.Status -ne 'Valid' -or $s.SignerCertificate.GetNameInfo('SimpleName',$false) -ne 'NVIDIA Corporation'){exit 1}
exit 0
"""
    result=subprocess.run([str(Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"),
                           "-NoProfile","-NonInteractive","-Command","$ErrorActionPreference='Stop';"+script],
                          env={**os.environ,"YAY_DRIVER":str(path)},creationflags=subprocess.CREATE_NO_WINDOW,
                          timeout=90,capture_output=True)
    if result.returncode:
        raise OSError("NVIDIA Authenticode")


def install(number,cards,progress):
    address,version,name,stamp=packages.get(number,("", "", "",0))
    if (time.time()-stamp>7200 or not package_url(address,version)
            or not any(c["name"]==name and c["version"]<version for c in cards)):
        raise ValueError("Refresh NVIDIA")
    if not install_lock.acquire(False):
        raise OSError("Setup already running")
    try:
        with tempfile.TemporaryDirectory(prefix="YayDriver-") as folder:
            path=Path(folder)/"NVIDIA.exe"
            with http.urlopen(address,timeout=60) as response,path.open("xb") as out:
                if not package_url(response.url,version):
                    raise ValueError("NVIDIA download redirect")
                total=int(response.headers.get("Content-Length",0))
                if total>3_000_000_000 or shutil.disk_usage(folder).free < (total or 1_500_000_000)+512*2**20:
                    raise OSError("Not enough temporary space")
                while chunk:=response.read(1024*1024):
                    out.write(chunk)
                    if out.tell()>3_000_000_000:
                        raise ValueError("Unexpected download size")
                    progress("download",out.tell(),total)
                if (total and out.tell()!=total) or out.tell()<50_000_000:
                    raise OSError("Incomplete download")
            progress("verify",0,0)
            verify(path)
            progress("setup",0,0)
            # Interactive vendor wizard. No silent switches or automatic restarts.
            return subprocess.run([str(path)],cwd=folder).returncode
    finally:
        install_lock.release()

