"""Isolation contract for the dedicated runner. No workstation policy fallback."""

import os
import re
import subprocess
from contextlib import contextmanager
from queue import Empty, Queue
from threading import Thread

from ci_platform import require


def dedicated(env):
    require(
        all(
            env.get(k) == v
            for k, v in {
                "CANDIDATE_RUNNER_ENVIRONMENT": "github-hosted",
                "RUNNER_OS": "Windows",
                "RUNNER_ARCH": "X64",
                "GITHUB_ACTIONS": "true",
                "SEEDANCE_WFP_PROBE": "authorized",
            }.items()
        ),
        "Dedicated authorized Windows runner required",
    )


@contextmanager
def session(binary, name, sid):
    dedicated(os.environ)
    require(
        re.fullmatch("scnet_[0-9a-f]{12}", name) and re.fullmatch("S-1-5-21-[0-9-]+", sid),
        "Disposable identity required",
    )
    with subprocess.Popen(
        [binary, name, sid],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    ) as proc:
        assert proc.stdout and proc.stdin
        stream = proc.stdin
        queue = Queue()

        def receive(source):
            for line in source:
                queue.put(line.strip())
            queue.put("closed")

        reader = Thread(target=receive, args=(proc.stdout,), daemon=True)
        reader.start()

        def check(first=False):
            require(proc.poll() is None, "WFP session lost")
            try:
                if not first:
                    stream.write("check\n")
                    stream.flush()
                require(queue.get(timeout=10) == "active", "WFP policy missing")
            except (Empty, OSError):
                raise ValueError("WFP probe unavailable") from None

        try:
            check(True)
            yield check
        finally:
            try:
                if proc.poll() is None:
                    stream.write("stop\n")
                    stream.flush()
                require(proc.wait(timeout=10) == 0, "WFP release unverified")
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
                reader.join(timeout=5)


def validate_controls(controls):
    """Require positive and negative controls, independently for parent and child."""
    require(
        isinstance(controls, dict) and set(controls) == {"ipv4", "ipv6", "proxy"},
        "Incomplete controls",
    )
    require(
        controls["proxy"] == ["forward", "deny", "deny", "deny"] and controls["ipv4"] != "no_route",
        "Missing positive control",
    )
    for family in ("ipv4", "ipv6"):
        data = controls[family]
        if family == "ipv6" and data in (
            {"route_table": "absent", "socket": "network_unreachable"},
            {"adapter": "disabled", "socket": "family_unavailable"},
        ):
            continue
        require(isinstance(data, dict) and set(data) == {"tcp", "udp"}, "Missing protocol")
        assert isinstance(data, dict)
        for peers in data.values():
            require(
                isinstance(peers, dict) and set(peers) == {"parent", "child"}, "Missing descendant"
            )
            for states in peers.values():
                require(
                    isinstance(states, list)
                    and len(states) == 5
                    and states[0] in ("reachable", "prior_policy_denied")
                    and states[1:] == ["policy_denied"] * 4,
                    "Ineffective isolation",
                )


def cleanup(driver, release=None):
    failures = []

    def attempt(name, action):
        try:
            if action() is False:
                raise ValueError
            return True
        except BaseException:
            failures.append(name)
            return False

    stopped = attempt("stop_tree", driver.stop_tree)
    attempt("close_proxy", driver.close_proxy)
    if stopped:
        if attempt("release", release or driver.release):
            attempt("remove_identity", driver.remove_identity)
    attempt("rescan", driver.rescan)
    if failures:
        attempt("quarantine", driver.quarantine)
        raise ValueError("Isolation cleanup unverified: " + ",".join(failures)) from None


@contextmanager
def isolated_case(driver):
    """Driver owns the privileged session. Never release it before the member tree exits."""
    try:
        driver.create_identity()
        driver.baseline()
        driver.install()
        driver.check()
        driver.verify_online()
        with watchdog(driver):
            yield driver
        driver.check()
    finally:
        cleanup(driver)


@contextmanager
def offline(driver):
    driver.check()
    driver.drain()
    driver.disable_forwarding()
    driver.check()
    driver.control("before")
    with driver.monitor():
        yield
        driver.check()
        driver.control("after")
    attempts = driver.external_attempts()
    require(
        driver.continuous() is True and type(attempts) is int and attempts == 0,
        "Offline boundary failed",
    )
    validate_controls(driver.controls())


def measure(samples, identity, executable):
    """Reduce independent observations without storing process identifiers or paths."""
    require(identity and executable and len(samples) == 5, "Missing control target")
    result: dict = {"proxy": []}
    target = samples[0]["destination"]
    require(target, "Missing controlled endpoint")
    for phase, sample in zip(
        ("before_policy", "proxy_only", "offline", "during", "restored"), samples, strict=True
    ):
        require(
            sample["phase"] == phase
            and sample["destination"] == target
            and sample["identity"] == identity
            and sample["binary"] == executable
            and all(
                type(sample[k]) is int and sample[k] > 0 for k in ("parent", "child", "child_of")
            )
            and sample["parent"] != sample["child"]
            and sample["child_of"] == sample["parent"]
            and sample["child_identity"] == identity
            and sample["child_binary"] == executable
            and sample["independent"] is True,
            "Mismatched controls",
        )
        if phase != "before_policy":
            result["proxy"].append(sample["proxy"])
        for family in ("ipv4", "ipv6"):
            row = sample[family]
            if family == "ipv6" and "tcp" not in row:
                require(result.setdefault(family, row) == row, "Address family drift")
                continue
            for proto in ("tcp", "udp"):
                for actor in ("parent", "child"):
                    outcome = row[proto][actor]
                    chain = (
                        result.setdefault(family, {}).setdefault(proto, {}).setdefault(actor, [])
                    )
                    if phase == "before_policy":
                        require(outcome in ("echo", "prior_policy_denied"), "No baseline")
                        chain.append("reachable" if outcome == "echo" else outcome)
                    else:
                        require(
                            outcome == "policy_denied" and sample["filter_match"] is True,
                            "Missing correlated denial",
                        )
                        chain.append(outcome)
    validate_controls(result)
    return result


@contextmanager
def probe(platform, binary, env):
    """Runner supplies an identity, process supervision and independent observations."""
    dedicated(env)
    require(
        platform.elevated() is True and platform.disposable() is True, "Probe privileges missing"
    )
    from contextlib import ExitStack

    # Keep the session reachable on the quarantined platform if the tree survives.
    platform.guard_stack = ExitStack()
    try:
        name, sid = platform.create_identity()
        require(platform.restricted(sid) is True, "Expected restricted identity")
        initial = platform.sample("before_policy")
        check = platform.guard_stack.enter_context(session(binary, name, sid))
        samples = [initial]
        for phase in ("proxy_only", "offline", "during", "restored"):
            check()
            platform.drain()
            platform.switch(phase)
            samples.append(platform.sample(phase))
            check()
        yield measure(samples, sid, platform.binary_digest())
    finally:
        cleanup(platform, platform.guard_stack.close)


@contextmanager
def watchdog(driver, period=0.5):
    """Keep checking the policy while a blocking member command is in progress."""
    from threading import Event

    stop = Event()
    failed = Event()

    def poll():
        while not stop.wait(period):
            try:
                driver.check()
            except BaseException:
                failed.set()
                try:
                    driver.stop_tree()
                except BaseException:
                    driver.quarantine()
                return

    thread = Thread(target=poll, daemon=True)
    thread.start()
    try:
        yield
    finally:
        stop.set()
        thread.join(timeout=12)
        if thread.is_alive():
            driver.quarantine()
            raise ValueError("Unresponsive observer")
        require(not failed.is_set(), "Lost policy observation")
