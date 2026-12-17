"""Google Cloud block calculators.

Each module exposes ``build_lines(resolved, values, snapshot) -> list[BillableLine]`` and may
expose ``pending_warnings(resolved) -> list[PendingWarning]``.
"""
