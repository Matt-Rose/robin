"""The guard as people run it: a plain script, in a real repository. Invented terms."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).parents[2] / "hygiene" / "repo_guard.py"
TERM = "Zanzibarra"
# None of the developer's own settings, and above all not the real list.
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "ROBIN_"))} | {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "TZ": "UTC",
}
# An invented place. This way of writing it needs no list of timezones.
ELSEWHERE = "XXX-05:30"


class Repo:
    def __init__(self, folder: Path) -> None:
        self.at = folder / "clone"
        self.terms = folder / "terms"
        self.terms.write_text(f"{TERM}\n")
        self.git("init", "-q", "--bare", str(folder / "public"), where=folder)
        self.git("clone", "-q", str(folder / "public"), str(self.at), where=folder)
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "test@example.invalid")

    def git(self, *args: str, where: Path | None = None, **env: str) -> None:
        subprocess.run(
            ["git", *args],
            cwd=where or self.at,
            env=ENV | env,
            check=True,
            capture_output=True,
        )

    def commit(self, name: str, text: str, message: str = "Change") -> None:
        (self.at / name).write_text(text)
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)

    def guard(self, *args: str) -> tuple[int, str]:
        done = subprocess.run(
            [sys.executable, "-I", str(GUARD), *args],
            cwd=self.at,
            env=ENV,
            capture_output=True,
            text=True,
        )
        assert TERM.lower() not in (done.stdout + done.stderr).lower()
        return done.returncode, done.stdout + done.stderr

    def outgoing(self) -> tuple[int, str]:
        return self.guard("--strict", "--terms", str(self.terms), "--outgoing")


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def test_outgoing_catches_a_term_that_a_later_commit_removed(repo: Repo) -> None:
    repo.commit("a.md", f"x\n{TERM}\n")
    repo.commit("a.md", "clean\n")
    code, said = repo.outgoing()
    assert code == 1 and "a.md:2: private term #1" in said
    assert repo.guard("--terms", str(repo.terms), "--all")[0] == 0, "it's gone here"


def test_outgoing_catches_names_and_messages(repo: Repo) -> None:
    repo.commit(f"{TERM}.md", "clean")
    assert "[redacted].md: private term #1 in the name" in repo.outgoing()[1]
    repo.commit("b.md", "clean", message=f"Subject\n\nFor {TERM}.")
    assert "message:3: private term #1" in repo.outgoing()[1]


def test_outgoing_is_only_what_has_not_been_pushed(repo: Repo) -> None:
    repo.commit("a.md", TERM)
    repo.git("push", "-q", "origin", "HEAD")
    repo.commit("b.md", "clean")
    assert repo.outgoing()[0] == 0
    code, said = repo.guard("--strict", "--terms", str(repo.terms), "--history")
    assert code == 1 and "a.md:1" in said


def test_outgoing_catches_a_time_that_says_where_somebody_is(repo: Repo) -> None:
    repo.commit("a.md", "clean")
    assert repo.outgoing()[0] == 0
    repo.git("commit", "-q", "--allow-empty", "-m", "Elsewhere", TZ=ELSEWHERE)
    repo.commit("b.md", "clean")
    code, said = repo.outgoing()
    assert code == 1 and "1 not in UTC" in said
    assert "0530" not in said and "05:30" not in said
    assert repo.guard("--outgoing")[0] == 1, "without a list too"


def test_a_rebase_elsewhere_changes_only_one_of_the_two_times(repo: Repo) -> None:
    repo.commit("a.md", "clean")
    repo.git("push", "-q", "origin", "HEAD")
    repo.commit("b.md", "clean")
    repo.git("rebase", "-q", "--force-rebase", "@{upstream}", TZ=ELSEWHERE)
    assert repo.outgoing()[0] == 1


def test_what_it_says_to_do_about_a_time_works(repo: Repo) -> None:
    repo.commit("a.md", "clean")
    repo.git("push", "-q", "origin", "HEAD")
    repo.git("commit", "-q", "--allow-empty", "-m", "Elsewhere", TZ=ELSEWHERE)
    (repo.at / "b.md").write_text("clean")
    repo.git("add", "b.md")
    repo.git("commit", "-q", "-m", "Elsewhere too", TZ=ELSEWHERE)
    said = repo.outgoing()[1]
    zone, git, *rest = said.strip().splitlines()[-1].split()
    assert (zone, git) == ("TZ=UTC", "git")
    repo.git(*rest)
    assert repo.outgoing()[0] == 0 and (repo.at / "b.md").exists()


def test_a_time_that_is_already_pushed_stops_nobody(repo: Repo) -> None:
    repo.git("commit", "-q", "--allow-empty", "-m", "Elsewhere", TZ=ELSEWHERE)
    repo.git("push", "-q", "origin", "HEAD")
    repo.commit("a.md", "clean")
    assert repo.outgoing()[0] == 0
    history = repo.guard("--strict", "--terms", str(repo.terms), "--history")
    assert history[0] == 0


def test_staged_reads_what_will_be_committed(repo: Repo) -> None:
    (repo.at / "a.md").write_text(TERM)
    repo.git("add", "a.md")
    (repo.at / "a.md").write_text("clean")
    assert repo.guard("--terms", str(repo.terms), "--staged")[0] == 1
    repo.git("add", "a.md")
    assert repo.guard("--terms", str(repo.terms), "--staged")[0] == 0


def test_all_includes_new_files_but_not_ignored_ones(repo: Repo) -> None:
    (repo.at / ".gitignore").write_text("ignored\n")
    (repo.at / "ignored").write_text(TERM)
    assert repo.guard("--terms", str(repo.terms), "--all")[0] == 0
    (repo.at / "draft").write_text(TERM)
    assert repo.guard("--terms", str(repo.terms), "--all")[0] == 1


def test_a_clone_can_remember_where_its_list_is(repo: Repo) -> None:
    repo.commit("a.md", TERM)
    assert "NOT CHECKED" in repo.guard("--outgoing")[1]
    assert repo.guard("--strict", "--outgoing")[0] == 2
    repo.git("config", "robin.privateTerms", str(repo.terms))
    assert repo.guard("--outgoing")[0] == 1


def test_the_commit_message_hook(repo: Repo) -> None:
    (repo.at / "MSG").write_text(f"Subject\n\n{TERM}\n")
    code, said = repo.guard("--terms", str(repo.terms), "--message", "MSG")
    assert code == 1 and "commit message:3" in said


def test_outside_a_repository_is_a_failure_not_a_pass(repo: Repo) -> None:
    repo.at = repo.at.parent
    assert repo.outgoing()[0] == 2
