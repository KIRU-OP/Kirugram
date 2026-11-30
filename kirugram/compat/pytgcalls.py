"""PyTgCalls compatibility for Kirugram clients.

PyTgCalls' Pyrogram bridge imports Pyrogram modules directly. This module
registers the corresponding Kirugram modules under those import names so the
bridge uses the same classes and exception types as the application.
"""

from __future__ import annotations

import importlib
import importlib.util
import sys


# Import the modules used by PyTgCalls before creating the aliases. Importing
# the package root also loads Client, enums, filters, types and handlers.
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


def _restore_modules(previous: dict[str, object | None]) -> None:
    """Restore the import table if the optional bridge cannot be prepared."""
    for name, module in previous.items():
        if module is None:
            sys.modules.pop(name, None)
        else:
            sys.modules[name] = module


def install() -> bool:
    """Install the Pyrogram import compatibility required by PyTgCalls.

    Returns False if PyTgCalls is absent or its Pyrogram bridge is incompatible.
    In that case, importing the core Kirugram package remains unaffected.
    """
    try:
        if importlib.util.find_spec("pytgcalls") is None:
            return False
    except (ImportError, ValueError, ModuleNotFoundError):
        return False

    try:
        kirugram = importlib.import_module("kirugram")

        # Import exact module objects first. Aliasing the same objects preserves
        # isinstance checks for updates, handlers, errors and raw TL objects.
        for module_name in _MODULES:
            importlib.import_module(f"kirugram.{module_name}")
    except Exception:
        # PyTgCalls is optional; a partial installation must not break imports.
        return False

    aliases = {
        "pyrogram" + name[len("kirugram") :]: module
        for name, module in tuple(sys.modules.items())
        if name == "kirugram" or name.startswith("kirugram.")
    }
    previous = {name: sys.modules.get(name) for name in aliases}
    sys.modules.update(aliases)

    try:
        # Import the actual bridge module now, not only BridgedClient. This
        # verifies every Pyrogram symbol PyTgCalls needs while aliases are live.
        bridged_client_module = importlib.import_module(
            "pytgcalls.mtproto.bridged_client"
        )
        pyrogram_client_module = importlib.import_module(
            "pytgcalls.mtproto.pyrogram_client"
        )

        bridged_client = bridged_client_module.BridgedClient
        current = getattr(bridged_client, "package_name", None)
        if not callable(current):
            raise ImportError(
                "PyTgCalls BridgedClient.package_name is unavailable"
            )

        # Fail safely if PyTgCalls imported a different Client implementation.
        if getattr(pyrogram_client_module, "Client", None) is not kirugram.Client:
            raise ImportError(
                "PyTgCalls Pyrogram bridge did not load Kirugram.Client"
            )
    except Exception:
        _restore_modules(previous)
        return False

    # Avoid wrapping our own callback on repeated install() calls.
    if getattr(current, "_kirugram_compat", False):
        return True

    def package_name(client):
        client_type = getattr(kirugram, "Client", None)
        if client_type is not None and isinstance(client, client_type):
            return "pyrogram"

        # Support compatible subclasses whose module still identifies them
        # as Kirugram clients.
        root_package = getattr(
            client.__class__, "__module__", ""
        ).split(".", 1)[0]
        if root_package == "kirugram":
            return "pyrogram"

        return current(client)

    package_name._kirugram_compat = True
    bridged_client.package_name = staticmethod(package_name)
    return True
