"""Conservative, source-controlled discovery rules. A name is never proof of identity."""
from dataclasses import dataclass
import ntpath
import re


@dataclass(frozen=True)
class Provider:
    key: str
    title: str
    names: tuple[str, ...]
    binaries: tuple[str, ...]
    publishers: tuple[str, ...]
    games: tuple[str, ...] = ()
    discovery_only: bool = False


PROVIDERS = (
    Provider("ace", "腾讯 ACE", ("AntiCheatExpert Service", "AntiCheatExpert Protection", "ACE-BASE", "ACE-ADVT", "ACE-GAME"),
             ("SGuard64.exe", "SGuardSvc64.exe", "SGuard32.exe", "SGuardSvc32.exe", "ACE-BASE.sys", "ACE-ADVT.sys", "ACE-GAME.sys"),
             ("Tencent Technology (Shenzhen) Company Limited", "Tencent Technology(Shenzhen) Company Limited", "Shenzhen Tencent Computer Systems Company Limited", "ACEVILLE PTE LTD"),
             ("DeltaForceClient-Win64-Shipping.exe", "CrossFire.exe", "VALORANT-Win64-Shipping.exe")),
    # Unreviewed PAC aliases still require enrollment; MessageTransfer has a narrow rule below.
    Provider("perfect", "完美竞技平台 · PAC", ("MessageTransfer", "PWAService", "PerfectWorldAntiCheat", "PAC"),
             ("MessageTransfer.sys", "PWAService.exe", "PerfectWorldAntiCheat.sys", "PAC.sys", "perfectworld.exe", "pwautil.exe", "WmgpOptimizer.exe"), (),
             ("cs2.exe", "csgo.exe", "perfectworld.exe", "pwautil.exe", "WmgpOptimizer.exe", "完美世界竞技平台.exe"), True),
    Provider("eac", "Easy Anti-Cheat", ("EasyAntiCheat", "EasyAntiCheat_EOS"),
             ("EasyAntiCheat.exe", "EasyAntiCheat_EOS.exe", "EasyAntiCheat.sys", "EasyAntiCheat_EOS.sys"),
             ("EasyAntiCheat Oy", "Epic Games, Inc."), ("FortniteClient-Win64-Shipping.exe",)),
    Provider("battleye", "BattlEye", ("BEService", "BEDaisy"),
             ("BEService.exe", "BEService_x64.exe", "BEDaisy.sys"),
             ("BattlEye Innovations e.K.",), ("TslGame.exe", "RainbowSix.exe", "DayZ_x64.exe")),
    Provider("vanguard", "Riot Vanguard", ("vgc", "vgk"), ("vgc.exe", "vgk.sys", "vgtray.exe"),
             ("Riot Games, Inc.",), ("VALORANT-Win64-Shipping.exe", "League of Legends.exe", "RiotClientServices.exe")),
    Provider("faceit", "FACEIT", ("FACEIT", "FACEITService"), ("FACEIT.sys", "FACEITService.exe", "faceitclient.exe"),
             ("FACE IT LIMITED", "FACEIT LIMITED"), ("cs2.exe", "faceitclient.exe")),
)


PERFECT_MESSAGE_TRANSFER_PUBLISHER = "完美世界征奇（上海）多媒体科技有限公司"


def reviewed_message_transfer(item) -> bool:
    """Exact exception for the observed PAC filter; never authorize other file-system drivers."""
    return (item.provider == "perfect" and item.name.casefold() == "messagetransfer"
            and ntpath.basename(item.path).casefold() == "messagetransfer.sys"
            and item.kind == "driver" and item.service_type == 2
            and item.publisher == PERFECT_MESSAGE_TRANSFER_PUBLISHER
            and item.signature == "Valid" and bool(item.digest))


def candidate(name: str, path: str = "") -> Provider | None:
    name, base = name.casefold(), ntpath.basename(path).casefold()
    for provider in PROVIDERS:
        if name in {s.casefold() for s in provider.names} or base in {s.casefold() for s in provider.binaries}:
            return provider
    return None


def binary_path(command: str, windows: str = r"C:\Windows") -> str:
    """Resolve only unambiguous, local SCM paths. Never execute an ImagePath."""
    value = command.strip()
    value = re.sub(r"%SystemRoot%|%windir%", lambda _: windows, value, flags=re.I)
    if value.lower().startswith("\\systemroot\\"):
        value = windows + value[11:]
    if value.startswith("\\??\\"):
        value = value[4:]
    if value.lower().startswith("system32\\"):
        value = ntpath.join(windows, value)
    if value.startswith('"'):
        match = re.match(r'^"([^"\r\n]+\.(?:exe|sys))"(?:\s.*)?$', value, re.I)
    else:
        # Unquoted executable paths with spaces have ambiguous Windows resolution.
        match = re.match(r'^([^\s"\r\n]+\.(?:exe|sys))(?:\s.*)?$', value, re.I)
    if not match:
        return ""
    path = ntpath.normpath(match.group(1))
    if not re.match(r"^[A-Za-z]:\\", path) or ":" in path[2:]:
        return ""
    return path
