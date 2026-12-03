"""The page: its data is exactly what export.py makes from the saved runs; nothing on it names the company; its words
pass the wording list; phone numbers are masked; nothing on it is a leftover placeholder."""
import hashlib
import json
import pathlib
import re
import subprocess
import sys
import unittest

HERE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import checks  # noqa: E402

SITE = HERE / "site"
DATA = json.loads((SITE / "data.json").read_text()) if (SITE / "data.json").exists() else None


def page_strings():
    out = [DATA["headline"], DATA["sentence"], DATA["ship_line"], DATA["change_head"], DATA["results_head"]]
    out += [r["text"] for r in DATA["reply"]] + DATA.get("reasons", []) + [DATA.get("after_run", "")]
    out += [r["situation"] for r in DATA["rows"]] + [r["check"] for r in DATA["results"]]
    out += [a["ask"] for a in DATA["asks"]] + [a.get("reshaped", "") for a in DATA["asks"]]
    html = (SITE / "index.html").read_text()
    out.append(re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>|<style.*?</style>", " ", html, flags=re.S)))
    return out


@unittest.skipIf(DATA is None, "no page data yet")
class Page(unittest.TestCase):
    def test_data_is_reproducible(self):
        r = subprocess.run([sys.executable, "export.py", DATA["set"], DATA.get("moments_set", "fresh"), "--check"]
                           + (["--practice"] if DATA["practice"] else []), cwd=HERE, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    @unittest.skipUnless((HERE / "tests" / "forbidden-hashes.json").exists(), "the hashed name list stays private")
    def test_no_company_name(self):
        hashes = set(json.loads((HERE / "tests" / "forbidden-hashes.json").read_text())["hashes"])
        n = json.loads((HERE / "tests" / "forbidden-hashes.json").read_text())["max_words"]
        files = [SITE / "index.html", SITE / "app.js", SITE / "style.css", SITE / "data.json"] + sorted((SITE / "calls").glob("*.json"))
        for f in files:
            words = re.findall(r"[a-z0-9+]+", f.read_text().lower())
            for k in range(1, n + 1):
                for i in range(len(words) - k + 1):
                    h = hashlib.sha256(" ".join(words[i:i + k]).encode()).hexdigest()
                    self.assertNotIn(h, hashes, f"{f.name}: a word that must not appear")

    def test_wording(self):
        for s in page_strings():
            self.assertEqual(checks.wording_hits(s, where="page"), [], s[:120])

    def test_no_placeholders_and_three_numbers(self):
        for s in page_strings():
            self.assertNotIn("[", s.replace("[number]", ""), s[:120])
            self.assertNotIn("{", s, s[:120])
        self.assertNotRegex(DATA["sentence"], r"\d", "the sentence must carry no number")
        self.assertLessEqual(len(re.findall(r"\d+", DATA["headline"])), 3)

    def test_numbers_masked(self):
        for f in sorted((SITE / "calls").glob("*.json")):
            text = f.read_text()
            for m in re.finditer(r"\(?\d{3}\)?[\s.-]*\d{3}[\s.-]*\d{4}", text):
                self.assertRegex(re.sub(r"\D", "", m.group()), r"55501\d\d$", f.name)

    def test_headline_matches_its_own_rule(self):
        """The headline's two counts, recomputed from the rows in the plain words of the headline."""
        two = [r for r in DATA["rows"] if r["group"] == "two"]
        self.assertEqual(sum(r["after"]["right"] for r in two), DATA["numbers"]["X"])
        self.assertEqual(sum(r["before"]["right"] for r in two), DATA["numbers"]["Y"])
        X, Y = DATA["numbers"]["X"], DATA["numbers"]["Y"]
        if X == Y == len(two):
            self.assertIn("all\u00a0" + str(len(two)), DATA["headline"])
        else:
            self.assertIn(str(X) + "\u00a0of\u00a0" + str(len(two)), DATA["headline"])


if __name__ == "__main__":
    unittest.main()
