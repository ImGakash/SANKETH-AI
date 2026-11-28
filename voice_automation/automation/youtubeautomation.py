"""
╔══════════════════════════════════════════════════════════════════════════════╗
║        SANKETH-AI  |  Phase 3 Stage 4: YouTube Automation Engine            ║
║                     (Audio & Video Content Automation)                       ║
║                                                                              ║
║  Strict Keyword Rules:                                                       ║
║    1. YouTube Query Search:                                                  ║
║       - Keywords: 'search', 'query', 'find results', 'explore', 'check'      ║
║       - System opens YouTube in browser and queries that specific topic.     ║
║       - Format: https://www.youtube.com/results?search_query={quote_plus}    ║
║                                                                              ║
║    2. Specific Video Playback:                                               ║
║       - Keywords: 'open video', 'load video', 'play video', 'show video',    ║
║                   'watch video' (and direct song/video requests)             ║
║       - System plays that specific video (if available, else displays        ║
║         'Video Not Available' message).                                      ║
║       - Uses: pytubefix (from pytubefix import YouTube) to verify & run      ║
║       - Strict URL & availability safety check before opening browser        ║
║                                                                              ║
║    3. Official Channel Navigation:                                           ║
║       - Keywords: 'open channel', 'official youtube channel', etc.           ║
║       - System opens the official channel page or verified handle directly   ║
║         instead of just the blank YouTube home page.                         ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

import re
import webbrowser
from typing import Dict, Any, Optional
from urllib.parse import quote_plus, urlparse, parse_qs


# ═════════════════════════════════════════════════════════════════════════════
#  SAFETY & URL VALIDATION HELPERS
# ═════════════════════════════════════════════════════════════════════════════

_ALLOWED_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtu.be",
    "music.youtube.com",
}

_BLOCKED_PATTERNS = re.compile(
    r"(localhost|127\.0\.0\.1|0\.0\.0\.0|\.onion|\.local|javascript:|data:|"
    r"file:|ftp:|vbscript:|about:|blob:)",
    re.IGNORECASE,
)

_YOUTUBE_VIDEO_ID_REGEX = re.compile(r"^[A-Za-z0-9_-]{11}$")


def is_valid_youtube_url(url: str) -> bool:
    """
    Validates that a URL is a legitimate, safe HTTPS YouTube URL.
    Supports watch URLs, search URLs, short URLs, and channel handles (@name).
    Blocks any non-HTTPS schemes, unknown domains, localhost, or injection payloads.
    """
    if not url or not isinstance(url, str):
        return False

    url_clean = url.strip()
    if not url_clean.lower().startswith("https://"):
        return False

    if _BLOCKED_PATTERNS.search(url_clean):
        return False

    try:
        parsed = urlparse(url_clean)
        host = parsed.netloc.lower().split(":")[0]

        if host not in _ALLOWED_YOUTUBE_HOSTS:
            return False

        # If it's a youtu.be short URL, path should contain the 11-char video ID
        if host == "youtu.be":
            video_id = parsed.path.lstrip("/").split("/")[0]
            if not _YOUTUBE_VIDEO_ID_REGEX.match(video_id):
                return False
            return True

        path = parsed.path.lower()

        # Search query URL
        if path.startswith("/results"):
            qs = parse_qs(parsed.query)
            return "search_query" in qs

        # Video watch / embed URL
        elif path.startswith(("/watch", "/embed", "/v")):
            qs = parse_qs(parsed.query)
            vid = qs.get("v", [None])[0]
            if vid and _YOUTUBE_VIDEO_ID_REGEX.match(vid):
                return True
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and _YOUTUBE_VIDEO_ID_REGEX.match(parts[1]):
                return True
            return False

        # Official channel URLs: /@handle, /channel/..., /c/..., /user/...
        elif path.startswith(("/@", "/channel/", "/c/", "/user/")):
            return len(parsed.path.strip("/")) > 1

        # Root YouTube domain
        elif path == "" or path == "/":
            return True

        return False
    except Exception:
        return False


def extract_youtube_video_id(url: str) -> Optional[str]:
    """
    Extracts the 11-character YouTube video ID from a watch URL or short URL.
    """
    if not url or not isinstance(url, str):
        return None
    try:
        parsed = urlparse(url.strip())
        host = parsed.netloc.lower().split(":")[0]
        if host == "youtu.be":
            vid = parsed.path.lstrip("/").split("/")[0]
            if _YOUTUBE_VIDEO_ID_REGEX.match(vid):
                return vid
        elif host in _ALLOWED_YOUTUBE_HOSTS:
            qs = parse_qs(parsed.query)
            vid = qs.get("v", [None])[0]
            if vid and _YOUTUBE_VIDEO_ID_REGEX.match(vid):
                return vid
            parts = [p for p in parsed.path.split("/") if p]
            if len(parts) >= 2 and _YOUTUBE_VIDEO_ID_REGEX.match(parts[1]):
                return parts[1]
    except Exception:
        pass
    return None


def format_duration(seconds: Optional[int]) -> str:
    """Formats length in seconds into a friendly mm:ss or hh:mm:ss string."""
    if seconds is None or seconds <= 0:
        return "Unknown"
    m, s = divmod(seconds, 60)
    h, m = divmod(m, 60)
    if h > 0:
        return f"{h}h {m}m {s}s"
    return f"{m}m {s:02d}s"


# ═════════════════════════════════════════════════════════════════════════════
#  PYTUBEFIX VIDEO VERIFICATION
# ═════════════════════════════════════════════════════════════════════════════

def verify_youtube_video(video_url: str) -> Dict[str, Any]:
    """
    Uses pytubefix (from pytubefix import YouTube) to strictly check and verify
    that a YouTube video exists, is accessible, and extracts its genuine metadata.
    """
    if not is_valid_youtube_url(video_url):
        return {
            "valid": False,
            "title": None,
            "author": None,
            "length": None,
            "length_str": "N/A",
            "views": None,
            "watch_url": video_url,
            "error": "URL failed safety and domain validation (not a valid HTTPS YouTube URL).",
        }

    try:
        from pytubefix import YouTube
        yt = YouTube(video_url)
        # Check video availability: raises VideoUnavailable if deleted/private/non-existent
        yt.check_availability()

        title = yt.title
        author = yt.author
        length = getattr(yt, "length", 0)
        views = getattr(yt, "views", 0)
        watch_url = getattr(yt, "watch_url", video_url)

        return {
            "valid": True,
            "title": title,
            "author": author,
            "length": length,
            "length_str": format_duration(length),
            "views": views,
            "watch_url": watch_url,
            "error": None,
        }
    except Exception as e:
        return {
            "valid": False,
            "title": None,
            "author": None,
            "length": None,
            "length_str": "N/A",
            "views": None,
            "watch_url": video_url,
            "error": f"Pytubefix verification failed: {e}",
        }


# ═════════════════════════════════════════════════════════════════════════════
#  WORKFLOW 1: YOUTUBE QUERY SEARCH (KEYWORDS: search, query, find results, explore, check)
# ═════════════════════════════════════════════════════════════════════════════

def search_youtube_query(query: str) -> Dict[str, Any]:
    """
    Workflow 1:
      Activated when user uses keywords: 'search', 'query', 'find results', 'explore', 'check'.
      Opens YouTube in browser and queries that specific topic inputted by user.

      Format:
        from urllib.parse import quote_plus
        webbrowser.open(f"https://www.youtube.com/results?search_query={quote_plus('query')}")
    """
    clean_query = query.strip() if query else ""
    if not clean_query:
        return {
            "success": False,
            "workflow": "query_search",
            "action": "YouTube Search",
            "method": "webbrowser",
            "target": None,
            "query": "",
            "message": "Cannot search YouTube: no query text provided.",
        }

    encoded_query = quote_plus(clean_query)
    search_url = f"https://www.youtube.com/results?search_query={encoded_query}"

    # Strict safety check
    if not is_valid_youtube_url(search_url):
        return {
            "success": False,
            "workflow": "query_search",
            "action": f"Search YouTube: \"{clean_query}\"",
            "method": "webbrowser",
            "target": search_url,
            "query": clean_query,
            "message": "Generated YouTube search URL failed safety validation.",
        }

    webbrowser.open(search_url)
    return {
        "success": True,
        "workflow": "query_search",
        "action": f"Searched YouTube: \"{clean_query}\"",
        "method": "webbrowser",
        "target": search_url,
        "query": clean_query,
        "message": f"Opened YouTube search for \"{clean_query}\" in default browser.",
    }


# ═════════════════════════════════════════════════════════════════════════════
#  WORKFLOW 2: SPECIFIC VIDEO PLAYBACK (KEYWORDS: open video, load video, play video, show video, watch video)
# ═════════════════════════════════════════════════════════════════════════════

def play_specific_youtube_video(
    video_url: Optional[str] = None,
    user_query: str = "",
    title_hint: str = "",
    channel_hint: str = "",
) -> Dict[str, Any]:
    """
    Workflow 2:
      Activated when user uses keywords: 'open video', 'load video', 'play video',
      'show video', 'watch video' (or direct song/video requests).

      System plays that specific video (if available, else displays 'Video Not Available').
      Strictly checks the outputted link/URL before opening or running it.
    """
    query_target = title_hint or user_query or "Requested Video"
    verified_info = None

    # Step 1: If a direct URL was provided by LLM, strictly verify it with pytubefix
    if video_url and is_valid_youtube_url(video_url):
        check = verify_youtube_video(video_url)
        if check["valid"]:
            verified_info = check
        else:
            print(f"⚠️  [Safety Alert] Provided link was unverified by pytubefix: {check['error']}")
            print("🔄 Attempting verified resolution via pytubefix Search...")

    # Step 2: If no verified URL yet, resolve via pytubefix.Search using specific title & channel
    if not verified_info and (user_query or title_hint):
        search_term = f"{title_hint} {channel_hint}".strip() or user_query
        try:
            from pytubefix import Search
            s = Search(search_term)
            if s.results:
                candidate = s.results[0]
                check = verify_youtube_video(candidate.watch_url)
                if check["valid"]:
                    verified_info = check
                    print(f"✅ Verified official video found via pytubefix: \"{check['title']}\"")
        except Exception as search_err:
            print(f"⚠️  pytubefix search error: {search_err}")

    # Step 3: Check if video was successfully verified and available
    if verified_info and verified_info["valid"]:
        target_url = verified_info["watch_url"]
        webbrowser.open(target_url)

        return {
            "success": True,
            "workflow": "specific_video",
            "action": f"Playing Video: {verified_info['title']}",
            "method": "pytubefix + webbrowser",
            "target": target_url,
            "title": verified_info["title"],
            "author": verified_info["author"],
            "length": verified_info["length"],
            "length_str": verified_info["length_str"],
            "views": verified_info["views"],
            "message": (
                f"Verified with pytubefix: \"{verified_info['title']}\" "
                f"by {verified_info['author']} ({verified_info['length_str']}). "
                f"Launched in default browser."
            ),
        }

    # Step 4: Video NOT available — display explicit not available message (no blind browser opening)
    failed_target = video_url or query_target
    return {
        "success": False,
        "workflow": "specific_video",
        "action": f"Load Video: {query_target}",
        "method": "pytubefix",
        "target": failed_target,
        "title": None,
        "author": None,
        "length": None,
        "length_str": "N/A",
        "views": None,
        "message": (
            f"Video Not Available. The specified YouTube video '{query_target}' "
            f"could not be found or verified on YouTube. Action halted for safety."
        ),
    }


# ═════════════════════════════════════════════════════════════════════════════
#  WORKFLOW 3: OFFICIAL CHANNEL NAVIGATION
# ═════════════════════════════════════════════════════════════════════════════

def open_youtube_channel(
    channel_name: str,
    channel_url: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Workflow 3:
      Opens an official YouTube channel directly in browser instead of blank YouTube homepage.
      If channel_url is provided and valid, launches it; otherwise searches directly for the channel.
    """
    clean_name = channel_name.strip() if channel_name else "YouTube Channel"

    target_url = None
    if channel_url and is_valid_youtube_url(channel_url):
        target_url = channel_url
    else:
        # Check if handle format: @Name
        if clean_name.startswith("@"):
            target_url = f"https://www.youtube.com/{clean_name}"
        else:
            # Query the official channel directly
            target_url = f"https://www.youtube.com/results?search_query={quote_plus(clean_name + ' official channel')}"

    webbrowser.open(target_url)
    return {
        "success": True,
        "workflow": "open_channel",
        "action": f"Open Official Channel: {clean_name}",
        "method": "webbrowser",
        "target": target_url,
        "channel": clean_name,
        "message": f"Opened official YouTube channel for '{clean_name}' ({target_url}) in default browser.",
    }


# ═════════════════════════════════════════════════════════════════════════════
#  YOUTUBE INTENT DETECTOR (KEYWORD RULES)
# ═════════════════════════════════════════════════════════════════════════════

# Keyword Category 2: Specific Video Playback
# "open video", "load video", "play video", "show video", "watch video"
_SPECIFIC_VIDEO_KEYWORD_REGEX = re.compile(
    r"\b(?:open\s+video|load\s+video|play\s+video|show\s+video|watch\s+video|stream\s+video|run\s+video)\b|"
    r"\b(?:play|load|stream|watch|listen\s+to)\s+(?:the\s+)?(?:song|track|music\s+video|official\s+video|official\s+song)\b|"
    r"\b(?:load|play|watch)\s+['\"].+?['\"]|"
    r"https?://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)[A-Za-z0-9_-]{11}",
    re.IGNORECASE,
)

# Keyword Category 1: Query Search
# "search", "query", "find results", "explore", "check"
_QUERY_SEARCH_KEYWORD_REGEX = re.compile(
    r"\b(?:search|query|find\s+results?|explore|check|look\s+up|lookup|browse)\b",
    re.IGNORECASE,
)

# Channel Navigation Keywords
_CHANNEL_KEYWORD_REGEX = re.compile(
    r"\b(?:open|load|visit|show|go\s+to)\s+(?:the\s+)?(?:official\s+)?(?:youtube\s+)?channel\b|"
    r"\b(?:official\s+)?youtube\s+channel\b|"
    r"\bchannel\s+of\b",
    re.IGNORECASE,
)


def detect_youtube_intent(user_text: str) -> Dict[str, Any]:
    """
    Analyzes user text to check if it represents a Stage 4 YouTube intent
    governed strictly by keyword rules:

      1. SPECIFIC VIDEO ('open video', 'load video', 'play video', 'show video', 'watch video'):
         -> intent_type: "specific_video"

      2. CHANNEL NAVIGATION ('open channel', 'official youtube channel'):
         -> intent_type: "open_channel"

      3. QUERY SEARCH ('search', 'query', 'find results', 'explore', 'check'):
         -> intent_type: "query_search"

      4. Bare 'open youtube' (without query/video/channel):
         -> intent_type: "none" (falls through to Command #88 in commands.txt)
    """
    text = user_text.strip()
    if not text:
        return {"is_youtube_intent": False, "intent_type": "none", "query_hint": "", "url_hint": None}

    # Direct YouTube URL pasted or spoken
    url_match = re.search(r"https?://(?:www\.)?(?:youtube\.com/watch\?v=[A-Za-z0-9_-]{11}|youtu\.be/[A-Za-z0-9_-]{11})", text)
    if url_match:
        return {
            "is_youtube_intent": True,
            "intent_type": "specific_video",
            "query_hint": text,
            "url_hint": url_match.group(0),
        }

    # Direct channel URL pasted
    channel_url_match = re.search(r"https?://(?:www\.)?youtube\.com/(?:@[A-Za-z0-9_.-]+|channel/[A-Za-z0-9_-]+|c/[A-Za-z0-9_-]+)", text)
    if channel_url_match:
        return {
            "is_youtube_intent": True,
            "intent_type": "open_channel",
            "query_hint": text,
            "url_hint": channel_url_match.group(0),
        }

    # Exclude BARE "open youtube [in browser]" (must have NO query, NO video name, NO channel)
    if re.fullmatch(r"(?:open|launch|start|show|go\s+to)\s+(?:the\s+)?youtube(?:\s+(?:in|on)\s+(?:the\s+)?browser)?\.?", text, re.IGNORECASE):
        return {"is_youtube_intent": False, "intent_type": "none", "query_hint": "", "url_hint": None}

    has_youtube_keyword = "youtube" in text.lower() or "yt" in text.lower()

    # ── KEYWORD RULE 2: Specific Video Keywords ───────────────────────────────
    # 'open video', 'load video', 'play video', 'show video', 'watch video'
    if _SPECIFIC_VIDEO_KEYWORD_REGEX.search(text):
        quoted = re.search(r"['\"]([^'\"]+)['\"]", text)
        title_hint = quoted.group(1) if quoted else text
        # Clean trigger phrases for cleaner title extraction
        title_clean = re.sub(
            r"^(?:open|load|play|show|watch|stream)\s+video\s*(?:of|for|called|named)?\s*",
            "",
            title_hint,
            flags=re.IGNORECASE,
        ).strip()
        return {
            "is_youtube_intent": True,
            "intent_type": "specific_video",
            "query_hint": title_clean or text,
            "url_hint": None,
        }

    # ── KEYWORD RULE 3: Official Channel Keywords ─────────────────────────────
    # 'open channel', 'official youtube channel', etc.
    if _CHANNEL_KEYWORD_REGEX.search(text):
        cleaned_channel = re.sub(
            r"^.*?\b(?:open|load|visit|show|go\s+to)?\s*(?:the\s+)?(?:official\s+)?(?:youtube\s+)?channel\s*(?:of|for|named|called)?\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        cleaned_channel = re.sub(r"\b(on youtube|in youtube|from youtube)\b", "", cleaned_channel, flags=re.IGNORECASE).strip()
        return {
            "is_youtube_intent": True,
            "intent_type": "open_channel",
            "query_hint": cleaned_channel or text,
            "url_hint": None,
        }

    # ── KEYWORD RULE 1: Query Search Keywords ─────────────────────────────────
    # 'search', 'query', 'find results', 'explore', 'check'
    if _QUERY_SEARCH_KEYWORD_REGEX.search(text):
        cleaned_query = re.sub(
            r"^.*?\b(?:search\s+for|search|query|find\s+results?\s+for|find\s+results?|explore|check|look\s+up|lookup|browse)\b\s*",
            "",
            text,
            flags=re.IGNORECASE,
        )
        cleaned_query = re.sub(r"\b(on youtube|in youtube|from youtube)\b", "", cleaned_query, flags=re.IGNORECASE).strip()
        return {
            "is_youtube_intent": True,
            "intent_type": "query_search",
            "query_hint": cleaned_query or text,
            "url_hint": None,
        }

    # Fallback: user said "play <title>" or "watch <title>"
    play_match = re.match(r"^(?:play|watch|listen\s+to)\s+(.+)$", text, re.IGNORECASE)
    if play_match:
        target = play_match.group(1).strip()
        target_clean = re.sub(r"\s+on\s+youtube$", "", target, flags=re.IGNORECASE)
        return {
            "is_youtube_intent": True,
            "intent_type": "specific_video",
            "query_hint": target_clean,
            "url_hint": None,
        }

    # If explicitly mentions YouTube with additional words, treat as query search
    if has_youtube_keyword:
        query_words = re.sub(r"\b(?:on\s+)?youtube\b", "", text, flags=re.IGNORECASE).strip()
        if query_words:
            return {
                "is_youtube_intent": True,
                "intent_type": "query_search",
                "query_hint": query_words,
                "url_hint": None,
            }

    return {"is_youtube_intent": False, "intent_type": "none", "query_hint": "", "url_hint": None}


# ═════════════════════════════════════════════════════════════════════════════
#  LLM YOUTUBE RESOLVER (STRICT KEYWORD INSTRUCTIONS)
# ═════════════════════════════════════════════════════════════════════════════

_YOUTUBE_SYSTEM_PROMPT = """You are the SANKETH-AI YouTube Automation Agent for a Windows PC.
Your job is to analyze user requests for YouTube video, audio, or channel content.

You MUST classify the user request according to these STRICT KEYWORD RULES:

1. KEYWORDS: 'search', 'query', 'find results', 'explore', 'check'
   → WORKFLOW: "query_search"
   → Output format:
     {
       "workflow": "query_search",
       "query": "<clean search terms, e.g. Kannada Hindi Songs>",
       "url": "https://www.youtube.com/results?search_query=<url_encoded_terms>"
     }

2. KEYWORDS: 'open video', 'load video', 'play video', 'show video', 'watch video' (or specific video/song playback)
   → WORKFLOW: "specific_video"
   → Output format:
     {
       "workflow": "specific_video",
       "title": "<exact title or query to identify video>",
       "channel": "<artist or channel name if specified>",
       "query": "<clean search query to locate this exact video on youtube>",
       "url": "<canonical https://www.youtube.com/watch?v=... URL if known, or empty string if uncertain>"
     }

3. KEYWORDS: 'open channel', 'official channel', 'youtube channel', 'channel of'
   → WORKFLOW: "open_channel"
   → Output format:
     {
       "workflow": "open_channel",
       "channel": "<official channel name, e.g. T-Series>",
       "url": "https://www.youtube.com/@<ChannelHandleOrName>"
     }

RULES:
- Always respond with ONLY a strictly valid JSON object matching the schemas above.
- No markdown formatting, no backticks, no conversational text.
- For specific videos, if you are not 100% sure of the exact 11-character video ID, leave "url" empty ("") and provide precise "title", "channel", and "query" so our verified search engine can safely resolve it without hallucination.
- Never output localhost, IP addresses, or non-HTTPS links."""


def resolve_youtube_intent_via_llm(
    user_text: str,
    groq_client=None,
    gemini_client=None,
) -> Dict[str, Any]:
    """
    Sends the user's YouTube intent to Groq (primary) or Gemini (fallback)
    to resolve query_search, specific_video, or open_channel.
    """
    import json as _json

    models_groq = ["openai/gpt-oss-120b", "qwen/qwen3.8-27b", "openai/gpt-oss-20b"]
    models_gemini = ["gemini-3.5-flash-lite", "gemini-3.8-flash"]

    def _parse(raw: str):
        raw = raw.strip()
        try:
            return _json.loads(raw)
        except Exception:
            pass
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:
                return _json.loads(m.group(0))
            except Exception:
                pass
        return None

    user_msg = f"User request: \"{user_text}\""

    # ── Tier 1: Groq API (Primary) ────────────────────────────────────────────
    if groq_client:
        for model in models_groq:
            try:
                resp = groq_client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": _YOUTUBE_SYSTEM_PROMPT},
                        {"role": "user", "content": user_msg},
                    ],
                    response_format={"type": "json_object"},
                    temperature=0.0,
                    max_completion_tokens=150,
                )
                data = _parse(resp.choices[0].message.content)
                if data and data.get("workflow") in ("query_search", "specific_video", "open_channel"):
                    data["source"] = f"Groq/{model}"
                    return data
            except Exception:
                continue

    # ── Tier 2: Gemini API (Fallback) ─────────────────────────────────────────
    if gemini_client:
        try:
            from google.genai import types as _gtypes
            full_prompt = f"{_YOUTUBE_SYSTEM_PROMPT}\n\n{user_msg}"
            for model in models_gemini:
                try:
                    resp = gemini_client.models.generate_content(
                        model=model,
                        contents=full_prompt,
                        config=_gtypes.GenerateContentConfig(
                            response_mime_type="application/json",
                            temperature=0.0,
                            max_output_tokens=150,
                        ),
                    )
                    data = _parse(resp.text)
                    if data and data.get("workflow") in ("query_search", "specific_video", "open_channel"):
                        data["source"] = f"Gemini/{model}"
                        return data
                except Exception:
                    continue
        except Exception:
            pass

    # ── Tier 3: Local cognitive heuristic fallback ────────────────────────────
    detected = detect_youtube_intent(user_text)
    if detected["intent_type"] == "specific_video":
        return {
            "workflow": "specific_video",
            "title": detected.get("query_hint") or user_text,
            "channel": "",
            "query": detected.get("query_hint") or user_text,
            "url": detected.get("url_hint") or "",
            "source": "local_fallback",
        }
    elif detected["intent_type"] == "open_channel":
        ch = detected.get("query_hint") or "Official Channel"
        return {
            "workflow": "open_channel",
            "channel": ch,
            "url": detected.get("url_hint") or f"https://www.youtube.com/results?search_query={quote_plus(ch + ' official channel')}",
            "source": "local_fallback",
        }
    else:
        q = detected.get("query_hint") or user_text
        return {
            "workflow": "query_search",
            "query": q,
            "url": f"https://www.youtube.com/results?search_query={quote_plus(q)}",
            "source": "local_fallback",
        }


# ═════════════════════════════════════════════════════════════════════════════
#  RESULT RENDERER
# ═════════════════════════════════════════════════════════════════════════════

def render_youtube_result(exec_res: Dict[str, Any]):
    """
    Renders Stage 4 YouTube automation execution clearly in the terminal.
    """
    box_width = 78
    print("═" * box_width)
    print(f"  ▶️  STAGE 4: YOUTUBE AUTOMATION EXECUTION")
    print("═" * box_width)

    success = exec_res.get("success", False)
    status_icon = "🟢" if success else "🔴"
    status_text = "ACTION COMPLETED SUCCESSFULLY" if success else "ACTION FAILED / VIDEO UNAVAILABLE"
    workflow = exec_res.get("workflow", "N/A").upper().replace("_", " ")

    print(f"  🎬  Workflow Mode     : {workflow}")
    print(f"  🚀  Action Performed  : {exec_res.get('action', 'N/A')}")
    print(f"  🛠️   Execution Method  : {exec_res.get('method', 'N/A').upper()}")

    if exec_res.get("title"):
        print(f"  🎵  Video Title       : {exec_res.get('title')}")
    if exec_res.get("author") or exec_res.get("channel"):
        print(f"  👤  Channel / Artist  : {exec_res.get('author') or exec_res.get('channel')}")
    if exec_res.get("length_str") and exec_res.get("length_str") != "N/A":
        print(f"  ⏱️  Duration / Length : {exec_res.get('length_str')}")
    if exec_res.get("views"):
        print(f"  👁️  Total Views       : {exec_res.get('views'):,}")
    if exec_res.get("target"):
        print(f"  🔗  Target Link       : {exec_res.get('target')}")

    print(f"  📢  Status Message    : {exec_res.get('message', 'Complete')}")
    print(f"  {status_icon}  Result State      : {status_text}")
    print("═" * box_width + "\n")


# ═════════════════════════════════════════════════════════════════════════════
#  STANDALONE SELF-TEST
# ═════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    print("=" * 72)
    print("  SANKETH-AI | youtubeautomation.py — Stage 4 Self-Test (Keyword Rules)")
    print("=" * 72)

    test_queries = [
        # Keyword 1: Query Search (search, query, find results, explore, check)
        ("Search for Kannada/Hindi Songs", "query_search"),
        ("query python tutorials on youtube", "query_search"),
        ("find results for lo-fi beats", "query_search"),
        ("explore space documentaries on youtube", "query_search"),
        ("check latest trailers on youtube", "query_search"),

        # Keyword 2: Specific Video (open video, load video, play video, show video, watch video)
        ("open video 'Saheba' official song from T-series channel", "specific_video"),
        ("load video Kesariya", "specific_video"),
        ("play video Bohemian Rhapsody", "specific_video"),
        ("show video Believer by Imagine Dragons", "specific_video"),
        ("watch video Inception trailer", "specific_video"),

        # Keyword 3: Official Channel Navigation
        ("open official youtube channel of T-series", "open_channel"),
        ("open T-series youtube channel", "open_channel"),
        ("open channel MrBeast on youtube", "open_channel"),

        # Excluded Bare Command (Command #88 in commands.txt)
        ("open youtube in browser", "none"),
        ("open youtube", "none"),
    ]

    all_passed = True
    for q, expected in test_queries:
        intent = detect_youtube_intent(q)
        actual = intent["intent_type"]
        is_ok = (actual == expected)
        mark = "✅" if is_ok else "❌ FAIL"
        if not is_ok:
            all_passed = False
        print(f"  {mark} {q:55s} -> {actual} (expected: {expected})")

    print("\n" + "=" * 72)
    print("  URL Validation tests:")
    test_urls = [
        ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", True),
        ("https://youtu.be/dQw4w9WgXcQ", True),
        ("https://www.youtube.com/results?search_query=python", True),
        ("https://www.youtube.com/@TSeries", True),
        ("https://www.youtube.com/channel/UCq-Fj5jknLsUf-MWSy4_brA", True),
        ("http://www.youtube.com/watch?v=dQw4w9WgXcQ", False),  # HTTP blocked
        ("https://localhost:8080/watch?v=dQw4w9WgXcQ", False),  # Localhost blocked
        ("https://fakeyoutube.com/watch?v=dQw4w9WgXcQ", False), # Fake domain blocked
    ]
    for u, expected in test_urls:
        valid = is_valid_youtube_url(u)
        mark = "✅" if valid == expected else "❌ MISMATCH"
        if valid != expected:
            all_passed = False
        print(f"  {mark} URL: {u:55s} -> Valid: {valid}")
    print("=" * 72)
    print(f"  OVERALL RESULT: {'✅ ALL TESTS PASSED' if all_passed else '❌ SOME TESTS FAILED'}")
    print("=" * 72)
