"""Test the generated Grafana contract, including each expanded workload row."""

import json
import pathlib
import unittest


class OverviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        repo = pathlib.Path(__file__).resolve().parents[2]
        path = (
            repo
            / "gitops/clusters/homelab/apps/photo-enrichment/knowledge-index-dashboard.yaml"
        )
        cls.top = json.loads(path.read_text().split("  knowledge-index.json: |")[1])[
            "panels"
        ]
        cls.all = {p["id"]: p for row in cls.top for p in [row, *row.get("panels", [])]}

    def test_all_original_panels_preserved_with_distinct_new_ids(self):
        self.assertEqual(self.top[0]["id"], 9100)
        self.assertEqual(self.all[301]["type"], "row")
        self.assertNotIn(9164, self.all, "Household video already has its native workload row")
        self.assertIn(247, self.all)
        self.assertIn(274, self.all)
        self.assertEqual(
            len(self.all), sum(1 + len(p.get("panels", [])) for p in self.top)
        )

    def test_mini_rows_have_six_stats_two_graphs_and_independent_scopes(self):
        rows = [p for p in self.top if p["type"] == "row" and 9140 <= p["id"] < 9700]
        self.assertGreaterEqual(len(rows), 10)
        for row in rows:
            cards = [self.all[row["id"] + i] for i in range(1, 9)]
            self.assertEqual(
                [p["type"] for p in cards], ["stat"] * 6 + ["timeseries"] * 2
            )
            self.assertEqual(
                [p["gridPos"]["x"] for p in cards[:6]], [0, 4, 8, 12, 16, 20]
            )
            self.assertTrue(
                all(
                    "$photo_stage" not in t["expr"] for p in cards for t in p["targets"]
                )
            )
            self.assertTrue(all(t["instant"] for p in cards[:6] for t in p["targets"]))
            self.assertTrue(
                all(
                    "vector(-1)" not in t["expr"]
                    for p in cards[6:]
                    for t in p["targets"]
                )
            )

    def test_primary_sections_match_the_open_photo_reference(self):
        reference = [self.all[i] for i in (248,249,250,251,252,253,273,274)]
        rows = [p for p in self.top if p["id"] == 9100 or 9140 <= p["id"] < 9700 and p["type"] == "row"]
        self.assertTrue(any("Downstream action backfill" in p["title"] for p in rows))
        for row in rows:
            with self.subTest(row=row["title"]):
                self.assertFalse(row["collapsed"])
                self.assertFalse(row["panels"])
                idx = self.top.index(row)
                for i, (actual, origin) in enumerate(zip(self.top[idx+1:idx+9], reference)):
                    self.assertEqual(actual["title"], origin["title"].split(" (")[0] if i == 6 else origin["title"])
                    for axis in ("w", "h", "x"):
                        self.assertEqual(actual["gridPos"][axis], origin["gridPos"][axis])
                    self.assertEqual(actual["gridPos"]["y"] - row["gridPos"]["y"],
                                     origin["gridPos"]["y"] - self.all[247]["gridPos"]["y"])
                    self.assertEqual(actual["options"], origin["options"])
                self.assertEqual(self.top[idx+6]["fieldConfig"]["defaults"]["thresholds"],
                                 reference[5]["fieldConfig"]["defaults"]["thresholds"])
        by_backend = self.all[9147]["targets"]
        self.assertTrue(any("remote_cold_unique_sources_per_second" in t["expr"] for t in by_backend))
        self.assertTrue(any("cold_unique_sources_per_second" in t["expr"] for t in by_backend))
        self.assertIn("All workers", self.all[9256]["targets"][0]["legendFormat"])

    def test_utilization_uses_physical_host_device_scope_and_fresh_mac_samples(self):
        panel = self.all[9108]
        cpu, rtx, mac_cpu, mac_gpu = [t["expr"] for t in panel["targets"]]
        self.assertIn('job="proxmox-node-exporter"', cpu)
        self.assertIn('Hostname="k3s-vm-pumped-piglet-gpu"', rtx)
        for q in (mac_cpu, mac_gpu):
            self.assertIn("enrichment_report_timestamp_seconds", q)
            self.assertNotIn("or vector(0)", q)
        self.assertIn(
            "photo_geometry_fleet_unique_eligible_source_versions",
            self.all[9101]["targets"][0]["expr"],
        )

    def test_photo_input_read_time_and_observation_duration_are_distinct(self):
        targets = {t["legendFormat"]: t["expr"] for t in self.all[9113]["targets"]}
        for label, metric in (
            ("Reading inputs · % of measured worker time", "photo_geometry_source_read_fraction"),
            ("Input read · summed worker s", "photo_geometry_source_read_window_seconds"),
            ("Observation window · s", "photo_geometry_rate_window_seconds"),
            ("Workers with unknown status", "photo_geometry_worker_status_unknown"),
        ):
            self.assertIn(metric, targets[label])
            self.assertIn("photo_geometry_scope_fresh", targets[label])
        self.assertNotIn("worker_heartbeat", targets["Workers with unknown status"])
        self.assertIn("worker_heartbeat", targets["Verified active baseline workers"])

    def test_executive_charts_preserve_native_units_and_table_follows_them(self):
        charts = [self.all[i] for i in (9120, 9121)]
        for chart in charts:
            targets = chart["targets"]
            ids = {t["refId"] for t in targets}
            self.assertEqual(len(ids), len(targets))
            fields = chart["fieldConfig"]
            self.assertFalse(fields["overrides"])
            self.assertEqual(fields["defaults"]["unit"], "short")
            self.assertEqual(fields["defaults"]["custom"]["axisPlacement"], "left")
            self.assertEqual(fields["defaults"]["custom"]["axisLabel"], "Outputs/min" if chart["id"] == 9120 else "Outputs")
            self.assertEqual(fields["defaults"]["custom"]["stacking"]["mode"], "none")
            for target in targets:
                self.assertGreaterEqual(len(target["legendFormat"].split(" · ")), 3)
                if chart["id"] == 9120:
                    self.assertTrue(target["legendFormat"].endswith("/min"))
            self.assertEqual(chart["links"][0]["url"].split("=")[-1], "9130")
            legends = " ".join(t["legendFormat"] for t in targets).lower()
            for unit in ("photos", "videos", "batches"):
                self.assertIn(unit, legends)
        self.assertEqual(self.all[9130]["type"], "table")
        table = self.all[9130]["gridPos"]
        self.assertEqual(table["w"], 24)
        self.assertEqual(table["y"], max(c["gridPos"]["y"] + c["gridPos"]["h"] for c in charts)+24)
        self.assertGreaterEqual(self.all[9107]["gridPos"]["y"], table["y"] + table["h"])

    def test_video_trends_use_range_queries_and_preserve_missing_samples(self):
        for ident in (9122,9123,9124,9125,9126):
            p=self.all[ident]
            self.assertEqual(p['type'],'timeseries')
            self.assertEqual(p['fieldConfig']['defaults']['custom']['drawStyle'],'line')
            self.assertFalse(p['fieldConfig']['defaults']['custom']['spanNulls'])
            for t in p['targets']:
                self.assertTrue(t['range']);self.assertFalse(t['instant'])
                self.assertIn('household_video_',t['expr'])
                self.assertNotIn('vector(-1)',t['expr'])
                self.assertNotIn('vector(0)',t['expr'])
        self.assertIn('deriv(',self.all[9124]['targets'][0]['expr'])
        self.assertIn('window_seconds="900"',self.all[9125]['targets'][0]['expr'])

    def test_index_bottleneck_uses_completed_production_phases_not_trials(self):
        query=self.all[9126]['targets'][0]['expr']
        self.assertIn('household_video_index_completed_phase_seconds',query)
        self.assertIn('household_video_index_last_completed_timestamp_seconds',query)
        self.assertIn('unless on()',query)
        self.assertNotIn('pg_trial',query)
        self.assertIn('In-flight attempts and private trials do not feed',self.all[9126]['description'])

    def test_video_exec_uses_piglet_queue_and_separate_index(self):
        for ident in (9101,9102,9103,9104):
            query=self.all[ident]['targets'][2]['expr']
            self.assertIn('household_video_jobs',query)
            self.assertIn('instance="pumped-piglet"',query)
            self.assertIn('queue_available',query)
            self.assertIn('time() - 90',query)
            self.assertNotIn('knowledge_index_video_items',query)
        for ident,state in ((9114,'indexed'),(9115,'pending'),(9116,'held')):
            self.assertIn('state="'+state+'"',self.all[ident]['targets'][0]['expr'])
        self.assertIn('not process occupancy',self.all[9117]['title'])
        self.assertNotIn('video_active_workers',str(self.all[9109]))

    def test_dashboard_fits_kubernetes_configmap_limit(self):
        # Kubernetes accounts for the bytes of the ConfigMap's decoded values.
        path = pathlib.Path(__file__).resolve().parents[2] / "gitops/clusters/homelab/apps/photo-enrichment/knowledge-index-dashboard.yaml"
        lines = path.read_text().split("  knowledge-index.json: |\n", 1)[1].splitlines(keepends=True)
        self.assertTrue(all(line.startswith("    ") for line in lines))
        self.assertLessEqual(len("".join(line[4:] for line in lines).encode()), 1024 * 1024)
