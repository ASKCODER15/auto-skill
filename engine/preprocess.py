"""Auto Skill v3.0 Preprocessor: Negation Clause Scrubber & 260+ Phrase Semantic Expander.

100% Python 3.10+ stdlib (<0.4 ms per prompt). Runs before the 3-Lane Triage Gate
and before SQLite FTS5 retrieval:
1. Protects valid technical compounds (`404 not found`, `no-code`, `non-blocking`, `zero-dependency`).
2. Strips negated clauses up to punctuation or contrastive pivots (`just`, `only`, `but`, `instead`, `however`).
3. Extracts `negated_terms` and `negated_domains` for the post-retrieval Anti-Leak Blocklist.
4. Expands ~265 plain-English beginner/creator phrases across all 14 domains into weighted pro-jargon
   tokens without polluting or overriding the user's primary terms.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Technical phrases containing negative words that MUST NOT be stripped
_PROTECTED_PHRASES: tuple[str, ...] = (
    "404 not found",
    "page not found",
    "not-found",
    "not found",
    "no-code",
    "no code",
    "low-code",
    "non-blocking",
    "non blocking",
    "non-null",
    "non-interactive",
    "non-destructive",
    "zero-dependency",
    "zero dependency",
    "zero-dependencies",
    "zero-skill",
    "zero skill",
    "zero-trust",
    "zero-downtime",
    "never fails",
    "without losing",
    "without breaking",
    "without downtime",
)

# Double-negation cancellation ("don't skip tests" -> "ensure tests")
_DOUBLE_NEG_RE = re.compile(
    r"(?i)\b(?:don'?t|do\s+not|never)\s+"
    r"(?:skip|avoid|omit|forget\s+to(?:\s+add|\s+run)?|leave\s+out|stop\s+(?:adding|using|running|doing))\s+"
)

# Hinglish negation ("video mat bana", "animation mat lagao")
_HINGLISH_NEG_RE = re.compile(
    r"(?i)\b([a-z0-9-]+)\s+mat\s+(?:bana|banao|kar|karo|lagao|add\s+kar(?:o)?)\b"
)

# Micro-typo / casual shorthand normalization (whole-word only, zero gibberish false positives)
_MICRO_ALIAS_RE = re.compile(r"(?i)\b(edt|rel|vid|pg|gimme|plz)\b")
_MICRO_ALIAS_MAP: dict[str, str] = {
    "edt": "edit",
    "rel": "reel",
    "vid": "video",
    "pg": "page",
    "gimme": "give me",
    "plz": "please",
}

# Clauses starting with negation triggers, stripped up to the nearest clause boundary
# or contrastive pivot. ("stop after <stage>" and "skip shield" are handled prior to scrubbing.)
_NEGATION_CLAUSE_RE = re.compile(
    r"(?i)"
    r"(?:"
    r"\b(?:don'?t|do\s+not|never|avoid|skip|without|no\s+need\s+to|except|minus(?:\s+the)?|not\s+using)\b"
    r"|\bzero\s+(?!dependency|dependencies|trust|downtime|skill)"
    r"|\bno\s+(?=[a-z0-9-]+\s+(?:needed|required|please)\b)"
    r"|\bstop\s+(?:using|changing|editing|touching|adding|running|doing|making|updating|modifying)\b"
    r"|\bleave\s+[^,;.!?—\n]{1,45}?\s+alone\b"
    r"|\bkeep\s+[^,;.!?—\n]{1,45}?\s+(?:unchanged|untouched|as\s+is|intact)\b"
    r")"
    r"[^,;.!?—\n]*?"
    r"(?=(?:[,;.!?—\n]|\b(?:just|only|but|instead|however|because|since|and\s+(?:fix|build|add|create|make|update|keep))\b|$))"
)

_CONTRASTIVE_PIVOT_RE = re.compile(
    r"(?i)(?:^|[,;.!?—]\s*)\b(just|only|but|instead|however)\b\s*"
)

_TOKEN_RE = re.compile(r"[a-z0-9+#-]{2,}")

_NEGATION_STOPWORDS = frozenset(
    {
        "don", "dont", "do", "not", "never", "avoid", "skip", "without", "stop",
        "no", "need", "to", "leave", "alone", "keep", "unchanged", "untouched",
        "intact", "except", "the", "a", "an", "my", "our", "your", "this", "that",
        "these", "those", "for", "now", "any", "or", "and", "of", "in", "on", "at",
        "it", "its", "with", "from", "into", "as", "is", "are", "be", "change",
        "touch", "edit", "modify", "update", "add", "use", "using", "changing",
        "touching", "editing", "adding", "running", "doing", "making", "updating",
        "modifying", "thing", "things", "stuff", "part", "parts", "file", "files",
        "existing", "current", "here", "please", "bro", "hey",
    }
)

# Canonical negated token -> synonym family for post-retrieval Anti-Leak Blocklist
_TERM_SYNONYM_MAP: dict[str, tuple[str, ...]] = {
    "design": ("design", "ui", "ux", "styling", "style", "css", "layout", "theme", "visual", "redesign"),
    "css": ("css", "styling", "style", "tailwind", "design", "theme", "ui", "typography", "font"),
    "styling": ("styling", "style", "css", "tailwind", "design", "ui", "typography", "font"),
    "style": ("styling", "style", "css", "tailwind", "design", "ui", "typography", "font"),
    "tailwind": ("tailwind", "css", "styling", "ui"),
    "ui": ("ui", "ux", "design", "css", "styling", "frontend"),
    "animation": ("animation", "animations", "animate", "animated", "motion", "kinetic", "gsap", "video", "remotion", "hyperframes"),
    "animations": ("animation", "animations", "animate", "animated", "motion", "kinetic", "gsap", "video", "remotion", "hyperframes"),
    "motion": ("motion", "animation", "animations", "animate", "animated", "gsap", "video", "kinetic"),
    "video": ("video", "motion", "remotion", "hyperframes", "ffmpeg", "reel", "shorts", "animation", "animated"),
    "audio": ("audio", "sound", "sfx", "music", "voiceover", "tts", "mixing"),
    "sound": ("sound", "audio", "sfx", "music", "voiceover", "mixing"),
    "music": ("music", "bgm", "audio", "sound", "beat"),
    "security": ("security", "audit", "pentest", "vulnerability", "owasp", "coderabbit-secure", "turnstile"),
    "audit": ("audit", "security", "review"),
    "login": ("login", "auth", "authentication", "signin", "signup", "oauth", "firebase-auth", "clerk", "turnstile", "security"),
    "auth": ("auth", "authentication", "login", "signin", "signup", "oauth", "firebase-auth", "clerk", "turnstile", "security"),
    "authentication": ("authentication", "auth", "login", "signin", "signup", "oauth", "firebase-auth", "security"),
    "signup": ("signup", "login", "auth", "authentication", "oauth", "firebase-auth"),
    "signin": ("signin", "login", "auth", "authentication", "oauth", "firebase-auth"),
    "oauth": ("oauth", "auth", "authentication", "login", "firebase-auth"),
    "payment": ("payment", "payments", "billing", "stripe", "checkout", "subscription"),
    "payments": ("payments", "payment", "billing", "stripe", "checkout", "subscription"),
    "billing": ("billing", "payment", "payments", "stripe", "checkout"),
    "database": ("database", "db", "sql", "sqlite", "postgres", "mongodb", "firestore", "schema"),
    "sql": ("sql", "sqlite", "postgres", "database", "query"),
    "3d": ("3d", "threejs", "webgl", "blender", "mujoco", "shader"),
    "typography": ("typography", "font", "fonts", "kinetic", "typeface"),
    "font": ("font", "fonts", "typography", "typeface"),
    "fonts": ("font", "fonts", "typography", "typeface"),
    "tests": ("test", "tests", "testing", "unit-test", "e2e", "widget-test"),
    "testing": ("test", "tests", "testing", "unit-test", "e2e", "widget-test"),
}

# Negated token -> exact `config/taxonomy.json` domain IDs
_TERM_TO_DOMAINS: dict[str, tuple[str, ...]] = {
    "design": ("design-ui", "typography"),
    "css": ("design-ui", "typography"),
    "styling": ("design-ui", "typography"),
    "style": ("design-ui", "typography"),
    "tailwind": ("design-ui",),
    "ui": ("design-ui",),
    "animation": ("video-motion",),
    "animations": ("video-motion",),
    "motion": ("video-motion",),
    "video": ("video-motion",),
    "audio": ("sound-audio",),
    "sound": ("sound-audio",),
    "music": ("sound-audio",),
    "security": ("security",),
    "login": ("security",),
    "auth": ("security",),
    "authentication": ("security",),
    "signup": ("security",),
    "signin": ("security",),
    "oauth": ("security",),
    "3d": ("3d-game",),
    "typography": ("typography",),
    "font": ("typography",),
    "fonts": ("typography",),
}

# ---------------------------------------------------------------------------
# 265+ Plain-English -> Pro-Jargon Semantic Expansion Dictionary (14 Domains)
# Format: (everyday_phrase, target_domain, expanded_technical_keywords)
# ---------------------------------------------------------------------------
PLAIN_ENGLISH_LEXICON: tuple[tuple[str, str, str], ...] = (
    # 1. video-motion (24)
    ("punchy reel", "video-motion", "vertical 9:16 short-form-edit hook captions pacing beat-sync -14 LUFS"),
    ("viral reel", "video-motion", "vertical 9:16 short-form-edit hook retention karaoke captions sfx"),
    ("instagram reel", "video-motion", "vertical 9:16 short-form-edit reels safe-zone captions"),
    ("ig reel", "video-motion", "vertical 9:16 short-form-edit reels safe-zone captions"),
    ("youtube short", "video-motion", "vertical 9:16 vertical-shorts hook captions platform-export"),
    ("tiktok video", "video-motion", "vertical 9:16 short-form-edit hook word-highlight captions"),
    ("talking head", "video-motion", "faster-whisper cut-silences cut-mistakes b-roll captions"),
    ("raw footage", "video-motion", "cut-silences faster-whisper edit-video pacing"),
    ("raw clip", "video-motion", "cut-silences short-form-edit faster-whisper hook"),
    ("remove awkward pauses", "video-motion", "cut-silences faster-whisper jump-cut"),
    ("trim dead air", "video-motion", "cut-silences ffmpeg trim silence"),
    ("cut out ums", "video-motion", "cut-mistakes faster-whisper transcript edit"),
    ("copy this video style", "video-motion", "rea-video reverse-any-video reference remake"),
    ("how did they edit this", "video-motion", "rea-video analyze-video-editing shot breakdown"),
    ("make a video like this", "video-motion", "rea-video reference remake motion-graphics"),
    ("product launch video", "video-motion", "launch-video brag cinetic-studio showreel sfx"),
    ("turn my site into a video", "video-motion", "brag website-to-hyperframes launch promo"),
    ("screen recording demo", "video-motion", "screen-recording-demos cursor zoom speed-ramp"),
    ("app walkthrough video", "video-motion", "screen-recording-demos product demo captions"),
    ("resize for vertical", "video-motion", "vertical-shorts 9:16 smart-reframe ffmpeg"),
    ("compress video for discord", "video-motion", "ffmpeg-essentials platform-export h264 bitrate"),
    ("compress video for whatsapp", "video-motion", "ffmpeg-essentials platform-export mp4 yuv420p"),
    ("video won't play", "video-motion", "video-qa ffmpeg-essentials yuv420p codec probe"),
    ("youtube thumbnail", "video-motion", "thumbnails poster-frame high-ctr cover"),
    # 2. typography (18)
    ("apple keynote text", "typography", "kinetic-typography editorial-type minimal smooth ease"),
    ("moving words", "typography", "kinetic-typography text-reveal split-text gsap"),
    ("bouncing subtitles", "typography", "captions-subtitles karaoke word-highlight"),
    ("hormozi captions", "typography", "captions-subtitles karaoke word-highlight short-form"),
    ("karaoke text", "typography", "captions-subtitles remotion-captions word-highlight"),
    ("clean font pairing", "typography", "frontend-design editorial typography serif sans hierarchy"),
    ("luxury font", "typography", "editorial typography high-contrast serif tracking"),
    ("bold poster text", "typography", "kinetic-typography display typeface brutalist"),
    ("animated headline", "typography", "kinetic-typography split-text stagger reveal"),
    ("typewriter effect", "typography", "kinetic-typography terminal-inserts monospace"),
    ("glowing neon text", "typography", "typography contrast readability"),
    ("newspaper look", "typography", "article-highlights editorial serif column layout"),
    ("highlight quote", "typography", "article-highlights layered-highlight editorial"),
    ("code snippet animation", "typography", "terminal-inserts monospace syntax reveal"),
    ("scrolling credits", "typography", "kinetic-typography motion-graphics"),
    ("title card slam", "typography", "kinetic-typography beat-sync impact"),
    ("big hero title", "typography", "frontend-design display typography hierarchy"),
    ("subtitle burn in", "typography", "captions-subtitles ffmpeg ass srt hardburn"),
    # 3. sound-audio (20)
    ("music is too loud", "sound-audio", "audio-mixing sidechain ducking voiceover -14 LUFS"),
    ("can't hear voice", "sound-audio", "audio-mixing ducking vocal-clarity loudness"),
    ("background noise", "sound-audio", "audio-mixing denoise voice-cleanup"),
    ("echoey mic", "sound-audio", "audio-mixing isolate-voice cleanup"),
    ("whoosh on cuts", "sound-audio", "real-sfx sound-effects transition whoosh"),
    ("cinematic hits", "sound-audio", "real-sfx riser impact sub-drop"),
    ("match cuts to beat", "sound-audio", "beat-sync-editing bpm transients"),
    ("sync to the drop", "sound-audio", "beat-sync-editing detect-beats impact"),
    ("ai voiceover", "sound-audio", "voiceover-tts elevenlabs narration pacing"),
    ("natural narration", "sound-audio", "voiceover-tts tts pacing loudness"),
    ("podcast audio cleanup", "sound-audio", "audio-mixing denoise compression -16 LUFS"),
    ("uneven volume", "sound-audio", "audio-mixing loudness normalization LUFS"),
    ("audio clipping", "sound-audio", "audio-mixing video-qa true-peak limiter"),
    ("fade out music", "sound-audio", "audio-mixing ffmpeg afade smooth tail"),
    ("extract song from video", "sound-audio", "ffmpeg-essentials audio-extraction wav mp3"),
    ("generate background music", "sound-audio", "acestep music-generation underscore"),
    ("click sound effect", "sound-audio", "real-sfx ui-click tactile sfx"),
    ("riser before drop", "sound-audio", "real-sfx riser tension transition"),
    ("auto transcribe", "sound-audio", "faster-whisper word-timestamps transcript"),
    ("dub into spanish", "sound-audio", "voiceover-tts video-translation lipsync"),
    # 4. storytelling (16)
    ("keep people watching", "storytelling", "video-planning 3-second-hook retention pacing"),
    ("scroll stopping intro", "storytelling", "video-planning hook pattern-interrupt"),
    ("3 second hook", "storytelling", "video-planning opening-hook tension"),
    ("plan my video", "storytelling", "video-planning script scene-list beat-sheet"),
    ("write a video script", "storytelling", "video-planning voiceover-timing storyboard"),
    ("boring intro", "storytelling", "video-planning hook cold-open pacing"),
    ("story arc", "storytelling", "video-storytelling problem-agitate-solve"),
    ("explainer video flow", "storytelling", "video-planning anidoodle clear narrative"),
    ("founder launch story", "storytelling", "video-planning launch-video problem-solution"),
    ("youtube retention drop", "storytelling", "video-planning pacing visual-reset"),
    ("scene by scene plan", "storytelling", "video-planning storyboard shot-list"),
    ("documentary vibe", "storytelling", "vox-director archival editorial storytelling"),
    ("vox style explainer", "storytelling", "vox-director article-highlights map chart"),
    ("ad script that converts", "storytelling", "video-planning ugc hook cta"),
    ("short film structure", "storytelling", "video-planning three-act beat-sheet"),
    ("pitch video script", "storytelling", "video-planning demo value-proposition"),
    # 5. design-ui (26)
    ("apple-style site", "design-ui", "hallmark minimal website landing page editorial whitespace responsive"),
    ("apple style website", "design-ui", "hallmark minimal website landing page editorial whitespace responsive"),
    ("linear style ui", "design-ui", "frontend-design website dark minimal crisp-borders micro-interactions"),
    ("stripe style landing", "design-ui", "hallmark frontend-design website landing page clean hierarchy"),
    ("frosted glass look", "design-ui", "glassmorphism translucent backdrop-blur subtle-border"),
    ("liquid glass ui", "design-ui", "glassmorphism minimal specular border"),
    ("bold gumroad look", "design-ui", "neobrutalism hard-shadow thick-border high-contrast"),
    ("clean and minimal", "design-ui", "minimal whitespace restrained-palette typography"),
    ("looks ai generated", "design-ui", "redesign-existing-projects anti-slop remove-neon"),
    ("looks too generic", "design-ui", "redesign-existing-projects hallmark intentional-design"),
    ("make it look expensive", "design-ui", "frontend-design hallmark editorial restraint"),
    ("premium saas look", "design-ui", "frontend-design-brain hallmark micro-interactions"),
    ("upgrade my ugly site", "design-ui", "redesign-existing-projects ui-audit hierarchy"),
    ("mobile friendly layout", "design-ui", "frontend-design responsive mobile-first tap-targets"),
    ("broken on phone", "design-ui", "frontend-design responsive overflow flex-grid"),
    ("bentobox layout", "design-ui", "frontend-design bento-grid card-hierarchy"),
    ("bento grid", "design-ui", "frontend-design modular grid visual-hierarchy"),
    ("smooth hover effects", "design-ui", "frontend-design-brain micro-interactions 60fps"),
    ("architecture diagram", "design-ui", "beautiful-mermaid flowchart svg diagram"),
    ("draw a flowchart", "design-ui", "beautiful-mermaid mermaid svg png"),
    ("interactive widget", "design-ui", "generative_ui interactive html visualization"),
    ("figma to code", "design-ui", "frontend-design design-tokens responsive"),
    ("color contrast issue", "design-ui", "a11y-debugging wcag contrast palette"),
    ("dark mode aesthetic", "design-ui", "frontend-design obsidian surface contrast"),
    ("portfolio website", "design-ui", "hallmark frontend-design showcase responsive"),
    ("restaurant website", "design-ui", "hallmark frontend-design menu booking mobile-first"),
    # 6. engineering (26)
    ("online store", "engineering", "ecommerce checkout cart stripe fullstack web-app"),
    ("sell products online", "engineering", "ecommerce stripe catalog checkout"),
    ("appointment booking site", "engineering", "fullstack booking calendar auth validation"),
    ("gym booking website", "engineering", "fullstack booking schedule responsive auth"),
    ("user login and signup", "engineering", "firebase-auth-basics authentication session"),
    ("google sign in", "engineering", "firebase-auth-basics oauth popup redirect"),
    ("save data to cloud", "engineering", "database firestore supabase crud schema"),
    ("serverless api", "engineering", "workers-best-practices cloudflare-workers edge"),
    ("fast edge backend", "engineering", "workers-best-practices durable-objects kv"),
    ("realtime chat", "engineering", "durable-objects websockets firestore realtime"),
    ("background cron job", "engineering", "automation scheduled worker cron"),
    ("send transactional email", "engineering", "cloudflare-email-service smtp dkim"),
    ("feature flags", "engineering", "flagship rollout kill-switch ab-test"),
    ("host my static site", "engineering", "firebase-hosting-basics netlify-deploy pages"),
    ("deploy my website", "engineering", "netlify-deploy wrangler firebase-hosting"),
    ("slow database query", "engineering", "database index query-optimizer sqlite"),
    ("clean up messy code", "engineering", "refactor architecture modular static-analysis"),
    ("cli tool in python", "engineering", "python argparse stdlib cli"),
    ("rest api endpoints", "engineering", "api-engineer http schema validation"),
    ("mock an api", "engineering", "api-mocking postman contract testing"),
    ("webhook listener", "engineering", "webhook-testing signature verification"),
    ("chrome extension", "engineering", "chrome-extensions manifest-v3 service-worker"),
    ("phone app for android and ios", "engineering", "flutter-apply-architecture-best-practices responsive"),
    ("flutter overflow error", "engineering", "flutter-fix-layout-issues renderflex constraints"),
    ("package version conflict", "engineering", "dart-resolve-package-conflicts dependencies"),
    ("full stack saas", "engineering", "fullstack auth database billing responsive"),
    # 7. 3d-game (18)
    ("spinning 3d product", "3d-game", "threejs-fundamentals pbr lighting orbit"),
    ("3d hero background", "3d-game", "threejs-fundamentals webgl shader lightweight"),
    ("camera fly through", "3d-game", "threejs-fundamentals monotonic camera spline"),
    ("realistic reflections", "3d-game", "threejs-lighting hdri pbr shadows"),
    ("cinematic bloom 3d", "3d-game", "threejs-postprocessing bloom dof bokeh"),
    ("2d browser game", "3d-game", "canvas-procedural-animation game-loop requestAnimationFrame"),
    ("pixel art walk cycle", "3d-game", "canvas-procedural-animation sprite squash-stretch"),
    ("falling snow particles", "3d-game", "canvas-procedural-animation particles weather"),
    ("confetti effect", "3d-game", "canvas-procedural-animation particle physics"),
    ("3d model in blender", "3d-game", "blender-creation mesh glb export"),
    ("export glb for web", "3d-game", "blender-creation gltf draco threejs"),
    ("interactive physics toy", "3d-game", "canvas-procedural-animation 2d-physics"),
    ("webgl shader effect", "3d-game", "threejs-postprocessing glsl fragment-shader"),
    ("low poly scene", "3d-game", "threejs-fundamentals blender lighting"),
    ("3d car configurator", "3d-game", "threejs-fundamentals materials lighting"),
    ("arcade mini game", "3d-game", "canvas-procedural-animation collision score"),
    ("parallax mouse tilt", "3d-game", "frontend-design-brain 3d-tilt perspective"),
    ("procedural terrain", "3d-game", "threejs-fundamentals noise mesh"),
    # 8. writing-marketing (18)
    ("rank higher on google", "writing-marketing", "seo sitemap json-ld llms.txt meta-tags"),
    ("show up in chatgpt search", "writing-marketing", "seo llms.txt robots.txt structured-data"),
    ("launch on product hunt", "writing-marketing", "marketing launch-plan tagline assets"),
    ("show hn post", "writing-marketing", "copywriting developer launch problem-solution"),
    ("viral twitter thread", "writing-marketing", "copywriting hook concise social"),
    ("linkedin launch post", "writing-marketing", "copywriting storytelling founder post"),
    ("content calendar", "writing-marketing", "notion-plan-marketing-campaigns schedule"),
    ("team onboarding doc", "writing-marketing", "notion-create-my-team-handbook wiki sop"),
    ("engineering wiki", "writing-marketing", "notion-build-my-engineering-wiki architecture docs"),
    ("aesthetic github readme", "writing-marketing", "documentation badges svg quickstart"),
    ("weekly status update", "writing-marketing", "notion-weekly-project-digest changelog"),
    ("landing page copy", "writing-marketing", "copywriting value-prop headline cta"),
    ("email newsletter", "writing-marketing", "copywriting subject-line retention"),
    ("investor pitch outline", "writing-marketing", "presentation story problem traction"),
    ("turn spec into tasks", "writing-marketing", "notion-spec-to-implementation roadmap"),
    ("organize college notes", "writing-marketing", "notion-organize-my-semester syllabus tracker"),
    ("press release draft", "writing-marketing", "copywriting announcement media"),
    ("changelog release notes", "writing-marketing", "documentation semantic-release highlights"),
    # 9. data-productivity (18)
    ("track my expenses", "data-productivity", "spreadsheet dashboard budget tracker chart"),
    ("kpi dashboard", "data-productivity", "analytics chart metrics table filter"),
    ("clean messy csv", "data-productivity", "python data parsing dedupe export"),
    ("excel formula help", "data-productivity", "spreadsheet formulas pivot table"),
    ("habit tracker in notion", "data-productivity", "notion-database-designer properties views"),
    ("crm for leads", "data-productivity", "notion-database-designer pipeline status"),
    ("stripe revenue report", "data-productivity", "analytics mrr churn chart"),
    ("sql analytics query", "data-productivity", "sql aggregation window-function cohort"),
    ("stream logs to iceberg", "data-productivity", "basin r2 catalog sql pipeline"),
    ("daily morning digest", "data-productivity", "automation schedule summary"),
    ("sync sheets to notion", "data-productivity", "zapier workflow automation"),
    ("visualize survey results", "data-productivity", "generative_ui chart distribution"),
    ("invoice generator", "data-productivity", "pdf template line-items total"),
    ("project bug tracker", "data-productivity", "notion-database-designer triage priority"),
    ("academic paper search", "data-productivity", "literature-search-arxiv europepmc citations"),
    ("verify paper citations", "data-productivity", "citation-checker bibliography audit"),
    ("curate benchmark dataset", "data-productivity", "dataset-curator schema dedupe"),
    ("obsidian vault notes", "data-productivity", "markdown backlinks knowledge-base"),
    # 10. security (18)
    ("block spam bots", "security", "turnstile-spin bot-verification rate-limit"),
    ("stop fake signups", "security", "turnstile-spin email-verification auth"),
    ("lock down firestore", "security", "firestore-rules-creation owner-scoped rbac"),
    ("check for leaked keys", "security", "coderabbit-secure secret-scanning gitignore"),
    ("prevent sql injection", "security", "security parameterized-queries input-validation"),
    ("prevent xss attacks", "security", "security csp output-encoding sanitization"),
    ("security check before launch", "security", "coderabbit-secure security-audit headers auth"),
    ("protect admin route", "security", "firebase-auth-basics rbac middleware"),
    ("zero trust access", "security", "cloudflare-one access-policy sso"),
    ("encrypt sensitive fields", "security", "mongodb-qe-size-estimation encryption secrets"),
    ("safe api key storage", "security", "credentials env-vars secret-hygiene"),
    ("cors security headers", "security", "security csp hsts frame-ancestors"),
    ("audit dependencies for cves", "security", "coderabbit-secure vulnerability audit"),
    ("rate limit login", "security", "security lockout brute-force protection"),
    ("gdpr cookie consent", "security", "privacy cookie-policy data-minimization"),
    ("webhook hmac verification", "security", "security signature replay-protection"),
    ("oauth token refresh", "security", "firebase-auth-basics token-lifecycle"),
    ("sanitize file uploads", "security", "security mime-check size-limit"),
    # 11. qa-ops (18)
    ("site feels sluggish", "qa-ops", "web-perf core-web-vitals lcp bundle-size"),
    ("boost lighthouse score", "qa-ops", "web-perf lcp cls tbt image-compression"),
    ("page loads slowly", "qa-ops", "web-perf debug-optimize-lcp network"),
    ("high ram usage in node", "qa-ops", "memory-leak-debugging heap-snapshot"),
    ("browser tab keeps crashing", "qa-ops", "memory-leak-debugging dom-leaks"),
    ("screen reader accessible", "qa-ops", "a11y-debugging aria keyboard-nav wcag"),
    ("keyboard navigation broken", "qa-ops", "a11y-debugging focus-ring tab-order"),
    ("review my code before pr", "qa-ops", "code-review coderabbit static-analysis"),
    ("fix pr review comments", "qa-ops", "autofix coderabbit thread-resolution"),
    ("write unit tests", "qa-ops", "unit-test edge-cases regression coverage"),
    ("end to end browser test", "qa-ops", "playwright e2e integration-test"),
    ("check rendered video quality", "qa-ops", "video-qa ffprobe black-frames loudness"),
    ("profile worker cpu", "qa-ops", "workers-profiling flamegraph latency"),
    ("load test my api", "qa-ops", "performance-testing throughput p95"),
    ("github actions ci failing", "qa-ops", "ci-integration workflow matrix"),
    ("cookie not saving in browser", "qa-ops", "cookie-debugging samesite secure"),
    ("crash reporting for mobile", "qa-ops", "firebase-crashlytics stacktrace"),
    ("coverage report", "qa-ops", "dart-collect-coverage lcov test"),
    # 12. ai-agents (18)
    ("build a voice bot", "ai-agents", "agents elevenlabs gemini-live-api realtime-voice"),
    ("talk to ai in real time", "ai-agents", "agents gemini-live-api low-latency voice"),
    ("custom mcp server", "ai-agents", "mcp-app-development tool-schema ui"),
    ("mcp tool with ui panel", "ai-agents", "mcp-app-development interactive side-pane"),
    ("team of ai agents", "ai-agents", "run-workflow google-antigravity-sdk subagents"),
    ("parallel agent pipeline", "ai-agents", "run-workflow fan-out aggregation"),
    ("chat with my pdfs", "ai-agents", "gemini-embeddings-rag chunking retrieval"),
    ("semantic search over docs", "ai-agents", "gemini-embeddings-rag vector hybrid-search"),
    ("create a reusable skill", "ai-agents", "auto-skill forge SKILL.md agentskills"),
    ("import claude config", "ai-agents", "migrate-agent-settings plugin rules"),
    ("package my agent plugin", "ai-agents", "plugin manifest skills hooks"),
    ("cloudflare stateful agent", "ai-agents", "agents-sdk durable-objects state"),
    ("automate gmail and slack", "ai-agents", "zapier-quickstart mcp workflow"),
    ("morning email summary bot", "ai-agents", "automation cron schedule"),
    ("call gemini from terminal", "ai-agents", "gemini-api-cli multimodal shell"),
    ("ai logic in firebase app", "ai-agents", "firebase-ai-logic-basics structured-output"),
    ("custom ide theme plugin", "ai-agents", "theme color-palette plugin"),
    ("remote coding agent on repo", "ai-agents", "netlify-agent-runner background pr"),
    # 13. bio-science — GATED (explicit bio phrases only, 14)
    ("3d protein structure", "bio-science", "alphafold-database-fetch-and-analyze biomolecular-structure-viewer pdb"),
    ("predict protein folding", "bio-science", "alphafold3 uniprot-database structure"),
    ("is this dna mutation pathogenic", "bio-science", "clinvar-database alphagenome-variant-impact-score gnomad"),
    ("human variant pathogenicity", "bio-science", "clinvar-database dbsnp-database variant"),
    ("gene expression across tissues", "bio-science", "gtex-database human-protein-atlas-database rna"),
    ("drug target for disease", "bio-science", "opentargets-database chembl-database tractability"),
    ("molecule logp and lipinski", "bio-science", "cheminformatics-core rdkit pubchem-database"),
    ("pains structural alerts", "bio-science", "cheminformatics-core medicinal-chemistry"),
    ("search chemical by smiles", "bio-science", "pubchem-database chembl-database similarity"),
    ("protein sequence alignment", "bio-science", "protein-sequence-msa uniprot-database"),
    ("find structurally similar proteins", "bio-science", "foldseek-structural-search pdb-database"),
    ("clinical trial lookup", "bio-science", "clinical-trials-database openfda-database"),
    ("pathway enrichment biology", "bio-science", "reactome-database string-database"),
    ("cell type ontology mapping", "bio-science", "map-uberon map-ncbi-taxonomy"),
    # 14. robotics — GATED (explicit robotics phrases only, 14)
    ("simulate robot arm in mujoco", "robotics", "mujoco-python mujoco-spec-editing mjcf"),
    ("mjcf robot scene", "robotics", "mujoco-spec-editing mujoco-audit physics"),
    ("train robot locomotion policy", "robotics", "mujoco-playground-rl sim2real-gauntlet"),
    ("robot pick and place", "robotics", "pick-and-place motion-planning ik"),
    ("calibrate robot camera", "robotics", "charuco-calibration workspace-calibration"),
    ("cad step file to mujoco", "robotics", "printable-cad-to-mujoco collision-mesh"),
    ("imitate human wave gesture", "robotics", "gesture-refinement mujoco-rendering"),
    ("so101 arm bringup", "robotics", "so101-bringup robot-repl servo"),
    ("franka fr3 control", "robotics", "fr3-duo-control motion-planning"),
    ("visual servoing gripper", "robotics", "visual-servoing rgb-object-localization"),
    ("sim to real transfer check", "robotics", "sim2real-gauntlet sysid-excitation"),
    ("interactive mujoco viewer", "robotics", "mujoco-studio mujoco-gui"),
    ("audit mjcf physics inertia", "robotics", "mujoco-audit mujoco-parity"),
    ("xlerobot hardware setup", "robotics", "xlerobot-bringup physical-safety"),
)

# Precompile phrase regexes once at import time (~1.2 ms one-time, <0.15 ms per call)
_COMPILED_LEXICON: tuple[tuple[re.Pattern[str], str, str], ...] = tuple(
    (re.compile(rf"\b{re.escape(phrase)}\b", re.IGNORECASE), domain, expansion)
    for phrase, domain, expansion in PLAIN_ENGLISH_LEXICON
)

# Fast word pre-filter: map anchor words -> indices into _COMPILED_LEXICON so we check
# ~5-15 candidate phrases per prompt instead of scanning all 268 regexes!
_ANCHOR_INDEX: dict[str, list[int]] = {}
for _idx, (_phrase, _dom, _exp) in enumerate(PLAIN_ENGLISH_LEXICON):
    _words = re.findall(r"[a-z0-9]+", _phrase.lower())
    if _words:
        # Index on the longest word in the phrase (highest selectivity)
        _anchor = max(_words, key=len)
        _ANCHOR_INDEX.setdefault(_anchor, []).append(_idx)


@dataclass
class PreprocessedPrompt:
    raw_prompt: str
    cleaned_prompt: str
    negated_clauses: list[str] = field(default_factory=list)
    negated_terms: list[str] = field(default_factory=list)
    negated_domains: list[str] = field(default_factory=list)
    has_contrastive_pivot: bool = False
    matched_phrases: list[str] = field(default_factory=list)
    expanded_terms: list[str] = field(default_factory=list)
    expanded_domains: dict[str, float] = field(default_factory=dict)


def scrub_negations(prompt: str) -> PreprocessedPrompt:
    """Scrub negated clauses, protect valid technical compounds, and extract negative blocklists."""
    raw = " ".join(prompt.strip().split())
    if not raw:
        return PreprocessedPrompt(raw_prompt="", cleaned_prompt="")

    # 0. Normalize micro-typos & cancel double negations ("don't skip tests" -> "ensure tests")
    raw = _MICRO_ALIAS_RE.sub(lambda m: _MICRO_ALIAS_MAP[m.group(1).lower()], raw)
    raw = _DOUBLE_NEG_RE.sub("ensure ", raw)

    # 1. Protect valid technical phrases with temporary tokens
    protected = raw
    restore_map: dict[str, str] = {}
    low_check = raw.lower()
    for idx, phrase in enumerate(_PROTECTED_PHRASES):
        if phrase in low_check:
            pat = re.compile(re.escape(phrase), re.IGNORECASE)
            token = f"__autoskill_prot_{idx}__"
            restore_map[token] = phrase
            protected = pat.sub(token, protected)

    # 2. Strip negated clauses up to natural boundaries / contrastive pivots
    negated_clauses: list[str] = []

    def _collect(match: re.Match[str]) -> str:
        clause = match.group(0).strip()
        if clause:
            negated_clauses.append(clause)
        return " "

    scrubbed = _NEGATION_CLAUSE_RE.sub(_collect, protected)
    scrubbed = _HINGLISH_NEG_RE.sub(_collect, scrubbed)

    # 3. Restore protected technical phrases
    for token, phrase in restore_map.items():
        scrubbed = scrubbed.replace(token, phrase)
        negated_clauses = [c.replace(token, phrase) for c in negated_clauses]

    # 4. Strip leading contrastive pivot markers ("just", "only", "instead", "but", "however")
    has_pivot = bool(_CONTRASTIVE_PIVOT_RE.search(scrubbed))
    cleaned = re.sub(r"^[\s,;.!?—-]+", "", scrubbed)
    cleaned = _CONTRASTIVE_PIVOT_RE.sub("", cleaned, count=1)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;—-")

    # 5. Extract negated terms & mapped taxonomy domains
    raw_neg_terms: list[str] = []
    expanded_neg: set[str] = set()
    neg_domains: set[str] = set()

    for clause in negated_clauses:
        for tok in _TOKEN_RE.findall(clause.lower()):
            if tok in _NEGATION_STOPWORDS or tok.startswith("__autoskill_prot_"):
                continue
            raw_neg_terms.append(tok)
            expanded_neg.add(tok)
            if tok.endswith("s") and len(tok) > 4:
                singular = tok[:-1]
                if singular not in _NEGATION_STOPWORDS:
                    expanded_neg.add(singular)
            for syn in _TERM_SYNONYM_MAP.get(tok, ()):
                expanded_neg.add(syn)
            for dom in _TERM_TO_DOMAINS.get(tok, ()):
                neg_domains.add(dom)

    joined_neg = " ".join(raw_neg_terms)
    if "security" in joined_neg or "audit" in joined_neg:
        neg_domains.add("security")

    # Subtract explicitly positive tokens from negated_terms / negated_domains
    # (e.g. "skip css but keep tailwind" keeps tailwind & design-ui positive)
    pos_tokens = set(_TOKEN_RE.findall(cleaned.lower()))
    if pos_tokens:
        expanded_neg -= pos_tokens
        for pt in pos_tokens:
            for dom in _TERM_TO_DOMAINS.get(pt, ()):
                if dom == "security" and ("security" in raw_neg_terms or "audit" in raw_neg_terms):
                    continue
                neg_domains.discard(dom)

    return PreprocessedPrompt(
        raw_prompt=raw,
        cleaned_prompt=cleaned,
        negated_clauses=negated_clauses,
        negated_terms=sorted(expanded_neg),
        negated_domains=sorted(neg_domains),
        has_contrastive_pivot=has_pivot,
    )


def preprocess_prompt(prompt: str) -> PreprocessedPrompt:
    """Full v3.0 preprocessor: Negation Scrubber + Plain-English -> Pro-Jargon Expander."""
    res = scrub_negations(prompt)
    if not res.cleaned_prompt:
        return res

    clean_low = res.cleaned_prompt.lower()
    prompt_words = set(re.findall(r"[a-z0-9]+", clean_low))
    neg_domain_set = set(res.negated_domains)
    neg_term_set = set(res.negated_terms)

    candidate_indices: set[int] = set()
    for w in prompt_words:
        idxs = _ANCHOR_INDEX.get(w)
        if idxs:
            candidate_indices.update(idxs)

    matched_phrases: list[str] = []
    exp_tokens: list[str] = []
    seen_exp: set[str] = set()
    exp_domains: dict[str, float] = {}

    for idx in sorted(candidate_indices):
        pat, dom, jargon = _COMPILED_LEXICON[idx]
        if dom in neg_domain_set:
            continue
        if pat.search(clean_low):
            matched_phrases.append(PLAIN_ENGLISH_LEXICON[idx][0])
            # Lower weight than direct user domain keywords (1.6 vs 2.0-3.0)
            exp_domains[dom] = exp_domains.get(dom, 0.0) + 1.6
            for jt in jargon.split():
                jt_low = jt.lower()
                if jt_low not in neg_term_set and jt_low not in seen_exp:
                    seen_exp.add(jt_low)
                    exp_tokens.append(jt)

    res.matched_phrases = matched_phrases
    res.expanded_terms = exp_tokens[:18]
    res.expanded_domains = exp_domains
    return res
