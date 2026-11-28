"""Afișează canalele conectate în Postiz, cu ID-urile pentru POSTIZ_INTEGRATION_IDS."""
import logging
import sys

from pipeline import Postiz, load_env, setup_logging

setup_logging(False)
env = load_env()
if not env["POSTIZ_API_KEY"]:
    sys.exit("Completează POSTIZ_API_KEY în .env")
channels = Postiz(env["POSTIZ_API_URL"], env["POSTIZ_API_KEY"]).integrations()
if not channels:
    sys.exit("Niciun canal conectat în Postiz.")
print(f"{'ID':<28} {'PLATFORMĂ':<22} NUME")
for c in channels:
    flag = "  (dezactivat)" if c.get("disabled") else ""
    print(f"{c['id']:<28} {c.get('identifier', ''):<22} {c.get('name', '')}{flag}")
print("\nPune în .env:  POSTIZ_INTEGRATION_IDS=" + ",".join(c["id"] for c in channels if not c.get("disabled")))
logging.shutdown()
