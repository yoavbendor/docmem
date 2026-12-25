"""The old name of ``docmem.egress.gateway``."""

import sys

from docmem.egress import gateway

if __name__ == "__main__":
    sys.exit(gateway.main())
sys.modules[__name__] = gateway
