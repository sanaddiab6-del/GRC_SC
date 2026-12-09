"""Shared helpers for tenancy tests (test DB only)."""

from __future__ import annotations

import uuid

from iam.models import Folder, User


def make_user(prefix: str = "user") -> User:
    return User.objects.create_user(email=f"{prefix}-{uuid.uuid4().hex[:8]}@example.test")


def make_folder(name: str, parent: Folder | None = None) -> Folder:
    return Folder.objects.create(
        name=name,
        parent_folder=parent or Folder.get_root_folder(),
        content_type=Folder.ContentType.DOMAIN,
        create_iam_groups=False,
    )
