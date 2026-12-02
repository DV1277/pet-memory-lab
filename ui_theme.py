"""Shared Paper-inspired palette and self-hosted fonts for Streamlit surfaces."""

import base64
from functools import lru_cache
from pathlib import Path

FONT_DIR = Path(__file__).resolve().parent / "components/pet_console/assets/fonts"


@lru_cache(maxsize=8)
def _font_data(path: str, modified: int) -> str:
    return base64.b64encode(Path(path).read_bytes()).decode("ascii")


def theme_css() -> str:
    faces = []
    for family, filename, weight in (
        ("Pixelify Sans", "PixelifySans.ttf", "400 700"),
        ("IBM Plex Sans", "IBMPlexSans.ttf", "100 700"),
        ("IBM Plex Mono", "IBMPlexMono-Regular.ttf", "400"),
    ):
        path = FONT_DIR / filename
        if path.exists():
            data = _font_data(str(path), path.stat().st_mtime_ns)
            faces.append(f"@font-face{{font-family:'{family}';src:url(data:font/ttf;base64,{data}) format('truetype');font-weight:{weight};font-display:swap;}}")
    return "<style>" + "\n".join(faces) + r"""
    :root {
      --pet-ink: #1D1A2B; --pet-muted: #3A3550;
      --pet-paper: #F6EFE1; --pet-inset: #EADFC8;
      --pet-green: #D7E6C3; --pet-rust: #A44E39;
    }
    html, body, [data-testid="stAppViewContainer"], button, input, textarea,
    [data-testid="stMarkdownContainer"] { font-family: 'IBM Plex Sans', sans-serif; }
    [data-testid="stAppViewContainer"] { background: var(--pet-paper); color: var(--pet-ink); }
    header[data-testid="stHeader"], [data-testid="stSidebar"],
    [data-testid="collapsedControl"] { display: none; }
    [data-testid="stMainBlockContainer"] { max-width: 1168px; padding: 24px 24px 40px; }
    h1, h2, h3, .pet-title, .pet-section-title { font-family: 'Pixelify Sans', sans-serif !important; color: var(--pet-ink); }
    h2, h3 { font-size: 24px !important; }
    .pet-title { font-size: 32px; font-weight: 600; line-height: 1.15; margin: 0; }
    .pet-subtitle { color: var(--pet-muted); font-size: 15px; margin: 6px 0 0; }
    .pet-count { display: inline-block; font-size: 14px; color: var(--pet-muted); padding-top: 8px; }
    .pet-section-title { margin: 0; font-size: 24px; line-height: 1.2; }
    .pet-conversation-note { font-size: 14px; color: var(--pet-muted); margin: 4px 0 12px; }
    .st-key-pet-layout { margin-top: 12px; }
    .st-key-pet-layout [data-testid="stColumn"] { min-width: 0; }
    .st-key-pet-console iframe { display: block; border: 0; }
    .st-key-conversation-history { background: #FBF7EF; border: 1px solid #B4A994; border-radius: 8px; padding: 16px; }
    .pet-row, .you-row { display: flex; margin: 0 0 16px; }
    .you-row { justify-content: flex-end; }
    .pet-bubble, .you-bubble { max-width: 90%; padding: 12px 14px; line-height: 1.45; overflow-wrap: anywhere; border-radius: 8px; }
    .pet-bubble { background: var(--pet-green); color: var(--pet-ink); }
    .you-bubble { background: var(--pet-rust); color: #FFFFFF; }
    .bubble-speaker { display: block; font-size: 12px; font-weight: 600; margin-bottom: 4px; }
    .bubble-text { white-space: pre-wrap; font-size: 16px; }
    .welcome-title { font-family: 'Pixelify Sans', sans-serif; font-size: 24px; margin: 4px 0 12px; }
    .welcome-copy { font-size: 16px; line-height: 1.55; color: var(--pet-muted); margin: 0 0 16px; }
    .welcome-example { padding: 12px 0; border-top: 1px solid #C5BAA6; font-size: 15px; color: var(--pet-muted); }
    .welcome-example strong { color: var(--pet-ink); }
    [data-testid="stButton"] button { min-height: 44px; border-radius: 8px; border-color: #8C8273; font-size: 15px; color: var(--pet-ink); }
    [data-testid="stButton"] button[kind="primary"], [data-testid="stFormSubmitButton"] button[kind="primary"] { background: #52683F; color: #FFFFFF; border-color: #52683F; }
    [data-testid="stButton"] button:hover { border-color: var(--pet-ink); color: var(--pet-ink); }
    [data-testid="stButton"] button[kind="primary"]:hover { color: #FFFFFF; background: #425532; }
    button:focus-visible, input:focus-visible, textarea:focus-visible, a:focus-visible { outline: 3px solid #52683F !important; outline-offset: 3px; }
    textarea, input { caret-color: var(--pet-ink); }
    textarea::placeholder, input::placeholder { color: #62596D !important; opacity: 1; }
    ::selection { background: #BED2A2; color: var(--pet-ink); }
    * { scrollbar-color: #9C927F #F6EFE1; scrollbar-width: thin; }
    code, [data-testid="stCaptionContainer"] { font-family: 'IBM Plex Mono', monospace; }
    a { color: #435B33; text-underline-offset: 3px; }
    .lab-header { display: flex; gap: 20px; flex-wrap: wrap; align-items: center; padding-bottom: 20px; border-bottom: 1px solid #B4A994; }
    .lab-header-copy { flex: 1; min-width: 220px; }
    .lab-header h1 { font-size: 32px; margin: 0 0 6px; }
    .lab-header p { margin: 0; color: var(--pet-muted); font-size: 16px; }
    .lab-count { color: var(--pet-muted); font-size: 14px; }
    @media (max-width: 767px) {
      [data-testid="stMainBlockContainer"] { padding: 16px 16px 32px; }
      .pet-title { font-size: 28px; }
      .st-key-pet-layout [data-testid="stHorizontalBlock"] { flex-wrap: wrap; }
      .st-key-pet-layout [data-testid="stColumn"] { width: 100% !important; flex: 1 1 100% !important; }
      .st-key-conversation-history { max-height: 360px; }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after { scroll-behavior: auto !important; }
    }
    </style>"""
