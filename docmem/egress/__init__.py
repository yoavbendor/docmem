"""Egress control: one policy file decides which hosts, ports and programs a docmem process may use. Standard library
only, so it can load before anything else, also before docmem's dependencies are installed.

Three levels, from lightest to strongest:

1. ``check_url(url, role)`` at configuration time: a configured endpoint outside the policy fails at
   startup.
2. The in-process guard (``install_from_env``), loaded by ``import docmem`` when
   ``DOCMEM_EGRESS_POLICY`` is set: every Python-level DNS lookup, connection, bind, subprocess and
   http.client request is checked.
3. ``python -m docmem.egress.isolate``: the program runs in a network namespace with only loopback;
   its single way out is an allowlisting proxy, which also covers native code and child programs.

Until December 2026 this was the package ``cognee_egress`` with ``COGNEE_EGRESS_POLICY`` and ``COGNEE_EGRESS_PHASE``.
Those names still work. See docs/egress.md.
"""

from .guard import EgressDenied, active_policy, check_url, install, install_from_env, starts_the_runner
from .policy import EgressPolicy, PolicyError, load_policy

__all__ = [
    "EgressDenied",
    "EgressPolicy",
    "PolicyError",
    "active_policy",
    "check_url",
    "install",
    "install_from_env",
    "load_policy",
    "starts_the_runner",
]
