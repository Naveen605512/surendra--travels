"""Vercel Python serverless entrypoint delegating to VoyageHandler."""

import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from server import VoyageHandler  # noqa: E402


class handler(VoyageHandler):
    """Vercel @vercel/python BaseHTTPRequestHandler entrypoint."""

    pass
