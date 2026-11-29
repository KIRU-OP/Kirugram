"""PyTgCalls compatibility for Kirugram clients.

All Pyrogram-compatibility required by PyTgCalls lives here. Applications should
only construct PyTgCalls with a Kirugram Client; they must not install aliases
or monkey-patch PyTgCalls themselves.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys


# Load the modules imported by PyTgCalls' Pyrogram bridge before registering
# aliases. Keep this list explicit so compatibility does not depend on which
# Kirugram features an application happened to import first.
_MODULES = (
    "errors",
    "handlers",
    "raw",
    "raw.core",
    "raw.core.primitives",
    "raw.base",
    "raw.functions",
    "raw.functions.auth",
    "raw.functions.channels",
    "raw.functions.messages",
    "raw.functions.phone",
    "raw.functions.updates",
    "raw.functions.upload",
    "raw.types",
    "raw.types.messages",
    "session",
    "session.auth",
    "session.session",
)


def install() -> bool:
    """Register Kirugram as PyTgCalls' Pyrogram-compatible MTProto client.

    Returns False when PyTgCalls is not installed. Importing Kirugram therefore
    remains supported without the optional voice-chat integration.
    """
    try:
        if importlib.util.find_spec("pytgcalls") is None:
            return False
    except (ImportError, ValueError):
        return False

    kirugram = importlib.import_module("kirugram")

    # Import the exact module objects first. Aliasing the same objects is
    # important: duplicate imports would break isinstance checks for updates,
    # handlers, errors and raw Telegram types.
    for module_name in _MODULES:
        importlib.import_module(f"kirugram.{module_name}")

    # PyTgCalls imports both the package root (pyrogram.Client) and selected
    # submodules (pyrogram.raw.*, pyrogram.handlers, etc.).
    sys.modules["pyrogram"] = kirugram
    for module_name, module in tuple(sys.modules.items()):
        if module_name == "kirugram" or module_name.startswith("kirugram."):
            alias = "pyrogram" + module_name[len("kirugram") :]
            sys.modules[alias] = module

    try:
        bridged_client_module = importlib.import_module(
            "pytgcalls.mtproto.bridged_client"
        )
    except ImportError:
        return False

    bridged_client = bridged_client_module.BridgedClient
    current = bridged_client.package_name

    # Make installation safe to call repeatedly without wrapping our own
    # wrapper and creating an ever-growing chain of callbacks.
    if getattr(current, "_kirugram_compat", False):
        return True

    def package_name(client):
        # Prefer an actual type check: subclasses and wrapped Kirugram clients
        # may live in an application's own module rather than kirugram.*.
        client_type = getattr(kirugram, "Client", None)
        if client_type is not None and isinstance(client, client_type):
            return "pyrogram"

        # Keep support for compatible Client subclasses whose import path still
        # identifies them as Kirugram clients.
        root_package = getattr(client.__class__, "__module__", "").split(".", 1)[0]
        if root_package == "kirugram":
            return "pyrogram"

        return current(client)

    package_name._kirugram_compat = True
    bridged_client.package_name = staticmethod(package_name)
    return True
