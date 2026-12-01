"""Minimal stub for prompt_toolkit so pymobiledevice3.services.installation_proxy imports cleanly."""
from prompt_toolkit.completion import HTML, print_formatted_text

class PromptSession:
    def __init__(self, *args, **kwargs):
        pass

def prompt(*args, **kwargs):
    return ""

__all__ = ["PromptSession", "prompt", "HTML", "print_formatted_text"]
