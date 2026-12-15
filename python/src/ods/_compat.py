"""Old public names that keep working through 0.7.x with a DeprecationWarning (issue #35, D-15, D-29).

The renamed names are listed in ``docs/se/rename-inventory.md``; the old ones are removed in 0.8.0.
"""

from __future__ import annotations

import functools
import warnings
from collections.abc import Callable
from typing import Any, TypeVar

REMOVED_IN = "0.8.0"

F = TypeVar("F", bound=Callable[..., Any])


def warn_renamed(old: str, new: str, stacklevel: int = 3) -> None:
    """Warn that ``old`` is deprecated in favour of ``new``.

    ``stacklevel`` 3 points the warning at the user's line when called from an alias one level
    below it (a property getter, a module ``__getattr__`` or a wrapper).
    """
    warnings.warn(f"{old} is deprecated and will be removed in {REMOVED_IN}; use {new}", DeprecationWarning, stacklevel=stacklevel)


def renamed_kwargs(_name: str | None = None, **old_to_new: str) -> Callable[[F], F]:
    """Decorator: accept each old keyword argument, warn, and pass its value as the new keyword.

    Passing both the old and the new name is a ``TypeError``, as passing one keyword twice is.
    ``inspect.signature`` of the result shows only the new names (it follows ``__wrapped__``).
    ``_name`` is the name the messages use (default: the function's own name).
    """

    def decorate(fn: F) -> F:
        name = _name or fn.__name__

        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            for old, new in old_to_new.items():
                if old in kwargs:
                    if new in kwargs:
                        raise TypeError(f"{name}() got both {old}= (deprecated) and {new}=")
                    warn_renamed(f"{name}({old}=)", f"{new}=")
                    kwargs[new] = kwargs.pop(old)
            return fn(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorate


def renamed_field(old: str, new: str) -> property:
    """A property ``old`` that reads and writes the dataclass field ``new``, with a warning.

    Not a dataclass field, so ``dataclasses.fields``, ``repr`` and ``==`` show only the new name.
    """

    def get(self: Any) -> Any:
        warn_renamed(f"{type(self).__name__}.{old}", f"{type(self).__name__}.{new}")
        return getattr(self, new)

    def set_(self: Any, value: Any) -> None:
        warn_renamed(f"{type(self).__name__}.{old}", f"{type(self).__name__}.{new}")
        setattr(self, new, value)

    return property(get, set_, doc=f"Deprecated alias of ``{new}`` (removed in {REMOVED_IN}).")


def renamed_fields(**old_to_new: str) -> Callable[[type], type]:
    """Class decorator for a dataclass (applied above ``@dataclass``): each old field name becomes a
    ``renamed_field`` property, and the constructor accepts it as a keyword with a warning.
    ``dataclasses.fields``, ``repr`` and ``==`` show only the new names. ``dataclasses.replace`` passes
    every current field, so an old name there meets its new one and raises the ``TypeError``.
    A subclass that is itself a dataclass gets a new ``__init__``: apply the decorator to it again.
    """

    def decorate(cls: type) -> type:
        for old, new in old_to_new.items():
            setattr(cls, old, renamed_field(old, new))
        cls.__init__ = renamed_kwargs(cls.__name__, **old_to_new)(cls.__init__)  # type: ignore[misc]
        return cls

    return decorate


def module_aliases(module_name: str, namespace: dict[str, Any], **old_to_new: str) -> Callable[[str], Any]:
    """A module ``__getattr__`` (PEP 562) that serves each old name as its new one, with a warning."""

    def __getattr__(name: str) -> Any:
        if name in old_to_new:
            new = old_to_new[name]
            warn_renamed(f"{module_name}.{name}", f"{module_name}.{new}")
            return namespace[new]
        raise AttributeError(f"module {module_name!r} has no attribute {name!r}")

    return __getattr__
