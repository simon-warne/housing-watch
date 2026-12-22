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


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_annual_chart_uses_latest_period_and_preserves_every_observation():
    subprocess.run(
        [
            "node",
            "-e",
            """
            const assert = require("node:assert/strict");
            const d = require(process.argv[1]);
            const archive = [{year:"2020", p10:0, p25:5, median:10, p75:20, p90:97},
                             {year:"2022", median:null, n:4}];
            const early = {end:"2020-03-01",avg:800};
            const last = {end:"2020-10-12",avg:0};
            const only = {end:"2018-12-01",avg:177};
            const conflict = {end:"2021-12-31",avg:null};
            const {rows,max} = d.annualChart(archive, [last,only,early,conflict]);
            assert.deepEqual(rows.map(r=>r.year), ["2018","2020","2021","2022"]);
            assert.equal(rows[1].leader, archive[0]);
            assert.deepEqual(rows[1].periods, [last,early]);
            assert.equal(rows[1].periods[0].avg, 0);
            assert.equal(rows[2].periods[0].avg, null);
            assert.deepEqual(rows[3].periods, []);
            assert.equal(max,200);
            assert.equal(d.annualChart(archive, []).max,100);
            assert.equal(d.annualChart([], [only]).max,200);
            assert.equal(d.annualChart([archive[1]], [conflict]).max, null);
            assert.equal(d.annualChart([], [last]).max, 1);
            """,
            str(dashboard.JS),
        ],
        check=True,
    )
