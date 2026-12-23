"""Forge responses for packet normalization and the documented fetch command."""
from __future__ import annotations

from typing import Any, Optional


def connection(nodes: list[Any], total: int, has_next: bool, cursor: Optional[str] = "cur") -> dict[str, Any]:
    return {"totalCount": total, "pageInfo": {"hasNextPage": has_next, "endCursor": cursor}, "nodes": nodes}


def sample_root() -> dict[str, Any]:
    return {
        "data": {
            "repository": {
                "url": "https://github.com/acme/payments",
                "pullRequest": {
                    "title": "Retry charges",
                    "body": "Closes #123.",
                    "state": "OPEN",
                    "merged": False,
                    "isDraft": False,
                    "baseRefName": "main",
                    "baseRefOid": "b" * 40,
                    "headRefOid": "a" * 40,
                    "updatedAt": "2026-09-01T10:00:00Z",
                    "lastEditedAt": None,
                    "baseRepository": {"url": "https://github.com/acme/payments"},
                    "closingIssuesReferences": connection(
                        [
                            {
                                "number": 123,
                                "title": "No double charge",
                                "body": "Criterion 2.",
                                "url": "https://github.com/acme/payments/issues/123",
                                "updatedAt": "2026-08-30T10:00:00Z",
                                "lastEditedAt": None,
                                "comments": connection(
                                    [
                                        {
                                            "fullDatabaseId": "42",
                                            "author": {"login": "maintainer"},
                                            "createdAt": "2026-08-30T10:00:00Z",
                                            "updatedAt": "2026-08-30T10:00:00Z",
                                            "lastEditedAt": None,
                                            "body": "Survive a timeout.",
                                            "url": "https://github.com/acme/payments/issues/123#issuecomment-42",
                                        }
                                    ],
                                    1,
                                    False,
                                ),
                            }
                        ],
                        1,
                        False,
                    ),
                    "reviews": connection(
                        [
                            {
                                "fullDatabaseId": "900",
                                "author": {"login": "reviewer"},
                                "state": "COMMENTED",
                                "body": "summary",
                                "submittedAt": "2026-09-01T09:00:00Z",
                                "updatedAt": "2026-09-01T09:00:00Z",
                                "lastEditedAt": None,
                                "commit": {"oid": "a" * 40},
                                "url": "https://github.com/acme/payments/pull/7#pullrequestreview-900",
                            }
                        ],
                        1,
                        False,
                    ),
                    "reviewThreads": connection(
                        [
                            {
                                "id": "PRRT_1",
                                "isResolved": False,
                                "isOutdated": False,
                                "path": "src/retry.ts",
                                "line": 18,
                                "originalLine": 18,
                                "diffSide": "RIGHT",
                                "comments": connection(
                                    [
                                        {
                                            "fullDatabaseId": "5000",
                                            "author": {"login": "reviewer"},
                                            "body": "finding",
                                            "createdAt": "2026-09-01T09:00:00Z",
                                            "updatedAt": "2026-09-01T09:00:00Z",
                                            "lastEditedAt": None,
                                            "replyTo": None,
                                            "pullRequestReview": {"fullDatabaseId": "900"},
                                            "url": "u",
                                        }
                                    ],
                                    1,
                                    False,
                                ),
                            }
                        ],
                        1,
                        False,
                    ),
                    "comments": connection([], 0, False, None),
                },
            }
        }
    }
