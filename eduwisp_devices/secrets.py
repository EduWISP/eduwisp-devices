# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (C) 2026 Michele Salerno e i contributori di EduWISP
"""Compatibilità: i segreti dei dispositivi vivono ora nel modulo di base condiviso
eduwisp_users.secrets (ADR-0031, separazione famiglia/scuola). Questo file resta per non
rompere gli import esistenti e va considerato deprecato."""

from eduwisp_users.secrets import check_secret, hash_secret, new_secret

__all__ = ["check_secret", "hash_secret", "new_secret"]
