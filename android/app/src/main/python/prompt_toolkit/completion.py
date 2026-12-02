"""Minimal stub for prompt_toolkit.completion."""
class CompleteEvent:
    pass
class Completer:
    pass
class Completion:
    def __init__(self, *args, **kwargs):
        pass
class PathCompleter(Completer):
    def __init__(self, *args, **kwargs):
        pass
class WordCompleter(Completer):
    def __init__(self, *args, **kwargs):
        pass
class NestedCompleter(Completer):
    @classmethod
    def from_nested_dict(cls, *args, **kwargs):
        return cls()
class Style:
    @classmethod
    def from_dict(cls, *args, **kwargs):
        return cls()
class AutoSuggestFromHistory:
    pass
class InMemoryHistory:
    pass
class FileHistory:
    def __init__(self, *args, **kwargs):
        pass
class PygmentsLexer:
    def __init__(self, *args, **kwargs):
        pass
class KeyBindings:
    def add(self, *args, **kwargs):
        return lambda f: f
class HTML(str):
    pass
class FormattedText(list):
    pass
class Document:
    def __init__(self, text="", cursor_position=0):
        self.text = text
        self.cursor_position = cursor_position
def print_formatted_text(*args, **kwargs):
    pass
