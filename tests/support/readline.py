"""Test-only readline shim.

Pytest imports ``readline`` very early on macOS to work around libedit.
In this environment, the native module import segfaults under the terminal
wrapper, so test commands prepend ``tests/support`` to ``PYTHONPATH`` and
pick up this inert shim instead.
"""
