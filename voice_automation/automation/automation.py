"""
╔══════════════════════════════════════════════════════════════════════════════╗
║               SANKETH-AI  |  Phase 3: PC Automation Engine                   ║
║     Stage 1 & Stage 2: Applications, Hardware, System & Diagnostics          ║
║     Stage 3 Web: Delegates to webautomation.py                               ║
║                                                                              ║
║  Core Capabilities:                                                          ║
║    - Subprocess execution & management for Windows applications (.exe)       ║
║    - Direct Hardware Gamma Screen Brightness & Night Light (Win32 gdi32)     ║
║    - Direct Powercfg Battery Saver Switch without opening Settings           ║
║    - Direct WinRT Radio API Bluetooth Toggle without opening Settings        ║
║    - Native Win32 Multimedia API & keybd_event for Audio & Volume controls   ║
║    - Win32 GetSystemPowerStatus & PowrProf for Battery & Power Management    ║
║    - Netsh WLAN & network diagnostics for Wi-Fi & Connectivity               ║
║    - PyAutoGUI keyboard shortcuts for Task Manager, Snip, Windows navigation ║
║    - Timestamped full-screen and active window Screen Capture                ║
║    - System diagnostics (Date/Time, System Specs, Disk Usage, Top Processes) ║
║    - Session controls (Lock, Sleep, Hibernate, Restart, Shutdown, Cancel)    ║
║    - Dynamic application discovery via Registry App Paths and System PATH    ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import shutil
import winreg
import datetime
import platform
import subprocess
import ctypes
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple

# Support both package-level and direct execution
try:
    from automation.webautomation import open_web_service
except ImportError:
    from webautomation import open_web_service

import pyautogui

# Safety & configuration for PyAutoGUI
pyautogui.FAILSAFE = False
pyautogui.PAUSE = 0.2

# Global registry of child processes launched in the current session
LAUNCHED_PROCESSES: List[subprocess.Popen] = []

# Directory for saving screen captures
SCREENSHOT_DIR = Path("screenshots")
SCREENSHOT_DIR.mkdir(exist_ok=True)

# Hardware Display State tracking
CURRENT_BRIGHTNESS_LEVEL = 80   # Percentage (10% to 100%)
NIGHT_LIGHT_ENABLED = False     # True when warm amber filter is active


# ═════════════════════════════════════════════════════════════════════════════
#  WIN32 STRUCTURES & CONSTANTS
# ═════════════════════════════════════════════════════════════════════════════

class SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]

class MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]

# Win32 Virtual Key Codes
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP   = 0xAF
KEYEVENTF_KEYUP = 0x0002

def press_win32_key(vk_code: int):
    """Sends a hardware keypress and release event via Win32 user32."""
    ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)


# ═════════════════════════════════════════════════════════════════════════════
#  DYNAMIC APPLICATION DISCOVERY & PATH RESOLUTION
# ═════════════════════════════════════════════════════════════════════════════

def resolve_app_path(app_identifier: str) -> Optional[str]:
    """
    Intelligently discovers the absolute executable path on Windows using:
      1. Direct existence check
      2. System PATH (shutil.which)
      3. Windows Registry App Paths (HKLM & HKCU)
      4. Common Program Files & User AppData standard directories
    """
    if os.path.exists(app_identifier) and os.path.isfile(app_identifier):
        return str(Path(app_identifier).resolve())

    target_names = [app_identifier]
    if not app_identifier.lower().endswith(".exe"):
        target_names.append(f"{app_identifier}.exe")
        target_names.append(f"{app_identifier}.cmd")

    for name in target_names:
        found = shutil.which(name)
        if found and os.path.exists(found):
            return str(Path(found).resolve())

    for target in target_names:
        for root_key in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            registry_subpath = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{target}"
            try:
                with winreg.OpenKey(root_key, registry_subpath) as key:
                    path_val, _ = winreg.QueryValueEx(key, "")
                    if path_val and os.path.exists(path_val):
                        return str(Path(path_val).resolve())
            except OSError:
                continue

    local_app_data = os.environ.get("LOCALAPPDATA", "")
    app_data = os.environ.get("APPDATA", "")
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")

    search_dirs = [
        Path(program_files),
        Path(program_files_x86),
        Path(local_app_data) / "Programs" if local_app_data else None,
        Path(local_app_data) / "Microsoft" / "WindowsApps" if local_app_data else None,
        Path(app_data) if app_data else None,
    ]

    for base_dir in search_dirs:
        if not base_dir or not base_dir.exists():
            continue
        for target in target_names:
            matches = list(base_dir.rglob(target))
            if matches:
                return str(matches[0].resolve())

    return None


# ═════════════════════════════════════════════════════════════════════════════
#  APPLICATION CATALOG & PROTOCOL MAPS
# ═════════════════════════════════════════════════════════════════════════════

KNOWN_APP_EXECUTABLES: Dict[str, Dict[str, Any]] = {
    # Text & Code Editors
    "notepad": {"exe": "notepad.exe", "name": "Notepad"},
    "code": {"exe": "code", "fallback_exe": "Code.exe", "name": "Visual Studio Code"},
    "intellij": {"exe": "idea64.exe", "name": "IntelliJ IDEA"},

    # Standard Windows Tools
    "calc": {"exe": "calc.exe", "name": "Calculator"},
    "paint": {"exe": "mspaint.exe", "name": "Paint"},
    "cmd": {"exe": "cmd.exe", "name": "Command Prompt", "new_console": True},
    "powershell": {"exe": "powershell.exe", "name": "PowerShell", "new_console": True},
    "control": {"exe": "control.exe", "name": "Control Panel"},
    "cleanmgr": {"exe": "cleanmgr.exe", "name": "Disk Cleanup"},
    "taskmgr": {"exe": "taskmgr.exe", "name": "Task Manager"},
    "snippingtool": {"exe": "snippingtool.exe", "name": "Snipping Tool"},
    "osk": {"exe": "osk.exe", "name": "On-Screen Keyboard"},

    # Web Browsers
    "chrome": {"exe": "chrome.exe", "name": "Google Chrome"},
    "edge": {"exe": "msedge.exe", "name": "Microsoft Edge"},
    "brave": {"exe": "brave.exe", "name": "Brave Browser"},

    # Communication & Media
    "outlook": {"exe": "olk.exe", "fallback_exe": "outlook.exe", "uri": "ms-outlook:", "name": "Microsoft Outlook"},
    "spotify": {"exe": "spotify.exe", "uri": "spotify:", "name": "Spotify"},
    "whatsapp": {"uri": "whatsapp:", "name": "WhatsApp"},
    "vlc": {"exe": "vlc.exe", "name": "VLC Media Player"},
    "discord": {"uri": "discord:", "fallback_url": "https://discord.com/app", "name": "Discord"},
    "zoom": {"exe": "zoom.exe", "uri": "zoommtg:", "name": "Zoom"},

    # Developer & Productivity Tools
    "ubuntu": {"exe": "ubuntu.exe", "fallback_exe": "wsl.exe", "name": "Ubuntu Terminal"},
    "pgadmin": {"exe": "pgadmin4.exe", "name": "pgAdmin 4"},
    "libreoffice": {"exe": "soffice.exe", "name": "LibreOffice"},

    # WPS Office Suite
    "wps_office": {"exe": "wps.exe", "name": "WPS Office"},
    "wps_writer": {"exe": "wps.exe", "args": ["/w"], "name": "WPS Docs Writer"},
    "wps_sheets": {"exe": "wps.exe", "fallback_exe": "et.exe", "args": ["/s"], "name": "WPS Sheets"},
    "wps_slides": {"exe": "wps.exe", "fallback_exe": "wpp.exe", "args": ["/p"], "name": "WPS Slides"},
    "wps_pdf": {"exe": "wps.exe", "args": ["/pdf"], "name": "WPS PDF"},
}



# ═════════════════════════════════════════════════════════════════════════════
#  STAGE 1: APPLICATION & SUBPROCESS ACTIONS
# ═════════════════════════════════════════════════════════════════════════════

def launch_subprocess_app(app_key: str) -> Dict[str, Any]:
    """Launches an application via subprocess.Popen with Windows Shell UAC fallback."""
    spec = KNOWN_APP_EXECUTABLES.get(app_key.lower())
    if not spec:
        return {
            "success": False,
            "action": f"Launch {app_key}",
            "method": "subprocess",
            "message": f"App key '{app_key}' not recognized in catalog.",
        }

    app_name = spec["name"]
    exe_target = spec.get("exe")
    args = spec.get("args", [])
    new_console = spec.get("new_console", False)

    resolved_path = None
    if exe_target:
        resolved_path = resolve_app_path(exe_target)

    if not resolved_path and "fallback_exe" in spec:
        resolved_path = resolve_app_path(spec["fallback_exe"])

    if resolved_path:
        try:
            cmd = [resolved_path] + args
            flags = subprocess.CREATE_NEW_CONSOLE if new_console else 0
            proc = subprocess.Popen(cmd, creationflags=flags)
            LAUNCHED_PROCESSES.append(proc)
            return {
                "success": True,
                "action": f"Opened {app_name}",
                "method": "subprocess",
                "target": resolved_path,
                "pid": proc.pid,
                "message": f"Successfully launched {app_name} (PID: {proc.pid}) via subprocess.",
            }
        except OSError:
            try:
                os.startfile(resolved_path)
                return {
                    "success": True,
                    "action": f"Opened {app_name}",
                    "method": "shell_execute",
                    "target": resolved_path,
                    "pid": None,
                    "message": f"Launched {app_name} via Windows Shell (Elevation handled).",
                }
            except Exception:
                pass
        except Exception:
            pass

    if "uri" in spec:
        try:
            os.startfile(spec["uri"])
            return {
                "success": True,
                "action": f"Opened {app_name}",
                "method": "shell_uri",
                "target": spec["uri"],
                "pid": None,
                "message": f"Successfully opened {app_name} using Windows protocol URI '{spec['uri']}'.",
            }
        except Exception:
            pass

    if "fallback_url" in spec:
        import webbrowser
        webbrowser.open(spec["fallback_url"])
        return {
            "success": True,
            "action": f"Opened {app_name} in Web Browser",
            "method": "webbrowser",
            "target": spec["fallback_url"],
            "pid": None,
            "message": f"Launched {app_name} web application in default browser.",
        }

    return {
        "success": False,
        "action": f"Launch {app_name}",
        "method": "subprocess",
        "message": f"Executable for {app_name} could not be located on this system.",
    }


def launch_hotkey_action(action_name: str, keys: List[str], fallback_fn=None) -> Dict[str, Any]:
    """Executes a keyboard shortcut action via PyAutoGUI with fallback."""
    try:
        pyautogui.hotkey(*keys)
        return {
            "success": True,
            "action": action_name,
            "method": "pyautogui",
            "target": "+".join(keys),
            "pid": None,
            "message": f"Triggered keyboard shortcut: {' + '.join(keys).upper()}.",
        }
    except Exception as e:
        if fallback_fn:
            return fallback_fn()
        return {
            "success": False,
            "action": action_name,
            "method": "pyautogui",
            "message": f"PyAutoGUI hotkey failed: {e}",
        }


def launch_uri_protocol(action_name: str, uri: str) -> Dict[str, Any]:
    """Launches a Windows URI protocol link (e.g. ms-settings:, whatsapp:)."""
    try:
        os.startfile(uri)
        return {
            "success": True,
            "action": action_name,
            "method": "shell_uri",
            "target": uri,
            "pid": None,
            "message": f"Opened Windows URI: {uri}",
        }
    except Exception:
        try:
            subprocess.Popen(f'start "" "{uri}"', shell=True)
            return {
                "success": True,
                "action": action_name,
                "method": "shell_start",
                "target": uri,
                "pid": None,
                "message": f"Opened Windows URI via shell: {uri}",
            }
        except Exception as ex:
            return {
                "success": False,
                "action": action_name,
                "method": "shell_uri",
                "message": f"Failed to open URI '{uri}': {ex}",
            }


def open_folder(folder_name: str, shell_target: str) -> Dict[str, Any]:
    """Opens a special system folder in Windows File Explorer via subprocess."""
    try:
        proc = subprocess.Popen(["explorer.exe", shell_target])
        LAUNCHED_PROCESSES.append(proc)
        return {
            "success": True,
            "action": f"Opened {folder_name} Folder",
            "method": "subprocess",
            "target": shell_target,
            "pid": proc.pid,
            "message": f"Opened {folder_name} in File Explorer (PID: {proc.pid}).",
        }
    except Exception as e:
        return {
            "success": False,
            "action": f"Open {folder_name} Folder",
            "method": "subprocess",
            "message": f"Error opening folder: {e}",
        }


def launch_admin_command_prompt() -> Dict[str, Any]:
    """Spawns an elevated Command Prompt with administrative privileges."""
    try:
        proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-Command", "Start-Process cmd.exe -Verb RunAs"]
        )
        return {
            "success": True,
            "action": "Opened Command Prompt (Administrator)",
            "method": "subprocess_powershell",
            "target": "cmd.exe (Elevated)",
            "pid": proc.pid,
            "message": "Requested elevated Command Prompt as Administrator.",
        }
    except Exception as e:
        return {
            "success": False,
            "action": "Open Administrator Command Prompt",
            "method": "subprocess",
            "message": f"Failed to spawn admin prompt: {e}",
        }


# ═════════════════════════════════════════════════════════════════════════════
#  STAGE 2: DIRECT HARDWARE, DISPLAY, AUDIO & NETWORK AUTOMATION
# ═════════════════════════════════════════════════════════════════════════════

def apply_hardware_display_gamma(brightness_pct: int, night_light: bool = False) -> bool:
    """
    Directly controls physical screen brightness and warm night-light color balance
    using native Win32 gdi32 SetDeviceGammaRamp without opening Settings windows.
    brightness_pct: 10% to 100%
    night_light: True to reduce blue wavelengths to warm amber
    """
    hdc = ctypes.windll.user32.GetDC(0)
    if not hdc:
        return False
    try:
        ramp = (ctypes.c_ushort * 768)()
        # Map 10%-100% to valid Windows gamma factor 0.50 to 1.00
        clamped_pct = max(10, min(100, brightness_pct))
        b_factor = 0.50 + ((clamped_pct - 10) / 90.0) * 0.50

        # Color multipliers for Night Light warm ambient tones
        g_scale = 0.90 if night_light else 1.0
        b_scale = 0.72 if night_light else 1.0

        for i in range(256):
            ramp[i]       = min(65535, max(0, int(i * 256 * b_factor)))
            ramp[256 + i] = min(65535, max(0, int(i * 256 * b_factor * g_scale)))
            ramp[512 + i] = min(65535, max(0, int(i * 256 * b_factor * b_scale)))

        res = ctypes.windll.gdi32.SetDeviceGammaRamp(hdc, ctypes.byref(ramp))
        return bool(res)
    except Exception:
        return False
    finally:
        ctypes.windll.user32.ReleaseDC(0, hdc)


def adjust_screen_brightness(level: str) -> Dict[str, Any]:
    """
    Directly adjusts screen brightness on the monitor without opening Settings.
    Levels: 'increase', 'decrease', 'max', 'min'
    """
    global CURRENT_BRIGHTNESS_LEVEL

    # Optional: try screen_brightness_control library if user installed it
    try:
        import screen_brightness_control as sbc
        if level == "increase":
            sbc.set_brightness("+15")
        elif level == "decrease":
            sbc.set_brightness("-15")
        elif level == "max":
            sbc.set_brightness(100)
        elif level == "min":
            sbc.set_brightness(15)
        new_b = sbc.get_brightness()
        return {
            "success": True,
            "action": f"Adjusted Screen Brightness ({level.title()})",
            "method": "screen_brightness_control_ddcci",
            "target": f"{new_b}%",
            "message": f"Screen brightness set to {new_b}% via hardware DDC/CI.",
        }
    except Exception:
        pass

    # Native Win32 SetDeviceGammaRamp direct control
    if level == "increase":
        CURRENT_BRIGHTNESS_LEVEL = min(100, CURRENT_BRIGHTNESS_LEVEL + 15)
    elif level == "decrease":
        CURRENT_BRIGHTNESS_LEVEL = max(15, CURRENT_BRIGHTNESS_LEVEL - 15)
    elif level == "max":
        CURRENT_BRIGHTNESS_LEVEL = 100
    elif level == "min":
        CURRENT_BRIGHTNESS_LEVEL = 15

    ok = apply_hardware_display_gamma(CURRENT_BRIGHTNESS_LEVEL, NIGHT_LIGHT_ENABLED)
    if ok:
        return {
            "success": True,
            "action": f"Adjusted Screen Brightness to {CURRENT_BRIGHTNESS_LEVEL}%",
            "method": "win32_hardware_gamma",
            "target": f"{CURRENT_BRIGHTNESS_LEVEL}%",
            "message": f"Screen brightness directly calibrated to {CURRENT_BRIGHTNESS_LEVEL}% (Zero settings windows opened).",
        }

    return {
        "success": False,
        "action": f"Adjust Screen Brightness ({level.title()})",
        "method": "win32_gamma",
        "message": "Unable to adjust display gamma ramp on this hardware.",
    }


def toggle_night_light(enable: bool) -> Dict[str, Any]:
    """
    Directly toggles Night Light warm color temperature on/off
    using hardware gamma ramping without opening Settings.
    """
    global NIGHT_LIGHT_ENABLED
    NIGHT_LIGHT_ENABLED = enable

    ok = apply_hardware_display_gamma(CURRENT_BRIGHTNESS_LEVEL, NIGHT_LIGHT_ENABLED)
    state_str = "ON" if enable else "OFF"
    desc = "Warm amber blue-light reduction active" if enable else "Standard neutral white balance restored"

    if ok:
        return {
            "success": True,
            "action": f"Turned {state_str} Night Light",
            "method": "win32_hardware_gamma",
            "target": f"Night Light: {state_str}",
            "message": f"Night Light directly switched {state_str} — {desc} (Zero settings windows opened).",
        }
    return {
        "success": False,
        "action": f"Toggle Night Light ({state_str})",
        "method": "win32_gamma",
        "message": f"Failed to apply {state_str} night light gamma ramp.",
    }


def toggle_battery_saver(enable: bool) -> Dict[str, Any]:
    """
    Directly toggles Windows Battery Saver mode ON or OFF via powercfg
    without opening ms-settings:batterysaver.
    """
    threshold = 100 if enable else 20
    state_str = "ON" if enable else "OFF"
    try:
        cmd1 = f"powercfg /setdcvalueindex SCHEME_CURRENT SUB_ENERGYSAVER ESBATTTHRESHOLD {threshold}"
        cmd2 = "powercfg /setactive SCHEME_CURRENT"
        subprocess.run(["powershell", "-NoProfile", "-Command", f"{cmd1}; {cmd2}"], capture_output=True, text=True, timeout=5)

        detail = "Battery Saver forced ON (100% threshold active)" if enable else "Battery Saver turned OFF (Normal power scheme restored)"
        return {
            "success": True,
            "action": f"Turned {state_str} Battery Saver Mode",
            "method": "powercfg_direct",
            "target": f"Threshold: {threshold}%",
            "message": f"Battery Saver directly switched {state_str}: {detail} (Zero settings windows opened).",
        }
    except Exception as e:
        return {"success": False, "action": f"Toggle Battery Saver ({state_str})", "method": "powercfg", "message": str(e)}


def toggle_bluetooth(enable: bool) -> Dict[str, Any]:
    """
    Directly turns the physical Bluetooth radio ON or OFF using
    the native Windows Runtime (WinRT) Radio API without opening Settings.
    """
    state_str = "On" if enable else "Off"
    ps_file = Path(__file__).resolve().parent.parent / "core_intelligence" / "toggle_bluetooth.ps1"
    if not ps_file.exists():
        ps_file = Path("toggle_bluetooth.ps1")

    # If script file exists, use it
    if ps_file.exists():
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_file.resolve()), "-State", state_str]
    else:
        # Inline WinRT Radio toggle execution
        inline_script = f"""
        Add-Type -AssemblyName System.Runtime.WindowsRuntime -ErrorAction Stop
        $asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
        Function Await($WinRtTask, $ResultType) {{
            $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
            $netTask = $asTask.Invoke($null, @($WinRtTask))
            $netTask.Wait(5000) | Out-Null
            $netTask.Result
        }}
        [Windows.Devices.Radios.Radio,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
        [Windows.Devices.Radios.RadioAccessStatus,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
        Await ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus]) | Out-Null
        $radios = Await ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]])
        $bluetooth = $radios | Where-Object {{ $_.Kind -eq 'Bluetooth' }}
        if ($bluetooth) {{
            [Windows.Devices.Radios.RadioState,Windows.System.Devices,ContentType=WindowsRuntime] | Out-Null
            $target = if ('{state_str}' -eq 'On') {{ [Windows.Devices.Radios.RadioState]::On }} else {{ [Windows.Devices.Radios.RadioState]::Off }}
            $res = Await ($bluetooth.SetStateAsync($target)) ([Windows.Devices.Radios.RadioAccessStatus])
            Write-Output "SUCCESS: Bluetooth set to {state_str}"
        }} else {{
            Write-Output "NO_RADIO"
        }}
        """
        cmd = ["powershell", "-NoProfile", "-Command", inline_script]

    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=8)
        stdout = res.stdout.strip()
        if "SUCCESS" in stdout:
            return {
                "success": True,
                "action": f"Turned {state_str.upper()} Bluetooth",
                "method": "winrt_radio_api",
                "target": f"Bluetooth Radio: {state_str.upper()}",
                "message": f"Bluetooth radio directly switched {state_str.upper()} via WinRT (Zero settings windows opened).",
            }
        elif "NO_RADIO" in stdout:
            return {
                "success": False,
                "action": f"Turn {state_str.upper()} Bluetooth",
                "method": "winrt_radio",
                "message": "No Bluetooth radio hardware detected on this PC.",
            }
        else:
            return {
                "success": True,
                "action": f"Switched Bluetooth State ({state_str.upper()})",
                "method": "winrt_radio",
                "message": f"Bluetooth radio state command dispatched ({state_str.upper()}).",
            }
    except Exception as e:
        return {"success": False, "action": f"Toggle Bluetooth ({state_str})", "method": "winrt_radio", "message": str(e)}


def adjust_volume(action: str, steps: int = 5) -> Dict[str, Any]:
    """
    Adjusts system volume using low-level Win32 hardware keybd_event.
    Actions: 'up', 'down', 'mute', 'unmute', '50', 'max'
    """
    try:
        if action == "up":
            for _ in range(steps):
                press_win32_key(VK_VOLUME_UP)
            return {
                "success": True,
                "action": "Increased System Volume",
                "method": "win32_multimedia",
                "message": f"Increased system volume by {steps} increments.",
            }
        elif action == "down":
            for _ in range(steps):
                press_win32_key(VK_VOLUME_DOWN)
            return {
                "success": True,
                "action": "Decreased System Volume",
                "method": "win32_multimedia",
                "message": f"Decreased system volume by {steps} increments.",
            }
        elif action == "mute":
            press_win32_key(VK_VOLUME_MUTE)
            return {
                "success": True,
                "action": "Muted System Audio",
                "method": "win32_multimedia",
                "message": "Toggled system audio mute state.",
            }
        elif action == "unmute":
            press_win32_key(VK_VOLUME_UP)
            return {
                "success": True,
                "action": "Unmuted System Audio",
                "method": "win32_multimedia",
                "message": "Unmuted system audio output.",
            }
        elif action == "50":
            for _ in range(50):
                press_win32_key(VK_VOLUME_DOWN)
            for _ in range(25):
                press_win32_key(VK_VOLUME_UP)
            return {
                "success": True,
                "action": "Set Volume to 50%",
                "method": "win32_multimedia",
                "message": "System volume calibrated to approximately 50%.",
            }
        elif action == "max":
            for _ in range(50):
                press_win32_key(VK_VOLUME_UP)
            return {
                "success": True,
                "action": "Set Volume to Maximum",
                "method": "win32_multimedia",
                "message": "System volume set to maximum (100%).",
            }
    except Exception as e:
        return {"success": False, "action": f"Adjust Volume ({action})", "method": "win32", "message": str(e)}


def get_battery_information() -> Dict[str, Any]:
    """Queries real-time battery charge percentage, charging status, and duration via Win32."""
    sps = SYSTEM_POWER_STATUS()
    if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(sps)):
        pct = sps.BatteryLifePercent
        ac = sps.ACLineStatus
        status_text = "Charging / AC Power Connected" if ac == 1 else ("On Battery" if ac == 0 else "Unknown Power Source")

        life_time_sec = sps.BatteryLifeTime
        if life_time_sec != 4294967295 and life_time_sec > 0:
            hrs = life_time_sec // 3600
            mins = (life_time_sec % 3600) // 60
            duration_str = f"Estimated lasting time: {hrs}h {mins}m"
        else:
            duration_str = "Plugged in (AC Power)" if ac == 1 else "Calculating duration..."

        return {
            "success": True,
            "action": "Queried Battery Status",
            "method": "win32_power_status",
            "target": f"{pct}% | {status_text}",
            "message": f"Battery Percentage: {pct}% | Power Status: {status_text} | {duration_str}",
        }
    return {
        "success": False,
        "action": "Query Battery Status",
        "method": "win32",
        "message": "Unable to query system battery status.",
    }


def get_network_diagnostics() -> Dict[str, Any]:
    """Inspects active network interfaces, Wi-Fi SSID, connection state, and IP details."""
    try:
        res = subprocess.run(["netsh", "wlan", "show", "interfaces"], capture_output=True, text=True, timeout=5)
        out = res.stdout.strip()
        ssid = "N/A"
        state = "Disconnected"
        signal = "N/A"

        for line in out.splitlines():
            line_str = line.strip()
            if line_str.startswith("State"):
                state = line_str.split(":", 1)[1].strip()
            elif line_str.startswith("SSID") and not line_str.startswith("BSSID"):
                ssid = line_str.split(":", 1)[1].strip()
            elif line_str.startswith("Signal"):
                signal = line_str.split(":", 1)[1].strip()

        msg = f"Network State: {state.upper()} | Connected SSID: '{ssid}' | Wi-Fi Signal: {signal}"
        return {
            "success": True,
            "action": "Showed Network Connection Status",
            "method": "netsh_wlan",
            "target": f"{ssid} ({state})",
            "message": msg,
        }
    except Exception as e:
        return {"success": False, "action": "Check Network Status", "method": "netsh", "message": str(e)}


def get_available_wifi_networks() -> Dict[str, Any]:
    """Scans and retrieves list of currently broadcasting Wi-Fi networks in range."""
    try:
        res = subprocess.run(["netsh", "wlan", "show", "networks"], capture_output=True, text=True, timeout=5)
        lines = res.stdout.strip().splitlines()
        networks = []
        for line in lines:
            if line.strip().startswith("SSID") and not line.strip().startswith("BSSID"):
                parts = line.split(":", 1)
                if len(parts) > 1:
                    net_name = parts[1].strip()
                    if net_name:
                        networks.append(net_name)

        net_list_str = ", ".join(networks[:8]) if networks else "None discovered"
        return {
            "success": True,
            "action": "Scanned Available Wi-Fi Networks",
            "method": "netsh_wlan",
            "target": f"{len(networks)} networks found",
            "message": f"Found {len(networks)} Wi-Fi networks in range: {net_list_str}",
        }
    except Exception as e:
        return {"success": False, "action": "Scan Wi-Fi Networks", "method": "netsh", "message": str(e)}


def toggle_wifi_interface(state: str) -> Dict[str, Any]:
    """Toggles Wi-Fi network interface on or off directly without settings."""
    target_state = "enable" if state.lower() in ("on", "enable") else "disable"
    try:
        res = subprocess.run(["netsh", "interface", "show", "interface"], capture_output=True, text=True, timeout=5)
        wifi_name = "Wi-Fi"
        for line in res.stdout.splitlines():
            if "Wi-Fi" in line:
                tokens = line.split()
                if len(tokens) >= 4:
                    wifi_name = " ".join(tokens[3:])
                break

        subprocess.run(["netsh", "interface", "set", "interface", wifi_name, target_state], capture_output=True, text=True, timeout=5)
        return {
            "success": True,
            "action": f"Turned {state.upper()} Wi-Fi",
            "method": "netsh_interface",
            "target": wifi_name,
            "message": f"Successfully set {wifi_name} interface state to {target_state.upper()}.",
        }
    except Exception:
        return launch_uri_protocol("Wi-Fi Settings", "ms-settings:network-wifi")


def capture_fullscreen_screenshot() -> Dict[str, Any]:
    """Captures and saves a timestamped full-screen snapshot to the screenshots directory."""
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = SCREENSHOT_DIR / f"screenshot_{ts}.png"
    try:
        img = pyautogui.screenshot()
        img.save(str(file_path))
        return {
            "success": True,
            "action": "Captured Full-Screen Screenshot",
            "method": "pyautogui_screenshot",
            "target": str(file_path.resolve()),
            "message": f"Screenshot successfully saved to: {file_path.name}",
        }
    except Exception:
        return launch_hotkey_action("Triggered Screen Snipping", ["win", "shift", "s"])


def get_system_diagnostics_info(diag_type: str) -> Dict[str, Any]:
    """Collects system time, hardware specs, disk usage, or top background processes."""
    if diag_type == "datetime":
        now_str = datetime.datetime.now().strftime("%A, %B %d, %Y - %I:%M:%S %p")
        return {
            "success": True,
            "action": "Showed Current Date and Time",
            "method": "datetime",
            "target": now_str,
            "message": f"Current System Time: {now_str}",
        }

    elif diag_type == "specs":
        stat = MEMORYSTATUSEX()
        stat.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
        total_ram = stat.ullTotalPhys / (1024**3)
        avail_ram = stat.ullAvailPhys / (1024**3)

        info = f"OS: {platform.platform()} | CPU: {platform.processor()} | RAM: {total_ram:.1f} GB ({avail_ram:.1f} GB free, {stat.dwMemoryLoad}% load)"
        return {
            "success": True,
            "action": "Showed System Specifications",
            "method": "platform_win32",
            "target": platform.node(),
            "message": info,
        }

    elif diag_type == "disk":
        total, used, free = shutil.disk_usage("C:\\")
        tot_gb = total / (1024**3)
        free_gb = free / (1024**3)
        used_gb = used / (1024**3)
        pct_free = (free / total) * 100.0

        info = f"Drive C: Total: {tot_gb:.1f} GB | Used: {used_gb:.1f} GB | Free: {free_gb:.1f} GB ({pct_free:.1f}% free)"
        return {
            "success": True,
            "action": "Showed Available Disk Storage",
            "method": "shutil_disk_usage",
            "target": "C:\\",
            "message": info,
        }

    elif diag_type == "processes":
        try:
            ps_cmd = "Get-Process | Sort-Object WorkingSet64 -Descending | Select-Object -First 8 Name, Id, @{Name='RAM_MB';Expression={[math]::Round($_.WorkingSet64/1MB,1)}} | Format-Table -HideTableHeaders | Out-String"
            res = subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], capture_output=True, text=True, timeout=6)
            proc_lines = [l.strip() for l in res.stdout.strip().splitlines() if l.strip()]
            summary = " | ".join(proc_lines[:6]) if proc_lines else "Processes inspected."
            return {
                "success": True,
                "action": "Inspected Background Processes & CPU Usage",
                "method": "powershell_processes",
                "target": "Top Active Processes",
                "message": f"Top Memory Processes: {summary}",
            }
        except Exception:
            return launch_subprocess_app("taskmgr")


def empty_recycle_bin() -> Dict[str, Any]:
    """Silently empties the Windows Recycle Bin buffer."""
    try:
        ctypes.windll.shell32.SHEmptyRecycleBinW(None, None, 7)
        return {
            "success": True,
            "action": "Emptied Recycle Bin",
            "method": "win32_shell32",
            "message": "Windows Recycle Bin has been emptied.",
        }
    except Exception as e:
        return {"success": False, "action": "Empty Recycle Bin", "method": "win32", "message": str(e)}


def manage_system_power_session(session_action: str) -> Dict[str, Any]:
    """Manages system session controls: lock, sleep, hibernate, shutdown, restart, and cancel."""
    try:
        if session_action == "lock":
            ctypes.windll.user32.LockWorkStation()
            return {"success": True, "action": "Locked Desktop Screen", "method": "win32_user32", "message": "Workstation locked."}

        elif session_action == "sleep":
            subprocess.Popen(["rundll32.exe", "powrprof.dll,SetSuspendState", "0,1,0"])
            return {"success": True, "action": "Switched to Sleep Mode", "method": "powrprof", "message": "System entering sleep mode."}

        elif session_action == "hibernate":
            subprocess.Popen(["shutdown", "/h"])
            return {"success": True, "action": "Put Computer in Hibernation", "method": "shutdown_cli", "message": "System hibernating."}

        elif session_action == "restart":
            subprocess.Popen(["shutdown", "/r", "/t", "60", "/c", "Restart initiated by SANKETH-AI. Type 'shutdown /a' in CMD to cancel."])
            return {
                "success": True,
                "action": "Scheduled Computer Restart",
                "method": "shutdown_cli",
                "message": "Computer scheduled to restart in 60 seconds (cancel anytime via 'shutdown /a').",
            }

        elif session_action == "shutdown":
            subprocess.Popen(["shutdown", "/s", "/t", "60", "/c", "Shutdown initiated by SANKETH-AI. Type 'shutdown /a' in CMD to cancel."])
            return {
                "success": True,
                "action": "Scheduled Computer Shutdown",
                "method": "shutdown_cli",
                "message": "Computer scheduled to shut down in 60 seconds (cancel anytime via 'shutdown /a').",
            }

        elif session_action == "cancel":
            subprocess.run(["shutdown", "/a"], capture_output=True)
            return {"success": True, "action": "Cancelled Shutdown / Restart", "method": "shutdown_cli", "message": "Scheduled shutdown/restart cancelled."}

        elif session_action == "signout":
            subprocess.Popen(["shutdown", "/l"])
            return {"success": True, "action": "Signed Out of Account", "method": "shutdown_cli", "message": "Signing out current user."}

    except Exception as e:
        return {"success": False, "action": f"Power Session ({session_action})", "method": "shutdown_cli", "message": str(e)}


# ═════════════════════════════════════════════════════════════════════════════
#  PHASE 3 COMPLETE DISPATCHER: ALL 111 COMMANDS AUTOMATED
# ═════════════════════════════════════════════════════════════════════════════

def execute_automation(command_id: int, command_text: str = "") -> Dict[str, Any]:
    """
    Primary automation dispatcher executing the identified command.
    Directly routes every single command from commands.txt (1-111).
    """
    home = Path.home()

    # ── Category 1: Screen & Display Controls (1–6) ──────────────────────────
    if command_id == 1:   # Increase screen brightness
        return adjust_screen_brightness("increase")
    elif command_id == 2: # Decrease screen brightness
        return adjust_screen_brightness("decrease")
    elif command_id == 3: # Set screen brightness to maximum
        return adjust_screen_brightness("max")
    elif command_id == 4: # Set screen brightness to minimum
        return adjust_screen_brightness("min")
    elif command_id == 5: # Turn on Night light (direct gamma warm amber filter)
        return toggle_night_light(True)
    elif command_id == 6: # Turn off Night light (direct neutral reset)
        return toggle_night_light(False)

    # ── Category 2: Audio & Sound Controls (7–14) ────────────────────────────
    elif command_id == 7: # Increase system volume
        return adjust_volume("up", steps=5)
    elif command_id == 8: # Decrease system volume
        return adjust_volume("down", steps=5)
    elif command_id == 9: # Mute system audio
        return adjust_volume("mute")
    elif command_id == 10: # Unmute system audio
        return adjust_volume("unmute")
    elif command_id == 11: # Set system volume to 50 percent
        return adjust_volume("50")
    elif command_id == 12: # Set system volume to maximum
        return adjust_volume("max")
    elif command_id == 13: # Open sound and volume mixer settings
        return launch_uri_protocol("Opened Sound Settings", "ms-settings:sound")
    elif command_id == 14: # Switch audio output playback device
        return launch_uri_protocol("Sound Output Device Settings", "ms-settings:sound")

    # ── Category 3: Battery & Power Management (15–19) ───────────────────────
    elif command_id == 15: # Show battery percentage
        return get_battery_information()
    elif command_id == 16: # Show battery estimated lasting duration
        return get_battery_information()
    elif command_id == 17: # Turn on battery saver mode (direct powercfg toggle)
        return toggle_battery_saver(True)
    elif command_id == 18: # Turn off battery saver mode (direct powercfg toggle)
        return toggle_battery_saver(False)
    elif command_id == 19: # Open power and sleep settings
        return launch_uri_protocol("Opened Power & Sleep Settings", "ms-settings:powersleep")

    # ── Category 4: Network, Wi-Fi & Bluetooth (20–28) ───────────────────────
    elif command_id == 20: # Show network connection status
        return get_network_diagnostics()
    elif command_id == 21: # Turn on Wi-Fi
        return toggle_wifi_interface("on")
    elif command_id == 22: # Turn off Wi-Fi
        return toggle_wifi_interface("off")
    elif command_id == 23: # Show available Wi-Fi networks
        return get_available_wifi_networks()
    elif command_id == 24: # Turn on Bluetooth (direct WinRT Radio toggle)
        return toggle_bluetooth(True)
    elif command_id == 25: # Turn off Bluetooth (direct WinRT Radio toggle)
        return toggle_bluetooth(False)
    elif command_id == 26: # Show paired Bluetooth devices
        return launch_uri_protocol("Paired Bluetooth Devices", "ms-settings:bluetooth")
    elif command_id in (27, 28): # Turn on / off Airplane mode
        return launch_uri_protocol("Airplane Mode Settings", "ms-settings:network-airplanemode")

    # ── Category 5: Screen Capture & Recording (29–34) ───────────────────────
    elif command_id == 29: # Take full-screen screenshot
        return capture_fullscreen_screenshot()
    elif command_id == 30: # Take snapshot of required part of screen
        return launch_hotkey_action("Triggered Region Screen Snip", ["win", "shift", "s"])
    elif command_id == 31: # Take screenshot of current active window
        return launch_hotkey_action("Captured Active Window Screenshot", ["alt", "printscreen"])
    elif command_id == 32: # Open Snipping Tool for manual capture
        return launch_hotkey_action("Opened Snipping Tool", ["win", "shift", "s"], fallback_fn=lambda: launch_subprocess_app("snippingtool"))
    elif command_id == 33: # Trigger keyboard shortcut for screenshot
        return launch_hotkey_action("Triggered Screenshot Shortcut", ["win", "shift", "s"])
    elif command_id == 34: # Open screen recording tool
        return launch_hotkey_action("Opened Screen Recording", ["win", "alt", "r"])

    # ── Category 6: Window Management & Multitasking (35–45) ─────────────────
    elif command_id == 35: # Minimize all windows
        return launch_hotkey_action("Minimized All Windows", ["win", "m"])
    elif command_id == 36: # Restore all minimized windows
        return launch_hotkey_action("Restored All Windows", ["win", "shift", "m"])
    elif command_id == 37: # Maximize current active window
        return launch_hotkey_action("Maximized Current Window", ["win", "up"])
    elif command_id == 38: # Minimize current active window
        return launch_hotkey_action("Minimized Current Window", ["win", "down"])
    elif command_id == 39: # Close current active window
        return launch_hotkey_action("Closed Active Window", ["alt", "f4"])
    elif command_id == 40: # Snap current window to left half of screen
        return launch_hotkey_action("Snapped Window to Left", ["win", "left"])
    elif command_id == 41: # Snap current window to right half of screen
        return launch_hotkey_action("Snapped Window to Right", ["win", "right"])
    elif command_id == 42: # Switch between open applications
        return launch_hotkey_action("Switched Applications", ["alt", "tab"])
    elif command_id == 43: # Open Task View virtual desktops
        return launch_hotkey_action("Opened Task View", ["win", "tab"])
    elif command_id == 44: # Create a new virtual desktop
        return launch_hotkey_action("Created Virtual Desktop", ["win", "ctrl", "d"])
    elif command_id == 45: # Close current virtual desktop
        return launch_hotkey_action("Closed Virtual Desktop", ["win", "ctrl", "f4"])

    # ── Category 7: Clipboard & On-Screen Input (46–49) ──────────────────────
    elif command_id == 46: # Open clipboard history
        return launch_hotkey_action("Opened Clipboard History", ["win", "v"])
    elif command_id == 47: # Clear clipboard history
        try:
            subprocess.Popen(["cmd.exe", "/c", "echo off | clip"])
            return {"success": True, "action": "Cleared Clipboard History", "method": "subprocess", "message": "Windows clipboard buffer cleared."}
        except Exception as e:
            return {"success": False, "action": "Clear Clipboard", "message": str(e)}
    elif command_id == 48: # Open emoji and symbol picker panel
        return launch_hotkey_action("Opened Emoji Picker", ["win", "."])
    elif command_id == 49: # Open on-screen touch keyboard
        return launch_subprocess_app("osk")

    # ── Category 8: File Explorer & Storage Folders (50–55) ──────────────────
    elif command_id == 50: # Open File Explorer
        return launch_hotkey_action("Opened File Explorer", ["win", "e"], fallback_fn=lambda: launch_subprocess_app("explorer"))
    elif command_id == 51: # Open Downloads folder
        return open_folder("Downloads", str(home / "Downloads"))
    elif command_id == 52: # Open Documents folder
        return open_folder("Documents", str(home / "Documents"))
    elif command_id == 53: # Open Pictures folder
        return open_folder("Pictures", str(home / "Pictures"))
    elif command_id == 54: # Open Desktop folder in File Explorer
        return open_folder("Desktop", str(home / "Desktop"))
    elif command_id == 55: # Search for files in File Explorer
        return launch_hotkey_action("Search Files in Explorer", ["win", "s"])

    # ── Category 9: Windows Utilities & Accessories (56–65) ──────────────────
    elif command_id == 56: # Open Notepad
        return launch_subprocess_app("notepad")
    elif command_id == 57: # Open Calculator
        return launch_subprocess_app("calc")
    elif command_id == 58: # Open Paint
        return launch_subprocess_app("paint")
    elif command_id == 59: # Open Command Prompt
        return launch_subprocess_app("cmd")
    elif command_id == 60: # Open PowerShell
        return launch_subprocess_app("powershell")
    elif command_id == 61: # Open Command Prompt as Administrator
        return launch_admin_command_prompt()
    elif command_id == 62: # Open Task Manager
        return launch_hotkey_action("Opened Task Manager", ["ctrl", "shift", "esc"], fallback_fn=lambda: launch_subprocess_app("taskmgr"))
    elif command_id == 63: # Open Windows Settings
        return launch_hotkey_action("Opened Windows Settings", ["win", "i"], fallback_fn=lambda: launch_uri_protocol("Opened Windows Settings", "ms-settings:"))
    elif command_id == 64: # Open Control Panel
        return launch_subprocess_app("control")
    elif command_id == 65: # Open Device Manager
        try:
            proc = subprocess.Popen(["mmc.exe", "devmgmt.msc"])
            LAUNCHED_PROCESSES.append(proc)
            return {"success": True, "action": "Opened Device Manager", "method": "subprocess", "target": "devmgmt.msc", "pid": proc.pid, "message": "Opened Device Manager management console."}
        except Exception:
            return launch_uri_protocol("Opened Device Manager", "control /name Microsoft.DeviceManager")

    # ── Category 10: System Diagnostics & Info (66–71) ───────────────────────
    elif command_id == 66: # Show current date and time
        return get_system_diagnostics_info("datetime")
    elif command_id == 67: # Show system specifications and device info
        return get_system_diagnostics_info("specs")
    elif command_id == 68: # Show available disk storage space
        return get_system_diagnostics_info("disk")
    elif command_id == 69: # Show running background processes and CPU usage
        return get_system_diagnostics_info("processes")
    elif command_id == 70: # Open Windows Update and check for updates
        return launch_uri_protocol("Opened Windows Update", "ms-settings:windowsupdate")
    elif command_id == 71: # Check Windows security and virus protection status
        return launch_uri_protocol("Opened Windows Security", "windowsdefender:")

    # ── Category 11: Power Sessions, Lock & Shutdown (72–78) ─────────────────
    elif command_id == 72: # Lock desktop screen
        return manage_system_power_session("lock")
    elif command_id == 73: # Switch system to sleep mode
        return manage_system_power_session("sleep")
    elif command_id == 74: # Put computer into hibernation mode
        return manage_system_power_session("hibernate")
    elif command_id == 75: # Restart the computer
        return manage_system_power_session("restart")
    elif command_id == 76: # Shut down the computer
        return manage_system_power_session("shutdown")
    elif command_id == 77: # Cancel scheduled computer shutdown or restart
        return manage_system_power_session("cancel")
    elif command_id == 78: # Sign out of current user account
        return manage_system_power_session("signout")

    # ── Category 12: Disk Maintenance & Recycle Bin (79–81) ──────────────────
    elif command_id == 79: # Empty the recycle bin
        return empty_recycle_bin()
    elif command_id == 80: # Open recycle bin
        return open_folder("Recycle Bin", "shell:RecycleBinFolder")
    elif command_id == 81: # Open Disk Cleanup utility
        return launch_subprocess_app("cleanmgr")

    # ── Category 13: Web Browsers (84–86) ────────────────────────────────────
    elif command_id == 84: # Open Google Chrome
        return launch_subprocess_app("chrome")
    elif command_id == 85: # Open Brave browser
        return launch_subprocess_app("brave")
    elif command_id == 86: # Open Microsoft Edge
        return launch_subprocess_app("edge")

    # ── Category 14: Communication Applications (82, 87, 97, 108) ────────────
    elif command_id == 82: # Open WhatsApp
        return launch_subprocess_app("whatsapp")
    elif command_id == 87: # Open Microsoft Outlook
        return launch_subprocess_app("outlook")
    elif command_id == 97: # Open Discord
        return launch_subprocess_app("discord")
    elif command_id == 108: # Open Zoom
        return launch_subprocess_app("zoom")

    # ── Category 15: Developer Tools & Terminals (83, 95, 109, 110) ──────────
    elif command_id == 83: # Open Ubuntu terminal
        return launch_subprocess_app("ubuntu")
    elif command_id == 95: # Open Visual Studio Code
        return launch_subprocess_app("code")
    elif command_id == 109: # Open IntelliJ IDEA
        return launch_subprocess_app("intellij")
    elif command_id == 110: # Open pgAdmin 4
        return launch_subprocess_app("pgadmin")

    # ── Category 16: Media Players (96, 107) ─────────────────────────────────
    elif command_id == 96: # Open Spotify
        return launch_subprocess_app("spotify")
    elif command_id == 107: # Open VLC media player
        return launch_subprocess_app("vlc")

    # ── Category 17: Cloud Web Services & Platforms (88–94, 98–101) ──────────
    elif command_id in (88, 89, 90, 91, 92, 93, 94, 98, 99, 100, 101):
        # Delegated to webautomation.py which owns WEB_SERVICES catalog
        return open_web_service(command_id)

    # ── Category 18: Office & Productivity Suites (102–106, 111) ─────────────
    elif command_id == 102: # Open WPS Office
        return launch_subprocess_app("wps_office")
    elif command_id == 103: # Open WPS Docs Writer
        return launch_subprocess_app("wps_writer")
    elif command_id == 104: # Open WPS Sheets
        return launch_subprocess_app("wps_sheets")
    elif command_id == 105: # Open WPS Slides
        return launch_subprocess_app("wps_slides")
    elif command_id == 106: # Open WPS PDF
        return launch_subprocess_app("wps_pdf")
    elif command_id == 111: # Open LibreOffice
        return launch_subprocess_app("libreoffice")

    # Fallback for unexpected command ID
    return {
        "success": False,
        "action": f"Command #{command_id}",
        "method": "unrecognized",
        "message": f"Command #{command_id} ('{command_text}') is not mapped in automation dispatcher.",
    }


# ═════════════════════════════════════════════════════════════════════════════
#  STANDALONE CLI TESTING
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="SANKETH-AI Phase 3 Automation Engine (Stage 1 & 2)")
    parser.add_argument("--cmd", type=int, help="Command ID to execute (1-111)")
    parser.add_argument("--app", type=str, help="Application key to launch directly (e.g. notepad, calc, code, vlc)")
    parser.add_argument("--test", action="store_true", help="Run automated path resolution test for registered apps")

    args = parser.parse_args()

    if args.test:
        print("\n🔍 Checking Application Resolutions on this System:")
        print("─" * 70)
        for key, spec in KNOWN_APP_EXECUTABLES.items():
            exe = spec.get("exe")
            resolved = resolve_app_path(exe) if exe else None
            uri = spec.get("uri")
            status = f"✅ Path: {resolved}" if resolved else (f"🌐 URI: {uri}" if uri else "❌ Not found")
            print(f"  {spec['name']:25s} [{key:12s}] -> {status}")
        print("─" * 70)
    elif args.app:
        res = launch_subprocess_app(args.app)
        print(f"\nResult: {res}")
    elif args.cmd:
        res = execute_automation(args.cmd, f"Command #{args.cmd}")
        print(f"\nResult: {res}")
    else:
        print("Usage: python automation.py --cmd <id> | --app <name> | --test")
