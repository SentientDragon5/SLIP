"""SLIP Gemini chat: a self-contained assistant that edits the project YAML.

The main window builds a ChatPanel dock and calls `bind_document`; removing the
dock and this directory leaves the rest of the application untouched.
"""

from slip.chat.panel import ChatContext, ChatPanel

__all__ = ["ChatContext", "ChatPanel"]
