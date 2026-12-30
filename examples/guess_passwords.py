"""Tries to log in 40 times, and counts how many guesses the API really checked.

Run it against your own API only: uv run python examples/guess_passwords.py 8001
"""

import sys
from collections import Counter

import httpx2

port = sys.argv[1] if len(sys.argv) > 1 else "8000"
answers: Counter[int] = Counter()
for number in range(40):
    # A new connection each time, so that the processes take turns.
    response = httpx2.post(
        f"http://127.0.0.1:{port}/auth/token",
        data={"username": "guess@example.com", "password": f"guess-{number}"},
    )
    answers[response.status_code] += 1

print(f"{answers[401]} guesses were checked, {answers[429]} were refused")
