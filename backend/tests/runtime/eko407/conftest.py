"""EKO-4-07 carriers: EKO-4-02's (the shipped `create_app()` on real PostgreSQL 18 and the local
OIDC stub, a real session per synthetic staff member, the application's clock the test's), bound
here by name. Every value is synthetic (ADR-0005).
"""

from tests.runtime.eko402 import conftest as eko402

pg = eko402.pg
clean = eko402.clean
stub = eko402.stub
clock = eko402.clock
make_app = eko402.make_app
browser_for = eko402.browser_for
clean_customers = eko402.clean_customers
crm = eko402.crm
