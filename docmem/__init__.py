"""docmem: index local documents into Lance tables written by nanolance, keeping only vectors and provenance
(file:// URI, byte offset, length, line, SHA-256), never the text; answer questions by reading the
cited byte ranges back from the files."""

from . import egress

if not egress.starts_the_runner():
    egress.install_from_env()

__version__ = "0.2.0"
PROTOCOL = 1
