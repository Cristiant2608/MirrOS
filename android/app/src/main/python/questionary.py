"""Minimal stub for questionary (interactive CLI prompts are not used on Android)."""
class Question:
    def ask(self):
        return None
    def unsafe_ask(self):
        return None

class _Prompt(Question):
    pass

def select(*args, **kwargs):
    return _Prompt()

def confirm(*args, **kwargs):
    return _Prompt()

def text(*args, **kwargs):
    return _Prompt()

def checkbox(*args, **kwargs):
    return _Prompt()

class Choice:
    def __init__(self, title=None, value=None, **kwargs):
        self.title = title
        self.value = value
