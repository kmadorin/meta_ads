from __future__ import annotations

import importlib


def test_placeholder_is_67_bytes_and_png(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setenv("IMAGE_PROXY_CACHE_DIR", str(tmp_path))
    import inference_proxy.main as mod

    importlib.reload(mod)
    b = mod.generate_image_bytes("anything")
    assert b == mod._placeholder_png()
    assert b.startswith(b"\x89PNG")
    assert len(b) == 68  # fixed-size 1x1 placeholder PNG
