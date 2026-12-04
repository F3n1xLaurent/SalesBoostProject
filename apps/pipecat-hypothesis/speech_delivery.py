"""Provider-only delivery directions; dialogue text stays unchanged."""


def tts_delivery_text(text,model):
    if model in ('eleven_v4','eleven_v4_turbo') and text.rstrip().endswith('?') and not text.lstrip().startswith('[questioning]'):
        return '[questioning] '+text
    return text
