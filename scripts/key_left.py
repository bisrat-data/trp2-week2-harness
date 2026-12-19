"""Print how many USD the tutors' key may still spend before its total reaches the given stop. Never prints the key."""
import json
import os
import sys
import urllib.request

stop = float(sys.argv[1])
try:
    ask = urllib.request.Request("https://openrouter.ai/api/v1/key", headers={"Authorization": f"Bearer {os.environ['TUTOR_API_KEY']}"})
    spent = float(json.load(urllib.request.urlopen(ask, timeout=20))["data"]["usage"])
    print(round(max(0.0, stop - spent), 4))
except Exception as exc:
    print(f"could not read what the key has spent ({type(exc).__name__}); using 2.00", file=sys.stderr)
    print("2.00")
