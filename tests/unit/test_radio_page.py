from pathlib import Path

PAGE = Path("web/radio.html")


def _page() -> str:
    return PAGE.read_text(encoding="utf-8")


def test_radio_page_is_self_contained_and_keeps_public_contracts():
    html = _page()
    assert "http://" not in html
    assert "https://" not in html
    assert 'id="radio"' in html
    assert 'id="toggle"' in html
    assert '<source src="/static/lofi-loop.mp3"' in html
    assert "/next-track" in html
    assert "/listener-status" in html
    assert "/listener-ping" in html
    assert "/say-feed" in html


def test_radio_page_restores_listener_presence_and_voice_overlay():
    html = _page()
    assert "rr_listener_token" in html
    assert "X-Rain-Radio-Token" in html
    assert "method: 'POST'" in html
    assert "let sayReady = false" in html
    assert "async function initSay" in html
    assert "async function pollSay" in html
    assert "await initSay();" in html
    assert "if (!sayReady) await initSay();" in html
    assert "Start live: never replay persisted history." in html
    assert "audio.volume = duckedVolume" in html
    assert "audio.volume = normalVolume" in html
    assert "sayReady = false;" in html
    assert "voiceQueue.length = 0;" in html


def test_radio_page_backs_off_before_retrying_broken_audio():
    html = _page()
    assert "let trackErrorCount = 0" in html
    assert "trackErrorCount > 4" in html
    assert "Math.min(8000, 500 * (2 ** (trackErrorCount - 1)))" in html
    assert "setTimeout(() =>" in html


def test_radio_page_uses_nord_palette_and_reduced_motion():
    html = _page().lower()
    for color in ("#2e3440", "#d8dee9", "#88c0d0", "#b48ead", "#a3be8c", "#ebcb8b"):
        assert color in html
    assert "prefers-reduced-motion" in html
    assert "backdrop-filter" in html
