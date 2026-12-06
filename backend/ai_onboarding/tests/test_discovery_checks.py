"""Step 2 check toolbox: every check type with pass, fail and edge cases (synthetic data, no DB).
The data here is invented for the tests and unrelated to any fixture organization."""
from datetime import date

from django.test import SimpleTestCase

from ai_onboarding import discovery_checks as dc

REF = date(2030, 6, 30)


def table(fid, name, header, rows):
    out = []
    for n, row in enumerate(rows, start=2):
        values = dict(zip(header, row))
        out.append({"locator": {"row": n}, "values": values,
                    "text": " | ".join(f"{k}: {v}" for k, v in values.items() if v != "")})
    return dc.SourceFile(fid, name, f"ev-{fid}", list(header), out)


def document(fid, name, lines):
    return dc.SourceFile(fid, name, f"ev-{fid}",
                         lines=[{"locator": {"page": 1, "line": n}, "text": t} for n, t in enumerate(lines, start=1)])


def rows_of(result):
    return [u["locator"]["row"] for u in result["failing_units"]]


class CheckToolboxTests(SimpleTestCase):
    def setUp(self):
        self.people = table("F1", "people.csv", ["pid", "name", "gone_on"],
                            [["P1", "Ana", "2030-01-10"], ["P2", "Ben", "2030-02-11"], ["P3", "Cy", ""]])
        self.logins = table("F2", "logins.csv", ["login", "person", "state", "hosts"],
                            [["ana", "p1", "On", "h1"], ["ben", "P2", "Off", "h2"], ["dee", "P9", "On", "h3"],
                             ["ana2", "P1", "Off", "h4"]])
        self.files = {"F1": self.people, "F2": self.logins}

    def run_check(self, check, threshold=None, **p):
        return dc.run_check(check, self.files, p, threshold=threshold, reference_date=REF)

    # cross_file_match -------------------------------------------------------------------------
    def test_cross_file_match_found_with_condition_case_insensitive(self):
        r = self.run_check("cross_file_match", file="F1", key_column="pid", other_file="F2", other_key_column="person",
                           other_where_column="state", other_where_values=["on"])
        self.assertEqual((r["outcome"], r["counts"]), ("fail", {"keys_checked": 3, "found": 1}))
        self.assertEqual([(u["file_id"], u["locator"]["row"]) for u in r["failing_units"]], [("F1", 2), ("F2", 2)])
        self.assertIn("1 of 3 pid values in people.csv are found in logins.csv", r["condition"])
        none = self.run_check("cross_file_match", file="F1", key_column="pid", other_file="F2", other_key_column="person",
                              other_where_column="state", other_where_values=["Disabled"])
        self.assertEqual((none["outcome"], none["failing_units"]), ("pass", []))

    def test_cross_file_match_not_found_mode_and_empty_keys(self):
        self.people.rows.append({"locator": {"row": 5}, "values": {"pid": "", "name": "Nobody"}, "text": "name: Nobody"})
        r = self.run_check("cross_file_match", file="F1", key_column="pid", other_file="F2", other_key_column="person",
                           mode="not_found")
        self.assertEqual((r["outcome"], r["counts"]["keys_checked"], rows_of(r)), ("fail", 3, [4]))  # empty key ignored

    # empty_column -----------------------------------------------------------------------------
    def test_empty_column(self):
        empty = table("F3", "jobs.csv", ["job", "verified"], [["a", ""], ["b", " "], ["c", "-"]])
        partly = table("F4", "jobs2.csv", ["job", "verified"], [["a", ""], ["b", "yes"]])
        self.files.update(F3=empty, F4=partly)
        r = self.run_check("empty_column", file="F3", column="verified")
        self.assertEqual((r["outcome"], r["counts"], rows_of(r)), ("fail", {"rows": 3, "empty": 3}, [2, 3, 4]))
        self.assertEqual(self.run_check("empty_column", file="F4", column="verified")["outcome"], "pass")
        self.files["F5"] = table("F5", "none.csv", ["job", "verified"], [])
        self.assertEqual(self.run_check("empty_column", file="F5", column="verified")["outcome"], "pass")  # no rows

    # stale_date -------------------------------------------------------------------------------
    def test_stale_date_latest_and_each(self):
        log = table("F3", "reviews.csv", ["when", "who"],
                    [["2030-01-02", "a"], ["2030-03-01T10:00:00Z", "b"], ["not a date", "c"]])
        self.files["F3"] = log
        r = self.run_check("stale_date", 30, file="F3", date_column="when")
        self.assertEqual((r["outcome"], r["counts"]["latest_date"], r["counts"]["age_days"], rows_of(r)),
                         ("fail", "2030-03-01", 121, [3]))
        self.assertEqual(self.run_check("stale_date", 200, file="F3", date_column="when")["outcome"], "pass")
        each = self.run_check("stale_date", 150, file="F3", date_column="when", mode="each")
        self.assertEqual((each["outcome"], each["counts"]["older_than_limit"], each["counts"]["undated"], rows_of(each)),
                         ("fail", 1, 1, [2, 4]))
        self.assertEqual(self.run_check("stale_date", 30, file="F3", date_column="who")["outcome"], "not_run")

    def test_dates_day_first_and_iso_with_time(self):
        self.assertEqual(dc.parse_date("05/04/2030"), date(2030, 4, 5))
        self.assertEqual(dc.parse_date("2030-04-05T23:59:59Z"), date(2030, 4, 5))
        self.assertIsNone(dc.parse_date("Never"))

    # ratio_threshold --------------------------------------------------------------------------
    def test_ratio_threshold(self):
        course = table("F3", "course.xlsx", ["who", "state", "unit"],
                       [["a", "Done", "X"], ["b", "done", "X"], ["c", "Pending", "Y"], ["d", "Done", "Y"]])
        self.files["F3"] = course
        r = self.run_check("ratio_threshold", 0.9, file="F3", column="state", values=["Done"])
        self.assertEqual((r["outcome"], r["counts"]["ratio"], rows_of(r)), ("fail", 0.75, [4]))
        self.assertIn("3 of 4 rows (75.0%)", r["condition"])
        self.assertEqual(self.run_check("ratio_threshold", 0.75, file="F3", column="state", values=["Done"])["outcome"], "pass")
        only_x = self.run_check("ratio_threshold", 1.0, file="F3", column="state", values=["Done"],
                                where_column="unit", where_values=["X"])
        self.assertEqual((only_x["outcome"], only_x["counts"]["rows"]), ("pass", 2))
        self.assertEqual(self.run_check("ratio_threshold", 1.0, file="F3", column="state", values=["Done"],
                                        where_column="unit", where_values=["Z"])["outcome"], "not_run")

    # open_too_long ----------------------------------------------------------------------------
    def test_open_too_long_by_date_or_days_with_status_and_filter(self):
        items = table("F3", "items.csv", ["opened", "level", "state", "age"],
                      [["2030-01-01", "Top", "Open", "180"], ["2030-06-20", "Top", "Open", "10"],
                       ["2030-01-01", "Top", "Closed", "0"], ["2030-01-01", "Low", "Open", "180"], ["", "Top", "Open", ""]])
        self.files["F3"] = items
        r = self.run_check("open_too_long", 30, file="F3", date_column="opened", status_column="state",
                           open_values=["Open"], where_column="level", where_values=["Top"])
        self.assertEqual((r["outcome"], r["counts"]["open_rows"], r["counts"]["too_long"], r["counts"]["undated"], rows_of(r)),
                         ("fail", 3, 1, 1, [2]))
        by_days = self.run_check("open_too_long", 200, file="F3", days_column="age")
        self.assertEqual(by_days["outcome"], "pass")

    # value_in ---------------------------------------------------------------------------------
    def test_value_in(self):
        r = self.run_check("value_in", file="F2", column="state", values=["off"])
        self.assertEqual((r["outcome"], rows_of(r)), ("fail", [3, 5]))
        self.assertEqual(self.run_check("value_in", file="F2", column="state", values=["Unknown"])["outcome"], "pass")

    # shared_usage -----------------------------------------------------------------------------
    def test_shared_usage(self):
        use = table("F3", "use.csv", ["acct", "who", "box"],
                    [["admin", "u1", "b1"], ["admin", "u2", "b1"], ["admin", "U1", "b2"], ["svc", "svc", "b1"],
                     ["svc", "svc", "b2"], ["", "u3", "b3"]])
        self.files["F3"] = use
        r = self.run_check("shared_usage", 1, file="F3", key_column="acct", actor_column="who")
        self.assertEqual((r["outcome"], r["counts"]["shared_keys"], r["counts"]["actors_per_shared_key"], rows_of(r)),
                         ("fail", 1, {"admin": 2}, [2, 3, 4]))
        self.assertEqual(self.run_check("shared_usage", 2, file="F3", key_column="acct", actor_column="who")["outcome"], "pass")
        by_box = self.run_check("shared_usage", 1, file="F3", key_column="acct", actor_column="box")
        self.assertEqual(by_box["counts"]["shared_keys"], 2)  # the chosen actor column decides

    # missing_field ----------------------------------------------------------------------------
    def test_missing_field_records_and_columns(self):
        r = self.run_check("missing_field", file="F1", fields=["gone_on"])
        self.assertEqual((r["outcome"], rows_of(r), r["counts"]["per_field"]), ("fail", [4], {"gone_on": 1}))
        self.assertEqual(self.run_check("missing_field", file="F1", fields=["pid", "name"])["outcome"], "pass")
        cols = self.run_check("missing_field", file="F1", fields=["pid", "approver"], mode="columns")
        self.assertEqual((cols["outcome"], cols["absent_columns"]), ("fail", ["approver"]))

    # document_field ---------------------------------------------------------------------------
    def test_document_field_empty_and_older_than(self):
        self.files["F3"] = document("F3", "rules.pdf", ["Rules", "Signed off by", "Last update: 2028-01-15",
                                                        "Owner Someone", "Signed off by the board each year."])
        empty = self.run_check("document_field", file="F3", label="signed off by", mode="empty")
        self.assertEqual((empty["outcome"], empty["failing_units"][0]["locator"]), ("fail", {"page": 1, "line": 2}))
        old = self.run_check("document_field", 365, file="F3", label="Last update", mode="older_than")
        self.assertEqual((old["outcome"], old["counts"]["age_days"]), ("fail", 897))
        self.assertEqual(self.run_check("document_field", 1000, file="F3", label="Last update", mode="older_than")["outcome"],
                         "pass")
        self.assertEqual(self.run_check("document_field", file="F3", label="Owner", mode="empty")["outcome"], "pass")
        self.assertEqual(self.run_check("document_field", file="F3", label="Approval", mode="empty")["outcome"], "not_run")
        self.assertEqual(self.run_check("document_field", 365, file="F3", label="Owner", mode="older_than")["outcome"],
                         "not_run")  # no date in the value
        # "Own" is not a label of the line "Owner Someone": the label must end at a word boundary.
        self.assertIsNone(dc.find_label(self.files["F3"], "Own")[0])

    def test_units_are_capped_but_counts_are_exact(self):
        many = table("F3", "many.csv", ["x"], [["bad"]] * (dc.MAX_UNITS + 50))
        self.files["F3"] = many
        r = self.run_check("value_in", file="F3", column="x", values=["bad"])
        self.assertEqual((len(r["failing_units"]), r["failing_units_total"], r["counts"]["matching"]),
                         (dc.MAX_UNITS, dc.MAX_UNITS + 50, dc.MAX_UNITS + 50))

    def test_negative_states_and_value_shapes(self):
        for value in ("No", "draft", "Not started", "NEVER", "Disabled", "not approved", "Non-compliant"):
            self.assertTrue(dc.states_negative(value), value)
        for value in ("Yes", "Completed", "Supporting", "Internal", "Critical", "0.3", "None"):
            self.assertFalse(dc.states_negative(value), value)
        self.assertEqual(dc.value_shape("E0903"), dc.value_shape("e1001"))
        self.assertNotEqual(dc.value_shape("ABC-XY-01"), dc.value_shape("AB-CD-001"))

    def test_column_kind(self):
        self.assertEqual(dc.column_kind(self.people, "gone_on"), "dates")
        self.assertEqual(dc.column_kind(self.people, "name"), "text")
        self.assertEqual(dc.column_kind(table("F9", "n.csv", ["n"], [["1"], ["2.5"]]), "n"), "numbers")
