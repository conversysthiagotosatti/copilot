"""Service package.

Keep this module side-effect free so importing a submodule does not eagerly load
the chat orchestrator and trigger circular imports in runtime/intent tests.
"""
