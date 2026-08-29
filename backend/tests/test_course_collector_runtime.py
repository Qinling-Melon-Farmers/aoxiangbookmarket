"""执行采集器纯函数钩子，覆盖 DOM fixture、nonce 和登录失效。"""

import subprocess
from pathlib import Path


def test_collector_runtime_fixtures():
    script = (
        Path(__file__).parents[2]
        / "scripts"
        / "course-crawler"
        / "tests"
        / "collector-runtime.test.js"
    )
    result = subprocess.run(
        ["node", str(script)],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    assert result.returncode == 0, result.stderr
    assert "collector runtime fixtures passed" in result.stdout
