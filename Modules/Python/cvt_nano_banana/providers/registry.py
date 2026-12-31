"""The image services there are. To add one: write its Provider and list it here."""

from .comfyui import ComfyUI
from .gemini import Gemini

PROVIDERS = [Gemini(), ComfyUI()]  # new ones go last: the node saves a model as its place in the list
MODELS = [entry for provider in PROVIDERS for entry in provider.models]  # [(label, model ID)]
DEFAULT_MODEL = ComfyUI.models[0][1]  # the node's own default is in its macro


def provider_for(model):
    """The provider a model ID belongs to (the first one for an ID nobody has)."""
    for provider in PROVIDERS:
        if model in [mid for _, mid in provider.models]:
            return provider
    return PROVIDERS[0]
