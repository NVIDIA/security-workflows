# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""First-party file for the license scan self-test: no third-party code, imports or packages."""


def greeting(name: str) -> str:
    return f"security-workflows license scan self-test: hello, {name}"
