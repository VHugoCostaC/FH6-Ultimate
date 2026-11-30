"""Validation issues. An issue reports a value as found; it never carries a corrected value."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Literal

Severity = Literal["error", "warning", "info"]


@dataclass(frozen=True)
class Issue:
    severity: Severity
    code: str
    path: str
    message: str
    record_id: str | None = None
    value: Any = None

    def value_json(self) -> str | None:
        if self.value is None:
            return None
        return json.dumps(self.value, ensure_ascii=False, default=str)[:2000]


@dataclass
class IssueLog:
    issues: list[Issue] = field(default_factory=list)

    def add(
        self,
        severity: Severity,
        code: str,
        path: str,
        message: str,
        record_id: object | None = None,
        value: Any = None,
    ) -> None:
        rid = None if record_id is None else str(record_id)
        self.issues.append(Issue(severity, code, path, message, rid, value))

    def error(
        self, code: str, path: str, message: str, record_id: object | None = None, value: Any = None
    ) -> None:
        self.add("error", code, path, message, record_id, value)

    def warning(
        self, code: str, path: str, message: str, record_id: object | None = None, value: Any = None
    ) -> None:
        self.add("warning", code, path, message, record_id, value)

    def info(
        self, code: str, path: str, message: str, record_id: object | None = None, value: Any = None
    ) -> None:
        self.add("info", code, path, message, record_id, value)

    def counts(self) -> dict[str, int]:
        c = Counter(i.severity for i in self.issues)
        return {s: c.get(s, 0) for s in ("error", "warning", "info")}

    def by_code(self) -> dict[str, list[Issue]]:
        out: dict[str, list[Issue]] = {}
        for i in self.issues:
            out.setdefault(i.code, []).append(i)
        return out

    @property
    def status(self) -> Literal["ok", "ok_with_warnings", "failed"]:
        c = self.counts()
        if c["error"]:
            return "failed"
        return "ok_with_warnings" if c["warning"] else "ok"
