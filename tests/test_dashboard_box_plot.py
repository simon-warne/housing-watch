"""Rendering uses the same published percentile pair for the scale and the whiskers."""

import shutil
import subprocess

import pytest

from research.analysis import dashboard


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_box_plot_scale_and_whisker_pair():
    subprocess.run(
        [
            "node",
            "-e",
            """
        const assert = require("node:assert/strict");
        const d = require(process.argv[1]);
        const cell = {p10: 0, p25: 2, median: 4, p75: 8, p90: 97};
        assert.equal(d.axisMax([cell, {median: 25}]), 100);
        assert.equal(d.hasWhiskers(cell), true);
        for (const partial of [{...cell, p10: null}, {...cell, p90: null}, {median: 4}]) {
          assert.equal(d.hasWhiskers(partial), false);
          assert.equal(d.axisMax([partial, {median: 25}]), 25);
        }
    """,
            str(dashboard.JS),
        ],
        check=True,
    )
