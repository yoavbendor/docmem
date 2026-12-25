"""The old name of ``docmem.egress.policy``."""

import sys

from docmem.egress import policy

sys.modules[__name__] = policy
