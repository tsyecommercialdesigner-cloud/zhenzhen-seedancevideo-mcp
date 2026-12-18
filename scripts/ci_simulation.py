"""Synthetic historical GitHub responses for isolated maintenance tests only."""


def historical_proof(repository, tag, sha, files, matrix_digest) -> dict:
    return dict(
        artifact_id=93,
        matrix_sha256=matrix_digest,
        schema=4,
        repository=repository,
        tag=tag,
        sha=sha,
        version=tag[1:],
        maintenance_version=tag[1:],
        workflow_sha="b" * 40,
        run_id=20,
        attempt=1,
        regression_job=42,
        files=files,
        main=dict(
            branch="main",
            workflow_id=1,
            workflow=f"{repository}/.github/workflows/pr-checks.yml@refs/pull/7/merge",
            job_id=2,
            run_id=10,
            attempt=1,
            sha=sha,
            head_branch="dev",
            event="pull_request",
            candidate="c" * 40,
            workflow_sha="c" * 40,
            source="e" * 40,
            baseline="d" * 40,
            tree="f" * 40,
            report_sha256="e" * 64,
            integration=["b" * 64],
            toolchain=dict(uv="0.12.9", python="3.12.14", project_env=True, managed_base=True),
            scope="regular",
            inputs=dict.fromkeys(
                (
                    "uv.lock",
                    "pyproject.toml",
                    ".python-version",
                    "scripts",
                    ".github",
                    "src",
                    "maintenance",
                    "tests",
                ),
                "f" * 40,
            ),
            counts={
                k: dict(selected=1, executed=1, passed=1, failed=0, skipped=0, discovered=1)
                for k in ("contract", "integration")
            },
            members=[dict(sha="e" * 40, number=7, ref="dev")],
            landings=[sha],
        ),
    )


def simulated_proof(repository, tag, sha, files, matrix_digest):
    p = historical_proof(repository, tag, sha, files, matrix_digest)
    r = p["main"]
    for k in (
        "branch",
        "sha",
        "head_branch",
        "source",
        "baseline",
        "report_sha256",
        "integration",
        "toolchain",
        "members",
        "landings",
    ):
        del r[k]
    r.update(
        schema=1,
        repository=repository,
        repository_id=100,
        pr=7,
        workflow=".github/workflows/ci.yml",
        job="gate",
        app_id=15368,
        merged=sha,
        conclusion="success",
        reason="regular",
        head=dict(ref="dev", repo=repository, sha="e" * 40),
        base=dict(ref="main", repo=repository, sha="d" * 40),
        tools=dict(python="3.12.14", uv="0.12.9"),
        artifact=dict(id=1, archive="sha256:" + "a" * 64, sha256="b" * 64),
    )
    for group in r["counts"].values():
        group["conclusion"] = "success"
    return dict(p, schema=5, quality_run_id=10, notes_sha256="d" * 64)


def regression_fields(proof):
    import ci_acceptance as acceptance

    return dict(
        schema=2,
        workflow=f"{proof['repository']}/.github/workflows/release.yml@refs/heads/main",
        event="workflow_dispatch",
        target="main",
        source=proof["sha"],
        python="3.12.14",
        uv="uv 0.12.9",
        omitted=[],
        steps=[dict(name=name, exit=0) for name in acceptance.REGRESSION_STEPS],
        **{
            name: dict(
                version=proof["version"],
                builder=["hatchling==1.33.0"],
                lock=acceptance.lock_digest(proof, path),
            )
            for name, path in (("service", "uv.lock"), ("maintenance", "maintenance/uv.lock"))
        },
    )
