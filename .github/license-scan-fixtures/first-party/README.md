<!--
SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
SPDX-License-Identifier: Apache-2.0
-->

# License scan self-test fixture (first-party only)

Scanned by the opt-in `license-scan-pulse` self-test lane in `ci.yml`. It holds only NVIDIA-authored
content and no third-party packages, so the expected verdict is `ALLOW` with nothing to review, and
the decision never needs nSpect. Do not add third-party code or dependency manifests here.
