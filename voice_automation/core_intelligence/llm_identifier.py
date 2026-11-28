"""
llm_identifier.py — SANKETH-AI Multi-Tier Command Identification Engine.

Tier 1: Groq API (Primary LLM Engine)
Tier 2: Gemini API (Secondary Fallback Backup)
Tier 3: Local Cognitive Decision Analyzer (Offline / Low-Network Fallback)
"""

import os
import sys
import time
import json
import re
import logging
from dataclasses import dataclass
from typing import Optional, Dict, Any
from pathlib import Path

# Add project root to sys.path so modules in other folders can be resolved
_ROOT_DIR = Path(__file__).resolve().parent.parent
if str(_ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(_ROOT_DIR))

from dotenv import load_dotenv

# Load .env from project root
load_dotenv(_ROOT_DIR / ".env")

from core_intelligence.command_store import CommandStore
from Standalones.local_analyzer import LocalCognitiveAnalyzer

log = logging.getLogger("SANKETH-AI.Identifier")


@dataclass
class CommandIdentificationResult:
    command_id: int
    command_text: str
    intent_analysis: str
    confidence: float
    provider: str            # 'groq' | 'gemini' | 'local_cognitive_engine'
    provider_label: str      # User-friendly label
    model_name: str
    latency_ms: float
    raw_query: str
    success: bool
    fallback_path: list[str]


SYSTEM_PROMPT = """You are the SANKETH-AI Smart Automation Agent for Windows PC.
Your objective is to carefully analyze the user's transcribed speech and accurately identify what PC action the user wants to accomplish.

IMPORTANT GUIDELINES:
1. The user may speak directly (e.g., "open notepad") or express their intent metaphorically, creatively, or in colloquial slang (e.g., "it is blindingly bright in here", "my ears are ringing turn it down", "freeze this moment on screen", "put the machine to sleep").
2. Perform cognitive intent analysis to decode the user's real meaning.
3. Map the decoded meaning to the SINGLE MOST APPROPRIATE command from the provided COMMANDS LIST.
4. You MUST respond with ONLY a valid JSON object strictly adhering to this schema:
{
  "command_id": <integer command number from the list>,
  "command_text": "<exact command text corresponding to the id>",
  "intent_analysis": "<1-2 concise sentences analyzing the user's creative/metaphorical speech and why this command is chosen>",
  "confidence": <float between 0.0 and 1.0>
}
Do NOT include markdown backticks around the JSON unless required, and output nothing else."""


class CommandIdentifier:
    """
    Orchestrates the 3-tier cascade:
    1st: Groq Cloud API
    2nd: Gemini Cloud API
    3rd: Local Cognitive Engine
    """

    def __init__(self, command_store: Optional[CommandStore] = None):
        self.store = command_store or CommandStore()
        self.local_analyzer = LocalCognitiveAnalyzer(self.store)

        # Keys
        self.groq_api_key = os.getenv("GROQ_API_KEY", "").strip()
        self.gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()

        # Clients
        self.groq_client = None
        self.gemini_client = None

        self._init_clients()

    def _init_clients(self):
        """Initializes API clients if keys are present."""
        if self.groq_api_key:
            try:
                from groq import Groq
                self.groq_client = Groq(api_key=self.groq_api_key)
            except Exception as e:
                log.warning(f"Groq client init error: {e}")

        if self.gemini_api_key:
            try:
                from google import genai
                self.gemini_client = genai.Client(api_key=self.gemini_api_key)
            except Exception as e:
                log.warning(f"Gemini client init error: {e}")

    def identify(self, transcribed_text: str, force_provider: Optional[str] = None) -> CommandIdentificationResult:
        """
        Executes the 3-tier cascade to identify the suitable command.
        """
        transcribed_text = transcribed_text.strip()
        fallback_path: list[str] = []

        if not transcribed_text:
            return CommandIdentificationResult(
                command_id=0,
                command_text="No input provided",
                intent_analysis="Empty input received.",
                confidence=0.0,
                provider="none",
                provider_label="None",
                model_name="none",
                latency_ms=0.0,
                raw_query="",
                success=False,
                fallback_path=[],
            )

        commands_context = self.store.get_prompt_text()

        # ─── TIER 1: GROQ API (Primary) ──────────────────────────────────────
        if force_provider in (None, "groq"):
            fallback_path.append("Tier 1: Groq API")
            if self.groq_client:
                t0 = time.perf_counter()
                res = self._call_groq(transcribed_text, commands_context)
                latency = (time.perf_counter() - t0) * 1000.0

                if res and res.get("command_id"):
                    cid = int(res["command_id"])
                    ctext = self.store.get_by_id(cid) or res.get("command_text", "")
                    return CommandIdentificationResult(
                        command_id=cid,
                        command_text=ctext,
                        intent_analysis=res.get("intent_analysis", "Analyzed via Groq LLM."),
                        confidence=float(res.get("confidence", 0.95)),
                        provider="groq",
                        provider_label="GROQ API [Primary]",
                        model_name=res.get("model", "openai/gpt-oss-120b"),
                        latency_ms=latency,
                        raw_query=transcribed_text,
                        success=True,
                        fallback_path=fallback_path,
                    )
                else:
                    log.warning("Groq identification failed or returned invalid response.")
            else:
                log.warning("Groq client not available or GROQ_API_KEY missing.")

        # ─── TIER 2: GEMINI API (Secondary Fallback Backup) ─────────────────
        if force_provider in (None, "gemini"):
            fallback_path.append("Tier 2: Gemini API")
            if self.gemini_client:
                t0 = time.perf_counter()
                res = self._call_gemini(transcribed_text, commands_context)
                latency = (time.perf_counter() - t0) * 1000.0

                if res and res.get("command_id"):
                    cid = int(res["command_id"])
                    ctext = self.store.get_by_id(cid) or res.get("command_text", "")
                    return CommandIdentificationResult(
                        command_id=cid,
                        command_text=ctext,
                        intent_analysis=res.get("intent_analysis", "Analyzed via Gemini LLM."),
                        confidence=float(res.get("confidence", 0.92)),
                        provider="gemini",
                        provider_label="GEMINI API [Secondary Backup]",
                        model_name=res.get("model", "gemini-3.5-flash-lite"),
                        latency_ms=latency,
                        raw_query=transcribed_text,
                        success=True,
                        fallback_path=fallback_path,
                    )
                else:
                    log.warning("Gemini identification failed or returned invalid response.")
            else:
                log.warning("Gemini client not available or GEMINI_API_KEY missing.")

        # ─── TIER 3: LOCAL COGNITIVE DECISION ANALYZER (Offline Backup) ──────
        fallback_path.append("Tier 3: Local Cognitive Engine")
        t0 = time.perf_counter()
        local_res = self.local_analyzer.analyze(transcribed_text)
        latency = (time.perf_counter() - t0) * 1000.0

        cid = local_res["command_id"]
        ctext = self.store.get_by_id(cid) or local_res["command_text"]

        return CommandIdentificationResult(
            command_id=cid,
            command_text=ctext,
            intent_analysis=local_res["intent_analysis"],
            confidence=local_res["confidence"],
            provider="local_cognitive_engine",
            provider_label="LOCAL COGNITIVE ENGINE [Offline Backup]",
            model_name="Heuristic Keyword & Semantic Matcher v2.0",
            latency_ms=latency,
            raw_query=transcribed_text,
            success=True,
            fallback_path=fallback_path,
        )

    def _call_groq(self, query: str, commands_context: str) -> Optional[Dict[str, Any]]:
        """Invokes Groq API with model fallback."""
        models_to_try = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
        user_message = f"COMMANDS LIST:\n{commands_context}\n\nUSER TRANSCRIBED SPEECH:\n\"{query}\""

        for model in models_to_try:
            try:
                resp = self.groq_client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_message},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.1,
                    max_completion_tokens=400,
                )
                content = resp.choices[0].message.content.strip()
                data = self._clean_and_parse_json(content)
                if data and "command_id" in data:
                    data["model"] = model
                    return data
            except Exception as e:
                log.debug(f"Groq model {model} attempt error: {e}")
                continue

        return None

    def _call_gemini(self, query: str, commands_context: str) -> Optional[Dict[str, Any]]:
        """Invokes Google Gemini API with model fallback."""
        from google.genai import types

        models_to_try = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]
        full_prompt = f"{SYSTEM_PROMPT}\n\nCOMMANDS LIST:\n{commands_context}\n\nUSER TRANSCRIBED SPEECH:\n\"{query}\""

        for model in models_to_try:
            try:
                resp = self.gemini_client.models.generate_content(
                    model=model,
                    contents=full_prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.1,
                        max_output_tokens=400,
                    ),
                )
                content = resp.text.strip()
                data = self._clean_and_parse_json(content)
                if data and "command_id" in data:
                    data["model"] = model
                    return data
            except Exception as e:
                log.debug(f"Gemini model {model} attempt error: {e}")
                continue

        return None

    def _clean_and_parse_json(self, raw_str: str) -> Optional[Dict[str, Any]]:
        """Extracts and parses JSON safely even if wrapped in markdown code blocks."""
        try:
            return json.loads(raw_str)
        except Exception:
            pass

        # Try to find JSON within ```json ... ``` or { ... }
        match = re.search(r"\{.*\}", raw_str, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                pass

        return None

# LOCAL TESTING
if __name__ == "__main__":
    identifier = CommandIdentifier()
    test_phrase = "It is blindingly bright in this room, tone it down"
    print(f"Testing query: '{test_phrase}'")
    result = identifier.identify(test_phrase)
    print(f"Provider: {result.provider_label} ({result.model_name})")
    print(f"Matched Command [{result.command_id}]: {result.command_text}")
    print(f"Intent Analysis: {result.intent_analysis}")
    print(f"Latency: {result.latency_ms:.1f}ms | Confidence: {result.confidence:.2f}")
