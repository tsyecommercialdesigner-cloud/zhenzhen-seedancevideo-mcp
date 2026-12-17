"""Versioned run records. Never include command output, credentials or request bodies."""

import hashlib
import json
import os
import platform
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path


def command(*args):
    return subprocess.check_output(args, text=True, encoding="utf8").strip().splitlines()[0]


class Record:
    def __init__(self, tier, event, target, base, source, *, schema=2):
        self.started = time.monotonic()
        self.data: dict = dict(
            schema=schema,
            tier=tier,
            event=event,
            target=target,
            baseline=base,
            source=source,
            steps=[],
            counts={},
            scope="unselected",
            reason="pending",
            omitted=[],
        )

    def identify(self, job_id):
        env = os.environ
        repo = env["GITHUB_REPOSITORY"]
        run = env["GITHUB_RUN_ID"]
        self.data.update(
            repository=repo,
            workflow=env["GITHUB_WORKFLOW_REF"],
            workflow_sha=env["GITHUB_WORKFLOW_SHA"],
            run_id=run,
            attempt=env["GITHUB_RUN_ATTEMPT"],
            job_id=job_id,
            link=f"https://github.com/{repo}/actions/runs/{run}/job/{job_id}",
            sha=command("git", "rev-parse", "HEAD"),
            tree=command("git", "rev-parse", "HEAD^{tree}"),
            python=platform.python_version(),
            uv=command("uv", "--version"),
            git=command("git", "--version"),
            gh=command("gh", "--version"),
            runner=env["RUNNER_OS"],
            arch=env["RUNNER_ARCH"],
            image=env["ImageOS"],
            image_version=env["ImageVersion"],
        )
        if not all(
            self.data[k]
            for k in ("workflow_sha", "workflow", "job_id", "run_id", "attempt", "image_version")
        ):
            raise ValueError("Incomplete CI identity")

    @contextmanager
    def step(self, name):
        start = time.monotonic()
        entry = {"name": name, "exit": 1}
        self.data["steps"].append(entry)
        try:
            yield
        except BaseException as exc:
            entry["exit"] = getattr(exc, "returncode", 1)
            entry["error"] = type(exc).__name__
            raise
        else:
            entry["exit"] = 0
        finally:
            entry["seconds"] = round(time.monotonic() - start, 3)

    @contextmanager
    def persist(self, path):
        try:
            yield
        except BaseException as exc:
            try:
                self.save(path, getattr(exc, "returncode", 1) or 1)
            except Exception as err:
                print("Evidence unavailable", type(err).__name__)
            raise
        else:
            self.save(path, 0)

    def save(self, path, code):
        self.data.update(exit_code=code, seconds=round(time.monotonic() - self.started, 3))
        Path(path).write_text(json.dumps(self.data, indent=2) + "\n", encoding="utf8")
        if "GITHUB_STEP_SUMMARY" in os.environ:
            with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a", encoding="utf8") as stream:
                stream.write(
                    "### Actual checks\n\n```json\n" + json.dumps(self.data, indent=2) + "\n```\n"
                )


# Historical v1 records are retained for read-only inspection.
PASSIVE_FACT_FILES = frozenset(
    {
        "README.md",
        "MANUAL.md",
        "docs/test-resource-register.json",
        "docs/verification-add-local-video-generation-service.md",
    }
)


def input_fingerprint(revision):
    listing = subprocess.check_output(["git", "ls-tree", "-r", "-z", revision])
    records = []
    for record in listing.split(b"\0"):
        if not record:
            continue
        meta, name = record.split(b"\t", 1)
        if name.decode("utf-8") not in PASSIVE_FACT_FILES:
            records.append(meta + b"\t" + name + b"\0")
    return hashlib.sha256(b"".join(records)).hexdigest()


def current_evidence():
    revision = command("git", "rev-parse", "HEAD")
    evidence = {
        "schema": 1,
        "scope": "full-windows-lint-format-tests-build",
        "source_commit": revision,
        "source_tree": command("git", "rev-parse", "HEAD^{tree}"),
        "operational_inputs_sha256": input_fingerprint("HEAD"),
        "excluded_passive_fact_files": sorted(PASSIVE_FACT_FILES),
        "workflow_ref": os.environ.get("GITHUB_WORKFLOW_REF", ""),
        "run_id": os.environ.get("GITHUB_RUN_ID", ""),
        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT", ""),
        "repository": os.environ.get("GITHUB_REPOSITORY", ""),
        "event": os.environ.get("GITHUB_EVENT_NAME", ""),
        "python": platform.python_version(),
        "uv": command("uv", "--version"),
        "git": command("git", "--version"),
        "gh": command("gh", "--version").splitlines()[0],
        "runner_os": os.environ.get("RUNNER_OS", ""),
        "runner_arch": os.environ.get("RUNNER_ARCH", ""),
        "image_os": os.environ.get("ImageOS", ""),
        "image_version": os.environ.get("ImageVersion", ""),
    }
    if any(
        not evidence[key]
        for key in (
            "workflow_ref",
            "run_id",
            "repository",
            "runner_os",
            "runner_arch",
            "image_os",
            "image_version",
        )
    ):
        raise RuntimeError("CI provenance is incomplete")
    return evidence
