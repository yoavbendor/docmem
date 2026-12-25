"""The old name of ``docmem.egress.guard``."""

import sys

from docmem.egress import guard

sys.modules[__name__] = guard
