# SPDX-License-Identifier: AGPL-3.0-only
"""The Console screenshot instrument refuses to write inside the repository work tree: the
screenshots show seeded fixture data and never belong in the public repository."""
import os

import console_screenshots as shots


def test_the_work_tree_and_anything_under_it_is_inside_the_repository():
    assert shots.inside_repository(shots.REPO_ROOT)
    assert shots.inside_repository(os.path.join(shots.REPO_ROOT, "shots", "new"))


def test_a_folder_elsewhere_and_a_sibling_with_the_same_prefix_are_outside(tmp_path):
    assert not shots.inside_repository(str(tmp_path))
    assert not shots.inside_repository(shots.REPO_ROOT + "-sibling")


def test_main_exits_with_the_refusal_status_and_creates_nothing_inside_the_repository():
    folder = os.path.join(shots.REPO_ROOT, "not-created-by-the-guard-test")
    status = shots.main(["--out", folder, "frame"])
    assert status == shots.EXIT_INSIDE_REPOSITORY
    assert not os.path.exists(folder)
