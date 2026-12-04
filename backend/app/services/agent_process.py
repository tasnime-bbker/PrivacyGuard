from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
from pathlib import Path
from typing import Callable


async def _stop_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        if os.name == "nt":
            await asyncio.to_thread(
                subprocess.run, ["taskkill", "/pid", str(process.pid), "/t", "/f"],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=2,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    if process.poll() is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass
    try:
        await asyncio.to_thread(process.wait, 1)
    except subprocess.TimeoutExpired:
        pass


async def run_agent_process(
    command: list[str],
    root: Path,
    environment: dict[str, str],
    timeout: float | None,
    progress_file: Path,
    on_progress: Callable[[dict], None] | None,
    agent_name: str,
    stop_file: Path | None = None,
) -> subprocess.CompletedProcess | None:
    if timeout is not None and timeout <= 0:
        raise TimeoutError
    process = None
    try:
        async with asyncio.timeout(timeout):
            with progress_file.with_suffix(".log").open("wb") as log_file:
                process = subprocess.Popen(
                    command,
                    cwd=str(root),
                    env=environment,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    start_new_session=os.name != "nt",
                )
            last_progress = None
            while (return_code := process.poll()) is None:
                try:
                    progress = json.loads(progress_file.read_text(encoding="utf-8"))
                    if progress != last_progress and on_progress:
                        on_progress({**progress, "agent": agent_name, "state": progress.get("phase", "running")})
                    last_progress = progress
                except (OSError, json.JSONDecodeError):
                    pass
                await asyncio.sleep(0.25)
            return subprocess.CompletedProcess(command, return_code)
    except asyncio.CancelledError:
        if process is not None and process.poll() is None and stop_file is not None:
            try:
                stop_file.touch()
                await asyncio.to_thread(process.wait, 12)
            except (OSError, subprocess.TimeoutExpired):
                pass
        raise
    except TimeoutError:
        raise
    except (OSError, subprocess.SubprocessError):
        return None
    finally:
        if process is not None:
            await _stop_process(process)
