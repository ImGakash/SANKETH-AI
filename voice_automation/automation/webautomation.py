"""
╔══════════════════════════════════════════════════════════════════════════════╗
║           SANKETH-AI  |  Phase 3 Stage 3: Web Automation Engine              ║
║                                                                              ║
║  Responsibilities:                                                           ║
║    - Open fixed cloud/web services (YouTube, Gmail, GitHub, etc.)            ║
║    - Open a user-specified custom website (LLM-resolved, safety-validated)   ║
║    - Perform a browser search query via Google (URL-encoded)                 ║
║                                                                              ║
║  Safety Rules:                                                               ║
║    1. Custom site URLs must pass regex/TLD validation before opening.        ║
║    2. URLs must be HTTPS and use a known TLD (no localhost, .onion, etc.).   ║
║    3. No URL is opened blindly – LLM must resolve, system must validate.     ║
║    4. If validation fails → error message, no browser launch.                ║
║                                                                              ║
║  Modules Used:                                                               ║
║    webbrowser   – Default system browser launch                              ║
║    urllib.parse – quote_plus for safe search URL encoding                    ║
║    re           – URL/domain pattern validation                              ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import re
import webbrowser
from typing import Dict, Any
from urllib.parse import quote_plus, urlparse


# ═════════════════════════════════════════════════════════════════════════════
#  STATIC WEB SERVICES CATALOG  (migrated from automation.py)
# ═════════════════════════════════════════════════════════════════════════════

WEB_SERVICES: Dict[int, Dict[str, str]] = {
    88:  {"name": "YouTube",       "url": "https://www.youtube.com"},
    89:  {"name": "Gmail",         "url": "https://mail.google.com"},
    90:  {"name": "Google Gemini", "url": "https://gemini.google.com"},
    91:  {"name": "ChatGPT",       "url": "https://chatgpt.com"},
    92:  {"name": "GitHub",        "url": "https://github.com"},
    93:  {"name": "Google Search", "url": "https://www.google.com"},
    94:  {"name": "LinkedIn",      "url": "https://www.linkedin.com"},
    98:  {"name": "Google Maps",   "url": "https://maps.google.com"},
    99:  {"name": "X (Twitter)",   "url": "https://x.com"},
    100: {"name": "Reddit",        "url": "https://www.reddit.com"},
    101: {"name": "Netflix",       "url": "https://www.netflix.com"},
    101: {"name": "Instagram",       "url": "https://www.instagram.com/"},
}


# ═════════════════════════════════════════════════════════════════════════════
#  SAFETY VALIDATION HELPERS
# ═════════════════════════════════════════════════════════════════════════════

# Allowed top-level domains (extend as needed)
_ALLOWED_TLDS = {
    "com", "org", "net", "edu", "gov", "io", "ai", "co", "dev", "app",
    "sh", "me", "info", "tech", "in", "uk", "us", "ca", "au", "de",
    "fr", "jp", "br", "eu", "tv", "fm", "gg", "cloud", "online",
}

# Blocked patterns (phishing-common strings, internal protos, etc.)
_BLOCKED_PATTERNS = re.compile(
    r"(localhost|127\.0\.0\.1|0\.0\.0\.0|\.onion|\.local|javascript:|data:|"
    r"file:|ftp:|vbscript:|about:|blob:)",
    re.IGNORECASE,
)

# Valid domain pattern: letters, digits, hyphens, dots; no leading/trailing hyphens
_DOMAIN_REGEX = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$"
)


def is_valid_url(url: str) -> bool:
    """
    Returns True only if the URL:
      - Is HTTPS
      - Has a well-formed domain matching alphanumeric + hyphens + dots
      - Ends with a known TLD from _ALLOWED_TLDS
      - Does NOT match any blocked pattern
    """
    if not url or not isinstance(url, str):
        return False

    # Must begin with https://
    if not url.lower().startswith("https://"):
        return False

    # Reject known dangerous patterns before even parsing
    if _BLOCKED_PATTERNS.search(url):
        return False

    try:
        parsed = urlparse(url)
        netloc = parsed.netloc.lower()

        # Strip port if present
        host = netloc.split(":")[0]

        # Domain pattern check
        if not _DOMAIN_REGEX.match(host):
            return False

        # TLD check
        tld = host.rsplit(".", 1)[-1]
        if tld not in _ALLOWED_TLDS:
            return False

        return True
    except Exception:
        return False


def _normalise_site_to_url(site_input: str) -> str:
    """
    Accepts a raw site name or partial URL from the LLM and normalises it to
    a full HTTPS URL.
    Examples:
        'roadmap.sh'          -> 'https://roadmap.sh'
        'www.geeksforgeeks.org' -> 'https://www.geeksforgeeks.org'
        'https://github.com'   -> 'https://github.com'
    """
    s = site_input.strip().rstrip("/")
    if not s:
        return ""
    # Already has scheme
    if s.lower().startswith("http://"):
        # Upgrade to HTTPS for safety
        s = "https://" + s[7:]
    elif not s.lower().startswith("https://"):
        s = "https://" + s
    return s


# ═════════════════════════════════════════════════════════════════════════════
#  PUBLIC API
# ═════════════════════════════════════════════════════════════════════════════

def open_web_service(command_id: int) -> Dict[str, Any]:
    """
    Opens a predefined cloud/web service from the WEB_SERVICES catalog.
    Called by automation.py dispatcher for command IDs 88–101.
    """
    site = WEB_SERVICES.get(command_id)
    if not site:
        return {
            "success": False,
            "action": f"Open Web Service (Command #{command_id})",
            "method": "webbrowser",
            "message": f"No web service mapped to command ID {command_id}.",
        }

    webbrowser.open(site["url"])
    return {
        "success": True,
        "action": f"Opened {site['name']} in Browser",
        "method": "webbrowser",
        "target": site["url"],
        "pid": None,
        "message": f"Opened {site['name']} ({site['url']}) in default browser.",
    }


def open_custom_website(llm_resolved_url: str, user_site_mention: str) -> Dict[str, Any]:
    """
    Opens a custom website that the LLM has resolved from the user's input.

    Parameters
    ----------
    llm_resolved_url   : URL string returned by the LLM (may be partial, e.g. 'roadmap.sh')
    user_site_mention  : The site name as mentioned by the user (for logging/messages)

    Returns a result dict with success/failure details.
    Safety: URL is validated before the browser is ever called.
    """
    if not llm_resolved_url or not llm_resolved_url.strip():
        return {
            "success": False,
            "action": f"Open Website: {user_site_mention}",
            "method": "webbrowser",
            "message": "Specified website not found or invalid site. The LLM returned an empty URL.",
        }

    full_url = _normalise_site_to_url(llm_resolved_url)

    if not is_valid_url(full_url):
        return {
            "success": False,
            "action": f"Open Website: {user_site_mention}",
            "method": "webbrowser",
            "message": (
                f"Specified website not found or invalid site. "
                f"'{llm_resolved_url}' did not pass safety validation "
                f"(unknown TLD, blocked pattern, or non-HTTPS)."
            ),
        }

    webbrowser.open(full_url)
    return {
        "success": True,
        "action": f"Opened Website: {user_site_mention}",
        "method": "webbrowser",
        "target": full_url,
        "pid": None,
        "message": f"Opened '{user_site_mention}' → {full_url} in default browser.",
    }


def search_web_query(query: str) -> Dict[str, Any]:
    """
    Opens the user's search query in the default browser via Google Search.
    Uses urllib.parse.quote_plus for safe URL encoding.

    Example:
        query = "learn javascript"
        → https://www.google.com/search?q=learn+javascript
    """
    if not query or not query.strip():
        return {
            "success": False,
            "action": "Web Search",
            "method": "webbrowser",
            "message": "Cannot perform search: no query text provided.",
        }

    encoded_query = quote_plus(query.strip())
    search_url = f"https://www.google.com/search?q={encoded_query}"

    webbrowser.open(search_url)
    return {
        "success": True,
        "action": f"Searched Web: \"{query.strip()}\"",
        "method": "webbrowser",
        "target": search_url,
        "pid": None,
        "message": f"Opened Google search for \"{query.strip()}\" in default browser.",
    }


# ═════════════════════════════════════════════════════════════════════════════
#  WEB INTENT DETECTOR  (used by main.py BEFORE hitting commands.txt)
# ═════════════════════════════════════════════════════════════════════════════

# Keywords that signal the user wants a web / online action.
# Also catches "open <name> site", "open sites to ...", and domain-in-text patterns.
_WEB_INTENT_KEYWORDS = re.compile(
    r"\b(online|remote|search|browse|google|look up|lookup|find online|"
    r"open sites?|open website|open the site|open the website|"
    r"go to site|go to website|visit site|visit website|"
    r"open\s+\S+\s+(?:site|website|page|url|web)|"
    r"open .{2,40}\.(?:com|org|net|io|sh|ai|dev|app|me|co|gov|edu|tv|gg|uk|us))\b",
    re.IGNORECASE,
)

# Signals the user is asking for a specific website (not a generic search)
_SPECIFIC_SITE_KEYWORDS = re.compile(
    r"\b(open|visit|go to|launch|load)\b.{1,60}"
    r"(?:site|website|page|url|link|web)?\b",
    re.IGNORECASE,
)

# Domain-like token in the user text  (e.g. "roadmap.sh", "geeksforgeeks.org")
_DOMAIN_TOKEN_REGEX = re.compile(
    r"\b([a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?)"
    r"\.(com|org|net|io|sh|ai|dev|app|me|co|gov|edu|tv|gg|uk|us|info|tech|in)\b",
    re.IGNORECASE,
)


def detect_web_intent(user_text: str) -> Dict[str, Any]:
    """
    Analyses the raw user text to decide whether this is a web / online intent
    that bypasses commands.txt entirely.

    Returns a dict:
        {
            "is_web_intent": bool,
            "intent_type":   "open_site" | "search_query" | "none",
            "domain_hint":   str | None,   # e.g. "roadmap.sh" if user typed it
            "query_hint":    str | None,   # cleaned search query
        }

    The calling code in main.py uses this to skip LLM command-ID identification
    and route directly to open_custom_website() or search_web_query().
    """
    text = user_text.strip()

    # Check if any domain token is embedded directly in the text
    domain_match = _DOMAIN_TOKEN_REGEX.search(text)
    if domain_match:
        domain_hint = domain_match.group(0)
        return {
            "is_web_intent": True,
            "intent_type": "open_site",
            "domain_hint": domain_hint,
            "query_hint": None,
        }

    # Check for general web-intent keywords
    if _WEB_INTENT_KEYWORDS.search(text):
        # Does it look like a "search" rather than "open a site"?
        # Signals: "search", "browse", "google", "look up", "find online",
        # or "open sites to ..." (plural "sites" = looking for multiple = search)
        search_signals = re.search(
            r"\b(search|google|look up|lookup|find online|browse)\b"
            r"|\bopen\s+sites\b",
            text, re.IGNORECASE
        )
        if search_signals:
            # Extract the meaningful query part after the trigger word
            query = re.sub(
                r"^.*?\b(?:search|google|look up|lookup|find online|browse|open\s+sites?(?:\s+to)?)\b\s*(for\s+)?",
                "",
                text,
                flags=re.IGNORECASE,
            ).strip().strip('"\'')
            return {
                "is_web_intent": True,
                "intent_type": "search_query",
                "domain_hint": None,
                "query_hint": query or text,
            }

        # It is an "open specific site" intent
        return {
            "is_web_intent": True,
            "intent_type": "open_site",
            "domain_hint": None,
            "query_hint": None,
        }

    return {"is_web_intent": False, "intent_type": "none", "domain_hint": None, "query_hint": None}


# ═════════════════════════════════════════════════════════════════════════════
#  LLM WEB RESOLVER  (asks the LLM to resolve site URL or clean query)
# ═════════════════════════════════════════════════════════════════════════════

_WEB_SYSTEM_PROMPT = """You are a web resolution assistant for a Windows PC automation system.
The user will describe a website they want to visit or a search they want to perform.

Your job:
1. If the user mentions a specific website → reply with ONLY its canonical HTTPS URL (e.g. https://roadmap.sh). No explanation, no markdown.
2. If the user wants a web search (not a specific site) → reply with ONLY the clean search query string (e.g. learn javascript). No explanation, no URL.
3. Reply format MUST be a JSON object: {"type": "site"|"search", "value": "<url_or_query>"}

RULES:
- Only return real, well-known, legitimate websites. NEVER make up URLs.
- If you are unsure whether a site exists or is legitimate, set type="search" and use the input as the query.
- Never return localhost, IP addresses, .onion, or non-HTTPS URLs.
- Do not include markdown backticks."""


def resolve_web_intent_via_llm(
    user_text: str,
    groq_client=None,
    gemini_client=None,
) -> Dict[str, Any]:
    """
    Sends the user's web-intent text to the LLM to resolve:
      - For "open site" intents: returns the canonical HTTPS URL.
      - For "search" intents: returns the clean query string.

    Uses Groq (primary) → Gemini (fallback).
    Returns:
        {
            "type":    "site" | "search" | "unknown",
            "value":   str,     # URL or query
            "source":  str,     # which LLM answered
        }
    """
    import json as _json
    import re as _re

    models_groq = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
    models_gemini = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]

    def _parse(raw: str):
        raw = raw.strip()
        try:
            return _json.loads(raw)
        except Exception:
            pass
        m = _re.search(r"\{.*\}", raw, _re.DOTALL)
        if m:
            try:
                return _json.loads(m.group(0))
            except Exception:
                pass
        return None

    user_msg = f"User input: \"{user_text}\""

    # ── Groq ──────────────────────────────────────────────────────────────────
    if groq_client:
        for model in models_groq:
            try:
                resp = groq_client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": _WEB_SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.0,
                    max_completion_tokens=120,
                )
                data = _parse(resp.choices[0].message.content)
                if data and data.get("type") in ("site", "search") and data.get("value"):
                    data["source"] = f"Groq/{model}"
                    return data
            except Exception:
                continue

    # ── Gemini ────────────────────────────────────────────────────────────────
    if gemini_client:
        try:
            from google.genai import types as _gtypes
            full_prompt = f"{_WEB_SYSTEM_PROMPT}\n\n{user_msg}"
            for model in models_gemini:
                try:
                    resp = gemini_client.models.generate_content(
                        model=model,
                        contents=full_prompt,
                        config=_gtypes.GenerateContentConfig(
                            response_mime_type="application/json",
                            temperature=0.0,
                            max_output_tokens=120,
                        ),
                    )
                    data = _parse(resp.text)
                    if data and data.get("type") in ("site", "search") and data.get("value"):
                        data["source"] = f"Gemini/{model}"
                        return data
                except Exception:
                    continue
        except Exception:
            pass

    # ── Fallback: treat as a search ───────────────────────────────────────────
    return {"type": "search", "value": user_text, "source": "local_fallback"}


# ═════════════════════════════════════════════════════════════════════════════
#  STANDALONE CLI  (for quick testing)
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    import sys

    print("=" * 72)
    print("  SANKETH-AI | webautomation.py — Stage 3 Web Automation Engine")
    print("=" * 72)

    tests = [
        "open geeksforgeeks site",
        "open roadmap.sh",
        "search how to learn python",
        "browse sites to learn javascript",
        "open sites to learn javascript",   # ex2 from user spec
        "open youtube in browser",          # handled by WEB_SERVICES cascade (not web intent)
        "visit github.com",
    ]

    for t in tests:
        intent = detect_web_intent(t)
        print(f"\n  Input  : \"{t}\"")
        print(f"  Intent : {intent}")

    print("\n" + "=" * 72)
    print("  Validation tests:")
    urls = [
        "https://roadmap.sh",
        "https://geeksforgeeks.org",
        "http://roadmap.sh",          # should fail (HTTP)
        "https://localhost:8080",     # should fail
        "https://evil.onion",         # should fail
        "https://github.com/user",    # should pass
        "https://unknownsite.fake",   # should fail (bad TLD)
    ]
    for u in urls:
        status = "✅ VALID" if is_valid_url(u) else "❌ BLOCKED"
        print(f"  {status}  {u}")
    print("=" * 72)
