"""Extended, isolated release exercises."""

import asyncio

import pytest
from test_admission import intake as intake
from test_admission import request

from zhenzhen_seedance_video.artifact_files import copy_async, fingerprint

pytestmark = pytest.mark.release_only


@pytest.mark.stress
@pytest.mark.concurrency
async def test_burst_reuses_each_identity(intake):
    keys = [f"burst-{i % 8}" for i in range(256)]
    results = await asyncio.gather(*(intake.submit(key, request()) for key in keys))
    assert len({r["task_id"] for r in results}) == 8
    for key in set(keys):
        stored = await intake.find(key)
        assert all(
            r["task_id"] == stored["task_id"]
            for k, r in zip(keys, results, strict=True)
            if k == key
        )


@pytest.mark.large_file
async def test_multiblock_large_copy_preserves_source(tmp_path):
    source, target = tmp_path / "in.mp4", tmp_path / "out.mp4"
    with source.open("wb") as stream:
        for index in range(64):
            stream.write(bytes([index]) * (1024 * 1024))
        stream.write(b"tail")
    expected = fingerprint(source)
    await copy_async(source, target, expected)
    assert fingerprint(source) == expected
    assert fingerprint(target)["sha256"] == expected["sha256"]
    assert target.stat().st_size == 64 * 1024 * 1024 + 4
