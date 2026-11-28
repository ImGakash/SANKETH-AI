"""
local_analyzer.py — SANKETH-AI Local Cognitive Decision Analyzer (Tier 3).
High-speed, offline keyword and semantic heuristic decision engine.
Functions as the resilient local backup when cloud LLM APIs are unavailable.
"""

import os
import sys
import re
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

# Add project root to sys.path
_ROOT_DIR = Path(__file__).resolve().parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from core_intelligence.command_store import CommandStore


class LocalCognitiveAnalyzer:
    """
    Tier 3 Local Cognitive Decision Analyzer.
    Uses multi-layered keyword extraction, semantic intent matching,
    metaphorical pattern mapping, and token overlap scoring to accurately
    identify PC commands without requiring any cloud API or network connectivity.
    """

    def __init__(self, command_store: Optional[CommandStore] = None):
        self.store = command_store or CommandStore()
        self.commands = self.store.get_all()
        self._precompute_command_index()

    def _tokenize(self, text: str) -> Set[str]:
        """Cleans and extracts words/tokens."""
        text = text.lower()
        words = re.findall(r"\b[a-z0-9\+\#\.]+\b", text)
        stop_words = {"the", "a", "an", "to", "in", "on", "for", "of", "and", "is", "it", "my", "me", "please", "i", "need", "want", "some"}
        return {w for w in words if w not in stop_words}

    def _precompute_command_index(self):
        """Precomputes token sets and search keys for all commands."""
        self.cmd_tokens: Dict[int, Set[str]] = {}
        for cid, text in self.commands.items():
            self.cmd_tokens[cid] = self._tokenize(text)

    def analyze(self, transcription: str) -> Dict[str, any]:
        """
        Analyzes transcribed text and maps to the best matching command.
        Returns dictionary with:
            - command_id (int)
            - command_text (str)
            - intent_analysis (str)
            - confidence (float)
            - matched_keywords (list of str)
        """
        raw_text = transcription.strip()
        text_lower = raw_text.lower()
        query_tokens = self._tokenize(text_lower)

        # ── 1. Metaphorical & Semantic Intent Rule Engine ───────────────────
        rule_match = self._match_semantic_rules(text_lower, query_tokens)
        if rule_match:
            cid, confidence, reason, matched_keys = rule_match
            if cid in self.commands:
                return {
                    "command_id": cid,
                    "command_text": self.commands[cid],
                    "intent_analysis": f"Local Cognitive Engine: {reason}",
                    "confidence": confidence,
                    "matched_keywords": matched_keys,
                }

        # ── 2. Weighted Keyword & Token Overlap Scoring ──────────────────────
        scored_candidates = []
        for cid, ctext in self.commands.items():
            ctext_lower = ctext.lower()
            tokens = self.cmd_tokens[cid]

            score = 0.0
            reasons = []

            # Exact phrase match
            if ctext_lower in text_lower:
                score += 8.0
                reasons.append(f"exact phrase match '{ctext}'")

            # Direct token overlap
            overlap = query_tokens.intersection(tokens)
            if overlap:
                score += len(overlap) * 2.0
                reasons.append(f"shared keywords: {', '.join(sorted(overlap))}")

            # Specific strong keyword matches
            for t in tokens:
                if t in query_tokens:
                    if len(t) > 4:  # Longer domain-specific words get higher weight
                        score += 1.5

            # Polarity / Action Conflict Penalty
            if ("increase" in tokens or "up" in ctext_lower or "maximum" in tokens) and any(w in query_tokens for w in ["decrease", "down", "minimum", "lower", "reduce"]):
                score -= 4.0
            if ("decrease" in tokens or "down" in ctext_lower or "minimum" in tokens) and any(w in query_tokens for w in ["increase", "up", "maximum", "raise", "boost"]):
                score -= 4.0
            if ("on" in tokens) and ("off" in query_tokens):
                score -= 3.5
            if ("off" in tokens) and ("on" in query_tokens and "off" not in query_tokens):
                score -= 3.5
            if ("mute" in tokens and "unmute" not in tokens) and ("unmute" in query_tokens):
                score -= 5.0
            if ("unmute" in tokens) and ("mute" in query_tokens and "unmute" not in query_tokens):
                score -= 5.0

            if score > 0:
                scored_candidates.append((score, cid, ctext, reasons))

        if scored_candidates:
            scored_candidates.sort(key=lambda x: x[0], reverse=True)
            top_score, top_cid, top_ctext, top_reasons = scored_candidates[0]
            confidence = min(0.95, max(0.50, round(top_score / 6.0, 2)))
            return {
                "command_id": top_cid,
                "command_text": top_ctext,
                "intent_analysis": f"Local Cognitive Engine: Matched via {'; '.join(top_reasons)}.",
                "confidence": confidence,
                "matched_keywords": [w for w in query_tokens if w in top_ctext.lower()],
            }

        # Default fallback if query is completely obscure
        default_cid = 84  # Open Google Chrome
        return {
            "command_id": default_cid,
            "command_text": self.commands.get(default_cid, "Open Google Chrome"),
            "intent_analysis": "Local Cognitive Engine: Low confidence generic intent fallback to web browser.",
            "confidence": 0.35,
            "matched_keywords": [],
        }

    def _match_semantic_rules(self, text: str, tokens: Set[str]) -> Optional[Tuple[int, float, str, List[str]]]:
        """
        Specialized heuristic rules mapping common metaphors, colloquialisms,
        and slang to their exact commands.
        """
        # Brightness / Night light
        if any(w in text for w in ["blinding", "hurts my eyes", "eyes hurt", "eyes are burning", "glare", "too bright", "dim the screen", "tone down display", "lower brightness", "reduce brightness", "less bright"]):
            return (2, 0.94, "Metaphorical eye discomfort/glare mapped to decreasing screen brightness.", ["bright", "eyes", "glare", "dim"])
        if any(w in text for w in ["can't see", "too dark", "brighter", "crank up brightness", "boost brightness", "make screen bright"]):
            return (1, 0.94, "Visual obscurity/darkness mapped to increasing screen brightness.", ["dark", "brighter", "brightness"])
        if any(w in text for w in ["max brightness", "maximum brightness", "full brightness", "brightest"]):
            return (3, 0.96, "Maximum screen illumination requested.", ["max", "brightness"])
        if any(w in text for w in ["min brightness", "minimum brightness", "lowest brightness", "darkest"]):
            return (4, 0.96, "Minimum screen illumination requested.", ["min", "brightness"])
        if any(w in text for w in ["night light", "blue light", "bedtime lighting", "amber filter", "night mode", "warm colors"]):
            if any(w in text for w in ["off", "disable", "stop"]):
                return (6, 0.95, "Disable night light / blue light filter.", ["night light", "off"])
            return (5, 0.95, "Enable night light / blue light filter to reduce eye strain.", ["night light", "on"])

        # Volume / Audio
        if any(w in text for w in ["silence everything", "shut up", "be quiet", "mute", "silence", "kill sound", "no sound", "kill the audio", "mute audio"]):
            return (9, 0.96, "Direct silence request mapped to mute audio.", ["mute", "silence", "quiet"])
        if any(w in text for w in ["unmute", "bring sound back", "restore sound", "turn audio back on"]):
            return (10, 0.96, "Audio restore request mapped to unmute.", ["unmute", "sound"])
        if any(w in text for w in ["ears are hurting", "deafening", "too loud", "turn it down", "lower sound", "lower the volume", "softer sound", "decrease volume", "turn down volume"]):
            return (8, 0.94, "High loudness/ear pain mapped to decreasing system volume.", ["too loud", "volume", "turn down"])
        if any(w in text for w in ["can't hear", "speak up", "boost volume", "crank the volume", "turn it up", "louder", "raise volume", "increase volume", "crank up the audio"]):
            return (7, 0.94, "Low auditory perception mapped to increasing system volume.", ["louder", "volume", "turn up"])
        if any(w in text for w in ["volume mixer", "sound mixer", "audio mixer", "sound settings"]):
            return (13, 0.95, "Audio mixing settings requested.", ["mixer", "sound settings"])
        if any(w in text for w in ["switch headphones", "switch speaker", "audio output", "playback device", "change audio output"]):
            return (14, 0.95, "Switching audio hardware device requested.", ["audio output", "playback"])
        if any(w in text for w in ["max volume", "100 percent volume", "full volume", "blast audio"]):
            return (12, 0.95, "Maximum volume output requested.", ["max", "volume"])
        if any(w in text for w in ["50 percent volume", "half volume", "medium volume"]):
            return (11, 0.95, "Half volume output requested.", ["50 percent", "volume"])

        # Battery
        if any(w in text for w in ["juice is left", "battery percentage", "battery level", "how much battery"]):
            return (15, 0.94, "Battery percentage inquiry.", ["battery", "percentage"])
        if any(w in text for w in ["how long will battery last", "battery duration", "battery life left", "battery lasting"]):
            return (16, 0.94, "Battery estimation inquiry.", ["battery", "duration"])
        if any(w in text for w in ["save power", "battery saver", "preserve battery", "power saver", "eco mode", "conserve power"]):
            if any(w in text for w in ["off", "disable"]):
                return (18, 0.94, "Turn off battery saver.", ["battery saver", "off"])
            return (17, 0.95, "Low power consumption / battery saver request.", ["battery saver", "on"])
        if any(w in text for w in ["power settings", "sleep settings", "power and sleep"]):
            return (19, 0.93, "Open power and sleep settings.", ["power", "settings"])

        # Connectivity / Network
        if any(w in text for w in ["airplane mode", "flight mode"]):
            if any(w in text for w in ["off", "disable"]):
                return (28, 0.95, "Turn off Airplane mode.", ["airplane", "off"])
            return (27, 0.95, "Turn on Airplane mode.", ["airplane", "on"])
        if any(w in text for w in ["am i online", "internet status", "connection status", "network status", "wifi status"]):
            return (20, 0.93, "Check network connection status.", ["network", "status"])
        if any(w in text for w in ["wifi networks", "available wifi", "scan wifi", "list wifi"]):
            return (23, 0.94, "Show available Wi-Fi networks.", ["wifi", "networks"])
        if "wifi" in text or "wi-fi" in text:
            if any(w in text for w in ["off", "disable", "turn off", "disconnect"]):
                return (22, 0.95, "Turn off Wi-Fi.", ["wifi", "off"])
            if any(w in text for w in ["on", "enable", "turn on", "connect"]):
                return (21, 0.95, "Turn on Wi-Fi.", ["wifi", "on"])
        if "bluetooth" in text:
            if any(w in text for w in ["devices", "paired", "list", "show"]):
                return (26, 0.94, "Show paired Bluetooth devices.", ["bluetooth", "devices"])
            if any(w in text for w in ["off", "disable", "turn off"]):
                return (25, 0.95, "Turn off Bluetooth.", ["bluetooth", "off"])
            if any(w in text for w in ["on", "enable", "turn on"]):
                return (24, 0.95, "Turn on Bluetooth.", ["bluetooth", "on"])

        # Screenshots & Snipping
        if any(w in text for w in ["freeze this moment", "snapshot", "screenshot", "screen capture", "capture screen", "screen grab", "snipping tool"]):
            if any(w in text for w in ["part", "portion", "area", "required part", "selection", "crop"]):
                return (30, 0.95, "Take snapshot of required part of screen.", ["snapshot", "part"])
            if any(w in text for w in ["active window", "current window", "this window", "active"]):
                return (31, 0.95, "Take screenshot of current active window.", ["screenshot", "window"])
            if "snipping" in text or "manual" in text:
                return (32, 0.95, "Open Snipping Tool.", ["snipping", "tool"])
            if "shortcut" in text or "keyboard" in text:
                return (33, 0.95, "Trigger keyboard shortcut to take screenshot.", ["shortcut", "screenshot"])
            return (29, 0.93, "Take full-screen screenshot.", ["screenshot"])
        if any(w in text for w in ["record screen", "screen recorder", "record my screen", "screen recording"]):
            return (34, 0.95, "Open screen recording tool.", ["screen", "record"])

        # Windows Management
        if any(w in text for w in ["clear my screen", "show desktop", "minimize everything", "minimize all", "hide all windows"]):
            return (35, 0.95, "Minimize all windows to show desktop.", ["minimize", "all"])
        if any(w in text for w in ["restore windows", "unminimize", "bring back windows", "restore all"]):
            return (36, 0.94, "Restore all minimized windows.", ["restore", "windows"])
        if any(w in text for w in ["maximize this window", "make window big", "fullscreen window", "maximize active"]):
            return (37, 0.94, "Maximize current active window.", ["maximize", "window"])
        if any(w in text for w in ["minimize this window", "minimize active"]):
            return (38, 0.94, "Minimize current active window.", ["minimize", "window"])
        if any(w in text for w in ["close this window", "kill this window", "close app", "quit this window"]):
            return (39, 0.95, "Close current active window.", ["close", "window"])
        if any(w in text for w in ["snap left", "tile left", "split left", "window to left"]):
            return (40, 0.95, "Snap current window to left half of screen.", ["snap", "left"])
        if any(w in text for w in ["snap right", "tile right", "split right", "window to right"]):
            return (41, 0.95, "Snap current window to right half of screen.", ["snap", "right"])
        if any(w in text for w in ["switch between apps", "switch app", "alt tab", "cycle apps"]):
            return (42, 0.94, "Switch between open applications.", ["switch", "apps"])
        if any(w in text for w in ["task view", "all desktops", "virtual desktop view"]):
            return (43, 0.94, "Open Task View virtual desktops.", ["task view"])
        if any(w in text for w in ["new virtual desktop", "create virtual desktop", "add desktop"]):
            return (44, 0.95, "Create a new virtual desktop.", ["new", "virtual desktop"])
        if any(w in text for w in ["close virtual desktop", "delete virtual desktop", "remove virtual desktop"]):
            return (45, 0.95, "Close current virtual desktop.", ["close", "virtual desktop"])

        # Clipboard & Input
        if any(w in text for w in ["clipboard history", "what did i copy", "clipboard", "copied items"]):
            if any(w in text for w in ["clear", "empty", "wipe"]):
                return (47, 0.95, "Clear clipboard history.", ["clear", "clipboard"])
            return (46, 0.94, "Open clipboard history.", ["clipboard"])
        if any(w in text for w in ["emoji", "smileys", "symbols picker", "insert emoji"]):
            return (48, 0.95, "Open emoji and symbol picker panel.", ["emoji", "picker"])
        if any(w in text for w in ["touch keyboard", "on screen keyboard", "virtual keyboard", "onscreen keyboard"]):
            return (49, 0.95, "Open on-screen touch keyboard.", ["touch", "keyboard"])

        # Folders & Explorer
        if any(w in text for w in ["downloads folder", "my downloads", "downloaded files", "open downloads"]):
            return (51, 0.96, "Open Downloads folder.", ["downloads"])
        if any(w in text for w in ["documents folder", "my documents", "my docs", "open documents"]):
            return (52, 0.96, "Open Documents folder.", ["documents"])
        if any(w in text for w in ["pictures folder", "my pictures", "my photos", "open pictures"]):
            return (53, 0.96, "Open Pictures folder.", ["pictures"])
        if any(w in text for w in ["desktop folder", "desktop in file explorer", "open desktop folder"]):
            return (54, 0.96, "Open Desktop folder in File Explorer.", ["desktop", "folder"])
        if any(w in text for w in ["search for files", "find file in explorer", "search files"]):
            return (55, 0.94, "Search for files in File Explorer.", ["search", "files"])
        if any(w in text for w in ["file explorer", "open explorer", "browse files", "file manager"]):
            return (50, 0.95, "Open File Explorer.", ["file explorer"])

        # Built-in Apps & Tools
        if any(w in text for w in ["note", "notes", "notepad", "jot down", "scratchpad", "write thoughts", "text editor"]):
            return (56, 0.96, "User wants to write notes -> Open Notepad.", ["notepad", "notes"])
        if any(w in text for w in ["calculate", "calculator", "math calculations", "compute math", "do math"]):
            return (57, 0.96, "Mathematical calculations -> Open Calculator.", ["calculator", "math"])
        if any(w in text for w in ["paint", "draw something", "doodle", "sketch", "ms paint"]):
            return (58, 0.95, "Open Paint for sketching/drawing.", ["paint", "draw"])
        if any(w in text for w in ["cmd as admin", "command prompt administrator", "admin cmd", "elevated cmd"]):
            return (61, 0.96, "Open Command Prompt as Administrator.", ["cmd", "admin"])
        if any(w in text for w in ["powershell", "posh terminal"]):
            return (60, 0.95, "Open PowerShell terminal.", ["powershell"])
        if any(w in text for w in ["command prompt", "cmd", "dos prompt"]):
            return (59, 0.95, "Open Command Prompt.", ["cmd", "prompt"])
        if any(w in text for w in ["task manager", "kill frozen process", "running processes", "cpu usage"]):
            if any(w in text for w in ["background processes", "show running"]):
                return (69, 0.93, "Show running background processes and CPU usage.", ["processes", "cpu"])
            return (62, 0.95, "Open Task Manager.", ["task manager"])
        if any(w in text for w in ["windows settings", "pc settings", "system settings"]):
            return (63, 0.95, "Open Windows Settings.", ["windows settings"])
        if any(w in text for w in ["control panel", "classic control"]):
            return (64, 0.95, "Open Control Panel.", ["control panel"])
        if any(w in text for w in ["device manager", "hardware drivers", "connected hardware"]):
            return (65, 0.95, "Open Device Manager.", ["device manager"])

        # System Diagnostics & State
        if any(w in text for w in ["what time is it", "current date", "what is today's date", "date and time", "clock"]):
            return (66, 0.96, "Show current date and time.", ["date", "time"])
        if any(w in text for w in ["system specs", "pc specifications", "device info", "hardware specs", "about pc"]):
            return (67, 0.95, "Show system specifications and device info.", ["system", "specs"])
        if any(w in text for w in ["disk storage", "free disk space", "hard drive space", "available storage"]):
            return (68, 0.95, "Show available disk storage space.", ["disk", "storage"])
        if any(w in text for w in ["check for updates", "windows update", "system update"]):
            return (70, 0.95, "Open Windows Update and check for updates.", ["windows update"])
        if any(w in text for w in ["antivirus", "virus protection", "security status", "windows defender"]):
            return (71, 0.95, "Check Windows security and virus protection status.", ["security", "virus"])
        if any(w in text for w in ["lock desktop", "lock screen", "lock the pc", "step away lock"]):
            return (72, 0.96, "Lock desktop screen.", ["lock", "desktop"])
        if any(w in text for w in ["sleep mode", "put pc to sleep", "put computer to sleep", "sleep pc", "take a nap"]):
            return (73, 0.95, "Switch system to sleep mode.", ["sleep", "mode"])
        if any(w in text for w in ["hibernate", "hibernation mode"]):
            return (74, 0.95, "Put computer into hibernation mode.", ["hibernate"])
        if any(w in text for w in ["restart pc", "reboot computer", "reboot pc", "restart the computer"]):
            return (75, 0.96, "Restart the computer.", ["restart", "reboot"])
        if any(w in text for w in ["shut down the computer", "shut down", "turn off the pc", "power off computer", "goodnight machine", "shut down pc", "power off"]):
            return (76, 0.96, "Shut down the computer.", ["shut down", "power off"])
        if any(w in text for w in ["cancel shutdown", "abort shutdown", "stop shutdown"]):
            return (77, 0.96, "Cancel scheduled computer shutdown.", ["cancel", "shutdown"])
        if any(w in text for w in ["sign out", "log out", "sign off"]):
            return (78, 0.95, "Sign out of current user account.", ["sign out"])
        if any(w in text for w in ["empty the recycle bin", "empty recycle bin", "empty the bin", "dump the trash", "clear the trash", "empty trash", "dump all the garbage", "garbage in the bin"]):
            return (79, 0.96, "Empty the recycle bin.", ["empty", "recycle bin", "trash", "garbage"])
        if any(w in text for w in ["open recycle bin", "open trash"]):
            return (80, 0.95, "Open recycle bin.", ["open", "recycle bin"])
        if any(w in text for w in ["disk cleanup", "clean disk space", "clean up disk"]):
            return (81, 0.95, "Open Disk Cleanup utility.", ["disk cleanup"])

        # Applications & Web services (82 - 111)
        if any(w in text for w in ["whatsapp", "text my friends on whatsapp"]):
            return (82, 0.96, "Open WhatsApp application.", ["whatsapp"])
        if any(w in text for w in ["ubuntu", "wsl", "linux terminal", "bash"]):
            return (83, 0.95, "Open Ubuntu terminal.", ["ubuntu", "terminal"])
        if any(w in text for w in ["google chrome", "open chrome", "browse on chrome"]):
            return (84, 0.96, "Open Google Chrome.", ["chrome"])
        if any(w in text for w in ["brave browser", "brave"]):
            return (85, 0.96, "Open Brave browser.", ["brave"])
        if any(w in text for w in ["microsoft edge", "edge browser"]):
            return (86, 0.96, "Open Microsoft Edge.", ["edge"])
        if any(w in text for w in ["outlook", "microsoft outlook"]):
            return (87, 0.96, "Open Microsoft Outlook.", ["outlook"])
        if any(w in text for w in ["youtube", "watch videos on youtube", "play videos on youtube"]):
            return (88, 0.96, "Open YouTube in browser.", ["youtube"])
        if any(w in text for w in ["gmail", "check my mail", "google mail"]):
            return (89, 0.96, "Open Gmail in browser.", ["gmail"])
        if any(w in text for w in ["gemini in browser", "google gemini", "open gemini"]):
            return (90, 0.96, "Open Google Gemini in browser.", ["gemini"])
        if any(w in text for w in ["chatgpt", "open chat gpt", "open openai"]):
            return (91, 0.96, "Open ChatGPT in browser.", ["chatgpt"])
        if any(w in text for w in ["github", "git repo in browser"]):
            return (92, 0.96, "Open GitHub in browser.", ["github"])
        if any(w in text for w in ["google search", "search google", "look up on google", "surf the web", "search on web"]):
            return (93, 0.94, "Open Google Search in browser.", ["google search", "web"])
        if any(w in text for w in ["linkedin", "check linkedin"]):
            return (94, 0.96, "Open LinkedIn in browser.", ["linkedin"])
        if any(w in text for w in ["vs code", "vscode", "visual studio code", "code editor", "write python code"]):
            return (95, 0.96, "Open Visual Studio Code.", ["vscode", "code"])
        if any(w in text for w in ["spotify", "music", "songs", "listen to music", "play songs", "jam to some songs", "music app"]):
            return (96, 0.96, "User wants music -> Open Spotify.", ["spotify", "music", "songs"])
        if any(w in text for w in ["discord", "talk to friends on discord"]):
            return (97, 0.96, "Open Discord.", ["discord"])
        if any(w in text for w in ["google maps", "maps in browser", "navigation maps"]):
            return (98, 0.96, "Open Google Maps in browser.", ["google maps"])
        if any(w in text for w in ["twitter", "x.com", "open x"]):
            return (99, 0.96, "Open X Twitter in browser.", ["twitter", "x"])
        if any(w in text for w in ["reddit", "browse reddit"]):
            return (100, 0.96, "Open Reddit in browser.", ["reddit"])
        if any(w in text for w in ["netflix", "watch movies on netflix", "stream netflix"]):
            return (101, 0.96, "Open Netflix in browser.", ["netflix"])
        if any(w in text for w in ["wps office", "office suite"]):
            return (102, 0.95, "Open WPS Office.", ["wps office"])
        if any(w in text for w in ["wps docs", "wps writer", "word document"]):
            return (103, 0.95, "Open WPS Docs Writer.", ["wps docs"])
        if any(w in text for w in ["wps sheets", "spreadsheet", "excel sheet"]):
            return (104, 0.95, "Open WPS Sheets.", ["wps sheets"])
        if any(w in text for w in ["wps slides", "presentation", "powerpoint"]):
            return (105, 0.95, "Open WPS Slides.", ["wps slides"])
        if any(w in text for w in ["wps pdf", "pdf reader", "open pdf"]):
            return (106, 0.95, "Open WPS PDF.", ["wps pdf"])
        if any(w in text for w in ["vlc", "vlc media player", "play video in vlc"]):
            return (107, 0.96, "Open VLC media player.", ["vlc"])
        if any(w in text for w in ["zoom", "zoom meeting"]):
            return (108, 0.96, "Open Zoom.", ["zoom"])
        if any(w in text for w in ["intellij", "idea"]):
            return (109, 0.96, "Open IntelliJ IDEA.", ["intellij"])
        if any(w in text for w in ["pgadmin", "postgres"]):
            return (110, 0.96, "Open pgAdmin 4.", ["pgadmin"])
        if any(w in text for w in ["libreoffice", "libre office"]):
            return (111, 0.96, "Open LibreOffice.", ["libreoffice"])

        return None


if __name__ == "__main__":
    analyzer = LocalCognitiveAnalyzer()
    test_queries = [
        "My eyes are burning, tone down the display light",
        "It's deafening in here, lower the sound",
        "Dump all the garbage in the bin",
        "I need to write some notes quickly",
        "Take a snapshot of this active window",
        "I want to listen to music on spotify",
        "Goodnight machine, power off",
    ]
    for q in test_queries:
        res = analyzer.analyze(q)
        print(f"Query: '{q}'")
        print(f" -> Matched [{res['command_id']}] {res['command_text']} (conf: {res['confidence']})")
        print(f"    Intent: {res['intent_analysis']}\n")
