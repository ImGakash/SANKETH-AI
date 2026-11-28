"""
╔══════════════════════════════════════════════════════════════════════════════╗
║               SANKETH-AI  |  Phase 3: PC Automation Engine                   ║
║          Stage 1: Application & System Launch                                ║
║          Stage 2: Modify System Utilities                                    ║
║          Stage 3: Web Automation (Custom Sites, Search Queries)              ║
║          Stage 4: YouTube Automation (Audio & Video Content, Pytubefix)      ║
║                    Master Controller & Orchestrator                          ║
║                                                                              ║
║  Pipeline:                                                                   ║
║    Input (Voice / Text) -> Pre-Checks (YouTube / Web) -> LLM Identification  ║
║                                                                              ║
║  Identification Cascade:                                                     ║
║    1st (Primary) : Groq API (High-speed LLaMA/GPT-OSS/Qwen LLMs)             ║
║    2nd (Fallback): Gemini API (Multimodal Reasoning Engine)                  ║
║    3rd (Backup)  : Local Cognitive Decision Analyzer (Offline Keywords/NLP)  ║
║                                                                              ║
║  Automation Execution:                                                       ║
║    - YouTube Engine: Search query (webbrowser) & specific videos (pytubefix) ║
║    - Subprocess: .exe applications (Notepad, Outlook, VS Code, WPS, etc.)    ║
║    - PyAutoGUI: Keyboard shortcuts (Task Manager, Settings, Explorer, etc.)  ║
║    - Shell URI: Windows protocol links (ms-settings:, whatsapp:, spotify:)   ║
║    - Web Browser: Cloud web apps (YouTube, Gmail, ChatGPT, GitHub, etc.)     ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import os
import sys
import json
import time
import argparse
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

from core_intelligence.command_store import CommandStore
from core_intelligence.llm_identifier import CommandIdentifier, CommandIdentificationResult
from automation.automation import execute_automation, resolve_app_path, KNOWN_APP_EXECUTABLES
from automation.webautomation import (
    detect_web_intent,
    resolve_web_intent_via_llm,
    open_custom_website,
    search_web_query,
)
from automation.youtubeautomation import (
    detect_youtube_intent,
    resolve_youtube_intent_via_llm,
    search_youtube_query,
    play_specific_youtube_video,
    open_youtube_channel,
    render_youtube_result,
)

BASE_DIR = Path(__file__).resolve().parent
HISTORY_FILE = BASE_DIR / "data_requirements" / "transcribed.json"
COMMANDS_FILE = BASE_DIR / "data_requirements" / "commands.txt"


# ═════════════════════════════════════════════════════════════════════════════
#  UI & FORMATTING HELPERS
# ═════════════════════════════════════════════════════════════════════════════

def print_header():
    print("""
╔══════════════════════════════════════════════════════════════════════════════╗
║                                                                              ║
║                                SANKETH-AI                                    ║
║                                                                              ║                                                     ║
╚══════════════════════════════════════════════════════════════════════════════╝
""")


def render_command_result(result: CommandIdentificationResult):
    """
    [1st: Groq  ->  2nd: Gemini  ->  3rd: Local Engine] 
    Renders the identified command output clearly to the user,
    highlighting the creative intent reasoning, provider badge, and target command.
    """
    box_width = 78
    print("\n" + "═" * box_width)
    print(f"  🎯 STEP 1: IDENTIFIED COMMAND SPECIFICATION")
    print("═" * box_width)
    print(f"  🎙️  Transcribed Speech : \"{result.raw_query}\"")
    print(f"  🧠  Cognitive Intent   : {result.intent_analysis}")
    print(f"  ⚡  Engine Resolved    : {result.provider_label}")
    print(f"  ⚙️  Model Reference    : {result.model_name}")
    print(f"  ⏱️  Processing Latency : {result.latency_ms:.1f} ms")
    print(f"  📊  Confidence Score   : {result.confidence * 100.0:.1f}%")
    if len(result.fallback_path) > 1:
        print(f"  🔄  Cascade Traversed  : {' -> '.join(result.fallback_path)}")
    print("─" * box_width)
    print(f"  👉  TARGET COMMAND:  ")
    print(f"      >>> {result.command_text} <<<")
    print("═" * box_width + "\n")


def render_web_result(exec_res: Dict[str, Any]):
    """
    Renders Stage 3 web-automation output (custom site / search query).
    """
    box_width = 78
    print("═" * box_width)
    print(f"  🌐 STAGE 3: WEB AUTOMATION EXECUTION")
    print("═" * box_width)
    success = exec_res.get("success", False)
    status_icon = "🟢" if success else "🔴"
    status_text = "OPENED SUCCESSFULLY" if success else "FAILED"

    print(f"  🚀  Action Performed  : {exec_res.get('action', 'N/A')}")
    print(f"  🛠️   Execution Method  : {exec_res.get('method', 'N/A').upper()}")
    if exec_res.get("target"):
        print(f"  🔗  URL / Target      : {exec_res.get('target')}")
    print(f"  📢  Status Message    : {exec_res.get('message', 'Complete')}")
    print(f"  {status_icon}  Result            : {status_text}")
    print("═" * box_width + "\n")


def render_automation_result(exec_res: Dict[str, Any]):
    """
    Renders Phase 3 execution output clearly to the user,
    highlighting the execution method (subprocess / PyAutoGUI / URI), PID, and status.
    """
    box_width = 78
    print("═" * box_width)
    print(f"  ⚡ STEP 2:  AUTOMATION EXECUTION DISPATCH")
    print("═" * box_width)
    success = exec_res.get("success", False)
    status_icon = "🟢" if success else "🔴"
    status_text = "EXECUTION SUCCESSFUL" if success else "EXECUTION FAILED"

    print(f"  🚀  Action Performed  : {exec_res.get('action', 'N/A')}")
    print(f"  🛠️   Execution Method  : {exec_res.get('method', 'N/A').upper()}")
    if exec_res.get("target"):
        print(f"  🎯  Target Resource   : {exec_res.get('target')}")
    if exec_res.get("pid"):
        print(f"  🔢  Process ID (PID)  : {exec_res.get('pid')}")
    print(f"  📢  Status Message    : {exec_res.get('message', 'Complete')}")
    print(f"  {status_icon}  Automation State  : {status_text}")
    print("═" * box_width + "\n")


# ═════════════════════════════════════════════════════════════════════════════
#  CONTROLLER CLASS
# ═════════════════════════════════════════════════════════════════════════════

class SankethController:
    """
    Central controller orchestrating:
      - Speech input (Live audio capture / Phase 1 history / Direct text)
      - Dynamic command repository management (commands.txt)
      - Multi-tier LLM & Cognitive decision engine (Groq -> Gemini -> Local)
      - Phase 3 Stage 1 Automation execution (subprocess / pyautogui / uri / browser)
      - User feedback rendering
    """

    def __init__(self, commands_path: Optional[str | Path] = None):
        print("🔄 Initializing SANKETH-AI Controller...")
        target_path = commands_path if commands_path is not None else COMMANDS_FILE
        self.store = CommandStore(target_path)
        # print(f"✅ Loaded {len(self.store)} system commands from {commands_path}.")

        self.identifier = CommandIdentifier(self.store)
        print("✅ Command Identification Engine initialized with 3-tier cascade:")
        print(f"   1️⃣  Groq API (Primary)     : {'Configured' if self.identifier.groq_client else 'Not Configured (Missing Key)'}")
        print(f"   2️⃣  Gemini API (Fallback)   : {'Configured' if self.identifier.gemini_client else 'Not Configured (Missing Key)'}")
        print(f"   3️⃣  Local Cognitive Engine  : Active & Ready (100% Offline)")
        print("✅ Phase 3 Automation Engine (Stage 1) Loaded & Ready.")

    def process_transcription(
        self,
        transcribed_text: str,
        force_provider: Optional[str] = None,
        execute: bool = True
    ) -> Tuple[CommandIdentificationResult, Optional[Dict[str, Any]]]:
        """
        Processes transcribed text through the full pipeline:

        STAGE 4 YOUTUBE PRE-CHECK (runs FIRST, bypasses commands.txt):
          → detect_youtube_intent() scans for YouTube search queries or specific video/audio requests.
          → If matched, resolve_youtube_intent_via_llm() resolves query or video target.
          → search_youtube_query() or play_specific_youtube_video() (via pytubefix) executes the action.
          → Strictly validates all URLs before opening (no blind trust).
          → Returns immediately — no command-ID identification needed.

        STAGE 3 WEB PRE-CHECK (runs SECOND, bypasses commands.txt):
          → detect_web_intent() scans for online/search/site keywords or domain tokens.
          → If matched, resolve_web_intent_via_llm() asks the LLM for a URL or query.
          → open_custom_website() or search_web_query() executes the action.
          → Returns immediately — no command-ID identification needed.

        STANDARD 3-TIER CASCADE (for all other intents):
          1st: Groq API  |  2nd: Gemini API  |  3rd: Local Cognitive Engine
          → execute_automation() dispatches the matched command ID.
        """
        print(f"\n🔍 Analyzing user transcribed speech: \"{transcribed_text}\"...")

        # ── STAGE 4: YouTube intent pre-check ─────────────────────────────────
        yt_intent = detect_youtube_intent(transcribed_text)
        if yt_intent["is_youtube_intent"] and execute:
            print(f"▶️ [STAGE 4] YouTube intent detected ({yt_intent['intent_type'].upper()}). "
                  f"Bypassing commands.txt and routing to YouTube Automation Engine...")

            # Ask LLM to resolve the YouTube intent
            llm_result = resolve_youtube_intent_via_llm(
                transcribed_text,
                groq_client=self.identifier.groq_client,
                gemini_client=self.identifier.gemini_client,
            )
            print(f"   🤖 LLM Resolution ({llm_result.get('source', 'unknown')}): "
                  f"workflow={llm_result.get('workflow')}  query=\"{llm_result.get('query')}\"")

            if llm_result.get("workflow") == "specific_video":
                exec_res = play_specific_youtube_video(
                    video_url=llm_result.get("url") or yt_intent.get("url_hint"),
                    user_query=llm_result.get("query") or transcribed_text,
                    title_hint=llm_result.get("title", ""),
                    channel_hint=llm_result.get("channel", ""),
                )
            elif llm_result.get("workflow") == "open_channel":
                exec_res = open_youtube_channel(
                    channel_name=llm_result.get("channel") or yt_intent.get("query_hint") or transcribed_text,
                    channel_url=llm_result.get("url") or yt_intent.get("url_hint"),
                )
            else:
                # Query search workflow (Workflow 1)
                exec_res = search_youtube_query(
                    query=llm_result.get("query") or yt_intent.get("query_hint") or transcribed_text
                )

            render_youtube_result(exec_res)

            dummy_result = CommandIdentificationResult(
                command_id=0,
                command_text="[YouTube Automation]",
                intent_analysis=f"YouTube intent routed directly: {yt_intent['intent_type']}",
                confidence=1.0,
                provider="youtubeautomation",
                provider_label="YOUTUBE AUTOMATION ENGINE [Stage 4]",
                model_name=llm_result.get("source", "youtubeautomation"),
                latency_ms=0.0,
                raw_query=transcribed_text,
                success=exec_res.get("success", False),
                fallback_path=["Stage 4: YouTube Pre-Check"],
            )
            return dummy_result, exec_res

        # ── STAGE 3: Web intent pre-check ─────────────────────────────────────
        web_intent = detect_web_intent(transcribed_text)
        if web_intent["is_web_intent"] and execute:
            print(f"🌐 [STAGE 3] Web intent detected ({web_intent['intent_type'].upper()}). "
                  f"Bypassing commands.txt and routing to Web Automation Engine...")

            # Ask LLM to resolve the site URL or clean the search query
            llm_result = resolve_web_intent_via_llm(
                transcribed_text,
                groq_client=self.identifier.groq_client,
                gemini_client=self.identifier.gemini_client,
            )
            print(f"   🤖 LLM Resolution ({llm_result.get('source', 'unknown')}): "
                  f"type={llm_result['type']}  value=\"{llm_result['value']}\"")

            if llm_result["type"] == "site":
                exec_res = open_custom_website(
                    llm_resolved_url=llm_result["value"],
                    user_site_mention=web_intent.get("domain_hint") or transcribed_text,
                )
            else:  # "search" or "unknown"
                exec_res = search_web_query(llm_result["value"])

            render_web_result(exec_res)

            # Return a synthetic result so callers stay compatible
            dummy_result = CommandIdentificationResult(
                command_id=0,
                command_text="[Web Automation]",
                intent_analysis=f"Web intent routed directly: {web_intent['intent_type']}",
                confidence=1.0,
                provider="webautomation",
                provider_label="WEB AUTOMATION ENGINE [Stage 3]",
                model_name=llm_result.get("source", "webautomation"),
                latency_ms=0.0,
                raw_query=transcribed_text,
                success=exec_res.get("success", False),
                fallback_path=["Stage 3: Web Pre-Check"],
            )
            return dummy_result, exec_res

        # ── STANDARD 3-tier command identification cascade ─────────────────────
        result = self.identifier.identify(transcribed_text, force_provider=force_provider)
        render_command_result(result)

        exec_res = None
        if execute and result.command_id > 0:
            print(f"⚡ Dispatching Command #{result.command_id} to Phase 3 Automation Engine...")
            exec_res = execute_automation(result.command_id, result.command_text)
            render_automation_result(exec_res)

        return result, exec_res

    def process_latest_history(self) -> Optional[Tuple[CommandIdentificationResult, Optional[Dict[str, Any]]]]:
        """Reads, identifies, and executes the most recent transcription from transcribed.json."""
        if not HISTORY_FILE.exists():
            print(f"⚠️ History file '{HISTORY_FILE}' does not exist yet.")
            return None

        try:
            with open(HISTORY_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not data or not isinstance(data, list):
                print("⚠️ No valid transcription entries found in history.")
                return None

            latest = data[-1]
            text = latest.get("transcribed_text", "").strip()
            ts = latest.get("timestamp", "unknown")
            print(f"\n📖 Loaded latest transcription from history [{ts}]:")
            print(f"   \"{text}\"")
            return self.process_transcription(text)
        except Exception as e:
            print(f"❌ Error reading history: {e}")
            return None

    def start_voice_mode(self):
        """
        Connects to Phase 1's live speech pipeline:
        Press & Hold 'S' to record voice -> Faster-Whisper transcribes ->
        Automatic hook delivers transcription to this controller ->
        LLM identifies command -> Stage 1 automation executes!
        """
        try:
            from Standalones.transcription import (
                load_rnnoise,
                load_vad,
                load_whisper,
                VoiceTranscriptionPipeline,
                TranscriptionHistory,
            )
        except ImportError as e:
            print(f"❌ Failed to load transcription modules: {e}")
            return

        print("\n🎙️ Starting Phase 1 Live Voice Capture Pipeline...")
        print("⏳ Loading AI models (RNNoise, Silero VAD, Faster-Whisper)...")

        rnnoise_denoiser = load_rnnoise()
        vad_model = load_vad()
        whisper_model = load_whisper()
        history = TranscriptionHistory(HISTORY_FILE)

        # Hook to process and execute transcriptions immediately
        def on_transcribe_callback(spoken_text: str):
            print("\n" + "─" * 70)
            print(f"⚡ [PIPELINE EVENT] Audio Transcribed: \"{spoken_text}\"")
            print("─" * 70)
            self.process_transcription(spoken_text, execute=True)
            print("👉 Ready for next command: Hold 'S' to speak or Ctrl+C to return to menu.\n")

        pipeline = VoiceTranscriptionPipeline(
            whisper_model=whisper_model,
            rnnoise_denoiser=rnnoise_denoiser,
            vad_model=vad_model,
            history=history,
            on_transcription=on_transcribe_callback,
        )

        pipeline.start()
        print("\n" + "═" * 78)
        print("🟢 LIVE VOICE AUTOMATION CONTROLLER IS RUNNING")
        print("👉 Press and HOLD 'S' key, speak your command (direct or metaphorical), and release.")
        print("👉 The system will automatically transcribe, identify, and EXECUTE the action!")
        print("👉 Press Ctrl+C to stop listening and return to the controller menu.")
        print("═" * 78 + "\n")

        try:
            while True:
                time.sleep(0.1)
        except KeyboardInterrupt:
            print("\n⏹️ Stopping Voice Capture Pipeline...")
            pipeline.stop()
            print("✅ Voice Pipeline safely stopped.")

    def run_verification_suite(self):
        """
        Runs comprehensive test scenarios covering:
          - Direct & metaphorical speech interpretation
          - Tier 1 (Groq) & Tier 2 (Gemini) & Tier 3 (Local) cascades
          - Stage 1 (Applications) & Stage 2 (Hardware & System Diagnostics) Automation
        """
        print("\n" + "═" * 78)
        print("🧪 RUNNING SANKETH-AI PHASE 3 (STAGE 1 & 2) VERIFICATION SUITE")
        print("═" * 78)

        test_cases = [
            ("Direct App Launch", "Open Notepad", None, True),
            ("Creative Writing Intent", "I need to quickly write down some ideas", "groq", False),
            ("Hardware Audio Control", "Increase system volume", None, True),
            ("Hardware Battery Status", "Show battery percentage", None, True),
            ("System Date & Time", "Show current date and time", None, True),
            ("Disk Storage Diagnostics", "Show available disk storage space", None, True),
            ("Network Wi-Fi Diagnostics", "Show network connection status", None, True),
            ("Metaphorical Offline Intent", "Dump all the garbage in the bin", "local_cognitive_engine", True),
        ]

        passed = 0
        for idx, (category, speech, forced, do_exec) in enumerate(test_cases, 1):
            print(f"\n[{idx}/{len(test_cases)}] Category: {category}")
            if forced:
                print(f"     Target Engine : Forced to '{forced}'")
            print(f"     Input Speech  : \"{speech}\"")

            res, exec_res = self.process_transcription(speech, force_provider=forced, execute=do_exec)
            if res.command_id > 0:
                passed += 1
                print(f"     ✅ Resolved Command #{res.command_id}: {res.command_text}")
                if exec_res:
                    print(f"        Automation Action: {exec_res.get('action')} [{exec_res.get('method')}]")
                    print(f"        Message: {exec_res.get('message')}")
            else:
                print(f"     ❌ Failed to resolve command.")

        print("\n" + "═" * 78)
        print(f"📊 VERIFICATION RESULTS: {passed}/{len(test_cases)} tests passed successfully!")
        print("═" * 78 + "\n")


# ═════════════════════════════════════════════════════════════════════════════
#  INTERACTIVE CLI MENU
# ═════════════════════════════════════════════════════════════════════════════

def interactive_loop(controller: SankethController):
    """Interactive console interface for controlling Phase 3 Automation."""
    while True:
        print_header()
        print("Please choose an operation mode:")
        print("  [1] 🎙️  Live Voice Input (Hold 'S' to speak -> Identify -> Auto Execute)")
        print("  [2] ✍️   Direct Speech Text Input (Enter speech -> Identify -> Auto Execute)")
        print("  [3] 📜  Process & Execute Latest Transcription")
        print("  [4] 🧪  Run Multi-Tier Verification Suite")
        print("  [5] 🔍  Check Installed Application Resolutions on System")
        print("  [6] 📋  View Available Commands List (commands.txt)")
        print("  [7] ❌  Exit")
        print()

        try:
            choice = input("👉 Enter choice (1-7): ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nExiting SANKETH-AI...")
            break

        if choice == "1":
            controller.start_voice_mode()
        elif choice == "2":
            print("\n💡 Tip: Try direct, creative, or web commands like:")
            print("   - 'Open Notepad' or 'I need to write some notes'")
            print("   - 'Open Task Manager' or 'My computer is freezing, open the process manager'")
            print("   - 'Open Windows Settings'")
            print("   - 'Launch Outlook' or 'Check my email inbox'")
            print("   - 'Open YouTube in browser'")
            print("   - 'Open Calculator'")
            # print("   ─── Stage 3 Web Commands ───────────────────────────────")
            # print("   - 'Open roadmap.sh'              → opens that exact site")
            # print("   - 'Open geeksforgeeks site'      → LLM resolves & opens")
            # print("   - 'Search how to learn Python'   → Google search")
            # print("   - 'Browse sites to learn React'  → Google search")
            # print("   ─── Stage 4 YouTube Automation (Keyword Rules) ────────")
            # print("   - 'Search Kannada songs' / 'Explore lofi beats' → Query search")
            # print("   - 'Open video Saheba' / 'Play video Bohemian'   → Play specific video")
            # print("   - 'Open official YouTube channel of T-series'   → Open official channel")
            try:
                speech_text = input("\n🎙️ Enter speech or command text: ").strip()
                if speech_text:
                    controller.process_transcription(speech_text, execute=True)
                else:
                    print("⚠️ No text entered.")
            except (KeyboardInterrupt, EOFError):
                print()
            input("\nPress Enter to return to menu...")
        elif choice == "3":
            controller.process_latest_history()
            input("\nPress Enter to return to menu...")
        elif choice == "4":
            controller.run_verification_suite()
            input("\nPress Enter to return to menu...")
        elif choice == "5":
            print("\n🔍 Checking Application Resolutions on this System:")
            print("─" * 70)
            for key, spec in KNOWN_APP_EXECUTABLES.items():
                exe = spec.get("exe")
                resolved = resolve_app_path(exe) if exe else None
                uri = spec.get("uri")
                status = f"✅ Path: {resolved}" if resolved else (f"🌐 URI: {uri}" if uri else "❌ Not found")
                print(f"  {spec['name']:25s} [{key:12s}] -> {status}")
            print("─" * 70)
            input("\nPress Enter to return to menu...")
        elif choice == "6":
            all_cmds = controller.store.get_all()
            print(f"\n📋 Loaded Commands ({len(all_cmds)} Total):")
            print("─" * 60)
            for cid in sorted(all_cmds.keys()):
                print(f"  {cid:3d}. {all_cmds[cid]}")
            print("─" * 60)
            input("\nPress Enter to return to menu...")
        elif choice == "7":
            print("\n👋 Exiting SANKETH-AI Controller. Have a great day!")
            break
        else:
            print("⚠️ Invalid choice. Please enter a number between 1 and 7.")
            time.sleep(1)


# ═════════════════════════════════════════════════════════════════════════════
#  ENTRY POINT & CLI ARGS
# ═════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="SANKETH-AI Phase 3: Command Identification & Automation Controller"
    )
    parser.add_argument(
        "--text", "-t",
        type=str,
        help="Directly identify and execute a transcribed text string without opening the menu."
    )
    parser.add_argument(
        "--last", "-l",
        action="store_true",
        help="Identify and execute the last transcribed audio from transcribed.json."
    )
    parser.add_argument(
        "--voice", "-v",
        action="store_true",
        help="Start live voice listening mode immediately."
    )
    parser.add_argument(
        "--test",
        action="store_true",
        help="Run the automated verification suite."
    )
    parser.add_argument(
        "--no-exec",
        action="store_true",
        help="Identify command only without executing automation (Phase 2 mode)."
    )
    parser.add_argument(
        "--engine", "-e",
        choices=["groq", "gemini", "local"],
        default=None,
        help="Force a specific identification engine (groq, gemini, or local)."
    )

    args = parser.parse_args()

    controller = SankethController(str(COMMANDS_FILE))

    engine_map = {
        "groq": "groq",
        "gemini": "gemini",
        "local": "local_cognitive_engine",
    }
    forced_engine = engine_map.get(args.engine)
    should_execute = not args.no_exec

    if args.text:
        controller.process_transcription(args.text, force_provider=forced_engine, execute=should_execute)
    elif args.last:
        controller.process_latest_history()
    elif args.voice:
        controller.start_voice_mode()
    elif args.test:
        controller.run_verification_suite()
    else:
        interactive_loop(controller)


if __name__ == "__main__":
    main()
