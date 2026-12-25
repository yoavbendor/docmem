"""The old name of ``docmem.egress.isolate``."""

import sys

from docmem.egress import isolate

if __name__ == "__main__":
    sys.exit(isolate.main())
sys.modules[__name__] = isolate
