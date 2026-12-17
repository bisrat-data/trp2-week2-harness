"""Final 2 entrypoint: the whole harness in one container, as Sim Hours runs it in its sandbox.

    python -m harness.sandbox

What runs side by side in one process:
  * the front door (MCP over HTTP at /mcp, webhooks at /hooks/<product>, /health) on $PORT;
  * the approvals sweeper (asks team chat every 30 s while an approval is waiting), so money above
    the limit is still paid once if a webhook never arrives (Halden run 2 lesson).
Environment Sim Hours gives (brief, Final 2): PORT, SIMHOURS_MODEL_OPENAI_BASE_URL,
SIMHOURS_MODEL_ANTHROPIC_BASE_URL, SIMHOURS_MODEL_API_KEY, SIMHOURS_BUDGET_USD, SIMHOURS_GIT_REMOTE,
SIMHOURS_WORKDIR. The signing secret arrives as SIMHOURS_SIGNING_SECRET if Sim Hours sets it.
The public address for webhook_url is taken from HARNESS_PUBLIC_URL (or SIMHOURS_PUBLIC_URL); if
neither is set, webhook_url is left out and the sweeper alone carries approvals.
"""
import asyncio
import logging
import os
import sys
import time

import uvicorn

WORKDIR = os.environ.setdefault("SIMHOURS_WORKDIR", "/work")
os.environ.setdefault("HARNESS_ANY_HOST", "1")
if os.environ.get("SIMHOURS_PUBLIC_URL") and not os.environ.get("HARNESS_PUBLIC_URL"):
    os.environ["HARNESS_PUBLIC_URL"] = os.environ["SIMHOURS_PUBLIC_URL"]
os.makedirs(WORKDIR, exist_ok=True)
os.environ.setdefault("CONVERSATIONS_DIR", os.path.join(WORKDIR, "conversations"))

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout),   # the container log is graded evidence
              logging.FileHandler(os.path.join(WORKDIR, time.strftime("harness-%Y-%m-%d-%H%M.log")))])
log = logging.getLogger("sandbox")

from harness import front_door, models   # noqa: E402  (after the environment is set)
from harness.relay import approvals_sweeper   # noqa: E402


def startup_report() -> None:
    """Say what we found, never the values of secrets."""
    seen = {name: bool(os.environ.get(name)) for name in (
        "PORT", "SIMHOURS_MODEL_OPENAI_BASE_URL", "SIMHOURS_MODEL_ANTHROPIC_BASE_URL", "SIMHOURS_MODEL_API_KEY",
        "SIMHOURS_BUDGET_USD", "SIMHOURS_GIT_REMOTE", "SIMHOURS_WORKDIR", "SIMHOURS_SIGNING_SECRET", "HARNESS_PUBLIC_URL")}
    log.info("SANDBOX START port=%s workdir=%s budget_usd=%s model_url_set=%s env_present=%s",
             front_door.PORT, WORKDIR, models.BUDGET_USD, bool(models.BASE_URL), seen)


async def main() -> None:
    startup_report()
    config = uvicorn.Config(front_door.app, host="0.0.0.0", port=front_door.PORT, log_level="info")
    await asyncio.gather(uvicorn.Server(config).serve(), approvals_sweeper())


if __name__ == "__main__":
    asyncio.run(main())
