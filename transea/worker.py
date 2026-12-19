"""Standalone durable queue worker. Run with python -m transea.worker."""
from argparse import ArgumentParser
import logging
from threading import Event

from .jobs import run_loop
from .store import initialize

if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--kind', choices=('simulation', 'message', 'media'))
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    initialize()
    stop = Event()
    try:
        run_loop(stop, kind=args.kind)
    except KeyboardInterrupt:
        stop.set()
