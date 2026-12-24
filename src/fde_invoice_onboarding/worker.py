"""Send approved invoices to the mock network every few seconds, including repeats."""

import time

from .app import get_workflow


def main() -> None:
    flow = get_workflow()
    while True:
        flow.deliver_due()
        time.sleep(10)


if __name__ == "__main__":
    main()
