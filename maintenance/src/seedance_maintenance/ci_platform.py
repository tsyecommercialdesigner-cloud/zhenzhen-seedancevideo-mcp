"""Offline scalar validators. No GitHub adapter."""

import re


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(value):
    require(isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value), "Expected full commit")
    return value


def one(rows):
    require(len(rows) == 1, "Expected one matching record")
    return rows[0]
